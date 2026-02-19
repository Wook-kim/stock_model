"""
종가 배팅 자동 종목 선정 모델 - 시그널 생성 모듈

종가 모멘텀, 리버설, 갭 전략, 복합 시그널을 생성한다.
"""

import logging
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from .config import Config

logger = logging.getLogger(__name__)


@dataclass
class Signal:
    """매매 시그널"""
    ticker: str
    ticker_name: str
    direction: str          # "BUY" or "SELL"
    strategy: str           # "momentum", "reversal", "gap", "composite"
    score: float            # 0 ~ 100
    entry_price: float
    stop_loss: float
    take_profit: float
    reason: str = ""
    details: Dict = field(default_factory=dict)


def _apply_closing_bet_bonus(score: float, df: pd.DataFrame, cb_cfg) -> float:
    """종가배팅 실전 기법 보너스/감점 적용 (공통)"""
    latest = df.iloc[-1]

    # Range Position 보너스 (캔들 상단 마감 = 강한 매수세)
    rp = latest.get("range_position", 50)
    if rp >= cb_cfg.min_range_position:
        score += 3.0  # RP ≥ 50% → +3
        if rp >= 75:
            score += 2.0  # RP ≥ 75% → 추가 +2

    # 전일 고가 돌파 보너스
    if latest.get("prev_high_breakout", False):
        score += cb_cfg.prev_high_breakout_bonus

    # 30일 신고가 근접 보너스
    high_pct = latest.get("high_30d_pct", 0)
    if high_pct >= cb_cfg.high_30d_threshold:
        score += cb_cfg.high_30d_bonus

    # 장대양봉 연속 과열 감점
    consec = latest.get("consecutive_large_candle", 0)
    if consec > cb_cfg.max_consecutive_large_candle:
        score -= 15.0  # 과열 패널티

    # 거래대금 부족 감점
    tv = latest.get("trade_value_억", 0)
    if tv < cb_cfg.min_trade_value:
        score -= 10.0

    return score


