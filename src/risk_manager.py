"""
종가 배팅 자동 종목 선정 모델 - 리스크 관리 모듈

포지션 사이징, 손절/익절, 드로다운 관리, 변동성 필터 등을 담당한다.
"""

import logging
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from .config import Config
from .signals import Signal

logger = logging.getLogger(__name__)


class PositionSizer:
    """포지션 사이징"""

    def __init__(self, config: Config):
        self.config = config

    def calculate(
        self,
        signal: Signal,
        total_capital: float,
        current_positions: int,
        volatility_multiplier: float = 1.0,
    ) -> float:
        """
        포지션 크기 결정

        Returns:
            투자 금액 (원)
        """
        method = self.config.risk.sizing_method

        if method == "kelly":
            position_pct = self._kelly_sizing(signal)
        elif method == "risk_parity":
            position_pct = self._risk_parity_sizing(signal, total_capital)
        else:
            position_pct = self._fixed_fractional_sizing(signal)

        # 변동성 조정
        position_pct *= volatility_multiplier

        # 상한 제한
        max_pct = self.config.risk.max_position_pct
        position_pct = min(position_pct, max_pct)

        # 총 노출 비중 제한 확인
        remaining_exposure = self.config.risk.max_total_exposure - (
            current_positions * max_pct
        )
        position_pct = min(position_pct, max(0, remaining_exposure))

        position_value = total_capital * position_pct
        return position_value

    def _kelly_sizing(self, signal: Signal) -> float:
        """Kelly Criterion 기반 사이징"""
        # 전략별 추정 승률/손익비 (리서치 결과 기반)
        strategy_stats = {
            "momentum": {"win_rate": 0.50, "avg_win": 0.021, "avg_loss": 0.018},
            "reversal": {"win_rate": 0.61, "avg_win": 0.018, "avg_loss": 0.015},
            "gap": {"win_rate": 0.55, "avg_win": 0.012, "avg_loss": 0.010},
            "composite": {"win_rate": 0.58, "avg_win": 0.016, "avg_loss": 0.013},
        }

        stats = strategy_stats.get(signal.strategy, strategy_stats["composite"])
        p = stats["win_rate"]
        b = stats["avg_win"] / stats["avg_loss"]  # 손익비
        q = 1 - p

        kelly = (p * b - q) / b
        kelly = max(0, kelly)

        # Quarter-Kelly 사용 (보수적)
        return kelly * self.config.risk.kelly_fraction

    def _fixed_fractional_sizing(self, signal: Signal) -> float:
        """고정 비율 사이징"""
        risk_per_trade = self.config.risk.risk_per_trade
        stop_loss_pct = self.config.risk.stop_loss_pct

        if stop_loss_pct <= 0:
            return risk_per_trade

        position_pct = risk_per_trade / stop_loss_pct
        return min(position_pct, self.config.risk.max_position_pct)

    def _risk_parity_sizing(self, signal: Signal, total_capital: float) -> float:
        """리스크 패리티 사이징 - ATR 기반 역변동성 가중"""
        # signal의 stop_loss에서 ATR 기반 변동성을 역추정
        if signal.entry_price > 0 and signal.stop_loss > 0:
            implied_vol = abs(signal.entry_price - signal.stop_loss) / signal.entry_price
            if implied_vol > 0:
                # 역변동성 가중: 변동성이 작을수록 큰 포지션
                target_risk = self.config.risk.risk_per_trade
                position_pct = target_risk / implied_vol
                return min(position_pct, self.config.risk.max_position_pct)

        # fallback: 고정 비율
        return self._fixed_fractional_sizing(signal)


class VolatilityFilter:
    """변동성 필터"""

    def __init__(self, config: Config):
        self.config = config
        self.regimes = {
            "low_vol": {"range": (0, 15), "multiplier": 1.2},
            "normal_vol": {"range": (15, 25), "multiplier": 1.0},
            "high_vol": {"range": (25, 35), "multiplier": 0.6},
            "extreme_vol": {"range": (35, 100), "multiplier": 0.0},
        }

    def get_regime(self, vkospi: float) -> Tuple[str, float]:
        """VKOSPI 기반 시장 변동성 국면 판단"""
        for regime, params in self.regimes.items():
            low, high = params["range"]
            if low <= vkospi < high:
                return regime, params["multiplier"]
        return "extreme_vol", 0.0

    def should_trade(self, vkospi: float) -> bool:
        """매매 가능 여부"""
        return vkospi < self.config.risk.max_vkospi


class MarketRegimeFilter:
    """시장 국면 필터"""

    @staticmethod
    def classify(market_data: pd.DataFrame) -> Tuple[str, Dict]:
        """
        시장 국면 분류

        Returns:
            (국면명, {momentum: bool, reversal: bool, position_multiplier: float})
        """
        if len(market_data) < 60:
            return "unknown", {"momentum": True, "reversal": True, "position_multiplier": 0.5}

        close = market_data["종가"]
        ma20 = close.rolling(20).mean().iloc[-1]
        ma60 = close.rolling(60).mean().iloc[-1]
        current = close.iloc[-1]

        if current > ma20 > ma60:
            return "UPTREND", {
                "momentum": True,
                "reversal": True,
                "position_multiplier": 1.0,
            }
        elif current < ma20 < ma60:
            return "DOWNTREND", {
                "momentum": False,
                "reversal": True,
                "position_multiplier": 0.5,
            }
        else:
            return "SIDEWAYS", {
                "momentum": True,
                "reversal": True,
                "position_multiplier": 0.8,
            }


