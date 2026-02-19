"""
상세 성과 분석 모듈

백테스팅 결과를 심층 분석하여:
- 전략별/시장 국면별 성과 분해
- 팩터 기여도 분석
- 월별/요일별 성과 패턴
- 연속 승패 분석
- 리스크 조정 성과 지표
"""

import logging
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from ..backtester import BacktestResult, Trade

logger = logging.getLogger(__name__)


class PerformanceAnalyzer:
    """상세 성과 분석"""

    def __init__(self, result: BacktestResult):
        self.result = result
        self.trades = result.trade_history
        self.equity = result.equity_curve

    # ──────────────────── 전략별 분석 ────────────────────

    def by_strategy(self) -> Dict[str, Dict]:
        """전략별 성과 분해"""
        strategy_trades: Dict[str, List[Trade]] = {}
        for t in self.trades:
            strategy_trades.setdefault(t.strategy, []).append(t)

        results = {}
        for strategy, trades in strategy_trades.items():
            returns = [t.pnl_pct for t in trades]
            arr = np.array(returns)

            wins = arr[arr > 0]
            losses = arr[arr < 0]

            results[strategy] = {
                "trades": len(trades),
                "win_rate": float(np.mean(arr > 0) * 100) if len(arr) > 0 else 0,
                "avg_return": float(np.mean(arr) * 100) if len(arr) > 0 else 0,
                "total_pnl": float(np.sum(arr) * 100),
                "avg_win": float(np.mean(wins) * 100) if len(wins) > 0 else 0,
                "avg_loss": float(np.mean(losses) * 100) if len(losses) > 0 else 0,
                "payoff_ratio": float(abs(np.mean(wins) / np.mean(losses)))
                if len(wins) > 0 and len(losses) > 0 and np.mean(losses) != 0
                else 0,
                "avg_holding_days": float(np.mean([t.holding_days for t in trades])),
            }

        return results

    # ──────────────────── 시간 패턴 분석 ────────────────────

    def by_month(self) -> Dict[str, Dict]:
        """월별 성과 분석"""
        monthly: Dict[str, List[float]] = {}
        for t in self.trades:
            if t.exit_date is not None:
                key = t.exit_date.strftime("%Y-%m")
                monthly.setdefault(key, []).append(t.pnl_pct)

        results = {}
        for month, returns in sorted(monthly.items()):
            arr = np.array(returns)
            results[month] = {
                "trades": len(arr),
                "win_rate": float(np.mean(arr > 0) * 100),
                "avg_return": float(np.mean(arr) * 100),
                "total_return": float(np.sum(arr) * 100),
            }
        return results

    def by_day_of_week(self) -> Dict[str, Dict]:
        """요일별 성과 분석 (매수 요일 기준)"""
        dow_names = ["월", "화", "수", "목", "금"]
        dow_trades: Dict[str, List[float]] = {d: [] for d in dow_names}

        for t in self.trades:
            if t.entry_date is not None:
                dow = t.entry_date.weekday()
                if dow < 5:
                    dow_trades[dow_names[dow]].append(t.pnl_pct)

        results = {}
        for dow, returns in dow_trades.items():
            if returns:
                arr = np.array(returns)
                results[dow] = {
                    "trades": len(arr),
                    "win_rate": float(np.mean(arr > 0) * 100),
                    "avg_return": float(np.mean(arr) * 100),
                }
            else:
                results[dow] = {"trades": 0, "win_rate": 0, "avg_return": 0}
        return results

    # ──────────────────── 연속 승패 분석 ────────────────────

    def streak_analysis(self) -> Dict:
        """연속 승/패 분석"""
        if not self.trades:
            return {}

        outcomes = [1 if t.pnl_pct > 0 else -1 for t in self.trades]

        max_win_streak = 0
        max_loss_streak = 0
        current_streak = 0

        for o in outcomes:
            if current_streak == 0:
                current_streak = o
            elif (current_streak > 0 and o > 0) or (current_streak < 0 and o < 0):
                current_streak += o
            else:
                if current_streak > 0:
                    max_win_streak = max(max_win_streak, current_streak)
                else:
                    max_loss_streak = max(max_loss_streak, abs(current_streak))
                current_streak = o

        # 마지막 스트릭 처리
        if current_streak > 0:
            max_win_streak = max(max_win_streak, current_streak)
        else:
            max_loss_streak = max(max_loss_streak, abs(current_streak))

        return {
            "max_win_streak": max_win_streak,
            "max_loss_streak": max_loss_streak,
            "current_streak": current_streak,
        }

    # ──────────────────── 청산 사유 분석 ────────────────────

    def by_exit_reason(self) -> Dict[str, Dict]:
        """청산 사유별 성과 분석"""
        reason_trades: Dict[str, List[float]] = {}
        for t in self.trades:
            reason_trades.setdefault(t.exit_reason, []).append(t.pnl_pct)

        results = {}
        for reason, returns in reason_trades.items():
            arr = np.array(returns)
            results[reason] = {
                "trades": len(arr),
                "avg_return": float(np.mean(arr) * 100),
                "total_pnl": float(np.sum(arr) * 100),
                "win_rate": float(np.mean(arr > 0) * 100),
            }
        return results

    # ──────────────────── 리스크 조정 지표 ────────────────────

    def risk_adjusted_metrics(self) -> Dict:
        """고급 리스크 조정 성과 지표"""
        if self.equity is None or len(self.equity) < 2:
            return {}

        daily_returns = self.equity.pct_change().dropna()

        # Calmar Ratio = 연환산 수익률 / MDD
        annual_ret = self.result.annual_return / 100
        mdd = abs(self.result.max_drawdown / 100)
        calmar = annual_ret / mdd if mdd > 0 else 0

        # Information Ratio (벤치마크 없이 자체 계산)
        # 여기서는 단순히 평균 수익률 / 추적 오차로 근사
        if daily_returns.std() > 0:
            info_ratio = float(daily_returns.mean() / daily_returns.std() * np.sqrt(252))
        else:
            info_ratio = 0

        # Tail Ratio = 95% 수익률 / 5% 수익률 (절대값)
        p95 = np.percentile(daily_returns, 95)
        p5 = np.percentile(daily_returns, 5)
        tail_ratio = abs(p95 / p5) if p5 != 0 else 0

        # 수익 안정성 (월별 수익률의 표준편차)
        monthly_equity = self.equity.resample("ME").last()
        monthly_returns = monthly_equity.pct_change().dropna()
        return_stability = float(monthly_returns.std() * 100) if len(monthly_returns) > 1 else 0

        return {
            "calmar_ratio": float(calmar),
            "information_ratio": info_ratio,
            "tail_ratio": float(tail_ratio),
            "monthly_return_std": return_stability,
            "daily_return_skew": float(daily_returns.skew()) if len(daily_returns) > 2 else 0,
            "daily_return_kurtosis": float(daily_returns.kurtosis()) if len(daily_returns) > 3 else 0,
        }

    # ──────────────────── 종합 리포트 ────────────────────

    def full_report(self) -> str:
        """종합 성과 분석 리포트"""
        lines = []
        lines.append("=" * 65)
        lines.append("        상세 성과 분석 리포트")
        lines.append("=" * 65)

        # 1. 전략별 성과
        lines.append("\n[1] 전략별 성과 분해")
        lines.append("-" * 65)
        strat = self.by_strategy()
        for name, metrics in strat.items():
            lines.append(
                f"  {name:12s}: 거래 {metrics['trades']:3d}회 | "
                f"승률 {metrics['win_rate']:5.1f}% | "
                f"평균 {metrics['avg_return']:+6.3f}% | "
                f"손익비 {metrics['payoff_ratio']:.2f}"
            )

        # 2. 청산 사유별
        lines.append(f"\n[2] 청산 사유별 분석")
        lines.append("-" * 65)
        exits = self.by_exit_reason()
        for reason, metrics in exits.items():
            lines.append(
                f"  {reason:15s}: {metrics['trades']:3d}회 | "
                f"평균 {metrics['avg_return']:+6.3f}% | "
                f"승률 {metrics['win_rate']:5.1f}%"
            )

        # 3. 연속 승패
        lines.append(f"\n[3] 연속 승패 분석")
        lines.append("-" * 65)
        streaks = self.streak_analysis()
        if streaks:
            lines.append(f"  최대 연승: {streaks['max_win_streak']}회")
            lines.append(f"  최대 연패: {streaks['max_loss_streak']}회")

        # 4. 요일별 성과
        lines.append(f"\n[4] 요일별 성과")
        lines.append("-" * 65)
        dow = self.by_day_of_week()
        for day, metrics in dow.items():
            if metrics["trades"] > 0:
                lines.append(
                    f"  {day}요일: {metrics['trades']:3d}회 | "
                    f"승률 {metrics['win_rate']:5.1f}% | "
                    f"평균 {metrics['avg_return']:+6.3f}%"
                )

        # 5. 리스크 조정 지표
        lines.append(f"\n[5] 리스크 조정 지표")
        lines.append("-" * 65)
        risk_metrics = self.risk_adjusted_metrics()
        if risk_metrics:
            lines.append(f"  Calmar Ratio:     {risk_metrics['calmar_ratio']:.2f}")
            lines.append(f"  Info Ratio:       {risk_metrics['information_ratio']:.2f}")
            lines.append(f"  Tail Ratio:       {risk_metrics['tail_ratio']:.2f}")
            lines.append(f"  월 수익률 표준편차: {risk_metrics['monthly_return_std']:.2f}%")
            lines.append(f"  일 수익률 왜도:   {risk_metrics['daily_return_skew']:.2f}")
            lines.append(f"  일 수익률 첨도:   {risk_metrics['daily_return_kurtosis']:.2f}")

        lines.append("=" * 65)
        return "\n".join(lines)