class MomentumSignalGenerator:
    """종가 모멘텀 시그널 생성기"""

    def __init__(self, config: Config):
        self.cfg = config.momentum
        self.risk_cfg = config.risk
        self.cb_cfg = config.closing_bet

    def generate(self, data: Dict[str, pd.DataFrame]) -> List[Signal]:
        """모멘텀 시그널 생성"""
        if not self.cfg.enabled:
            return []

        signals = []
        for ticker, df in data.items():
            if len(df) < 60:
                continue

            score = self._calculate_score(df)
            if score >= 60:
                latest = df.iloc[-1]
                entry = latest["종가"]
                sl = entry * (1 - self.risk_cfg.stop_loss_pct)
                tp = entry * (1 + self.risk_cfg.take_profit_pct)

                signals.append(Signal(
                    ticker=ticker,
                    ticker_name=ticker,
                    direction="BUY",
                    strategy="momentum",
                    score=score,
                    entry_price=entry,
                    stop_loss=sl,
                    take_profit=tp,
                    reason=self._get_reason(df),
                    details=self._get_details(df),
                ))

        signals.sort(key=lambda s: s.score, reverse=True)
        return signals[: self.cfg.max_signals]

    def _calculate_score(self, df: pd.DataFrame) -> float:
        """모멘텀 스코어 (0~100)"""
        latest = df.iloc[-1]
        prev_close = df["종가"].iloc[-2]
        score = 0.0

        # 1. 당일 수익률 (25점)
        daily_return = (latest["종가"] - prev_close) / prev_close
        if daily_return >= self.cfg.min_daily_return:
            score += min(25.0, daily_return * 500)

        # 2. 거래량 비율 (20점)
        vol_ratio = latest.get("volume_ratio", 0)
        if vol_ratio >= self.cfg.min_volume_ratio:
            score += min(20.0, (vol_ratio - 1) * 20)

        # 3. RSI 적정 범위 (15점)
        rsi = latest.get("rsi_14", 50)
        if self.cfg.rsi_range[0] < rsi < self.cfg.rsi_range[1]:
            score += 15.0

        # 4. 이동평균 정배열 (15점)
        above_ma5 = latest["종가"] > latest.get("sma_5", 0)
        above_ma20 = latest["종가"] > latest.get("sma_20", 0)
        above_ma60 = latest["종가"] > latest.get("sma_60", 0)

        if above_ma5 and above_ma20 and above_ma60:
            score += 15.0
        elif above_ma5 and above_ma20:
            score += 10.0
        elif above_ma5:
            score += 5.0

        # 5. 양봉 마감 (10점)
        if latest["종가"] > latest["시가"]:
            score += 10.0

        # 6. 스마트머니 / 대체 지표 (15점)
        smart_money = latest.get("smart_money", 0)
        has_investor_data = (
            smart_money != 0
            or latest.get("외국인합계", 0) != 0
            or latest.get("기관합계", 0) != 0
        )

        if has_investor_data:
            # 투자자 데이터 있으면 기존 로직
            if smart_money > 0:
                score += 15.0
            elif latest.get("외국인합계", 0) > 0:
                score += 10.0
        else:
            # 투자자 데이터 없을 때 대체 지표
            # OBV > OBV_MA20 → 8점
            obv = latest.get("obv", 0)
            obv_ma = latest.get("obv_ma", 0)
            if obv > 0 and obv_ma > 0 and obv > obv_ma:
                score += 8.0
            # MACD 히스토그램 양수 전환 → 7점
            macd_hist = latest.get("macd_hist", 0)
            if len(df) >= 2:
                prev_macd_hist = df.iloc[-2].get("macd_hist", 0)
                if macd_hist > 0 and prev_macd_hist <= 0:
                    score += 7.0

        # 종가배팅 실전 보너스/감점
        score = _apply_closing_bet_bonus(score, df, self.cb_cfg)

        return max(0.0, min(100.0, score))

    def _get_reason(self, df: pd.DataFrame) -> str:
        latest = df.iloc[-1]
        prev = df["종가"].iloc[-2]
        ret = (latest["종가"] - prev) / prev * 100
        vr = latest.get("volume_ratio", 0)
        rp = latest.get("range_position", 0)
        return f"수익률 {ret:+.1f}%, 거래량비 {vr:.1f}x, RP {rp:.0f}%"

    def _get_details(self, df: pd.DataFrame) -> Dict:
        latest = df.iloc[-1]
        return {
            "rsi_14": latest.get("rsi_14", None),
            "volume_ratio": latest.get("volume_ratio", None),
            "macd_hist": latest.get("macd_hist", None),
        }


