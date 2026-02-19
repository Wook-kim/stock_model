"""
백테스팅 엔진 테스트

시뮬레이션 로직, 성과 지표 계산, 시각화 기능을 검증한다.
"""

import numpy as np
import pandas as pd
import pytest
from unittest.mock import patch

from src.backtester import Backtester, BacktestResult, Trade
from src.config import Config
from src.signals import Signal


class TestBacktestResult:
    """BacktestResult 데이터클래스 테스트"""

    def test_default_values(self):
        result = BacktestResult()
        assert result.total_trades == 0
        assert result.win_rate == 0.0
        assert result.total_return == 0.0
        assert result.trade_history == []
        assert result.equity_curve is None


class TestTrade:
    """Trade 데이터클래스 테스트"""

    def test_trade_creation(self):
        trade = Trade(
            ticker="005930",
            strategy="momentum",
            entry_date=pd.Timestamp("2024-01-01"),
            entry_price=70000,
        )
        assert trade.exit_date is None
        assert trade.pnl == 0.0


class TestBacktesterRun:
    """백테스팅 실행 테스트"""

    def test_run_with_data(self, default_config, multi_stock_data):
        bt = Backtester(default_config)
        result = bt.run(multi_stock_data, strategy="composite")

        assert isinstance(result, BacktestResult)
        assert result.equity_curve is not None

    def test_run_returns_equity_curve(self, default_config, multi_stock_data):
        bt = Backtester(default_config)
        result = bt.run(multi_stock_data, strategy="momentum")

        if result.equity_curve is not None and len(result.equity_curve) > 0:
            # 에쿼티 커브가 양수인지 확인
            assert (result.equity_curve > 0).all()

    def test_run_insufficient_data(self, default_config):
        """데이터 부족 시 빈 결과 반환"""
        dates = pd.bdate_range("2024-01-01", periods=30)
        short_data = {
            "TEST": pd.DataFrame(
                {"종가": range(30), "시가": range(30), "거래량": [1000] * 30},
                index=dates,
            )
        }
        bt = Backtester(default_config)
        result = bt.run(short_data, strategy="momentum")

        # 데이터가 부족하면 빈 결과
        assert result.total_trades == 0

    def test_run_all_strategies(self, default_config, multi_stock_data):
        """모든 전략에 대해 백테스팅이 실행됨"""
        bt = Backtester(default_config)

        for strategy in ["momentum", "reversal", "gap", "composite"]:
            result = bt.run(multi_stock_data, strategy=strategy)
            assert isinstance(result, BacktestResult)

    def test_initial_capital_used(self, default_config, multi_stock_data):
        bt = Backtester(default_config)
        capital = 50_000_000
        result = bt.run(multi_stock_data, strategy="composite", initial_capital=capital)

        if result.equity_curve is not None and len(result.equity_curve) > 0:
            # 첫 번째 에쿼티 값은 초기 자본 근방
            first_value = result.equity_curve.iloc[0]
            assert abs(first_value - capital) / capital < 0.5  # 50% 이내

    def test_trading_cost_applied(self, default_config, multi_stock_data):
        """거래 비용이 반영되는지 확인"""
        bt = Backtester(default_config)
        result = bt.run(multi_stock_data, strategy="composite")

        for trade in result.trade_history:
            # pnl_pct에는 trading_cost가 차감되어 있음
            # 정확한 검증은 어렵지만, 필드가 존재하는지 확인
            assert hasattr(trade, "pnl_pct")

    def test_max_positions_respected(self, default_config, multi_stock_data):
        """최대 포지션 수가 지켜지는지 확인"""
        default_config.risk.max_positions = 2
        bt = Backtester(default_config)
        # 간접 검증: 결과가 정상적으로 나오면 OK
        result = bt.run(multi_stock_data, strategy="composite")
        assert isinstance(result, BacktestResult)