class DrawdownManager:
    """드로다운 관리"""

    def __init__(self, config: Config):
        self.config = config
        self.peak_value: float = 0.0
        self.consecutive_losses: int = 0

    def update(self, current_value: float, last_trade_win: Optional[bool] = None) -> Dict:
        """드로다운 상태 업데이트"""
        if current_value > self.peak_value:
            self.peak_value = current_value

        if last_trade_win is not None:
            if last_trade_win:
                self.consecutive_losses = 0
            else:
                self.consecutive_losses += 1

        current_dd = (
            (current_value - self.peak_value) / self.peak_value
            if self.peak_value > 0
            else 0
        )

        return {
            "current_drawdown": current_dd,
            "peak_value": self.peak_value,
            "consecutive_losses": self.consecutive_losses,
        }

    def get_position_multiplier(self, current_dd: float) -> float:
        """드로다운에 따른 포지션 조절 배수"""
        thresholds = [
            (0.00, 1.0),
            (-0.05, 0.7),
            (-0.10, 0.5),
            (-0.15, 0.2),
            (-0.20, 0.0),
        ]

        for threshold, mult in thresholds:
            if current_dd >= threshold:
                return mult
        return 0.0

    def check_circuit_breaker(self, current_dd: float) -> Dict:
        """서킷 브레이커 확인"""
        if current_dd <= -0.20:
            return {
                "action": "FULL_STOP",
                "message": "MDD -20% 도달. 모든 포지션 청산 및 전략 중단.",
                "can_trade": False,
            }
        elif current_dd <= -0.15:
            return {
                "action": "REDUCE",
                "message": "MDD -15% 도달. 포지션 대폭 축소.",
                "can_trade": True,
                "max_position_pct": 0.02,
            }
        elif self.consecutive_losses >= self.config.risk.pause_consecutive_losses:
            return {
                "action": "PAUSE",
                "message": f"{self.consecutive_losses}연패. 매매 일시 중단.",
                "can_trade": False,
            }

        return {"action": "CONTINUE", "can_trade": True}


class RiskManager:
    """통합 리스크 관리자"""

    def __init__(self, config: Config):
        self.config = config
        self.sizer = PositionSizer(config)
        self.vol_filter = VolatilityFilter(config)
        self.market_filter = MarketRegimeFilter()
        self.dd_manager = DrawdownManager(config)

    def pre_trade_check(
        self,
        total_capital: float,
        current_positions: int,
        current_drawdown: float = 0.0,
        vkospi: float = 20.0,
    ) -> Dict:
        """매매 전 리스크 점검"""
        checks = {"can_trade": True, "warnings": []}

        # 1. 최대 포지션 수 확인
        if current_positions >= self.config.risk.max_positions:
            checks["can_trade"] = False
            checks["warnings"].append(
                f"최대 포지션 수({self.config.risk.max_positions}) 도달"
            )

        # 2. 변동성 필터
        if not self.vol_filter.should_trade(vkospi):
            checks["can_trade"] = False
            checks["warnings"].append(
                f"VKOSPI {vkospi:.1f} > 임계값 {self.config.risk.max_vkospi:.1f}"
            )

        # 3. 드로다운 체크
        cb = self.dd_manager.check_circuit_breaker(current_drawdown)
        if not cb["can_trade"]:
            checks["can_trade"] = False
            checks["warnings"].append(cb["message"])

        return checks

    def calculate_position_size(
        self,
        signal: Signal,
        total_capital: float,
        current_positions: int,
        market_data: Optional[pd.DataFrame] = None,
        vkospi: float = 20.0,
    ) -> float:
        """최종 포지션 크기 계산"""
        # 변동성 조정
        _, vol_mult = self.vol_filter.get_regime(vkospi)

        # 시장 국면 조정
        regime_mult = 1.0
        if market_data is not None and len(market_data) >= 60:
            _, regime_info = self.market_filter.classify(market_data)
            regime_mult = regime_info["position_multiplier"]

        # 드로다운 조정
        dd_state = self.dd_manager.update(total_capital)
        dd_mult = self.dd_manager.get_position_multiplier(dd_state["current_drawdown"])

        # 최종 승수
        combined_mult = vol_mult * regime_mult * dd_mult

        position_value = self.sizer.calculate(
            signal, total_capital, current_positions, combined_mult
        )

        return position_value

    def calculate_stop_levels(
        self,
        entry_price: float,
        df: Optional[pd.DataFrame] = None,
        strategy: str = "composite",
    ) -> Tuple[float, float]:
        """
        손절/익절 가격 계산

        ATR 기반 동적 손절을 우선 사용하고, 데이터가 없으면 고정 비율 사용.
        """
        # ATR 기반 동적 손절
        if df is not None and "atr" in df.columns:
            atr = df["atr"].iloc[-1]
            if atr > 0:
                stop_loss = entry_price - (atr * 2.0)
                take_profit = entry_price + (atr * 3.0)  # 손익비 1.5:1
                return stop_loss, take_profit

        # 고정 비율 손절
        stop_loss = entry_price * (1 - self.config.risk.stop_loss_pct)
        take_profit = entry_price * (1 + self.config.risk.take_profit_pct)
        return stop_loss, take_profit

    @staticmethod
    def calculate_trading_cost(
        amount: float,
        commission_rate: float = 0.00015,
        tax_rate: float = 0.0018,
    ) -> float:
        """왕복 거래 비용 계산"""
        buy_cost = amount * commission_rate
        sell_cost = amount * (commission_rate + tax_rate)
        return buy_cost + sell_cost
