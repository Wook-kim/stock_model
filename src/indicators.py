"""
종가 배팅 자동 종목 선정 모델 - 기술적 지표 계산 엔진

이동평균, RSI, MACD, 볼린저밴드, VWAP, 거래량 분석, 매물대 분석 등
종가 배팅에 필요한 기술적 지표를 계산한다.
"""

from typing import Dict, Tuple

import numpy as np
import pandas as pd

from .config import IndicatorConfig


class TechnicalIndicators:
    """기술적 지표 계산 엔진"""

    def __init__(self, config: IndicatorConfig = None):
        self.config = config or IndicatorConfig()

    def calculate_all(self, df: pd.DataFrame) -> pd.DataFrame:
        """모든 기술적 지표를 한번에 계산하여 DataFrame에 추가"""
        df = df.copy()

        # 기본 수익률
        df = self.add_returns(df)

        # 이동평균
        df = self.add_moving_averages(df)

        # 이격도
        df = self.add_disparity(df)

        # RSI
        df = self.add_rsi(df)

        # MACD
        df = self.add_macd(df)

        # 볼린저밴드
        df = self.add_bollinger_bands(df)

        # ATR
        df = self.add_atr(df)

        # 거래량 지표
        df = self.add_volume_indicators(df)

        # OBV
        df = self.add_obv(df)

        # 투자자 수급 지표
        df = self.add_investor_flow(df)

        # 종가배팅 전용 지표
        df = self.add_closing_bet_indicators(df)

        return df

    # ──────────────────── 수익률 ────────────────────

    def add_returns(self, df: pd.DataFrame) -> pd.DataFrame:
        """수익률 관련 지표"""
        close = df["종가"]
        df["daily_return"] = close.pct_change()
        df["overnight_return"] = (df["시가"] - close.shift(1)) / close.shift(1)
        df["intraday_return"] = (close - df["시가"]) / df["시가"]
        return df

    # ──────────────────── 이동평균 ────────────────────

    def add_moving_averages(self, df: pd.DataFrame) -> pd.DataFrame:
        """SMA 및 EMA 추가"""
        close = df["종가"]

        for period in self.config.ma_periods:
            df[f"sma_{period}"] = close.rolling(window=period).mean()
            df[f"ema_{period}"] = close.ewm(span=period, adjust=False).mean()

        # 정배열/역배열 판별
        if all(p in self.config.ma_periods for p in [5, 20, 60]):
            df["ma_aligned_bull"] = (
                (df["sma_5"] > df["sma_20"]) & (df["sma_20"] > df["sma_60"])
            )
            df["ma_aligned_bear"] = (
                (df["sma_5"] < df["sma_20"]) & (df["sma_20"] < df["sma_60"])
            )

        return df

    # ──────────────────── 이격도 ────────────────────

    def add_disparity(self, df: pd.DataFrame) -> pd.DataFrame:
        """이동평균 이격도"""
        close = df["종가"]
        for period in [5, 20, 60]:
            sma_col = f"sma_{period}"
            if sma_col in df.columns:
                df[f"disparity_{period}"] = (close / df[sma_col]) * 100
        return df

    # ──────────────────── RSI ────────────────────

    def add_rsi(self, df: pd.DataFrame) -> pd.DataFrame:
        """RSI (Relative Strength Index) - Wilder 방식"""
        for period in [self.config.rsi_period, self.config.rsi_short_period]:
            df[f"rsi_{period}"] = self._calculate_rsi(df["종가"], period)
        return df

    @staticmethod
    def _calculate_rsi(series: pd.Series, period: int) -> pd.Series:
        """RSI 계산 (Wilder smoothing) - 벡터화 버전"""
        delta = series.diff()
        gain = delta.where(delta > 0, 0.0)
        loss = (-delta).where(delta < 0, 0.0)

        # numpy 배열로 변환하여 Wilder smoothing 수행 (iloc 루프 제거)
        gain_arr = gain.values
        loss_arr = loss.values

        avg_gain_arr = np.full(len(series), np.nan)
        avg_loss_arr = np.full(len(series), np.nan)

        # 데이터가 period보다 짧으면 RSI 계산 불가 → NaN 반환
        if len(series) <= period:
            return pd.Series(avg_gain_arr, index=series.index)

        # 초기값: 첫 period 구간의 단순 평균
        first_avg_gain = np.nanmean(gain_arr[1:period + 1])
        first_avg_loss = np.nanmean(loss_arr[1:period + 1])

        avg_gain_arr[period] = first_avg_gain
        avg_loss_arr[period] = first_avg_loss

        # Wilder smoothing (numpy 배열 직접 접근으로 성능 개선)
        alpha = 1.0 / period
        for i in range(period + 1, len(series)):
            avg_gain_arr[i] = avg_gain_arr[i - 1] * (1 - alpha) + gain_arr[i] * alpha
            avg_loss_arr[i] = avg_loss_arr[i - 1] * (1 - alpha) + loss_arr[i] * alpha

        avg_gain = pd.Series(avg_gain_arr, index=series.index)
        avg_loss = pd.Series(avg_loss_arr, index=series.index)

        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))
        return rsi

    # ──────────────────── MACD ────────────────────

    def add_macd(self, df: pd.DataFrame) -> pd.DataFrame:
        """MACD (Moving Average Convergence Divergence)"""
        fast = self.config.macd_fast
        slow = self.config.macd_slow
        signal = self.config.macd_signal

        ema_fast = df["종가"].ewm(span=fast, adjust=False).mean()
        ema_slow = df["종가"].ewm(span=slow, adjust=False).mean()

        df["macd_line"] = ema_fast - ema_slow
        df["macd_signal"] = df["macd_line"].ewm(span=signal, adjust=False).mean()
        df["macd_hist"] = df["macd_line"] - df["macd_signal"]

        # MACD 골든크로스/데드크로스
        df["macd_golden_cross"] = (
            (df["macd_line"] > df["macd_signal"])
            & (df["macd_line"].shift(1) <= df["macd_signal"].shift(1))
        )
        df["macd_dead_cross"] = (
            (df["macd_line"] < df["macd_signal"])
            & (df["macd_line"].shift(1) >= df["macd_signal"].shift(1))
        )

        return df

    # ──────────────────── 볼린저밴드 ────────────────────

    def add_bollinger_bands(self, df: pd.DataFrame) -> pd.DataFrame:
        """볼린저밴드"""
        period = self.config.bb_period
        num_std = self.config.bb_std
        close = df["종가"]

        df["bb_middle"] = close.rolling(window=period).mean()
        bb_std = close.rolling(window=period).std()
        df["bb_upper"] = df["bb_middle"] + (bb_std * num_std)
        df["bb_lower"] = df["bb_middle"] - (bb_std * num_std)

        # %B: 밴드 내 위치 (0~1, 벗어나면 0 미만 또는 1 초과)
        band_width = df["bb_upper"] - df["bb_lower"]
        df["bb_pct_b"] = (close - df["bb_lower"]) / band_width.replace(0, np.nan)

        # 밴드폭 (%)
        df["bb_bandwidth"] = (band_width / df["bb_middle"]) * 100

        return df

    # ──────────────────── ATR ────────────────────

    def add_atr(self, df: pd.DataFrame) -> pd.DataFrame:
        """ATR (Average True Range) - 변동성 측정"""
        period = self.config.atr_period

        high_low = df["고가"] - df["저가"]
        high_close = (df["고가"] - df["종가"].shift(1)).abs()
        low_close = (df["저가"] - df["종가"].shift(1)).abs()

        true_range = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
        df["atr"] = true_range.rolling(window=period).mean()
        df["atr_pct"] = df["atr"] / df["종가"] * 100  # 종가 대비 ATR 비율

        return df

    # ──────────────────── 거래량 지표 ────────────────────

    def add_volume_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        """거래량 관련 지표"""
        vol = df["거래량"]
        period = self.config.volume_ma_period

        # 거래량 이동평균
        df["volume_ma"] = vol.rolling(window=period).mean()

        # 거래량 비율 (당일 / 20일 평균)
        df["volume_ratio"] = vol / df["volume_ma"].replace(0, np.nan)

        # 거래량 급증 감지
        df["volume_surge"] = df["volume_ratio"] > 2.0

        # 거래대금 이동평균
        if "거래대금" in df.columns:
            df["trade_value_ma"] = df["거래대금"].rolling(window=period).mean()

        return df

    # ──────────────────── OBV ────────────────────

    def add_obv(self, df: pd.DataFrame) -> pd.DataFrame:
        """OBV (On Balance Volume) - 벡터화 버전"""
        close = df["종가"]
        volume = df["거래량"]

        # np.where로 벡터화: 상승이면 +volume, 하락이면 -volume, 동일이면 0
        direction = np.where(
            close > close.shift(1), volume,
            np.where(close < close.shift(1), -volume, 0)
        )
        direction = pd.Series(direction, index=df.index)
        direction.iloc[0] = 0  # 첫 번째 값은 비교 대상 없음

        df["obv"] = direction.cumsum()
        df["obv_ma"] = df["obv"].rolling(window=20).mean()

        return df

    # ──────────────────── 투자자 수급 ────────────────────

    def add_investor_flow(self, df: pd.DataFrame) -> pd.DataFrame:
        """투자자별 수급 지표"""
        if "기관합계" in df.columns and "외국인합계" in df.columns:
            df["smart_money"] = df["기관합계"] + df["외국인합계"]
            df["smart_money_cum5"] = df["smart_money"].rolling(5).sum()

        if "외국인합계" in df.columns:
            df["foreign_cum5"] = df["외국인합계"].rolling(5).sum()

            # 외국인 연속 순매수 일수 (벡터화)
            foreign_buy = (df["외국인합계"] > 0).astype(int)
            # 그룹별 누적합으로 연속 매수 일수 계산
            groups = (foreign_buy != foreign_buy.shift(1)).cumsum()
            df["foreign_consecutive_buy"] = foreign_buy.groupby(groups).cumsum()

        return df

    # ──────────────────── 종가배팅 전용 지표 ────────────────────

    def add_closing_bet_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        """종가배팅 실전 기법에서 사용되는 지표 일괄 추가"""
        # Range Position: (종가-저가)/(고가-저가)*100
        # 종가가 캔들 상단에 위치할수록 높은 값 (강한 매수세)
        candle_range = df["고가"] - df["저가"]
        df["range_position"] = (
            (df["종가"] - df["저가"]) / candle_range.replace(0, np.nan) * 100
        )

        # 전일 고가 돌파 여부
        df["prev_high_breakout"] = df["종가"] > df["고가"].shift(1)

        # N일 신고가 근접도 (30일 기준, 95% 이상이면 근접)
        df["high_30d"] = df["고가"].rolling(window=30).max()
        df["high_30d_pct"] = df["종가"] / df["high_30d"].replace(0, np.nan) * 100

        # 장대양봉 연속 감지 (당일 몸통이 ATR의 1.5배 이상)
        body = (df["종가"] - df["시가"]).abs()
        atr = df.get("atr")
        if atr is not None:
            df["large_candle"] = (body > atr * 1.5) & (df["종가"] > df["시가"])
            # 연속 장대양봉 카운트
            lc = df["large_candle"].astype(int)
            groups = (lc != lc.shift(1)).cumsum()
            df["consecutive_large_candle"] = lc.groupby(groups).cumsum()
        else:
            df["large_candle"] = False
            df["consecutive_large_candle"] = 0

        # 거래대금 (억원 단위)
        if "거래대금" in df.columns:
            df["trade_value_억"] = df["거래대금"] / 1e8
        else:
            df["trade_value_억"] = df["종가"] * df["거래량"] / 1e8

        return df

    # ──────────────────── 매물대 분석 ────────────────────

    @staticmethod
    def volume_profile(df: pd.DataFrame, bins: int = 50) -> Dict:
        """
        매물대(Volume Profile) 분석 - 벡터화 버전

        Returns:
            poc: Point of Control (최대 거래량 가격대)
            value_area_high: Value Area 상단
            value_area_low: Value Area 하단
        """
        price_range = np.linspace(df["저가"].min(), df["고가"].max(), bins + 1)
        volume_by_price = np.zeros(bins)

        # np.digitize로 벡터화 (iterrows 루프 제거)
        bin_indices = np.digitize(df["종가"].values, price_range) - 1
        bin_indices = np.clip(bin_indices, 0, bins - 1)
        volumes = df["거래량"].values
        np.add.at(volume_by_price, bin_indices, volumes)

        # POC (Point of Control)
        poc_idx = int(np.argmax(volume_by_price))
        poc_price = (price_range[poc_idx] + price_range[poc_idx + 1]) / 2

        # Value Area (거래량 70% 집중 구간)
        total_vol = volume_by_price.sum()
        if total_vol == 0:
            return {"poc": poc_price, "value_area_high": poc_price, "value_area_low": poc_price}

        sorted_indices = np.argsort(volume_by_price)[::-1]
        cum_vol = 0.0
        value_area_indices = []
        for idx in sorted_indices:
            cum_vol += volume_by_price[idx]
            value_area_indices.append(idx)
            if cum_vol >= total_vol * 0.70:
                break

        va_high = float(price_range[max(value_area_indices) + 1])
        va_low = float(price_range[min(value_area_indices)])

        return {
            "poc": float(poc_price),
            "value_area_high": va_high,
            "value_area_low": va_low,
        }
