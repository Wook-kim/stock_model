"""
고급 리스크 관리 모듈

기존 risk_manager.py의 기능을 보완하여:
- VaR (Value at Risk) / CVaR (Conditional VaR)
- 동적 포지션 사이징 (ATR 기반 역변동성)
- 상관관계 기반 분산 관리
- 일별 투입 한도 관리
"""

import logging
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


class VaRCalculator:
    """VaR / CVaR 계산기"""

    @staticmethod
    def historical_var(
        returns: pd.Series, confidence: float = 0.95, holding_period: int = 1
    ) -> float:
        """
        과거 수익률 분포 기반 VaR (Historical Simulation)

        Args:
            returns: 일별 수익률 시리즈
            confidence: 신뢰수준 (기본 95%)
            holding_period: 보유 기간 (일)

        Returns:
            VaR 값 (음수, 예: -0.032 = 3.2% 손실)
        """
        if len(returns) < 30:
            return 0.0
        percentile = (1 - confidence) * 100
        var = np.percentile(returns.dropna(), percentile)
        # 보유 기간 조정 (√T 규칙)
        return var * np.sqrt(holding_period)

    @staticmethod
    def parametric_var(
        returns: pd.Series, confidence: float = 0.95, holding_period: int = 1
    ) -> float:
        """분산-공분산 방법 VaR"""
        if len(returns) < 30:
            return 0.0
        from scipy.stats import norm

        mu = returns.mean()
        sigma = returns.std()
        z = norm.ppf(1 - confidence)
        var = mu + z * sigma
        return var * np.sqrt(holding_period)

    @staticmethod
    def cvar(returns: pd.Series, confidence: float = 0.95) -> float:
        """
        CVaR (Conditional Value at Risk) = Expected Shortfall

        VaR 초과 손실의 평균. VaR보다 보수적인 리스크 측정치.
        """
        if len(returns) < 30:
            return 0.0
        var = VaRCalculator.historical_var(returns, confidence)
        tail_returns = returns[returns <= var]
        if len(tail_returns) == 0:
            return var
        return tail_returns.mean()


class DynamicPositionSizer:
    """동적 포지션 사이징"""

    def __init__(
        self,
        base_risk_pct: float = 0.02,
        max_position_pct: float = 0.10,
        atr_multiplier: float = 2.0,
    ):
        self.base_risk_pct = base_risk_pct
        self.max_position_pct = max_position_pct
        self.atr_multiplier = atr_multiplier

    def atr_based_sizing(
        self,
        total_capital: float,
        entry_price: float,
        atr: float,
    ) -> Tuple[float, float, float]:
        """
        ATR 기반 동적 포지션 사이징

        리스크 금액 = 총자본 × 거래당 리스크
        포지션 크기 = 리스크 금액 / (ATR × 배수)

        Returns:
            (투자금액, 손절가, 익절가)
        """
        if atr <= 0 or entry_price <= 0:
            return 0.0, entry_price, entry_price

        # ATR 기반 손절폭
        stop_distance = atr * self.atr_multiplier
        stop_loss = entry_price - stop_distance
        take_profit = entry_price + stop_distance * 1.5  # 손익비 1.5:1

        # 리스크 기반 포지션 크기
        risk_amount = total_capital * self.base_risk_pct
        stop_loss_pct = stop_distance / entry_price

        if stop_loss_pct > 0:
            position_pct = self.base_risk_pct / stop_loss_pct
        else:
            position_pct = self.base_risk_pct

        position_pct = min(position_pct, self.max_position_pct)
        position_value = total_capital * position_pct

        return position_value, stop_loss, take_profit

    def inverse_volatility_sizing(
        self,
        total_capital: float,
        stock_volatilities: Dict[str, float],
    ) -> Dict[str, float]:
        """
        역변동성 가중 포지션 사이징 (리스크 패리티)

        변동성이 낮은 종목에 더 많은 자금을 배분하여
        각 종목의 리스크 기여도를 동일하게 만든다.

        Args:
            total_capital: 총 투자 가능 자본
            stock_volatilities: {ticker: 연환산 변동성}

        Returns:
            {ticker: 투자 금액}
        """
        if not stock_volatilities:
            return {}

        # 역변동성 가중치
        inv_vols = {
            t: 1.0 / v for t, v in stock_volatilities.items() if v > 0
        }
        if not inv_vols:
            return {}

        total_inv_vol = sum(inv_vols.values())
        allocations = {}

        for ticker, inv_vol in inv_vols.items():
            weight = inv_vol / total_inv_vol
            # 단일 종목 최대 비중 제한
            weight = min(weight, self.max_position_pct)
            allocations[ticker] = total_capital * weight

        return allocations