class ReversalSignalGenerator:
    """종가 리버설(평균 회귀) 시그널 생성기"""

    def __init__(self, config: Config):
        self.cfg = config.reversal
        self.risk_cfg = config.risk
        self.cb_cfg = config.closing_bet

    def generate(
        self,
        data: Dict[str, pd.DataFrame],
        market_return: float = 0.0,
    ) -> List[Signal]:
        """리버설 시그널 생성"""
        if not self.cfg.enabled:
            return []

        # 시장 전체 급락 시 전략 비활성화
        if market_return < self.cfg.market_drop_threshold:
            logger.info(
                f"리버설 비활성화: 시장 수익률 {market_return*100:.1f}% "
                f"< 임계값 {self.cfg.market_drop_threshold*100:.1f}%"
            )
            return []

        signals = []
        for ticker, df in data.items():
            if len(df) < 60:
                continue

            score = self._calculate_score(df)
            if score >= 50:
                latest = df.iloc[-1]
                entry = latest["종가"]
                # 리버설은 보수적 익절
                sl = entry * (1 - self.risk_cfg.stop_loss_pct)
                tp = entry * (1 + self.risk_cfg.stop_loss_pct)  # 손익비 1:1

                signals.append(Signal(
                    ticker=ticker,
                    ticker_name=ticker,
                    direction="BUY",
                    strategy="reversal",
                    score=score,
                    entry_price=entry,
                    stop_loss=sl,
                    take_profit=tp,
                    reason=self._get_reason(df),
                    details=self._get_details(df),
                ))

        signals.sort(key=lambda s: s.score, reverse=True)
        return signals[: self.cfg.max_signals]

    def _calculate_score(self, df: pd.DataFrame) -> float:
        """리버설 스코어 (0~100) - 연속 스코어링 방식"""
        latest = df.iloc[-1]
        prev_close = df["종가"].iloc[-2]
        score = 0.0

        daily_return = (latest["종가"] - prev_close) / prev_close

        # 1. 하락률 점수 - 연속 스코어링 (10~25점)
        if self.cfg.min_daily_drop <= daily_return <= self.cfg.max_daily_drop:
            # 하락이 클수록 높은 점수 (선형 보간: -1.5%→10점, -7%이하→25점)
            drop_abs = abs(daily_return)
            score += min(25.0, 10.0 + (drop_abs - 0.015) / (0.07 - 0.015) * 15.0)

        # 2. RSI 과매도 - 연속 스코어링 (최대 20점)
        rsi_14 = latest.get("rsi_14", 50)
        if rsi_14 < self.cfg.rsi_threshold:
            # RSI가 낮을수록 높은 점수 (35→10점, 20이하→20점)
            score += min(20.0, 10.0 + (self.cfg.rsi_threshold - rsi_14) / 15.0 * 10.0)

        # 3. RSI(5) 극과매도 (최대 15점)
        rsi_5 = latest.get("rsi_5", 50)
        if rsi_5 < 20:
            score += 15.0
        elif rsi_5 < 30:
            score += 8.0  # 부분점수

        # 4. 볼린저밴드 하단 (최대 15점)
        bb_lower = latest.get("bb_lower", 0)
        if bb_lower > 0:
            if latest["종가"] < bb_lower:
                score += 15.0
            elif latest["종가"] < bb_lower * 1.01:
                score += 10.0  # 하단 1% 근접 부분점수

        # 5. 거래량 급증 (매도 클라이맥스) (15점)
        vol_ratio = latest.get("volume_ratio", 1)
        if vol_ratio > 2.0:
            score += 15.0
        elif vol_ratio > 1.5:
            score += 8.0

        # 6. 5일 이격도 95% 미만 (12점)
        disparity_5 = latest.get("disparity_5", 100)
        if disparity_5 < 95:
            score += 12.0

        # 7. 20일 이격도 추가 (3점)
        disparity_20 = latest.get("disparity_20", 100)
        if disparity_20 < 95:
            score += 3.0

        # 리버설은 Range Position이 낮을수록 유리 (매도 클라이맥스 확인)
        rp = latest.get("range_position", 50)
        if rp < 20:
            score += 5.0  # 극저 RP = 매도 클라이맥스
        elif rp < 35:
            score += 3.0

        # 거래대금 부족 감점
        tv = latest.get("trade_value_억", 0)
        if tv < self.cb_cfg.min_trade_value:
            score -= 10.0

        # 장대양봉 연속 과열 감점 (리버설에서도 적용)
        consec = latest.get("consecutive_large_candle", 0)
        if consec > self.cb_cfg.max_consecutive_large_candle:
            score -= 10.0

        return max(0.0, min(100.0, score))

    def _get_reason(self, df: pd.DataFrame) -> str:
        latest = df.iloc[-1]
        prev = df["종가"].iloc[-2]
        ret = (latest["종가"] - prev) / prev * 100
        rsi = latest.get("rsi_14", 0)
        return f"하락률 {ret:.1f}%, RSI {rsi:.0f}"

    def _get_details(self, df: pd.DataFrame) -> Dict:
        latest = df.iloc[-1]
        return {
            "rsi_14": latest.get("rsi_14", None),
            "rsi_5": latest.get("rsi_5", None),
            "disparity_5": latest.get("disparity_5", None),
            "bb_pct_b": latest.get("bb_pct_b", None),
        }


