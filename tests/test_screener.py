"""
종목 스크리닝 모듈 테스트

필터링, 랭킹 로직을 검증한다. 외부 API는 mock으로 처리.
"""

import numpy as np
import pandas as pd
import pytest
from unittest.mock import MagicMock, patch

from src.config import Config
from src.screener import StockScreener
from src.signals import Signal


class TestApplyFilters:
    """필터링 로직 테스트"""

    def test_volume_filter(self, default_config, enriched_data):
        screener = StockScreener(default_config)
        # 거래량이 매우 적은 시그널
        sig = Signal(
            ticker="TEST01",
            ticker_name="테스트",
            direction="BUY",
            strategy="composite",
            score=80.0,
            entry_price=50000,
            stop_loss=48500,
            take_profit=52500,
        )

        # 거래량 0으로 설정
        low_vol = enriched_data.copy()
        low_vol.loc[low_vol.index[-1], "거래량"] = 0

        filtered = screener._apply_filters([sig], {"TEST01": low_vol})
        assert len(filtered) == 0

    def test_atr_filter(self, default_config, enriched_data):
        """ATR이 10% 초과하면 제외"""
        screener = StockScreener(default_config)
        sig = Signal(
            ticker="TEST01",
            ticker_name="테스트",
            direction="BUY",
            strategy="composite",
            score=80.0,
            entry_price=50000,
            stop_loss=48500,
            take_profit=52500,
        )

        high_atr = enriched_data.copy()
        high_atr.loc[high_atr.index[-1], "atr_pct"] = 15.0

        filtered = screener._apply_filters([sig], {"TEST01": high_atr})
        assert len(filtered) == 0

    def test_daily_return_filter(self, default_config, enriched_data):
        """상한가 근접(+10% 초과)만 제외, 하락은 리버설 대상 유지"""
        screener = StockScreener(default_config)
        sig = Signal(
            ticker="TEST01",
            ticker_name="테스트",
            direction="BUY",
            strategy="composite",
            score=80.0,
            entry_price=50000,
            stop_loss=48500,
            take_profit=52500,
        )

        # +11%는 상한가 근접 → 제외
        high_return = enriched_data.copy()
        high_return.loc[high_return.index[-1], "daily_return"] = 0.11
        filtered = screener._apply_filters([sig], {"TEST01": high_return})
        assert len(filtered) == 0

        # +9%는 통과 (상한가 근접 아님)
        mid_return = enriched_data.copy()
        mid_return.loc[mid_return.index[-1], "daily_return"] = 0.09
        filtered = screener._apply_filters([sig], {"TEST01": mid_return})
        assert len(filtered) == 1

        # -9%는 하락 → 리버설 대상이므로 통과
        neg_return = enriched_data.copy()
        neg_return.loc[neg_return.index[-1], "daily_return"] = -0.09
        filtered = screener._apply_filters([sig], {"TEST01": neg_return})
        assert len(filtered) == 1

    def test_max_positions_limit(self, default_config, enriched_data):
        """최대 보유 종목 수 제한"""
        default_config.risk.max_positions = 2
        screener = StockScreener(default_config)

        signals = []
        data = {}
        for i in range(5):
            ticker = f"TEST{i:02d}"
            sig = Signal(
                ticker=ticker,
                ticker_name=f"테스트{i}",
                direction="BUY",
                strategy="composite",
                score=80.0 - i,
                entry_price=50000,
                stop_loss=48500,
                take_profit=52500,
            )
            signals.append(sig)
            d = enriched_data.copy()
            # 필터를 통과할 수 있는 값 보장
            d.loc[d.index[-1], "거래량"] = 200000.0
            d.loc[d.index[-1], "atr_pct"] = 3.0
            d.loc[d.index[-1], "daily_return"] = 0.02
            data[ticker] = d

        filtered = screener._apply_filters(signals, data)
        assert len(filtered) <= 2

    def test_missing_data_skipped(self, default_config):
        """데이터가 없는 종목은 건너뛰기"""
        screener = StockScreener(default_config)
        sig = Signal(
            ticker="MISSING",
            ticker_name="없는종목",
            direction="BUY",
            strategy="composite",
            score=90.0,
            entry_price=50000,
            stop_loss=48500,
            take_profit=52500,
        )

        filtered = screener._apply_filters([sig], {})
        assert len(filtered) == 0


class TestGetMarketReturn:
    """시장 수익률 계산 테스트"""

    def test_market_return_normal(self, default_config):
        screener = StockScreener(default_config)

        # mock market data
        dates = pd.bdate_range("2024-01-01", periods=10)
        market_df = pd.DataFrame({"종가": [2500 + i * 10 for i in range(10)]}, index=dates)

        with patch.object(screener.collector, "collect_market_index", return_value=market_df):
            ret = screener._get_market_return("20240101", "20240115")
            expected = (market_df["종가"].iloc[-1] - market_df["종가"].iloc[-2]) / market_df["종가"].iloc[-2]
            assert abs(ret - expected) < 1e-10

    def test_market_return_no_data(self, default_config):
        screener = StockScreener(default_config)

        with patch.object(screener.collector, "collect_market_index", return_value=None):
            ret = screener._get_market_return("20240101", "20240115")
            assert ret == 0.0

    def test_market_return_exception(self, default_config):
        screener = StockScreener(default_config)

        with patch.object(
            screener.collector,
            "collect_market_index",
            side_effect=Exception("API error"),
        ):
            ret = screener._get_market_return("20240101", "20240115")
            assert ret == 0.0


class TestGetScreeningReport:
    """스크리닝 리포트 생성 테스트"""

    def test_empty_signals(self, default_config):
        screener = StockScreener(default_config)
        report = screener.get_screening_report([])
        assert "없습니다" in report

    def test_report_format(self, default_config):
        screener = StockScreener(default_config)
        signals = [
            Signal(
                ticker="005930",
                ticker_name="삼성전자",
                direction="BUY",
                strategy="composite",
                score=78.5,
                entry_price=70000,
                stop_loss=67900,
                take_profit=73500,
                reason="복합[momentum+gap]",
            )
        ]
        report = screener.get_screening_report(signals)

        assert "005930" in report
        assert "삼성전자" in report
        assert "70,000" in report
        assert "1" in report  # 순위


class TestRunScreening:
    """전체 스크리닝 파이프라인 테스트 (mock)"""

    def test_empty_universe(self, default_config):
        screener = StockScreener(default_config)

        with patch.object(screener.collector, "get_universe", return_value={"KOSPI": [], "KOSDAQ": []}):
            signals = screener.run_screening(date="20240101")
            assert signals == []