class DailyExposureManager:
    """일별 투입 한도 및 노출 관리"""

    def __init__(
        self,
        daily_max_new_positions: int = 3,
        daily_max_capital_pct: float = 0.15,
        max_total_exposure: float = 0.50,
        max_sector_pct: float = 0.30,
    ):
        self.daily_max_new_positions = daily_max_new_positions
        self.daily_max_capital_pct = daily_max_capital_pct
        self.max_total_exposure = max_total_exposure
        self.max_sector_pct = max_sector_pct
        self._today_new_positions = 0
        self._today_capital_used = 0.0

    def reset_daily(self) -> None:
        """일별 카운터 초기화 (매일 장 시작 시 호출)"""
        self._today_new_positions = 0
        self._today_capital_used = 0.0

    def can_open_position(
        self,
        total_capital: float,
        position_value: float,
        current_exposure: float,
    ) -> Tuple[bool, str]:
        """
        신규 포지션 진입 가능 여부

        Returns:
            (가능 여부, 사유)
        """
        # 일별 신규 포지션 수 제한
        if self._today_new_positions >= self.daily_max_new_positions:
            return False, f"일별 최대 신규 포지션 {self.daily_max_new_positions}개 도달"

        # 일별 자본 투입 한도
        daily_limit = total_capital * self.daily_max_capital_pct
        if self._today_capital_used + position_value > daily_limit:
            return False, f"일별 투입 한도 {self.daily_max_capital_pct*100:.0f}% 초과"

        # 총 노출 한도
        new_exposure = current_exposure + position_value / total_capital
        if new_exposure > self.max_total_exposure:
            return False, f"총 노출 한도 {self.max_total_exposure*100:.0f}% 초과"

        return True, "OK"

    def record_new_position(self, position_value: float) -> None:
        """신규 포지션 기록"""
        self._today_new_positions += 1
        self._today_capital_used += position_value


class AdvancedRiskManager:
    """통합 고급 리스크 관리"""

    def __init__(
        self,
        base_risk_pct: float = 0.02,
        max_position_pct: float = 0.10,
        var_confidence: float = 0.95,
        max_portfolio_var: float = 0.05,
    ):
        self.var_calc = VaRCalculator()
        self.sizer = DynamicPositionSizer(base_risk_pct, max_position_pct)
        self.exposure_mgr = DailyExposureManager()
        self.var_confidence = var_confidence
        self.max_portfolio_var = max_portfolio_var

    def portfolio_risk_check(
        self,
        portfolio_returns: pd.Series,
        total_capital: float,
    ) -> Dict:
        """
        포트폴리오 리스크 종합 점검

        Returns:
            var, cvar, 매매 가능 여부, 경고 메시지
        """
        var = self.var_calc.historical_var(portfolio_returns, self.var_confidence)
        cvar = self.var_calc.cvar(portfolio_returns, self.var_confidence)

        result = {
            "var_95": var,
            "cvar_95": cvar,
            "var_amount": total_capital * abs(var),
            "cvar_amount": total_capital * abs(cvar),
            "can_trade": True,
            "warnings": [],
        }

        if abs(var) > self.max_portfolio_var:
            result["can_trade"] = False
            result["warnings"].append(
                f"포트폴리오 VaR {var*100:.2f}% > 한도 {self.max_portfolio_var*100:.1f}%"
            )

        return result

    def calculate_optimal_position(
        self,
        total_capital: float,
        entry_price: float,
        atr: float,
        current_exposure: float,
    ) -> Dict:
        """
        최적 포지션 크기 계산 (ATR + 일별 한도 통합)

        Returns:
            position_value, stop_loss, take_profit, approved, reason
        """
        position_value, stop_loss, take_profit = self.sizer.atr_based_sizing(
            total_capital, entry_price, atr
        )

        can_open, reason = self.exposure_mgr.can_open_position(
            total_capital, position_value, current_exposure
        )

        if can_open:
            self.exposure_mgr.record_new_position(position_value)

        return {
            "position_value": position_value if can_open else 0.0,
            "stop_loss": stop_loss,
            "take_profit": take_profit,
            "approved": can_open,
            "reason": reason,
        }
