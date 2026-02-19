"""
종가 배팅 자동 종목 선정 모델 - 데이터 수집 모듈

pykrx / FinanceDataReader / KIS OpenAPI 이중 소스 데이터 수집,
투자자별 매매 데이터 수집을 담당한다.
"""

import logging
import os
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional

import pandas as pd

from .config import Config
from .kis_client import KISClient

try:
    from pykrx import stock
except ImportError:
    stock = None

logger = logging.getLogger(__name__)

# pykrx 지수코드 → KIS 지수코드 매핑
INDEX_CODE_MAP_TO_KIS = {
    "1001": "0001",   # KOSPI
    "2001": "1001",   # KOSDAQ
}


class DataCollector:
    """한국 주식 데이터 수집기"""

    def __init__(self, config: Config):
        self.config = config
        self.cache_dir = config.data.data_cache_dir
        os.makedirs(self.cache_dir, exist_ok=True)

        self._kis_client = None
        self._ticker_name_cache: Dict[str, str] = {}

        if config.data.primary_source in ("kis", "hybrid"):
            self._kis_client = KISClient(config.kis)

    # ── 유니버스 ──────────────────────────────────────────

    def get_universe(self, date: Optional[str] = None) -> Dict[str, List[str]]:
        """
        투자 유니버스 선정

        Returns:
            {"KOSPI": ["005930", ...], "KOSDAQ": ["068270", ...]}
        """
        if self.config.data.primary_source == "kis":
            return self._get_universe_kis()
        # hybrid: 유니버스는 FDR(pykrx), 데이터 수집은 KIS
        return self._get_universe_fdr()

    def _get_universe_fdr(self) -> Dict[str, List[str]]:
        """FinanceDataReader 기반 유니버스"""
        import FinanceDataReader as fdr

        universe = {}
        market_map = {"KOSPI": "KOSPI", "KOSDAQ": "KOSDAQ"}

        for market in self.config.data.markets:
            try:
                fdr_market = market_map.get(market, market)
                listing = fdr.StockListing(fdr_market)

                if listing.empty:
                    logger.warning(f"{market} 종목 목록 조회 결과 없음")
                    universe[market] = []
                    continue

                for col in ["Close", "Marcap", "Volume", "Amount"]:
                    if col in listing.columns:
                        listing[col] = pd.to_numeric(listing[col], errors="coerce")

                min_cap = self.config.data.min_market_cap * 100_000_000
                min_vol = self.config.data.min_avg_volume
                min_trade_val = self.config.data.min_avg_trade_value * 100_000_000

                filtered = listing[
                    (listing["Marcap"] >= min_cap)
                    & (listing["Volume"] >= min_vol)
                    & (listing["Amount"] >= min_trade_val)
                    & (listing["Close"] > 0)
                ]

                filtered = filtered[filtered["Code"].str[-1] == "0"]
                filtered = filtered.sort_values("Marcap", ascending=False)

                universe[market] = filtered["Code"].tolist()
                logger.info(
                    f"{market} 유니버스: {len(filtered)}개 종목 "
                    f"(전체 {len(listing)}개 중)"
                )

            except Exception as e:
                logger.error(f"{market} 유니버스 조회 실패: {e}")
                universe[market] = []

        return universe

    def _get_universe_kis(self) -> Dict[str, List[str]]:
        """KIS OpenAPI 기반 유니버스 (시가총액 상위)

        KIS 시가총액 랭킹 API는 KOSPI("J")만 지원하며,
        KOSDAQ은 미지원이므로 KOSPI 결과를 전체 유니버스로 사용한다.
        stck_avls 필드는 억원 단위.
        """
        universe = {}

        try:
            ranking = self._kis_client.get_market_cap_ranking(market="J")

            tickers = []
            for item in ranking:
                ticker = item.get("mksc_shrn_iscd", "")
                if not ticker:
                    continue

                # 우선주 제외
                if ticker[-1] != "0":
                    continue

                # 시가총액 필터 — stck_avls 단위: 억원, min_market_cap 단위: 억원
                marcap = int(item.get("stck_avls", "0") or "0")
                if marcap < self.config.data.min_market_cap:
                    continue

                # 거래량 필터
                volume = int(item.get("acml_vol", "0") or "0")
                if volume < self.config.data.min_avg_volume:
                    continue

                tickers.append(ticker)

                # 종목명 캐시
                name = item.get("hts_kor_isnm", "")
                if name:
                    self._ticker_name_cache[ticker] = name

            # KOSPI에 할당, KOSDAQ은 빈 리스트 (KIS 랭킹 API 미지원)
            for market in self.config.data.markets:
                if market == "KOSPI":
                    universe[market] = tickers
                else:
                    universe[market] = []

            logger.info(f"유니버스 (KIS): {len(tickers)}개 종목")

        except Exception as e:
            logger.error(f"유니버스 조회 실패 (KIS): {e}")
            for market in self.config.data.markets:
                universe[market] = []

        return universe

    # ── 개별 종목 데이터 ──────────────────────────────────

    def collect_stock_data(
        self,
        ticker: str,
        start_date: str,
        end_date: str,
    ) -> Optional[pd.DataFrame]:
        """
        개별 종목 데이터 수집 (OHLCV + 투자자별 순매수)

        Returns:
            columns: 시가, 고가, 저가, 종가, 거래량, 등락률,
                     (가용 시) 기관합계, 외국인합계, 개인
        """
        if self.config.data.primary_source in ("kis", "hybrid"):
            return self._collect_stock_data_kis(ticker, start_date, end_date)
        return self._collect_stock_data_pykrx(ticker, start_date, end_date)

    def _collect_stock_data_pykrx(
        self, ticker: str, start_date: str, end_date: str,
    ) -> Optional[pd.DataFrame]:
        """pykrx 기반 종목 데이터 수집 (기존 로직)"""
        try:
            ohlcv = stock.get_market_ohlcv_by_date(start_date, end_date, ticker)
            if ohlcv.empty:
                logger.warning(f"{ticker}: OHLCV 데이터 없음")
                return None

            if "거래대금" not in ohlcv.columns:
                ohlcv["거래대금"] = ohlcv["종가"] * ohlcv["거래량"]

            time.sleep(self.config.data.api_call_delay)

            investor_merged = False
            try:
                investor = stock.get_market_trading_value_by_date(
                    start_date, end_date, ticker
                )
                if not investor.empty:
                    cols = []
                    for col in ["기관합계", "외국인합계", "개인"]:
                        if col in investor.columns:
                            cols.append(col)
                    if cols:
                        ohlcv = ohlcv.join(investor[cols], how="left")
                        investor_merged = True
            except Exception:
                pass

            if not investor_merged:
                try:
                    naver_inv = self._fetch_investor_data(ticker, start_date, end_date)
                    if naver_inv is not None and not naver_inv.empty:
                        cols = [c for c in ["기관합계", "외국인합계"] if c in naver_inv.columns]
                        if cols:
                            ohlcv = ohlcv.join(naver_inv[cols], how="left")
                except Exception:
                    pass

            time.sleep(self.config.data.api_call_delay)
            return ohlcv

        except Exception as e:
            logger.error(f"{ticker} 데이터 수집 실패: {e}")
            return None

    def _collect_stock_data_kis(
        self, ticker: str, start_date: str, end_date: str,
    ) -> Optional[pd.DataFrame]:
        """KIS OpenAPI 기반 종목 데이터 수집"""
        try:
            ohlcv = self._kis_client.get_daily_ohlcv(ticker, start_date, end_date)
            if ohlcv.empty:
                logger.warning(f"{ticker}: OHLCV 데이터 없음 (KIS)")
                return None

            # 거래대금 없으면 근사치
            if "거래대금" not in ohlcv.columns:
                ohlcv["거래대금"] = ohlcv["종가"] * ohlcv["거래량"]

            # 투자자 데이터 (KIS investor API는 당일/최근만 제공 → 히스토리컬은 생략)
            # 기관/외국인 데이터는 가용 시 추가
            try:
                inv = self._kis_client.get_investor_data(ticker)
                if inv and isinstance(inv, list) and len(inv) > 0:
                    # KIS investor data는 최근 데이터만 제공하므로
                    # 히스토리컬 분석에는 제한적
                    logger.debug(f"{ticker}: 투자자 데이터 가용 (당일 한정)")
            except Exception:
                pass

            return ohlcv

        except Exception as e:
            logger.error(f"{ticker} 데이터 수집 실패 (KIS): {e}")
            return None

    # ── 복수 종목 수집 ────────────────────────────────────

    def collect_all(
        self,
        tickers: List[str],
        start_date: str,
        end_date: str,
    ) -> Dict[str, pd.DataFrame]:
        """복수 종목 일괄 데이터 수집"""
        all_data: Dict[str, pd.DataFrame] = {}
        total = len(tickers)

        for idx, ticker in enumerate(tickers, 1):
            if idx % 50 == 0:
                logger.info(f"데이터 수집 진행: {idx}/{total}")

            df = self.collect_stock_data(ticker, start_date, end_date)
            if df is not None and len(df) >= 60:
                all_data[ticker] = df

        logger.info(f"데이터 수집 완료: {len(all_data)}/{total} 종목")
        return all_data

    # ── 시장 지수 ─────────────────────────────────────────

    def collect_market_index(
        self,
        index_ticker: str,
        start_date: str,
        end_date: str,
    ) -> Optional[pd.DataFrame]:
        """
        시장 지수 데이터 수집

        Args:
            index_ticker: pykrx 코드 기준 ("1001" KOSPI, "2001" KOSDAQ)
        """
        if self.config.data.primary_source in ("kis", "hybrid"):
            return self._collect_market_index_kis(index_ticker, start_date, end_date)
        return self._collect_market_index_pykrx(index_ticker, start_date, end_date)

    def _collect_market_index_pykrx(
        self, index_ticker: str, start_date: str, end_date: str,
    ) -> Optional[pd.DataFrame]:
        """pykrx 기반 지수 데이터"""
        try:
            df = stock.get_index_ohlcv_by_date(start_date, end_date, index_ticker)
            return df
        except Exception as e:
            logger.error(f"지수 {index_ticker} 데이터 수집 실패: {e}")
            return None

    def _collect_market_index_kis(
        self, index_ticker: str, start_date: str, end_date: str,
    ) -> Optional[pd.DataFrame]:
        """KIS OpenAPI 기반 지수 데이터"""
        try:
            kis_code = INDEX_CODE_MAP_TO_KIS.get(index_ticker, index_ticker)
            df = self._kis_client.get_index_daily_price(kis_code, start_date, end_date)
            if df.empty:
                return None
            return df
        except Exception as e:
            logger.error(f"지수 {index_ticker} 데이터 수집 실패 (KIS): {e}")
            return None

    # ── 스냅샷 ────────────────────────────────────────────

    def get_all_tickers_snapshot(self, date: str, market: str = "KOSPI") -> Optional[pd.DataFrame]:
        """특정일 전체 종목 시세 스냅샷 (스크리닝용)"""
        try:
            ohlcv = stock.get_market_ohlcv_by_ticker(date, market)
            cap = stock.get_market_cap_by_ticker(date, market)
            investor = stock.get_market_trading_value_by_ticker(date, market)

            df = ohlcv.join(cap[["시가총액"]], how="inner")

            if not investor.empty:
                inv_cols = [c for c in ["기관합계", "외국인합계", "개인"] if c in investor.columns]
                if inv_cols:
                    df = df.join(investor[inv_cols], how="left")

            return df

        except Exception as e:
            logger.error(f"전체 종목 스냅샷 실패: {e}")
            return None

    # ── 종목명 ────────────────────────────────────────────

    def get_ticker_name(self, ticker: str) -> str:
        """종목코드 → 종목명"""
        # 캐시 확인
        if ticker in self._ticker_name_cache:
            return self._ticker_name_cache[ticker]

        if self.config.data.primary_source == "kis":
            return self._get_ticker_name_kis(ticker)
        # hybrid와 pykrx 모두 pykrx로 종목명 조회 (API 호출 절약)
        return self._get_ticker_name_pykrx(ticker)

    def _get_ticker_name_pykrx(self, ticker: str) -> str:
        """pykrx 기반 종목명"""
        try:
            name = stock.get_market_ticker_name(ticker)
            self._ticker_name_cache[ticker] = name
            return name
        except Exception:
            return ticker

    def _get_ticker_name_kis(self, ticker: str) -> str:
        """KIS 현재가 API에서 종목명 추출"""
        try:
            price_data = self._kis_client.get_current_price(ticker)
            name = price_data.get("hts_kor_isnm", ticker)
            self._ticker_name_cache[ticker] = name
            return name
        except Exception:
            return ticker

    # ── 투자자 데이터 폴백 ────────────────────────────────

    def _fetch_investor_data(
        self,
        ticker: str,
        start_date: str,
        end_date: str,
    ) -> Optional[pd.DataFrame]:
        """pykrx 실패 시 네이버 금융에서 투자자 데이터 크롤링"""
        try:
            return self._crawl_naver_investor(ticker, start_date, end_date)
        except Exception as e:
            logger.debug(f"{ticker} 네이버 투자자 데이터 크롤링 실패: {e}")
            return None

    @staticmethod
    def _crawl_naver_investor(
        ticker: str,
        start_date: str,
        end_date: str,
    ) -> Optional[pd.DataFrame]:
        """네이버 금융에서 외국인/기관 순매수 데이터 수집"""
        import requests
        from io import StringIO

        url = f"https://finance.naver.com/item/frgn.naver?code={ticker}"
        headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"
        }

        all_rows = []
        sd = datetime.strptime(start_date, "%Y%m%d")
        ed = datetime.strptime(end_date, "%Y%m%d")

        for page in range(1, 11):
            try:
                resp = requests.get(
                    url, params={"page": page}, headers=headers, timeout=10
                )
                resp.encoding = "euc-kr"
                tables = pd.read_html(StringIO(resp.text), header=0)
                if not tables:
                    break

                tbl = None
                for t in tables:
                    if "외국인" in str(t.columns):
                        tbl = t
                        break
                if tbl is None or tbl.empty:
                    break

                tbl = tbl.dropna(subset=[tbl.columns[0]])
                tbl["날짜"] = pd.to_datetime(tbl.iloc[:, 0], errors="coerce")
                tbl = tbl.dropna(subset=["날짜"])

                tbl = tbl[(tbl["날짜"] >= sd) & (tbl["날짜"] <= ed)]

                if tbl.empty:
                    if tbl["날짜"].min() < sd if len(tbl) > 0 else True:
                        break
                    continue

                row_data = pd.DataFrame(index=tbl["날짜"])
                for col in tbl.columns:
                    col_str = str(col)
                    if "외국인" in col_str and "순매" in col_str:
                        row_data["외국인합계"] = pd.to_numeric(
                            tbl[col].str.replace(",", "", regex=False)
                            if tbl[col].dtype == object else tbl[col],
                            errors="coerce",
                        ).values
                    elif "기관" in col_str and "순매" in col_str:
                        row_data["기관합계"] = pd.to_numeric(
                            tbl[col].str.replace(",", "", regex=False)
                            if tbl[col].dtype == object else tbl[col],
                            errors="coerce",
                        ).values

                if not row_data.empty:
                    all_rows.append(row_data)

                time.sleep(0.3)
            except Exception:
                break

        if not all_rows:
            return None

        result = pd.concat(all_rows)
        result = result[~result.index.duplicated(keep="first")]
        result = result.sort_index()
        return result

    # ── 캐시 ──────────────────────────────────────────────

    def save_cache(self, data: Dict[str, pd.DataFrame], prefix: str = "daily") -> None:
        """데이터 캐시 저장"""
        for ticker, df in data.items():
            filepath = os.path.join(self.cache_dir, f"{prefix}_{ticker}.parquet")
            df.to_parquet(filepath)

    def load_cache(self, ticker: str, prefix: str = "daily") -> Optional[pd.DataFrame]:
        """데이터 캐시 로드"""
        filepath = os.path.join(self.cache_dir, f"{prefix}_{ticker}.parquet")
        if os.path.exists(filepath):
            return pd.read_parquet(filepath)
        return None

    @staticmethod
    def _get_prev_trading_date(date_str: str, max_lookback: int = 10) -> str:
        """이전 거래일 찾기 (삼성전자 데이터로 확인)"""
        dt = datetime.strptime(date_str, "%Y%m%d")
        for i in range(1, max_lookback + 1):
            prev = dt - timedelta(days=i)
            prev_str = prev.strftime("%Y%m%d")
            try:
                ohlcv = stock.get_market_ohlcv_by_date(prev_str, prev_str, "005930")
                if not ohlcv.empty:
                    return prev_str
            except Exception:
                continue
        return date_str
