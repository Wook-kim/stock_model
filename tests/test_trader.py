"""
매매 실행 엔진 테스트

KISClient를 mock하여 트레이더 로직을 검증한다.
"""

from unittest.mock import MagicMock, patch, PropertyMock

import pytest

from src.config import Config, KISConfig, LiveTradingConfig
from src.signals import Signal
from src.trader import LiveTrader, OrderResult, Position


@pytest.fixture
def trade_config():
    """매매 테스트용 Config"""
    config = Config()
    config.kis = KISConfig(
        app_key="test_key",
        app_secret="test_secret",
        account_no="5012345601",
        is_production=False,
        rate_limit_delay=0,
    )
    config.live = LiveTradingConfig(
        enabled=True,
        dry_run=True,
        max_order_amount=10_000_000,
    )
    return config


@pytest.fixture
def mock_kis():
    """mock KISClient"""
    return MagicMock()


@pytest.fixture
def trader(trade_config, mock_kis):
    """mock KIS 클라이언트를 사용하는 LiveTrader"""
    with patch("src.trader.KISClient", return_value=mock_kis):
        t = LiveTrader(trade_config)
    t.kis = mock_kis
    return t


@pytest.fixture
def sample_signals():
    """테스트용 시그널 리스트"""
    return [
        Signal(
            ticker="005930",
            ticker_name="삼성전자",
            direction="buy",
            strategy="momentum",
            score=75.0,
            entry_price=70000,
            stop_loss=67900,
            take_profit=73500,
            reason="강한 모멘텀",
            details={},
        ),
        Signal(
            ticker="000660",
            ticker_name="SK하이닉스",
            direction="buy",
            strategy="momentum",
            score=68.0,
            entry_price=150000,
            stop_loss=145500,
            take_profit=157500,
            reason="반도체 강세",
            details={},
        ),
    ]


@pytest.fixture
def sample_positions():
    """테스트용 포지션 리스트"""
    return [
        Position(
            ticker="005930",
            ticker_name="삼성전자",
            qty=10,
            avg_price=70000,
            current_price=67000,
            pnl=-30000,
            pnl_pct=-4.29,
        ),
        Position(
            ticker="035420",
            ticker_name="NAVER",
            qty=5,
            avg_price=200000,
            current_price=212000,
            pnl=60000,
            pnl_pct=6.0,
        ),
    ]


class TestDryRunMode:
    """dry_run 모드 테스트"""

    def test_dry_run_no_actual_order(self, trader, mock_kis, sample_signals):
        """dry_run에서 실제 주문이 실행되지 않음"""
        mock_kis.get_balance.return_value = ([], [{"tot_evlu_amt": "100000000"}])

        results = trader.execute_signals(sample_signals)

        # 주문은 성공으로 처리되지만 실제 KIS 주문은 호출되지 않음
        assert len(results) > 0
        for r in results:
            assert r.success is True
            assert r.message == "DRY RUN"
        mock_kis.order_cash.assert_not_called()

    def test_dry_run_exit_no_actual_order(self, trader, mock_kis, sample_positions):
        """dry_run에서 청산도 실제 주문 없음"""
        results = trader.execute_exits(sample_positions)

        for r in results:
            assert "DRY RUN" in r.message
        mock_kis.order_cash.assert_not_called()


