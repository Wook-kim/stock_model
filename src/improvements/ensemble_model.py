"""
앙상블 전략 모듈

개별 전략(모멘텀, 리버설, 갭)의 시그널을 지능적으로 결합하여
단일 전략보다 안정적인 성과를 추구한다.

결합 방식:
  1. 가중 투표 (Weighted Voting)
  2. 시장 국면 적응형 가중치 (Regime-Adaptive)
  3. 성과 기반 동적 가중치 (Performance-Based)
"""

import logging
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from ..config import Config
from ..signals import (
    CompositeSignalGenerator,
    GapSignalGenerator,
    MomentumSignalGenerator,
    ReversalSignalGenerator,
    Signal,
)

logger = logging.getLogger(__name__)


class EnsembleStrategy:
    """앙상블 전략: 다중 전략 지능적 결합"""

    def __init__(self, config: Config):
        self.config = config
        self.momentum_gen = MomentumSignalGenerator(config)
        self.reversal_gen = ReversalSignalGenerator(config)
        self.gap_gen = GapSignalGenerator(config)

        # 전략별 기본 가중치
        self.base_weights = {
            "momentum": config.momentum.weight,
            "reversal": config.reversal.weight,
            "gap": config.gap.weight,
        }

        # 전략별 최근 성과 추적
        self._strategy_performance: Dict[str, List[float]] = {
            "momentum": [],
            "reversal": [],
            "gap": [],
        }
        self._lookback = 20  # 최근 20개 거래 성과 기반

    def generate(
        self,
        data: Dict[str, pd.DataFrame],
        market_return: float = 0.0,
        regime_weights: Optional[Dict[str, float]] = None,
        method: str = "adaptive",
    ) -> List[Signal]:
        """
        앙상블 시그널 생성

        Args:
            data: {ticker: DataFrame}
            market_return: 시장 수익률
            regime_weights: 시장 국면 기반 가중치 (옵션)
            method: 결합 방식
                - "weighted_vote": 고정 가중 투표
                - "adaptive": 시장 국면 적응형
                - "performance": 성과 기반 동적

        Returns:
            통합 Signal 리스트
        """
        # 각 전략 시그널 수집
        momentum_signals = (
            self.momentum_gen.generate(data) if self.config.momentum.enabled else []
        )
        reversal_signals = (
            self.reversal_gen.generate(data, market_return)
            if self.config.reversal.enabled
            else []
        )
        gap_signals = (
            self.gap_gen.generate(data) if self.config.gap.enabled else []
        )

        # 가중치 결정
        if method == "adaptive" and regime_weights:
            weights = regime_weights
        elif method == "performance":
            weights = self._get_performance_weights()
        else:
            weights = self.base_weights

        # 정규화
        total_w = sum(weights.values())
        if total_w > 0:
            weights = {k: v / total_w for k, v in weights.items()}

        # 종목별 그룹핑
        ticker_signals: Dict[str, Dict[str, Signal]] = {}
        for sig in momentum_signals:
            ticker_signals.setdefault(sig.ticker, {})["momentum"] = sig
        for sig in reversal_signals:
            ticker_signals.setdefault(sig.ticker, {})["reversal"] = sig
        for sig in gap_signals:
            ticker_signals.setdefault(sig.ticker, {})["gap"] = sig

        # 앙상블 통합
        ensemble_signals = []
        for ticker, strat_sigs in ticker_signals.items():
            score, entry, sl, tp, strategies = self._combine_signals(
                strat_sigs, weights
            )

            if score >= 50:  # 최소 임계값
                ensemble_signals.append(
                    Signal(
                        ticker=ticker,
                        ticker_name=ticker,
                        direction="BUY",
                        strategy="ensemble",
                        score=score,
                        entry_price=entry,
                        stop_loss=sl,
                        take_profit=tp,
                        reason=f"앙상블[{'+'.join(strategies)}] ({method})",
                        details={
                            "sub_strategies": strategies,
                            "weights": {s: weights.get(s, 0) for s in strategies},
                            "method": method,
                        },
                    )
                )

        ensemble_signals.sort(key=lambda s: s.score, reverse=True)
        return ensemble_signals

    def _combine_signals(
        self,
        strat_sigs: Dict[str, Signal],
        weights: Dict[str, float],
    ) -> Tuple[float, float, float, float, List[str]]:
        """
        개별 전략 시그널을 가중 결합

        Returns:
            (score, entry_price, stop_loss, take_profit, strategies)
        """
        weighted_score = 0.0
        total_weight = 0.0
        strategies = []

        for strategy, sig in strat_sigs.items():
            w = weights.get(strategy, 0.0)
            weighted_score += sig.score * w
            total_weight += w
            strategies.append(strategy)

        if total_weight > 0:
            final_score = weighted_score / total_weight
        else:
            final_score = 0

        # 다중 전략 동의 보너스 (중복 보너스 없이 단일 적용)
        if len(strat_sigs) >= 3:
            final_score = min(100, final_score * 1.15)
        elif len(strat_sigs) >= 2:
            final_score = min(100, final_score * 1.08)

        # 가격 정보: 가장 높은 스코어의 시그널 사용
        best_sig = max(strat_sigs.values(), key=lambda s: s.score)
        entry = best_sig.entry_price

        # 손절/익절: 가장 보수적인 값 사용 (최소한의 리스크)
        sl = max(s.stop_loss for s in strat_sigs.values())
        tp = min(s.take_profit for s in strat_sigs.values())

        return final_score, entry, sl, tp, strategies

    def _get_performance_weights(self) -> Dict[str, float]:
        """
        최근 성과 기반 동적 가중치 계산

        최근 승률이 높은 전략에 더 높은 가중치를 부여한다.
        """
        weights = {}
        for strategy, perf_list in self._strategy_performance.items():
            if len(perf_list) < 5:
                # 성과 데이터 부족 시 기본 가중치 사용
                weights[strategy] = self.base_weights.get(strategy, 0.33)
            else:
                recent = perf_list[-self._lookback :]
                win_rate = sum(1 for p in recent if p > 0) / len(recent)
                avg_return = np.mean(recent)
                # 승률과 평균 수익률 모두 반영
                weights[strategy] = max(0.05, win_rate * 0.7 + max(0, avg_return * 10) * 0.3)

        return weights

    def update_performance(self, strategy: str, pnl_pct: float) -> None:
        """
        전략 성과 업데이트 (거래 완료 시 호출)

        Args:
            strategy: 전략명
            pnl_pct: 수익률 (예: 0.02 = 2%)
        """
        if strategy in self._strategy_performance:
            self._strategy_performance[strategy].append(pnl_pct)
            # 최대 100개 유지
            if len(self._strategy_performance[strategy]) > 100:
                self._strategy_performance[strategy] = self._strategy_performance[
                    strategy
                ][-100:]

    def get_performance_summary(self) -> Dict[str, Dict]:
        """전략별 성과 요약"""
        summary = {}
        for strategy, perf in self._strategy_performance.items():
            if not perf:
                summary[strategy] = {"trades": 0}
                continue

            arr = np.array(perf)
            summary[strategy] = {
                "trades": len(arr),
                "win_rate": float(np.mean(arr > 0) * 100),
                "avg_return": float(np.mean(arr) * 100),
                "total_return": float(np.sum(arr) * 100),
                "current_weight": self._get_performance_weights().get(strategy, 0),
            }
        return summary
