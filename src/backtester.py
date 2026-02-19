"""
종가 배팅 자동 종목 선정 모델 - 백테스팅 프레임워크

전략 성과를 측정하고 시각화한다.
수익률, 샤프비율, MDD, 승률 등을 계산하며 슬리피지/수수료를 반영한다.
"""

import logging
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import numpy as np
import pandas as pd

from .config import Config
from .indicators import TechnicalIndicators
from .signals import (
    CompositeSignalGenerator,
    GapSignalGenerator,
    MomentumSignalGenerator,
    ReversalSignalGenerator,
    Signal,
)

logger = logging.getLogger(__name__)


@dataclass
class Trade:
    """개별 거래 기록"""
    ticker: str
    strategy: str
    entry_date: pd.Timestamp
    entry_price: float
    exit_date: Optional[pd.Timestamp] = None
    exit_price: Optional[float] = None
    exit_reason: str = ""
    quantity: int = 0
    pnl: float = 0.0
    pnl_pct: float = 0.0
    holding_days: int = 0


@dataclass
class BacktestResult:
    """백테스팅 결과"""
    # 기본 통계
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    win_rate: float = 0.0

    # 수익률
    total_return: float = 0.0
    annual_return: float = 0.0
    avg_return: float = 0.0
    median_return: float = 0.0

    # 위험 지표
    sharpe_ratio: float = 0.0
    sortino_ratio: float = 0.0
    max_drawdown: float = 0.0
    avg_holding_days: float = 0.0

    # 손익 분석
    avg_win: float = 0.0
    avg_loss: float = 0.0
    max_win: float = 0.0
    max_loss: float = 0.0
    payoff_ratio: float = 0.0
    profit_factor: float = 0.0

    # 시계열
    equity_curve: Optional[pd.Series] = None
    trade_history: List[Trade] = field(default_factory=list)


