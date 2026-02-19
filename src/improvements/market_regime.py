"""
시장 국면 판단 모듈

기존 MarketRegimeFilter의 단순 MA 비교를 넘어,
다중 지표 기반으로 시장 국면을 정밀하게 분류한다.

국면 종류:
  - STRONG_BULL: 강한 상승장 (모멘텀 전략 적극)
  - BULL: 상승장
  - SIDEWAYS: 횡보장 (리버설 전략 유리)
  - BEAR: 하락장 (포지션 축소)
  - CRISIS: 위기 국면 (매매 중단)
"""

import logging
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


@dataclass
class RegimeInfo:
    """시장 국면 정보"""
    regime: str
    confidence: float  # 0~1
    momentum_allowed: bool
    reversal_allowed: bool
    gap_allowed: bool
    position_multiplier: float
    description: str


class AdvancedMarketRegime:
    """다중 지표 기반 시장 국면 판단"""

    def __init__(
        self,
        ma_short: int = 20,
        ma_long: int = 60,
        vol_window: int = 20,
        trend_strength_threshold: float = 0.02,
    ):
        self.ma_short = ma_short
        self.ma_long = ma_long
        self.vol_window = vol_window
        self.trend_strength_threshold = trend_strength_threshold

    def classify(self, market_data: pd.DataFrame, vkospi: Optional[float] = None) -> RegimeInfo:
        """
        시장 국면 분류

        Args:
            market_data: KOSPI 지수 OHLCV DataFrame (최소 120일)
            vkospi: VKOSPI 값 (옵션)

        Returns:
            RegimeInfo 국면 정보
        """
        if len(market_data) < 120:
            return RegimeInfo(
                regime="UNKNOWN",
                confidence=0.0,
                momentum_allowed=True,
                reversal_allowed=True,
                gap_allowed=True,
                position_multiplier=0.5,
                description="데이터 부족으로 국면 판단 불가",
            )

        close = market_data["종가"]

        # 1. 추세 판단
        ma_short = close.rolling(self.ma_short).mean()
        ma_long = close.rolling(self.ma_long).mean()

        current = close.iloc[-1]
        ma_s = ma_short.iloc[-1]
        ma_l = ma_long.iloc[-1]

        # MA 기울기 (20일간 변화율)
        ma_short_slope = (ma_short.iloc[-1] - ma_short.iloc[-20]) / ma_short.iloc[-20]
        ma_long_slope = (ma_long.iloc[-1] - ma_long.iloc[-60]) / ma_long.iloc[-60] if len(close) >= 120 else 0

        # 현재가와 MA 이격도
        disparity_short = (current - ma_s) / ma_s
        disparity_long = (current - ma_l) / ma_l

        # 2. 변동성 판단
        daily_returns = close.pct_change().dropna()
        realized_vol = daily_returns.tail(self.vol_window).std() * np.sqrt(252) * 100
        vol_sma = daily_returns.rolling(60).std().iloc[-1] * np.sqrt(252) * 100

        # VKOSPI 반영
        vol_score = vkospi if vkospi is not None else realized_vol

        # 3. 모멘텀 지표
        ret_5d = (close.iloc[-1] / close.iloc[-6] - 1) if len(close) > 5 else 0
        ret_20d = (close.iloc[-1] / close.iloc[-21] - 1) if len(close) > 20 else 0
        ret_60d = (close.iloc[-1] / close.iloc[-61] - 1) if len(close) > 60 else 0

        # 4. 국면 분류
        # 위기 국면 (최우선)
        if vol_score > 35 or (vkospi is not None and vkospi > 35):
            return RegimeInfo(
                regime="CRISIS",
                confidence=0.9,
                momentum_allowed=False,
                reversal_allowed=False,
                gap_allowed=False,
                position_multiplier=0.0,
                description=f"변동성 극단 (vol={vol_score:.1f}). 매매 중단.",
            )

        # 강한 상승장
        if (
            current > ma_s > ma_l
            and ma_short_slope > self.trend_strength_threshold
            and ma_long_slope > 0
            and ret_20d > 0.03
        ):
            confidence = min(1.0, (disparity_short + disparity_long) / 0.10)
            return RegimeInfo(
                regime="STRONG_BULL",
                confidence=abs(confidence),
                momentum_allowed=True,
                reversal_allowed=True,
                gap_allowed=True,
                position_multiplier=1.2,
                description=f"강한 상승장. 20일 수익률 {ret_20d*100:+.1f}%",
            )

        # 상승장
        if current > ma_s and current > ma_l:
            return RegimeInfo(
                regime="BULL",
                confidence=0.7,
                momentum_allowed=True,
                reversal_allowed=True,
                gap_allowed=True,
                position_multiplier=1.0,
                description=f"상승장. 단기MA 이격 {disparity_short*100:+.1f}%",
            )

        # 하락장
        if current < ma_s < ma_l and ma_short_slope < -self.trend_strength_threshold:
            return RegimeInfo(
                regime="BEAR",
                confidence=0.8,
                momentum_allowed=False,
                reversal_allowed=True,  # 선별적 리버설만
                gap_allowed=False,
                position_multiplier=0.3,
                description=f"하락장. 20일 수익률 {ret_20d*100:+.1f}%",
            )

        # 횡보장 (기본)
        return RegimeInfo(
            regime="SIDEWAYS",
            confidence=0.6,
            momentum_allowed=True,
            reversal_allowed=True,
            gap_allowed=True,
            position_multiplier=0.7,
            description=f"횡보장. 변동성 {realized_vol:.1f}%",
        )

    def get_strategy_weights(self, regime_info: RegimeInfo) -> Dict[str, float]:
        """
        국면에 따른 전략별 가중치 반환

        Returns:
            {"momentum": 0.4, "reversal": 0.3, "gap": 0.3} 형태
        """
        weight_map = {
            "STRONG_BULL": {"momentum": 0.50, "reversal": 0.20, "gap": 0.30},
            "BULL": {"momentum": 0.40, "reversal": 0.25, "gap": 0.35},
            "SIDEWAYS": {"momentum": 0.25, "reversal": 0.40, "gap": 0.35},
            "BEAR": {"momentum": 0.10, "reversal": 0.60, "gap": 0.30},
            "CRISIS": {"momentum": 0.0, "reversal": 0.0, "gap": 0.0},
        }
        return weight_map.get(
            regime_info.regime,
            {"momentum": 0.33, "reversal": 0.34, "gap": 0.33},
        )