class TestExecuteSignals:
    """시그널 → 주문 변환 테스트"""

    def test_signal_to_order_conversion(self, trader, mock_kis, sample_signals):
        """시그널이 올바른 주문으로 변환"""
        mock_kis.get_balance.return_value = ([], [{"tot_evlu_amt": "100000000"}])

        results = trader.execute_signals(sample_signals)

        assert len(results) >= 1
        assert results[0].ticker == "005930"
        assert results[0].side == "buy"
        assert results[0].qty > 0

    def test_max_positions_limit(self, trader, mock_kis, sample_signals):
        """최대 포지션 수 도달 시 추가 매수 중단"""
        # 이미 5개 포지션 보유
        existing = [
            {
                "pdno": f"00{i}000",
                "prdt_name": f"종목{i}",
                "hldg_qty": "10",
                "pchs_avg_pric": "50000",
                "prpr": "51000",
                "evlu_pfls_amt": "10000",
                "evlu_pfls_rt": "2.0",
            }
            for i in range(5)
        ]
        mock_kis.get_balance.return_value = (existing, [{"tot_evlu_amt": "100000000"}])

        results = trader.execute_signals(sample_signals)

        assert len(results) == 0

    def test_skip_already_held(self, trader, mock_kis, sample_signals):
        """이미 보유 중인 종목 스킵"""
        existing = [
            {
                "pdno": "005930",
                "prdt_name": "삼성전자",
                "hldg_qty": "10",
                "pchs_avg_pric": "70000",
                "prpr": "71000",
                "evlu_pfls_amt": "10000",
                "evlu_pfls_rt": "1.43",
            },
        ]
        mock_kis.get_balance.return_value = (existing, [{"tot_evlu_amt": "100000000"}])

        results = trader.execute_signals(sample_signals)

        # 005930은 스킵, 000660만 주문
        tickers = [r.ticker for r in results]
        assert "005930" not in tickers

    def test_max_order_amount_limit(self, trader, mock_kis):
        """최대 주문 금액 제한"""
        mock_kis.get_balance.return_value = ([], [{"tot_evlu_amt": "1000000000"}])  # 10억

        expensive_signal = Signal(
            ticker="005930",
            ticker_name="삼성전자",
            direction="buy",
            strategy="momentum",
            score=80.0,
            entry_price=70000,
            stop_loss=67900,
            take_profit=73500,
            reason="test",
            details={},
        )

        results = trader.execute_signals([expensive_signal])

        if results:
            # max_order_amount=10_000_000 / price=70000 = 최대 142주
            assert results[0].qty <= 143


class TestExecuteExits:
    """포지션 exit 테스트"""

    def test_stop_loss_exit(self, trader, mock_kis):
        """손절 조건 충족 시 매도"""
        positions = [
            Position(
                ticker="005930",
                ticker_name="삼성전자",
                qty=10,
                avg_price=70000,
                current_price=67000,
                pnl=-30000,
                pnl_pct=-4.29,  # > 3% 손절
            ),
        ]

        results = trader.execute_exits(positions)

        assert len(results) == 1
        assert results[0].ticker == "005930"
        assert results[0].side == "sell"
        assert "손절" in results[0].message

    def test_take_profit_exit(self, trader, mock_kis):
        """익절 조건 충족 시 매도"""
        positions = [
            Position(
                ticker="005930",
                ticker_name="삼성전자",
                qty=10,
                avg_price=70000,
                current_price=74000,
                pnl=40000,
                pnl_pct=5.71,  # > 5% 익절
            ),
        ]

        results = trader.execute_exits(positions)

        assert len(results) == 1
        assert "익절" in results[0].message

    def test_time_stop_exit(self, trader, mock_kis):
        """시간손절 조건 충족 시 매도"""
        positions = [
            Position(
                ticker="005930",
                ticker_name="삼성전자",
                qty=10,
                avg_price=70000,
                current_price=70500,
                pnl=5000,
                pnl_pct=0.71,
                holding_days=7,  # > 6일 시간손절
            ),
        ]

        results = trader.execute_exits(positions)

        assert len(results) == 1
        assert "시간손절" in results[0].message

    def test_no_exit_normal_position(self, trader, mock_kis):
        """정상 범위 포지션은 청산하지 않음"""
        positions = [
            Position(
                ticker="005930",
                ticker_name="삼성전자",
                qty=10,
                avg_price=70000,
                current_price=71000,
                pnl=10000,
                pnl_pct=1.43,
                holding_days=2,
            ),
        ]

        results = trader.execute_exits(positions)
        assert len(results) == 0


