"""
종가 배팅 자동 종목 선정 모델 - 종목 스크리닝 및 랭킹 모듈

전체 종목을 필터링하고, 시그널 기반으로 랭킹하여 상위 N개를 선정한다.
업종별 분산을 고려하여 최종 종목 리스트를 결정한다.
"""

import logging
from typing import Dict, List, Optional, Tuple

import pandas as pd

from .config import Config
from .data_collector import DataCollector
from .indicators import TechnicalIndicators
from .signals import CompositeSignalGenerator, Signal

logger = logging.getLogger(__name__)


class StockScreener:
    """종목 스크리닝 및 랭킹 시스템"""

    def __init__(self, config: Config):
        self.config = config
        self.collector = DataCollector(config)
        self.indicators = TechnicalIndicators(config.indicators)
        self.signal_gen = CompositeSignalGenerator(config)

    def run_screening(
        self,
        date: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> List[Signal]:
        """
        종목 스크리닝 전체 파이프라인 실행

        1. 유니버스 선정
        2. 데이터 수집
        3. 기술적 지표 계산
        4. 시장 환경 분석
        5. 시그널 생성
        6. 최종 종목 선정

        Returns:
            랭킹된 Signal 리스트
        """
        # 1. 유니버스 선정
        logger.info("[1/6] 유니버스 선정 중...")
        universe = self.collector.get_universe(date)
        all_tickers = []
        for market, tickers in universe.items():
            all_tickers.extend(tickers)
        logger.info(f"  유니버스 크기: {len(all_tickers)}개 종목")

        if not all_tickers:
            logger.warning("유니버스가 비어있습니다.")
            return []

        if not start_date or not end_date:
            from datetime import datetime, timedelta
            ed = datetime.now()
            sd = ed - timedelta(days=400)  # 약 1.5년
            start_date = sd.strftime("%Y%m%d")
            end_date = ed.strftime("%Y%m%d")

        # 2. 데이터 수집
        logger.info("[2/6] 데이터 수집 중...")
        raw_data = self.collector.collect_all(all_tickers, start_date, end_date)

        # 3. 기술적 지표 계산
        logger.info("[3/6] 기술적 지표 계산 중...")
        enriched_data = {}
        for ticker, df in raw_data.items():
            try:
                enriched = self.indicators.calculate_all(df)
                enriched_data[ticker] = enriched
            except Exception as e:
                logger.debug(f"{ticker} 지표 계산 실패: {e}")

        logger.info(f"  지표 계산 완료: {len(enriched_data)}개 종목")

        # 4. 시장 환경 분석
        logger.info("[4/6] 시장 환경 분석 중...")
        market_return = self._get_market_return(start_date, end_date)
        logger.info(f"  시장 당일 수익률: {market_return*100:.2f}%")

        # 5. 시그널 생성
        logger.info("[5/6] 시그널 생성 중...")
        signals = self.signal_gen.generate(enriched_data, market_return)
        logger.info(f"  시그널 {len(signals)}개 생성됨")

        # 6. 필터링 및 랭킹
        logger.info("[6/6] 최종 종목 선정 중...")
        final_signals = self._apply_filters(signals, enriched_data)

        # 종목명 매핑
        for sig in final_signals:
            sig.ticker_name = self.collector.get_ticker_name(sig.ticker)

        logger.info(f"  최종 선정: {len(final_signals)}개 종목")
        return final_signals

    def _apply_filters(
        self,
        signals: List[Signal],
        data: Dict[str, pd.DataFrame],
    ) -> List[Signal]:
        """추가 필터 적용"""
        filtered = []
        for sig in signals:
            df = data.get(sig.ticker)
            if df is None:
                continue

            latest = df.iloc[-1]

            # 1. 거래량 필터: 너무 적은 거래량 제외
            vol = latest.get("거래량", 0)
            if vol < self.config.data.min_avg_volume:
                continue

            # 2. 변동성 필터: ATR 기반 과도한 변동성 제외
            atr_pct = latest.get("atr_pct", 0)
            if atr_pct > 10:  # ATR이 종가의 10% 초과
                continue

            # 3. VI 근접 종목 제외 (상한가 근접 +10%만 제외, 하락은 리버설 대상 유지)
            daily_return = latest.get("daily_return", 0)
            if daily_return > 0.10:
                continue

            # 4. 거래대금 필터 (실전 종가배팅 기준 100억 이상)
            tv = latest.get("trade_value_억", 0)
            if tv < self.config.closing_bet.min_trade_value:
                continue

            # 5. 장대양봉 연속 과열 필터
            consec = latest.get("consecutive_large_candle", 0)
            if consec > self.config.closing_bet.max_consecutive_large_candle:
                continue

            filtered.append(sig)

        # 최대 보유 종목 수 제한
        max_pos = self.config.risk.max_positions
        return filtered[:max_pos]

    def _get_market_return(self, start_date: str, end_date: str) -> float:
        """시장(KOSPI) 당일 수익률"""
        try:
            kospi = self.collector.collect_market_index("1001", start_date, end_date)
            if kospi is not None and len(kospi) >= 2:
                return (kospi["종가"].iloc[-1] - kospi["종가"].iloc[-2]) / kospi["종가"].iloc[-2]
        except Exception as e:
            logger.warning(f"시장 수익률 조회 실패: {e}")
        return 0.0

    def get_screening_report(self, signals: List[Signal]) -> str:
        """스크리닝 결과 리포트 생성"""
        if not signals:
            return "선정된 종목이 없습니다."

        lines = []
        lines.append("=" * 60)
        lines.append("  종가 배팅 종목 스크리닝 결과")
        lines.append("=" * 60)
        lines.append(f"{'순위':>4}  {'종목코드':>8}  {'종목명':>12}  {'전략':>10}  {'점수':>6}  {'매수가':>10}")
        lines.append("-" * 60)

        for rank, sig in enumerate(signals, 1):
            lines.append(
                f"{rank:4d}  {sig.ticker:>8}  {sig.ticker_name:>12}  "
                f"{sig.strategy:>10}  {sig.score:6.1f}  "
                f"{sig.entry_price:>10,.0f}"
            )

        lines.append("-" * 60)
        lines.append(f"총 {len(signals)}개 종목 선정")
        lines.append("")

        for sig in signals:
            lines.append(
                f"  [{sig.ticker}] {sig.ticker_name} - {sig.reason}"
            )
            lines.append(
                f"    매수가: {sig.entry_price:,.0f} | "
                f"손절: {sig.stop_loss:,.0f} ({(sig.stop_loss/sig.entry_price-1)*100:+.1f}%) | "
                f"익절: {sig.take_profit:,.0f} ({(sig.take_profit/sig.entry_price-1)*100:+.1f}%)"
            )

        return "\n".join(lines)