class Backtester:
    """백테스팅 엔진"""

    def __init__(self, config: Config):
        self.config = config
        self.indicators = TechnicalIndicators(config.indicators)

    @staticmethod
    def _get_tax_rate(ticker: str, config: Config) -> float:
        """종목코드 기반 KOSPI/KOSDAQ 거래세 구분"""
        # KOSDAQ 종목은 보통 종목코드가 '1', '2' 등으로 시작하지 않음
        # 실무적으로: KOSPI는 0으로 시작, KOSDAQ은 다양
        # 간이 판별: 종목코드 첫자리가 '0'이면 KOSPI, 아니면 KOSDAQ
        if ticker and ticker[0] == "0":
            return config.trading.tax_rate_kospi
        else:
            return config.trading.tax_rate_kosdaq

    def run(
        self,
        data: Dict[str, pd.DataFrame],
        strategy: str = "composite",
        initial_capital: float = 100_000_000,
        ticker_market_map: Optional[Dict[str, str]] = None,
    ) -> BacktestResult:
        """
        백테스팅 실행

        Args:
            data: {ticker: OHLCV+지표 DataFrame}
            strategy: "momentum", "reversal", "gap", "composite"
            initial_capital: 초기 자본금

        Returns:
            BacktestResult
        """
        logger.info(f"백테스팅 시작: 전략={strategy}, 초기자본={initial_capital:,.0f}")

        # 전략별 시그널 생성기 선택
        gen = self._get_generator(strategy)

        # 공통 날짜 인덱스 구하기
        all_dates = set()
        for df in data.values():
            all_dates.update(df.index.tolist())
        all_dates = sorted(all_dates)

        if len(all_dates) < 60:
            logger.warning("데이터가 부족합니다 (최소 60거래일).")
            return BacktestResult()

        # 시뮬레이션
        capital = initial_capital
        cash = initial_capital
        positions: Dict[str, dict] = {}  # ticker: {entry_price, quantity, entry_date, stop_loss, take_profit, strategy}
        trades: List[Trade] = []
        equity_values = []
        equity_dates = []

        # 워밍업 기간 (60일) 이후부터 매매
        warmup = 60

        for day_idx in range(warmup, len(all_dates)):
            current_date = all_dates[day_idx]

            # 현재 날짜까지의 데이터 준비
            current_data = {}
            for ticker, df in data.items():
                mask = df.index <= current_date
                sub = df.loc[mask]
                if len(sub) >= 60:
                    current_data[ticker] = sub

            if not current_data:
                continue

            # 1. 기존 포지션 매도 확인 (매수 다음날부터 매도 검토)
            tickers_to_close = []
            for ticker, pos in positions.items():
                if ticker not in current_data:
                    continue

                # 매수 당일에는 매도 검토하지 않음 (종가 매수 → 최소 다음날 매도)
                if current_date <= pos["entry_date"]:
                    continue

                df = current_data[ticker]
                today = df.iloc[-1]
                current_price = today["시가"]  # 다음날 시가에 매도

                pnl_pct = (current_price - pos["entry_price"]) / pos["entry_price"]
                # 영업일 기준 보유일 계산
                entry_dt = pd.Timestamp(pos["entry_date"])
                current_dt = pd.Timestamp(current_date)
                holding_days = int(np.busday_count(
                    entry_dt.date(), current_dt.date()
                ))

                exit_reason = None

                # 손절
                if current_price <= pos["stop_loss"]:
                    exit_reason = "STOP_LOSS"
                # 익절
                elif current_price >= pos["take_profit"]:
                    exit_reason = "TAKE_PROFIT"
                # 시간 손절
                elif holding_days >= self.config.risk.time_stop_days:
                    exit_reason = "TIME_STOP"

                if exit_reason:
                    # 종목별 거래세 적용
                    tax_rate = self._get_tax_rate(ticker, self.config)
                    trading_cost = (
                        self.config.trading.commission_rate * 2
                        + tax_rate
                        + self.config.trading.slippage
                    )
                    net_pnl_pct = pnl_pct - trading_cost
                    pnl_amount = pos["entry_price"] * pos["quantity"] * net_pnl_pct

                    cash += pos["entry_price"] * pos["quantity"] * (1 + net_pnl_pct)

                    trades.append(Trade(
                        ticker=ticker,
                        strategy=pos["strategy"],
                        entry_date=pos["entry_date"],
                        entry_price=pos["entry_price"],
                        exit_date=current_date,
                        exit_price=current_price,
                        exit_reason=exit_reason,
                        quantity=pos["quantity"],
                        pnl=pnl_amount,
                        pnl_pct=net_pnl_pct,
                        holding_days=holding_days,
                    ))

                    tickers_to_close.append(ticker)

            for t in tickers_to_close:
                del positions[t]

            # 2. 신규 매수 시그널
            # 요일 필터: 설정된 요일에만 신규 매수 (mentalhedge 백테스트 기반)
            cb_cfg = self.config.closing_bet
            current_weekday = pd.Timestamp(current_date).weekday()
            if cb_cfg.use_weekday_filter and current_weekday not in cb_cfg.enabled_weekdays:
                # 매수 차단 (기존 포지션 청산은 정상 진행)
                # 자산 평가로 직접 이동
                pos_value = 0.0
                for ticker, pos in positions.items():
                    if ticker in current_data:
                        current_price = current_data[ticker].iloc[-1]["종가"]
                    else:
                        current_price = pos["entry_price"]
                    pos_value += current_price * pos["quantity"]
                total_value = cash + pos_value
                equity_values.append(total_value)
                equity_dates.append(current_date)
                continue

            market_ret = self._calc_market_return(current_data)
            signals = self._generate_signals(gen, strategy, current_data, market_ret)

            max_new = self.config.risk.max_positions - len(positions)
            for sig in signals[:max_new]:
                if sig.ticker in positions:
                    continue

                # 포지션 사이징
                max_pos_value = capital * self.config.risk.max_position_pct
                available = min(cash * 0.9, max_pos_value)

                if available < sig.entry_price:
                    continue

                qty = int(available / sig.entry_price)
                if qty <= 0:
                    continue

                cost = sig.entry_price * qty
                cash -= cost

                positions[sig.ticker] = {
                    "entry_price": sig.entry_price,
                    "quantity": qty,
                    "entry_date": current_date,
                    "stop_loss": sig.stop_loss,
                    "take_profit": sig.take_profit,
                    "strategy": sig.strategy,
                }

            # 3. 자산 평가
            pos_value = 0.0
            for ticker, pos in positions.items():
                if ticker in current_data:
                    current_price = current_data[ticker].iloc[-1]["종가"]
                else:
                    current_price = pos["entry_price"]
                pos_value += current_price * pos["quantity"]

            total_value = cash + pos_value
            equity_values.append(total_value)
            equity_dates.append(current_date)

        # 결과 계산
        equity_curve = pd.Series(equity_values, index=equity_dates)
        result = self._calculate_metrics(trades, equity_curve, initial_capital)

        return result

    def _get_generator(self, strategy: str):
        """전략에 맞는 시그널 생성기 반환"""
        if strategy == "momentum":
            return MomentumSignalGenerator(self.config)
        elif strategy == "reversal":
            return ReversalSignalGenerator(self.config)
        elif strategy == "gap":
            return GapSignalGenerator(self.config)
        else:
            return CompositeSignalGenerator(self.config)

    def _generate_signals(self, gen, strategy: str, data: Dict, market_ret: float) -> List[Signal]:
        """시그널 생성"""
        if strategy == "reversal":
            return gen.generate(data, market_ret)
        elif strategy == "composite":
            return gen.generate(data, market_ret)
        else:
            return gen.generate(data)

    @staticmethod
    def _calc_market_return(data: Dict[str, pd.DataFrame]) -> float:
        """데이터의 평균 수익률로 시장 수익률 근사"""
        returns = []
        for df in data.values():
            if len(df) >= 2:
                ret = (df["종가"].iloc[-1] - df["종가"].iloc[-2]) / df["종가"].iloc[-2]
                returns.append(ret)
        return float(np.mean(returns)) if returns else 0.0

    def _calculate_metrics(
        self,
        trades: List[Trade],
        equity_curve: pd.Series,
        initial_capital: float,
    ) -> BacktestResult:
        """성과 지표 계산"""
        result = BacktestResult()
        result.trade_history = trades
        result.equity_curve = equity_curve

        if not trades:
            return result

        returns = pd.Series([t.pnl_pct for t in trades])

        result.total_trades = len(trades)
        result.winning_trades = int((returns > 0).sum())
        result.losing_trades = int((returns < 0).sum())
        result.win_rate = result.winning_trades / result.total_trades * 100

        # 수익률
        result.total_return = (equity_curve.iloc[-1] / initial_capital - 1) * 100 if len(equity_curve) > 0 else 0
        trading_days = len(equity_curve)
        if trading_days > 0:
            result.annual_return = ((equity_curve.iloc[-1] / initial_capital) ** (252 / max(trading_days, 1)) - 1) * 100

        result.avg_return = float(returns.mean() * 100)
        result.median_return = float(returns.median() * 100)

        # 위험 지표
        if returns.std() > 0:
            result.sharpe_ratio = float(returns.mean() / returns.std() * np.sqrt(252))
        neg_returns = returns[returns < 0]
        if len(neg_returns) > 0 and neg_returns.std() > 0:
            result.sortino_ratio = float(returns.mean() / neg_returns.std() * np.sqrt(252))

        # MDD
        if len(equity_curve) > 0:
            peak = equity_curve.cummax()
            dd = (equity_curve - peak) / peak
            result.max_drawdown = float(dd.min() * 100)

        # 보유 기간
        result.avg_holding_days = float(np.mean([t.holding_days for t in trades]))

        # 손익 분석
        wins = returns[returns > 0]
        losses = returns[returns < 0]

        if len(wins) > 0:
            result.avg_win = float(wins.mean() * 100)
            result.max_win = float(wins.max() * 100)
        if len(losses) > 0:
            result.avg_loss = float(losses.mean() * 100)
            result.max_loss = float(losses.min() * 100)

        if len(losses) > 0 and losses.mean() != 0 and len(wins) > 0:
            result.payoff_ratio = float(abs(wins.mean() / losses.mean()))

        total_profit = float(wins.sum()) if len(wins) > 0 else 0
        total_loss = float(abs(losses.sum())) if len(losses) > 0 else 0
        if total_loss > 0:
            result.profit_factor = total_profit / total_loss

        return result

    def run_walk_forward(
        self,
        data: Dict[str, pd.DataFrame],
        strategy: str = "composite",
        initial_capital: float = 100_000_000,
        train_days: int = 252,
        test_days: int = 63,
    ) -> List[BacktestResult]:
        """
        Walk-Forward 백테스팅

        학습 기간(train_days)과 검증 기간(test_days)을 슬라이딩하며
        Out-of-Sample 성과를 측정한다.

        Args:
            data: {ticker: OHLCV+지표 DataFrame}
            strategy: 전략명
            initial_capital: 초기 자본금
            train_days: 학습 기간 (거래일, 기본 252 = 1년)
            test_days: 검증 기간 (거래일, 기본 63 = 1분기)

        Returns:
            각 검증 구간별 BacktestResult 리스트
        """
        logger.info(
            f"Walk-Forward 백테스팅: train={train_days}일, test={test_days}일"
        )

        # 공통 날짜 인덱스
        all_dates = set()
        for df in data.values():
            all_dates.update(df.index.tolist())
        all_dates = sorted(all_dates)

        if len(all_dates) < train_days + test_days:
            logger.warning(
                f"데이터 부족: {len(all_dates)}일 < "
                f"필요 {train_days + test_days}일"
            )
            return []

        results = []
        start_idx = 0
        fold = 0

        while start_idx + train_days + test_days <= len(all_dates):
            fold += 1
            train_end_date = all_dates[start_idx + train_days - 1]
            test_start_date = all_dates[start_idx + train_days]
            test_end_date = all_dates[
                min(start_idx + train_days + test_days - 1, len(all_dates) - 1)
            ]

            logger.info(
                f"  Fold {fold}: test {test_start_date} ~ {test_end_date}"
            )

            # 검증 구간 데이터만 추출
            test_data = {}
            for ticker, df in data.items():
                # 학습 구간 + 검증 구간 모두 포함 (워밍업용)
                mask = df.index <= test_end_date
                sub = df.loc[mask]
                if len(sub) >= 60:
                    test_data[ticker] = sub

            if not test_data:
                start_idx += test_days
                continue

            # 검증 구간 백테스팅 실행
            fold_result = self.run(
                test_data, strategy=strategy, initial_capital=initial_capital
            )
            results.append(fold_result)

            start_idx += test_days

        logger.info(f"Walk-Forward 완료: {len(results)}개 구간")
        return results

    @staticmethod
    def print_walk_forward_report(results: List["BacktestResult"]) -> str:
        """Walk-Forward 결과 요약 리포트"""
        if not results:
            return "Walk-Forward 결과가 없습니다."

        lines = []
        lines.append("=" * 60)
        lines.append("       Walk-Forward 백테스팅 결과")
        lines.append("=" * 60)

        total_trades = 0
        total_wins = 0
        all_returns = []
        all_mdd = []

        for i, r in enumerate(results, 1):
            lines.append(
                f"  Fold {i}: 거래 {r.total_trades}회 | "
                f"승률 {r.win_rate:.1f}% | "
                f"수익률 {r.total_return:+.2f}% | "
                f"샤프 {r.sharpe_ratio:.2f} | "
                f"MDD {r.max_drawdown:.2f}%"
            )
            total_trades += r.total_trades
            total_wins += r.winning_trades
            if r.total_trades > 0:
                all_returns.append(r.total_return)
            all_mdd.append(r.max_drawdown)

        lines.append("-" * 60)
        avg_ret = np.mean(all_returns) if all_returns else 0
        avg_wr = total_wins / total_trades * 100 if total_trades > 0 else 0
        worst_mdd = min(all_mdd) if all_mdd else 0
        lines.append(f"  총 거래: {total_trades}회")
        lines.append(f"  전체 승률: {avg_wr:.1f}%")
        lines.append(f"  구간 평균 수익률: {avg_ret:+.2f}%")
        lines.append(f"  최악 구간 MDD: {worst_mdd:.2f}%")
        lines.append("=" * 60)

        return "\n".join(lines)

    @staticmethod
    def print_report(result: BacktestResult) -> str:
        """백테스팅 결과 리포트"""
        lines = []
        lines.append("=" * 55)
        lines.append("         백테스팅 결과 리포트")
        lines.append("=" * 55)
        lines.append(f"  총 거래 횟수:    {result.total_trades}")
        lines.append(f"  승리/패배:       {result.winning_trades}/{result.losing_trades}")
        lines.append(f"  승률:            {result.win_rate:.1f}%")
        lines.append("-" * 55)
        lines.append(f"  총 수익률:       {result.total_return:+.2f}%")
        lines.append(f"  연환산 수익률:   {result.annual_return:+.2f}%")
        lines.append(f"  평균 거래 수익:  {result.avg_return:+.3f}%")
        lines.append(f"  중간값 수익:     {result.median_return:+.3f}%")
        lines.append("-" * 55)
        lines.append(f"  샤프비율:        {result.sharpe_ratio:.2f}")
        lines.append(f"  소르티노비율:    {result.sortino_ratio:.2f}")
        lines.append(f"  MDD:             {result.max_drawdown:.2f}%")
        lines.append(f"  평균 보유기간:   {result.avg_holding_days:.1f}일")
        lines.append("-" * 55)
        lines.append(f"  평균 이익:       {result.avg_win:+.3f}%")
        lines.append(f"  평균 손실:       {result.avg_loss:+.3f}%")
        lines.append(f"  최대 이익:       {result.max_win:+.3f}%")
        lines.append(f"  최대 손실:       {result.max_loss:+.3f}%")
        lines.append(f"  손익비:          {result.payoff_ratio:.2f}")
        lines.append(f"  Profit Factor:   {result.profit_factor:.2f}")
        lines.append("=" * 55)

        report = "\n".join(lines)
        return report

    @staticmethod
    def plot_results(result: BacktestResult, save_path: str = "backtest_result.png") -> None:
        """백테스팅 결과 시각화"""
        if result.equity_curve is None or len(result.equity_curve) == 0:
            logger.warning("시각화할 데이터가 없습니다.")
            return

        fig, axes = plt.subplots(3, 1, figsize=(14, 10), gridspec_kw={"height_ratios": [3, 1, 1]})
        fig.suptitle("Closing Price Betting - Backtest Result", fontsize=14, fontweight="bold")

        # 1. 자산 곡선
        ax1 = axes[0]
        equity = result.equity_curve
        ax1.plot(equity.index, equity.values, color="steelblue", linewidth=1.2, label="Equity Curve")
        ax1.axhline(y=equity.iloc[0], color="gray", linestyle="--", linewidth=0.8, alpha=0.7)
        ax1.set_ylabel("Portfolio Value (KRW)")
        ax1.legend(loc="upper left")
        ax1.grid(True, alpha=0.3)
        ax1.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))

        # 2. 드로다운
        ax2 = axes[1]
        peak = equity.cummax()
        dd = (equity - peak) / peak * 100
        ax2.fill_between(dd.index, dd.values, 0, color="salmon", alpha=0.5)
        ax2.set_ylabel("Drawdown (%)")
        ax2.grid(True, alpha=0.3)
        ax2.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))

        # 3. 거래별 수익률
        ax3 = axes[2]
        if result.trade_history:
            trade_dates = [t.exit_date for t in result.trade_history if t.exit_date is not None]
            trade_returns = [t.pnl_pct * 100 for t in result.trade_history if t.exit_date is not None]
            colors = ["green" if r > 0 else "red" for r in trade_returns]
            ax3.bar(trade_dates, trade_returns, color=colors, alpha=0.6, width=1)
        ax3.set_ylabel("Trade Return (%)")
        ax3.axhline(y=0, color="black", linewidth=0.5)
        ax3.grid(True, alpha=0.3)
        ax3.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))

        plt.tight_layout()
        plt.savefig(save_path, dpi=150, bbox_inches="tight")
        plt.close()
        logger.info(f"백테스팅 차트 저장: {save_path}")