class GapSignalGenerator:
    """갭(오버나이트) 전략 시그널 생성기"""

    def __init__(self, config: Config):
        self.cfg = config.gap
        self.risk_cfg = config.risk
        self.cb_cfg = config.closing_bet

    def generate(self, data: Dict[str, pd.DataFrame]) -> List[Signal]:
        """갭 전략 시그널 생성"""
        if not self.cfg.enabled:
            return []

        signals = []
        for ticker, df in data.items():
            if len(df) < 60:
                continue

            score = self._calculate_score(df)
            if score >= 55:
                latest = df.iloc[-1]
                entry = latest["종가"]
                # 갭 전략은 보수적 (시가 매도 목적) - risk_cfg 설정 사용
                sl = entry * (1 - min(self.risk_cfg.stop_loss_pct, 0.02))
                tp = entry * (1 + min(self.risk_cfg.take_profit_pct, 0.03))

                signals.append(Signal(
                    ticker=ticker,
                    ticker_name=ticker,
                    direction="BUY",
                    strategy="gap",
                    score=score,
                    entry_price=entry,
                    stop_loss=sl,
                    take_profit=tp,
                    reason=self._get_reason(df),
                    details=self._get_details(df),
                ))

        signals.sort(key=lambda s: s.score, reverse=True)
        return signals[: self.cfg.max_signals]

    def _calculate_score(self, df: pd.DataFrame) -> float:
        """갭 전략 스코어 (0~100) - 투자자 데이터 유무에 따른 분기"""
        latest = df.iloc[-1]
        score = 0.0

        # 투자자 데이터 유무 판단
        smart_money = latest.get("smart_money", 0)
        has_investor_data = (
            smart_money != 0
            or latest.get("외국인합계", 0) != 0
            or latest.get("기관합계", 0) != 0
        )

        # 1. 스마트머니 순매수 / 대체 지표 (30점)
        if has_investor_data:
            # 투자자 데이터 있으면 기존 로직 100% 유지
            if smart_money > 0:
                score += 30.0
            elif latest.get("외국인합계", 0) > 0:
                score += 20.0
            elif latest.get("기관합계", 0) > 0:
                score += 15.0
        else:
            # 대체: OBV 추세 (15점) + 5일 연속 양봉/거래량증가 패턴 (15점)
            obv = latest.get("obv", 0)
            obv_ma = latest.get("obv_ma", 0)
            if obv > 0 and obv_ma > 0 and obv > obv_ma:
                score += 15.0

            # 최근 5일 연속 양봉 + 거래량 증가 패턴
            if len(df) >= 5:
                recent = df.iloc[-5:]
                positive_days = (recent["종가"] > recent["시가"]).sum()
                vol_increasing = all(
                    recent["거래량"].iloc[i] > recent["거래량"].iloc[i - 1]
                    for i in range(1, len(recent))
                )
                if positive_days >= 4:
                    score += 8.0
                if vol_increasing:
                    score += 7.0

        # 2. 상승 추세 (20점)
        above_ma5 = latest["종가"] > latest.get("sma_5", 0)
        above_ma20 = latest["종가"] > latest.get("sma_20", 0)
        sma5 = latest.get("sma_5", 0)
        sma20 = latest.get("sma_20", 0)

        if above_ma5 and above_ma20 and sma5 > sma20:
            score += 20.0
        elif above_ma5 and above_ma20:
            score += 12.0

        # 3. 거래량 증가 (15점)
        vol_ratio = latest.get("volume_ratio", 1)
        if vol_ratio >= self.cfg.min_volume_ratio:
            score += 15.0

        # 4. RSI 적정 범위 (15점)
        rsi = latest.get("rsi_14", 50)
        if self.cfg.rsi_range[0] < rsi < self.cfg.rsi_range[1]:
            score += 15.0

        # 5. 양봉 마감 (10점)
        if latest["종가"] > latest["시가"]:
            score += 10.0

        # 6. MACD 양수 (10점)
        macd_hist = latest.get("macd_hist", 0)
        if macd_hist > 0:
            score += 10.0

        # 종가배팅 실전 보너스/감점
        score = _apply_closing_bet_bonus(score, df, self.cb_cfg)

        return max(0.0, min(100.0, score))

    def _get_reason(self, df: pd.DataFrame) -> str:
        latest = df.iloc[-1]
        sm = latest.get("smart_money", 0)
        vr = latest.get("volume_ratio", 0)
        rp = latest.get("range_position", 0)
        return f"스마트머니 {sm/1e8:.0f}억, 거래량비 {vr:.1f}x, RP {rp:.0f}%"

    def _get_details(self, df: pd.DataFrame) -> Dict:
        latest = df.iloc[-1]
        return {
            "smart_money": latest.get("smart_money", None),
            "foreign_net": latest.get("외국인합계", None),
            "inst_net": latest.get("기관합계", None),
            "volume_ratio": latest.get("volume_ratio", None),
        }


