"""
한국투자증권 OpenAPI 저수준 클라이언트

KIS OpenAPI의 모든 HTTP 통신을 담당한다.
인증, 토큰 관리, 시세 조회, 주문/잔고 조회 기능을 제공한다.
"""

import json
import logging
import os
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import requests

from .config import KISConfig

logger = logging.getLogger(__name__)

# KIS 응답 → DataFrame 컬럼 매핑
OHLCV_MAP = {
    "stck_bsop_date": "날짜",
    "stck_oprc": "시가",
    "stck_hgpr": "고가",
    "stck_lwpr": "저가",
    "stck_clpr": "종가",
    "acml_vol": "거래량",
    "acml_tr_pbmn": "거래대금",
    "prdy_ctrt": "등락률",
}

INDEX_MAP = {
    "bsop_date": "날짜",
    "bstp_nmix_prpr": "종가",
    "bstp_nmix_oprc": "시가",
    "bstp_nmix_hgpr": "고가",
    "bstp_nmix_lwpr": "저가",
    "acml_vol": "거래량",
    "acml_tr_pbmn": "거래대금",
}

# 실전/모의 TR_ID 매핑 (신TR 기준 — 구TR은 예고 없이 차단될 수 있음)
TR_IDS = {
    "order_buy": {"prod": "TTTC0012U", "mock": "VTTC0012U"},
    "order_sell": {"prod": "TTTC0011U", "mock": "VTTC0011U"},
    "balance": {"prod": "TTTC8434R", "mock": "VTTC8434R"},
    "orders": {"prod": "TTTC0081R", "mock": "VTTC0081R"},
}

BASE_URLS = {
    "prod": "https://openapi.koreainvestment.com:9443",
    "mock": "https://openapivts.koreainvestment.com:29443",
}


class KISAPIError(Exception):
    """KIS API 에러"""

    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(f"[{code}] {message}")


