"""
리스크 관리 모듈 테스트

포지션 사이징, 변동성 필터, 드로다운 관리, 통합 리스크 관리를 검증한다.
"""

import numpy as np
import pandas as pd
import pytest

from src.config import Config
from src.risk_manager import (
    PositionSizer,
    VolatilityFilter,
    MarketRegimeFilter,
    DrawdownManager,
    RiskManager,
)
from src.signals import Signal


def make_signal(strategy="composite", score=70.0, entry=50000):
    return Signal(
        ticker="005930",
        ticker_name="삼성전자",
        direction="BUY",
        strategy=strategy,
        score=score,
        entry_price=entry,
        stop_loss=entry * 0.97,
        take_profit=entry * 1.05,
    )


class TestPositionSizer:
    """포지션 사이징 테스트"""

    def test_fixed_fractional(self, default_config):
        default_config.risk.sizing_method = "fixed_fractional"
        sizer = PositionSizer(default_config)
        signal = make_signal()

        value = sizer.calculate(signal, 100_000_000, 0)
        assert value > 0
        assert value <= 100_000_000 * default_config.risk.max_position_pct

    def test_kelly_sizing(self, default_config):
        default_config.risk.sizing_method = "kelly"
        sizer = PositionSizer(default_config)
        signal = make_signal()

        value = sizer.calculate(signal, 100_000_000, 0)
        assert value >= 0
        assert value <= 100_000_000 * default_config.risk.max_position_pct

    def test_risk_parity_sizing(self, default_config):
        default_config.risk.sizing_method = "risk_parity"
        sizer = PositionSizer(default_config)
        signal = make_signal()

        value = sizer.calculate(signal, 100_000_000, 0)
        assert value >= 0

    def test_max_position_cap(self, default_config):
        sizer = PositionSizer(default_config)
        signal = make_signal()

        value = sizer.calculate(signal, 100_000_000, 0)
        max_allowed = 100_000_000 * default_config.risk.max_position_pct
        assert value <= max_allowed

    def test_total_exposure_limit(self, default_config):
        """총 노출 비중 제한이 적용되는지 확인"""
        default_config.risk.max_total_exposure = 0.50
        default_config.risk.max_position_pct = 0.10
        sizer = PositionSizer(default_config)
        signal = make_signal()

        # 이미 5개 포지션 (5 * 10% = 50%)이면 추가 불가
        value = sizer.calculate(signal, 100_000_000, 5)
        assert value == 0

    def test_volatility_multiplier(self, default_config):
        sizer = PositionSizer(default_config)
        signal = make_signal()

        full = sizer.calculate(signal, 100_000_000, 0, volatility_multiplier=1.0)
        half = sizer.calculate(signal, 100_000_000, 0, volatility_multiplier=0.5)

        assert half <= full

    def test_kelly_all_strategies(self, default_config):
        """모든 전략에 대한 Kelly 사이징"""
        default_config.risk.sizing_method = "kelly"
        sizer = PositionSizer(default_config)

        for strat in ["momentum", "reversal", "gap", "composite"]:
            signal = make_signal(strategy=strat)
            value = sizer.calculate(signal, 100_000_000, 0)
            assert value >= 0

    def test_zero_stop_loss_pct(self, default_config):
        """손절 비율이 0이면 risk_per_trade 반환"""
        default_config.risk.stop_loss_pct = 0
        default_config.risk.sizing_method = "fixed_fractional"
        sizer = PositionSizer(default_config)
        signal = make_signal()

        value = sizer.calculate(signal, 100_000_000, 0)
        # stop_loss_pct <= 0일 때 risk_per_trade 반환
        expected_pct = min(
            default_config.risk.risk_per_trade,
            default_config.risk.max_position_pct,
        )
        assert abs(value - 100_000_000 * expected_pct) < 1


class TestVolatilityFilter:
    """변동성 필터 테스트"""

    def test_low_vol_regime(self, default_config):
        vf = VolatilityFilter(default_config)
        regime, mult = vf.get_regime(10.0)
        assert regime == "low_vol"
        assert mult == 1.2

    def test_normal_vol_regime(self, default_config):
        vf = VolatilityFilter(default_config)
        regime, mult = vf.get_regime(20.0)
        assert regime == "normal_vol"
        assert mult == 1.0

    def test_high_vol_regime(self, default_config):
        vf = VolatilityFilter(default_config)
        regime, mult = vf.get_regime(30.0)
        assert regime == "high_vol"
        assert mult == 0.6

    def test_extreme_vol_regime(self, default_config):
        vf = VolatilityFilter(default_config)
        regime, mult = vf.get_regime(40.0)
        assert regime == "extreme_vol"
        assert mult == 0.0

    def test_should_trade_below_threshold(self, default_config):
        vf = VolatilityFilter(default_config)
        assert vf.should_trade(20.0) is True

    def test_should_not_trade_above_threshold(self, default_config):
        vf = VolatilityFilter(default_config)
        assert vf.should_trade(40.0) is False

    def test_boundary_vkospi(self, default_config):
        """경계값 테스트"""
        vf = VolatilityFilter(default_config)

        # 정확히 경계
        regime, mult = vf.get_regime(15.0)
        assert regime == "normal_vol"

        regime, mult = vf.get_regime(25.0)
        assert regime == "high_vol"

        regime, mult = vf.get_regime(35.0)
        assert regime == "extreme_vol"