class TestGetPositions:
    """잔고 조회 테스트"""

    def test_get_positions_with_data(self, trader, mock_kis):
        """보유 종목 있는 경우"""
        mock_kis.get_balance.return_value = (
            [
                {
                    "pdno": "005930",
                    "prdt_name": "삼성전자",
                    "hldg_qty": "10",
                    "pchs_avg_pric": "70000",
                    "prpr": "71000",
                    "evlu_pfls_amt": "10000",
                    "evlu_pfls_rt": "1.43",
                },
            ],
            [{}],
        )

        positions = trader.get_positions()

        assert len(positions) == 1
        assert positions[0].ticker == "005930"
        assert positions[0].qty == 10

    def test_get_positions_empty(self, trader, mock_kis):
        """보유 종목 없는 경우"""
        mock_kis.get_balance.return_value = ([], [{}])

        positions = trader.get_positions()
        assert len(positions) == 0

    def test_get_positions_filters_zero_qty(self, trader, mock_kis):
        """수량 0인 종목 필터링"""
        mock_kis.get_balance.return_value = (
            [
                {
                    "pdno": "005930",
                    "prdt_name": "삼성전자",
                    "hldg_qty": "0",
                    "pchs_avg_pric": "70000",
                    "prpr": "71000",
                    "evlu_pfls_amt": "0",
                    "evlu_pfls_rt": "0",
                },
            ],
            [{}],
        )

        positions = trader.get_positions()
        assert len(positions) == 0


class TestGetAccountSummary:
    """계좌 요약 테스트"""

    def test_account_summary(self, trader, mock_kis):
        mock_kis.get_balance.return_value = (
            [],
            {
                "tot_evlu_amt": "100000000",
                "dnca_tot_amt": "50000000",
                "evlu_pfls_smtl_amt": "5000000",
                "evlu_pfls_rt": "5.26",
            },
        )

        summary = trader.get_account_summary()

        assert summary["total_eval"] == 100_000_000
        assert summary["total_deposit"] == 50_000_000
        assert summary["total_pnl"] == 5_000_000

    def test_account_summary_error(self, trader, mock_kis):
        """API 에러 시 기본값 반환"""
        mock_kis.get_balance.side_effect = Exception("API error")

        summary = trader.get_account_summary()

        assert summary["total_eval"] == 0
        assert summary["total_deposit"] == 0


class TestDailyCycle:
    """일간 사이클 오케스트레이션 테스트"""

    def test_daily_cycle_with_signals(self, trader, mock_kis, sample_signals):
        """시그널 포함 일간 사이클"""
        mock_kis.get_balance.return_value = ([], [{"tot_evlu_amt": "100000000"}])

        result = trader.run_daily_cycle(signals=sample_signals)

        assert "timestamp" in result
        assert result["mode"] == "dry_run"
        assert result["env"] == "paper"
        assert isinstance(result["entries"], list)
        assert isinstance(result["exits"], list)

    def test_daily_cycle_no_signals(self, trader, mock_kis):
        """시그널 없는 일간 사이클"""
        mock_kis.get_balance.return_value = ([], [{"tot_evlu_amt": "100000000"}])

        result = trader.run_daily_cycle(signals=None)

        assert result["entries"] == []

    def test_daily_cycle_with_existing_positions(self, trader, mock_kis):
        """기존 포지션이 있는 경우 exit 체크"""
        existing = [
            {
                "pdno": "005930",
                "prdt_name": "삼성전자",
                "hldg_qty": "10",
                "pchs_avg_pric": "70000",
                "prpr": "67000",
                "evlu_pfls_amt": "-30000",
                "evlu_pfls_rt": "-4.29",
            },
        ]
        mock_kis.get_balance.return_value = (existing, [{"tot_evlu_amt": "10000000"}])

        result = trader.run_daily_cycle(signals=[])

        # 손절 조건 충족 → exit 발생
        assert len(result["exits"]) == 1


class TestLiveMode:
    """실전 모드 (dry_run=False) 테스트"""

    def test_live_order_calls_kis(self, trade_config, mock_kis):
        """실전 모드에서 KIS order_cash가 호출됨"""
        trade_config.live.dry_run = False
        mock_kis.get_balance.return_value = ([], [{"tot_evlu_amt": "100000000"}])
        mock_kis.order_cash.return_value = {"ODNO": "0000099999"}

        with patch("src.trader.KISClient", return_value=mock_kis):
            t = LiveTrader(trade_config)
        t.kis = mock_kis

        signal = Signal(
            ticker="005930",
            ticker_name="삼성전자",
            direction="buy",
            strategy="momentum",
            score=75.0,
            entry_price=70000,
            stop_loss=67900,
            take_profit=73500,
            reason="test",
            details={},
        )

        results = t.execute_signals([signal])

        assert len(results) == 1
        assert results[0].success is True
        mock_kis.order_cash.assert_called_once()