class KISClient:
    """한국투자증권 OpenAPI 클라이언트"""

    def __init__(self, config: KISConfig):
        self.config = config
        env = "prod" if config.is_production else "mock"
        self.base_url = BASE_URLS[env]
        self.env = env
        self.session = requests.Session()
        self._token: Optional[str] = None
        self._token_expires: Optional[datetime] = None

    # ── 인증 ──────────────────────────────────────────────

    def _get_token(self) -> str:
        """OAuth2 토큰 발급 (파일 캐시 사용)"""
        # 메모리 캐시 확인
        if self._token and self._token_expires and datetime.now() < self._token_expires:
            return self._token

        # 파일 캐시 확인
        cache_path = Path(self.config.token_cache_path).expanduser()
        if cache_path.exists():
            try:
                cached = json.loads(cache_path.read_text())
                expires = datetime.fromisoformat(cached["expires_at"])
                if datetime.now() < expires and cached.get("env") == self.env:
                    self._token = cached["token"]
                    self._token_expires = expires
                    return self._token
            except (json.JSONDecodeError, KeyError, ValueError):
                pass

        # 신규 토큰 발급
        url = f"{self.base_url}/oauth2/tokenP"
        body = {
            "grant_type": "client_credentials",
            "appkey": self.config.app_key,
            "appsecret": self.config.app_secret,
        }
        resp = self.session.post(url, json=body, timeout=self.config.request_timeout)
        resp.raise_for_status()
        data = resp.json()

        self._token = data["access_token"]
        # 토큰 유효기간: 발급 후 약 24시간 (안전하게 23시간으로 설정)
        self._token_expires = datetime.now() + timedelta(hours=23)

        # 파일 캐시 저장
        try:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps({
                "token": self._token,
                "expires_at": self._token_expires.isoformat(),
                "env": self.env,
            }))
        except OSError:
            logger.debug("토큰 캐시 저장 실패")

        return self._token

    def _build_headers(self, tr_id: str, tr_cont: str = "") -> Dict[str, str]:
        """공통 헤더 조합"""
        token = self._get_token()
        headers = {
            "content-type": "application/json; charset=utf-8",
            "authorization": f"Bearer {token}",
            "appkey": self.config.app_key,
            "appsecret": self.config.app_secret,
            "tr_id": tr_id,
        }
        if tr_cont:
            headers["tr_cont"] = tr_cont
        return headers

    # ── 핵심 HTTP 메서드 ──────────────────────────────────

    def _request(
        self,
        method: str,
        path: str,
        tr_id: str,
        params: Optional[Dict] = None,
        body: Optional[Dict] = None,
        paginate: bool = False,
    ) -> Dict[str, Any]:
        """
        핵심 HTTP 요청 메서드

        레이트 리밋, 재시도 (429/5xx, 지수 백오프), 401 시 토큰 갱신,
        paginate=True 시 tr_cont == "M" 자동 연속조회를 지원한다.
        """
        url = f"{self.base_url}{path}"

        all_output = []
        tr_cont_header = ""
        page = 0

        while True:
            # 레이트 리밋
            time.sleep(self.config.rate_limit_delay)

            headers = self._build_headers(tr_id, tr_cont=tr_cont_header)
            last_error = None

            for attempt in range(self.config.max_retries):
                try:
                    if method.upper() == "GET":
                        resp = self.session.get(
                            url, headers=headers, params=params,
                            timeout=self.config.request_timeout,
                        )
                    else:
                        resp = self.session.post(
                            url, headers=headers, json=body,
                            timeout=self.config.request_timeout,
                        )

                    # 401: 토큰 갱신 후 재시도
                    if resp.status_code == 401:
                        self._token = None
                        self._token_expires = None
                        headers = self._build_headers(tr_id, tr_cont=tr_cont_header)
                        continue

                    # 429/5xx: 지수 백오프 재시도
                    if resp.status_code == 429 or resp.status_code >= 500:
                        wait = (2 ** attempt) * 0.5
                        logger.warning(
                            f"HTTP {resp.status_code}, {wait:.1f}s 후 재시도 ({attempt + 1}/{self.config.max_retries})"
                        )
                        time.sleep(wait)
                        continue

                    resp.raise_for_status()
                    data = resp.json()

                    # KIS 비즈니스 에러 확인
                    rt_cd = data.get("rt_cd", "0")
                    if rt_cd != "0":
                        raise KISAPIError(rt_cd, data.get("msg1", "Unknown error"))

                    # 페이징 처리
                    if paginate:
                        output = data.get("output2", data.get("output", []))
                        if isinstance(output, list):
                            all_output.extend(output)
                        else:
                            all_output.append(output)

                        # 연속조회 판단
                        resp_tr_cont = resp.headers.get("tr_cont", "")
                        if resp_tr_cont == "M":
                            tr_cont_header = "N"
                            page += 1
                            # 페이징용 파라미터 업데이트는 호출자가 담당하므로
                            # 여기서는 output의 마지막 날짜로 end_date를 갱신
                            if output and params and "FID_INPUT_DATE_2" in params:
                                last_date = output[-1].get(
                                    "stck_bsop_date",
                                    output[-1].get("bsop_date", ""),
                                )
                                if last_date:
                                    params["FID_INPUT_DATE_2"] = last_date
                            break  # inner retry loop → continue outer pagination loop
                        else:
                            # 더 이상 페이지 없음
                            data["output2"] = all_output
                            return data
                    else:
                        return data

                except KISAPIError:
                    raise
                except requests.exceptions.RequestException as e:
                    last_error = e
                    if attempt < self.config.max_retries - 1:
                        wait = (2 ** attempt) * 0.5
                        time.sleep(wait)
                    continue

            else:
                # 재시도 소진
                if last_error:
                    raise last_error
                if paginate and all_output:
                    data = {"output2": all_output}
                    return data
                raise KISAPIError("RETRY_EXHAUSTED", "최대 재시도 횟수 초과")

            # 페이징 계속 (break from retry loop → continue pagination)
            continue

        # unreachable, but for safety
        return {"output2": all_output} if all_output else {}

    # ── 시세 조회 ─────────────────────────────────────────

    def get_daily_ohlcv(
        self,
        ticker: str,
        start_date: str,
        end_date: str,
    ) -> pd.DataFrame:
        """
        일봉 OHLCV 조회 (날짜 범위 시프트 페이징)

        KIS API는 한 번에 최대 100건을 역순으로 반환하며,
        tr_cont를 이용한 연속조회를 지원하지 않는다.
        따라서 가장 오래된 날짜를 기준으로 end_date를 시프트하며 반복 호출한다.

        Args:
            ticker: 종목코드 (예: "005930")
            start_date: 시작일 "YYYYMMDD"
            end_date: 종료일 "YYYYMMDD"

        Returns:
            DatetimeIndex를 가진 OHLCV DataFrame
        """
        all_rows: List[Dict] = []
        current_end = end_date

        while True:
            time.sleep(self.config.rate_limit_delay)

            params = {
                "FID_COND_MRKT_DIV_CODE": "J",
                "FID_INPUT_ISCD": ticker,
                "FID_INPUT_DATE_1": start_date,
                "FID_INPUT_DATE_2": current_end,
                "FID_PERIOD_DIV_CODE": "D",
                "FID_ORG_ADJ_PRC": "0",
            }

            headers = self._build_headers("FHKST03010100")

            for attempt in range(self.config.max_retries):
                try:
                    resp = self.session.get(
                        f"{self.base_url}/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice",
                        headers=headers, params=params,
                        timeout=self.config.request_timeout,
                    )

                    if resp.status_code == 401:
                        self._token = None
                        self._token_expires = None
                        headers = self._build_headers("FHKST03010100")
                        continue

                    if resp.status_code == 429 or resp.status_code >= 500:
                        time.sleep((2 ** attempt) * 0.5)
                        continue

                    resp.raise_for_status()
                    data = resp.json()

                    rt_cd = data.get("rt_cd", "0")
                    if rt_cd != "0":
                        raise KISAPIError(rt_cd, data.get("msg1", "Unknown error"))

                    break  # 성공

                except KISAPIError:
                    raise
                except requests.exceptions.RequestException:
                    if attempt < self.config.max_retries - 1:
                        time.sleep((2 ** attempt) * 0.5)
                        continue
                    raise
            else:
                break  # 재시도 소진

            output = data.get("output2", [])
            if not output:
                break

            # 유효 데이터만 필터링 (빈 날짜 제외)
            valid = [r for r in output if r.get("stck_bsop_date", "").strip()]
            if not valid:
                break

            all_rows.extend(valid)

            # 100건 미만이면 더 이상 데이터 없음
            if len(valid) < 100:
                break

            # 가장 오래된 날짜를 다음 end_date로 시프트
            oldest = valid[-1]["stck_bsop_date"]
            if oldest <= start_date:
                break
            current_end = oldest

        if not all_rows:
            return pd.DataFrame()

        return self._rows_to_ohlcv_df(all_rows, start_date)

    def _rows_to_ohlcv_df(self, rows: List[Dict], start_date: str) -> pd.DataFrame:
        """KIS 응답 row 리스트 → OHLCV DataFrame 변환"""
        df = pd.DataFrame(rows)

        # 컬럼 매핑
        rename = {k: v for k, v in OHLCV_MAP.items() if k in df.columns}
        df = df.rename(columns=rename)

        # 숫자 변환
        for col in ["시가", "고가", "저가", "종가", "거래량", "거래대금", "등락률"]:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce")

        # 날짜 인덱스
        df["날짜"] = pd.to_datetime(df["날짜"], format="%Y%m%d")
        df = df.set_index("날짜")
        df = df.sort_index()

        # 중복 날짜 제거
        df = df[~df.index.duplicated(keep="first")]

        # start_date 이후만 필터
        start_dt = pd.to_datetime(start_date, format="%Y%m%d")
        df = df[df.index >= start_dt]

        # 필수 컬럼만 유지
        keep_cols = ["시가", "고가", "저가", "종가", "거래량", "거래대금", "등락률"]
        return df[[c for c in keep_cols if c in df.columns]]

    def get_current_price(self, ticker: str) -> Dict[str, Any]:
        """현재가 조회"""
        params = {
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_INPUT_ISCD": ticker,
        }
        data = self._request(
            "GET",
            "/uapi/domestic-stock/v1/quotations/inquire-price",
            tr_id="FHKST01010100",
            params=params,
        )
        return data.get("output", {})

    def get_investor_data(self, ticker: str) -> Dict[str, Any]:
        """투자자별 매매동향 조회"""
        params = {
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_INPUT_ISCD": ticker,
        }
        data = self._request(
            "GET",
            "/uapi/domestic-stock/v1/quotations/inquire-investor",
            tr_id="FHKST01010900",
            params=params,
        )
        return data.get("output", {})

    def get_market_cap_ranking(self, market: str = "J") -> List[Dict]:
        """시가총액 상위 종목 조회 (유니버스용)"""
        params = {
            "FID_COND_MRKT_DIV_CODE": market,
            "FID_COND_SCR_DIV_CODE": "20174",
            "FID_INPUT_ISCD": "",
            "FID_DIV_CLS_CODE": "0",
            "FID_BLNG_CLS_CODE": "0",
            "FID_TRGT_CLS_CODE": "0",
            "FID_TRGT_EXLS_CLS_CODE": "0",
            "FID_INPUT_PRICE_1": "",
            "FID_INPUT_PRICE_2": "",
            "FID_VOL_CNT": "",
            "FID_INPUT_DATE_1": "",
        }
        data = self._request(
            "GET",
            "/uapi/domestic-stock/v1/ranking/market-cap",
            tr_id="FHPST01740000",
            params=params,
        )
        return data.get("output", [])

    def get_volume_ranking(self, market: str = "J") -> List[Dict]:
        """거래량 순위 조회"""
        params = {
            "FID_COND_MRKT_DIV_CODE": market,
            "FID_COND_SCR_DIV_CODE": "20171",
            "FID_INPUT_ISCD": "0000",
            "FID_DIV_CLS_CODE": "0",
            "FID_BLNG_CLS_CODE": "0",
            "FID_TRGT_CLS_CODE": "111111111",
            "FID_TRGT_EXLS_CLS_CODE": "000000",
            "FID_INPUT_PRICE_1": "0",
            "FID_INPUT_PRICE_2": "0",
            "FID_VOL_CNT": "0",
            "FID_INPUT_DATE_1": "",
        }
        data = self._request(
            "GET",
            "/uapi/domestic-stock/v1/quotations/volume-rank",
            tr_id="FHPST01710000",
            params=params,
        )
        return data.get("output", [])

    def get_index_daily_price(
        self,
        index_code: str,
        start_date: str,
        end_date: str,
    ) -> pd.DataFrame:
        """
        지수 일봉 조회

        KIS API는 FID_INPUT_DATE_1 하나만 받으며 (FID_INPUT_DATE_2 미지원),
        해당 날짜부터 역순으로 최대 100건을 반환한다.
        tr_cont 연속조회를 지원하지 않으므로 날짜 시프트로 페이징한다.

        실전투자 전용 API (모의투자 미지원).

        Args:
            index_code: KIS 지수코드 (KOSPI: "0001", KOSDAQ: "1001")
            start_date, end_date: "YYYYMMDD"
        """
        all_rows: List[Dict] = []
        current_date = end_date

        while True:
            time.sleep(self.config.rate_limit_delay)

            params = {
                "FID_COND_MRKT_DIV_CODE": "U",
                "FID_INPUT_ISCD": index_code,
                "FID_INPUT_DATE_1": current_date,
                "FID_PERIOD_DIV_CODE": "D",
            }

            headers = self._build_headers("FHPUP02120000")

            try:
                resp = self.session.get(
                    f"{self.base_url}/uapi/domestic-stock/v1/quotations/inquire-index-daily-price",
                    headers=headers, params=params,
                    timeout=self.config.request_timeout,
                )
                resp.raise_for_status()
                data = resp.json()

                rt_cd = data.get("rt_cd", "0")
                if rt_cd != "0":
                    raise KISAPIError(rt_cd, data.get("msg1", "Unknown error"))

                output = data.get("output2", [])
                if not output:
                    break

                valid = [r for r in output if r.get("bsop_date", "").strip()]
                if not valid:
                    break

                all_rows.extend(valid)

                # 100건 미만이면 더 이상 데이터 없음
                if len(valid) < 100:
                    break

                # 가장 오래된 날짜로 시프트
                oldest = valid[-1]["bsop_date"]
                if oldest <= start_date:
                    break
                current_date = oldest

            except KISAPIError:
                raise
            except requests.exceptions.RequestException as e:
                logger.error(f"지수 데이터 조회 실패: {e}")
                break

        if not all_rows:
            return pd.DataFrame()

        df = pd.DataFrame(all_rows)
        rename = {k: v for k, v in INDEX_MAP.items() if k in df.columns}
        df = df.rename(columns=rename)

        for col in ["시가", "고가", "저가", "종가", "거래량", "거래대금"]:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce")

        df["날짜"] = pd.to_datetime(df["날짜"], format="%Y%m%d")
        df = df.set_index("날짜")
        df = df.sort_index()
        df = df[~df.index.duplicated(keep="first")]

        start_dt = pd.to_datetime(start_date, format="%Y%m%d")
        df = df[df.index >= start_dt]

        keep_cols = ["시가", "고가", "저가", "종가", "거래량", "거래대금"]
        return df[[c for c in keep_cols if c in df.columns]]

    # ── 주문/계좌 ─────────────────────────────────────────

    def order_cash(
        self,
        ticker: str,
        side: str,
        qty: int,
        price: int = 0,
    ) -> Dict[str, Any]:
        """
        현금 매수/매도 주문

        Args:
            ticker: 종목코드
            side: "buy" or "sell"
            qty: 수량
            price: 가격 (0이면 시장가)
        """
        if side == "buy":
            tr_id = TR_IDS["order_buy"][self.env]
        else:
            tr_id = TR_IDS["order_sell"][self.env]

        # 주문 유형: "01"=시장가, "00"=지정가
        ord_dvsn = "01" if price == 0 else "00"

        acct_prefix = self.config.account_no[:8]
        acct_suffix = self.config.account_no[8:]

        body = {
            "CANO": acct_prefix,
            "ACNT_PRDT_CD": acct_suffix,
            "PDNO": ticker,
            "ORD_DVSN": ord_dvsn,
            "ORD_QTY": str(qty),
            "ORD_UNPR": str(price),
        }

        data = self._request(
            "POST",
            "/uapi/domestic-stock/v1/trading/order-cash",
            tr_id=tr_id,
            body=body,
        )
        return data.get("output", {})

    def get_balance(self) -> Tuple[List[Dict], Dict]:
        """
        계좌 잔고 조회

        Returns:
            (보유종목 리스트, 계좌 요약)
        """
        tr_id = TR_IDS["balance"][self.env]
        acct_prefix = self.config.account_no[:8]
        acct_suffix = self.config.account_no[8:]

        params = {
            "CANO": acct_prefix,
            "ACNT_PRDT_CD": acct_suffix,
            "AFHR_FLPR_YN": "N",
            "OFL_YN": "",
            "INQR_DVSN": "02",
            "UNPR_DVSN": "01",
            "FUND_STTL_ICLD_YN": "N",
            "FNCG_AMT_AUTO_RDPT_YN": "N",
            "PRCS_DVSN": "01",
            "CTX_AREA_FK100": "",
            "CTX_AREA_NK100": "",
        }

        data = self._request(
            "GET",
            "/uapi/domestic-stock/v1/trading/inquire-balance",
            tr_id=tr_id,
            params=params,
        )

        positions = data.get("output1", [])
        summary = data.get("output2", [{}])
        if isinstance(summary, list):
            summary = summary[0] if summary else {}

        return positions, summary

    def get_orders(self) -> List[Dict]:
        """체결 내역 조회"""
        tr_id = TR_IDS["orders"][self.env]
        acct_prefix = self.config.account_no[:8]
        acct_suffix = self.config.account_no[8:]

        today = datetime.now().strftime("%Y%m%d")
        params = {
            "CANO": acct_prefix,
            "ACNT_PRDT_CD": acct_suffix,
            "INQR_STRT_DT": today,
            "INQR_END_DT": today,
            "SLL_BUY_DVSN_CD": "00",
            "INQR_DVSN": "00",
            "PDNO": "",
            "CCLD_DVSN": "01",
            "ORD_GNO_BRNO": "",
            "ODNO": "",
            "INQR_DVSN_3": "00",
            "INQR_DVSN_1": "",
            "EXCG_ID_DVSN_CD": "ALL",
            "CTX_AREA_FK100": "",
            "CTX_AREA_NK100": "",
        }

        data = self._request(
            "GET",
            "/uapi/domestic-stock/v1/trading/inquire-daily-ccld",
            tr_id=tr_id,
            params=params,
        )

        return data.get("output1", [])