class TestMarketRegimeFilter:
    """시장 국면 필터 테스트"""

    def test_uptrend(self, sample_ohlcv_uptrend):
        regime, info = MarketRegimeFilter.classify(sample_ohlcv_uptrend)

        assert regime == "UPTREND"
        assert info["momentum"] is True
        assert info["reversal"] is True
        assert info["position_multiplier"] == 1.0

    def test_downtrend(self, sample_ohlcv_downtrend):
        regime, info = MarketRegimeFilter.classify(sample_ohlcv_downtrend)

        assert regime == "DOWNTREND"
        assert info["momentum"] is False
        assert info["reversal"] is True
        assert info["position_multiplier"] == 0.5

    def test_insufficient_data(self):
        """데이터 부족 시 unknown"""
        dates = pd.bdate_range("2024-01-01", periods=30)
        df = pd.DataFrame({"종가": range(30)}, index=dates)

        regime, info = MarketRegimeFilter.classify(df)

        assert regime == "unknown"
        assert info["position_multiplier"] == 0.5


class TestDrawdownManager:
    """드로다운 관리 테스트"""

    def test_initial_state(self, default_config):
        dm = DrawdownManager(default_config)
        assert dm.peak_value == 0.0
        assert dm.consecutive_losses == 0

    def test_update_peak(self, default_config):
        dm = DrawdownManager(default_config)
        dm.update(100e6)
        assert dm.peak_value == 100e6

        dm.update(110e6)
        assert dm.peak_value == 110e6

        dm.update(105e6)
        assert dm.peak_value == 110e6  # 피크 유지

    def test_consecutive_losses(self, default_config):
        dm = DrawdownManager(default_config)
        dm.update(100e6, last_trade_win=False)
        assert dm.consecutive_losses == 1

        dm.update(98e6, last_trade_win=False)
        assert dm.consecutive_losses == 2

        dm.update(99e6, last_trade_win=True)
        assert dm.consecutive_losses == 0

    def test_position_multiplier(self, default_config):
        dm = DrawdownManager(default_config)

        assert dm.get_position_multiplier(0.0) == 1.0
        assert dm.get_position_multiplier(-0.05) == 0.7
        assert dm.get_position_multiplier(-0.10) == 0.5
        assert dm.get_position_multiplier(-0.15) == 0.2
        assert dm.get_position_multiplier(-0.20) == 0.0

    def test_circuit_breaker_full_stop(self, default_config):
        dm = DrawdownManager(default_config)
        result = dm.check_circuit_breaker(-0.20)

        assert result["action"] == "FULL_STOP"
        assert result["can_trade"] is False

    def test_circuit_breaker_reduce(self, default_config):
        dm = DrawdownManager(default_config)
        result = dm.check_circuit_breaker(-0.15)

        assert result["action"] == "REDUCE"
        assert result["can_trade"] is True

    def test_circuit_breaker_consecutive_losses(self, default_config):
        dm = DrawdownManager(default_config)
        # 5연패 설정
        for _ in range(5):
            dm.update(100e6, last_trade_win=False)

        result = dm.check_circuit_breaker(-0.05)
        assert result["action"] == "PAUSE"
        assert result["can_trade"] is False

    def test_circuit_breaker_continue(self, default_config):
        dm = DrawdownManager(default_config)
        result = dm.check_circuit_breaker(-0.03)

        assert result["action"] == "CONTINUE"
        assert result["can_trade"] is True

    def test_drawdown_zero_peak(self, default_config):
        """peak가 0일 때 안전하게 처리"""
        dm = DrawdownManager(default_config)
        state = dm.update(0.0)
        assert state["current_drawdown"] == 0


class TestRiskManager:
    """통합 리스크 관리자 테스트"""

    def test_pre_trade_check_max_positions(self, default_config):
        rm = RiskManager(default_config)
        check = rm.pre_trade_check(100e6, 5)  # max_positions = 5

        assert check["can_trade"] is False
        assert len(check["warnings"]) > 0

    def test_pre_trade_check_high_vkospi(self, default_config):
        rm = RiskManager(default_config)
        check = rm.pre_trade_check(100e6, 0, vkospi=40.0)

        assert check["can_trade"] is False

    def test_pre_trade_check_drawdown(self, default_config):
        rm = RiskManager(default_config)
        # 서킷 브레이커 트리거
        rm.dd_manager.consecutive_losses = 5
        check = rm.pre_trade_check(100e6, 0, current_drawdown=-0.05)

        assert check["can_trade"] is False

    def test_pre_trade_check_all_clear(self, default_config):
        rm = RiskManager(default_config)
        check = rm.pre_trade_check(100e6, 0, vkospi=20.0)

        assert check["can_trade"] is True
        assert check["warnings"] == []

    def test_calculate_position_size(self, default_config):
        rm = RiskManager(default_config)
        signal = make_signal()

        value = rm.calculate_position_size(signal, 100e6, 0)
        assert value >= 0

    def test_calculate_stop_levels_atr(self, default_config, enriched_data):
        rm = RiskManager(default_config)
        sl, tp = rm.calculate_stop_levels(50000, enriched_data)

        assert sl < 50000
        assert tp > 50000

    def test_calculate_stop_levels_fixed(self, default_config):
        rm = RiskManager(default_config)
        sl, tp = rm.calculate_stop_levels(50000, df=None)

        expected_sl = 50000 * (1 - default_config.risk.stop_loss_pct)
        expected_tp = 50000 * (1 + default_config.risk.take_profit_pct)
        assert abs(sl - expected_sl) < 0.01
        assert abs(tp - expected_tp) < 0.01

    def test_calculate_trading_cost(self):
        cost = RiskManager.calculate_trading_cost(1_000_000)
        # buy: 1M * 0.00015 = 150
        # sell: 1M * (0.00015 + 0.0018) = 1950
        expected = 150 + 1950
        assert abs(cost - expected) < 0.01