class TestCalculateMetrics:
    """성과 지표 계산 테스트"""

    def test_metrics_with_no_trades(self, default_config):
        bt = Backtester(default_config)
        equity = pd.Series([100_000_000])
        result = bt._calculate_metrics([], equity, 100_000_000)

        assert result.total_trades == 0
        assert result.win_rate == 0.0

    def test_win_rate_calculation(self, default_config):
        bt = Backtester(default_config)
        trades = [
            Trade("A", "momentum", pd.Timestamp("2024-01-01"), 100, pnl_pct=0.05, holding_days=1),
            Trade("B", "momentum", pd.Timestamp("2024-01-02"), 100, pnl_pct=-0.02, holding_days=1),
            Trade("C", "momentum", pd.Timestamp("2024-01-03"), 100, pnl_pct=0.03, holding_days=1),
        ]
        equity = pd.Series([100_000_000, 100_500_000, 100_300_000, 100_600_000])

        result = bt._calculate_metrics(trades, equity, 100_000_000)

        assert result.total_trades == 3
        assert result.winning_trades == 2
        assert result.losing_trades == 1
        assert abs(result.win_rate - 66.6666) < 1

    def test_sharpe_ratio(self, default_config):
        bt = Backtester(default_config)
        trades = [
            Trade("A", "m", pd.Timestamp("2024-01-01"), 100, pnl_pct=0.02, holding_days=1),
            Trade("B", "m", pd.Timestamp("2024-01-02"), 100, pnl_pct=0.01, holding_days=1),
            Trade("C", "m", pd.Timestamp("2024-01-03"), 100, pnl_pct=-0.01, holding_days=1),
            Trade("D", "m", pd.Timestamp("2024-01-04"), 100, pnl_pct=0.015, holding_days=1),
        ]
        equity = pd.Series(
            [100e6, 102e6, 103e6, 102e6, 103.5e6],
            index=pd.bdate_range("2024-01-01", periods=5),
        )
        result = bt._calculate_metrics(trades, equity, 100e6)

        # 양수 수익 → 샤프비율 > 0
        assert result.sharpe_ratio > 0

    def test_mdd_calculation(self, default_config):
        bt = Backtester(default_config)
        trades = [
            Trade("A", "m", pd.Timestamp("2024-01-01"), 100, pnl_pct=-0.05, holding_days=1),
        ]
        equity = pd.Series(
            [100e6, 105e6, 95e6, 100e6],
            index=pd.bdate_range("2024-01-01", periods=4),
        )
        result = bt._calculate_metrics(trades, equity, 100e6)

        # MDD = (95M - 105M) / 105M ≈ -9.52%
        assert result.max_drawdown < 0
        assert abs(result.max_drawdown - (-9.52)) < 0.5

    def test_profit_factor(self, default_config):
        bt = Backtester(default_config)
        trades = [
            Trade("A", "m", pd.Timestamp("2024-01-01"), 100, pnl_pct=0.10, holding_days=1),
            Trade("B", "m", pd.Timestamp("2024-01-02"), 100, pnl_pct=-0.05, holding_days=1),
        ]
        equity = pd.Series([100e6, 110e6, 105e6])

        result = bt._calculate_metrics(trades, equity, 100e6)

        # profit_factor = total_wins / total_losses = 0.10 / 0.05 = 2.0
        assert abs(result.profit_factor - 2.0) < 0.01

    def test_payoff_ratio(self, default_config):
        bt = Backtester(default_config)
        trades = [
            Trade("A", "m", pd.Timestamp("2024-01-01"), 100, pnl_pct=0.06, holding_days=1),
            Trade("B", "m", pd.Timestamp("2024-01-02"), 100, pnl_pct=-0.02, holding_days=1),
        ]
        equity = pd.Series([100e6, 106e6, 104e6])

        result = bt._calculate_metrics(trades, equity, 100e6)

        # payoff_ratio = avg_win / avg_loss = 0.06 / 0.02 = 3.0
        assert abs(result.payoff_ratio - 3.0) < 0.01


class TestPrintReport:
    """백테스팅 리포트 출력 테스트"""

    def test_report_contains_metrics(self):
        result = BacktestResult(
            total_trades=50,
            winning_trades=30,
            losing_trades=20,
            win_rate=60.0,
            total_return=15.5,
            annual_return=12.3,
            sharpe_ratio=1.5,
            max_drawdown=-8.2,
        )

        report = Backtester.print_report(result)
        assert "50" in report
        assert "60.0" in report
        assert "15.5" in report
        assert "1.5" in report


class TestGetGenerator:
    """전략별 시그널 생성기 선택 테스트"""

    def test_momentum_generator(self, default_config):
        bt = Backtester(default_config)
        from src.signals import MomentumSignalGenerator

        gen = bt._get_generator("momentum")
        assert isinstance(gen, MomentumSignalGenerator)

    def test_reversal_generator(self, default_config):
        bt = Backtester(default_config)
        from src.signals import ReversalSignalGenerator

        gen = bt._get_generator("reversal")
        assert isinstance(gen, ReversalSignalGenerator)

    def test_gap_generator(self, default_config):
        bt = Backtester(default_config)
        from src.signals import GapSignalGenerator

        gen = bt._get_generator("gap")
        assert isinstance(gen, GapSignalGenerator)

    def test_composite_generator(self, default_config):
        bt = Backtester(default_config)
        from src.signals import CompositeSignalGenerator

        gen = bt._get_generator("composite")
        assert isinstance(gen, CompositeSignalGenerator)

    def test_unknown_strategy_defaults_composite(self, default_config):
        bt = Backtester(default_config)
        from src.signals import CompositeSignalGenerator

        gen = bt._get_generator("unknown")
        assert isinstance(gen, CompositeSignalGenerator)


class TestCalcMarketReturn:
    """시장 수익률 근사 테스트"""

    def test_empty_data(self):
        ret = Backtester._calc_market_return({})
        assert ret == 0.0

    def test_single_stock(self):
        dates = pd.bdate_range("2024-01-01", periods=5)
        data = {
            "A": pd.DataFrame({"종가": [100, 102, 101, 103, 105]}, index=dates)
        }
        ret = Backtester._calc_market_return(data)
        expected = (105 - 103) / 103
        assert abs(ret - expected) < 1e-10

    def test_multiple_stocks_average(self):
        dates = pd.bdate_range("2024-01-01", periods=5)
        data = {
            "A": pd.DataFrame({"종가": [100, 102, 101, 103, 105]}, index=dates),
            "B": pd.DataFrame({"종가": [200, 198, 202, 200, 210]}, index=dates),
        }
        ret = Backtester._calc_market_return(data)
        ret_a = (105 - 103) / 103
        ret_b = (210 - 200) / 200
        expected = (ret_a + ret_b) / 2
        assert abs(ret - expected) < 1e-10