class CompositeSignalGenerator:
    """복합 시그널 생성기 - 다중 전략 통합"""

    def __init__(self, config: Config):
        self.config = config
        self.momentum_gen = MomentumSignalGenerator(config)
        self.reversal_gen = ReversalSignalGenerator(config)
        self.gap_gen = GapSignalGenerator(config)

    def generate(
        self,
        data: Dict[str, pd.DataFrame],
        market_return: float = 0.0,
    ) -> List[Signal]:
        """
        모든 전략의 시그널을 통합하여 최종 시그널 생성

        동일 종목에 대해 여러 전략이 시그널을 내면 가중 평균으로 통합.
        """
        # 각 전략별 시그널 수집
        momentum_signals = self.momentum_gen.generate(data)
        reversal_signals = self.reversal_gen.generate(data, market_return)
        gap_signals = self.gap_gen.generate(data)

        # 종목별로 그룹핑
        ticker_signals: Dict[str, List[Signal]] = {}
        for sig in momentum_signals + reversal_signals + gap_signals:
            ticker_signals.setdefault(sig.ticker, []).append(sig)

        # 통합 시그널 생성
        composite_signals = []
        for ticker, sigs in ticker_signals.items():
            # 가중 평균 스코어
            weight_map = {
                "momentum": self.config.momentum.weight,
                "reversal": self.config.reversal.weight,
                "gap": self.config.gap.weight,
            }

            weighted_score = 0.0
            total_weight = 0.0
            strategies = []

            for sig in sigs:
                w = weight_map.get(sig.strategy, 0.2)
                weighted_score += sig.score * w
                total_weight += w
                strategies.append(sig.strategy)

            if total_weight > 0:
                final_score = weighted_score / total_weight
            else:
                final_score = 0

            # 복수 전략이 동의하면 보너스 (elif로 이중 적용 방지)
            if len(sigs) >= 3:
                final_score = min(100, final_score * 1.20)
            elif len(sigs) >= 2:
                final_score = min(100, final_score * 1.10)

            # 최우선 시그널의 가격 정보 사용
            best_sig = max(sigs, key=lambda s: s.score)

            composite_signals.append(Signal(
                ticker=ticker,
                ticker_name=best_sig.ticker_name,
                direction="BUY",
                strategy="composite",
                score=final_score,
                entry_price=best_sig.entry_price,
                stop_loss=best_sig.stop_loss,
                take_profit=best_sig.take_profit,
                reason=f"복합[{'+'.join(strategies)}]",
                details={"sub_signals": [s.strategy for s in sigs]},
            ))

        composite_signals.sort(key=lambda s: s.score, reverse=True)
        return composite_signals
