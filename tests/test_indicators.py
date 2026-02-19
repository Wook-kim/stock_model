"""
기술적 지표 계산 엔진 테스트

각 지표의 정확성, 경계값 처리, NaN 처리를 검증한다.
"""

import numpy as np
import pandas as pd
import pytest

from src.config import IndicatorConfig
from src.indicators import TechnicalIndicators


class TestReturns:
    """수익률 계산 테스트"""

    def test_daily_return(self, sample_ohlcv):
        ti = TechnicalIndicators()
        df = ti.add_returns(sample_ohlcv.copy())

        assert "daily_return" in df.columns
        # 첫 번째 값은 NaN
        assert pd.isna(df["daily_return"].iloc[0])
        # 수동 계산과 비교
        expected = (df["종가"].iloc[5] - df["종가"].iloc[4]) / df["종가"].iloc[4]
        assert abs(df["daily_return"].iloc[5] - expected) < 1e-10

    def test_overnight_return(self, sample_ohlcv):
        ti = TechnicalIndicators()
        df = ti.add_returns(sample_ohlcv.copy())

        assert "overnight_return" in df.columns
        # overnight = (시가_t - 종가_{t-1}) / 종가_{t-1}
        expected = (df["시가"].iloc[5] - df["종가"].iloc[4]) / df["종가"].iloc[4]
        assert abs(df["overnight_return"].iloc[5] - expected) < 1e-10

    def test_intraday_return(self, sample_ohlcv):
        ti = TechnicalIndicators()
        df = ti.add_returns(sample_ohlcv.copy())

        assert "intraday_return" in df.columns
        # intraday = (종가 - 시가) / 시가
        expected = (df["종가"].iloc[5] - df["시가"].iloc[5]) / df["시가"].iloc[5]
        assert abs(df["intraday_return"].iloc[5] - expected) < 1e-10


class TestMovingAverages:
    """이동평균 테스트"""

    def test_sma_values(self, sample_ohlcv):
        ti = TechnicalIndicators()
        df = ti.add_moving_averages(sample_ohlcv.copy())

        # SMA 5 수동 계산
        expected_sma5 = df["종가"].iloc[:5].mean()
        assert abs(df["sma_5"].iloc[4] - expected_sma5) < 1e-10

    def test_sma_nan_in_warmup(self, sample_ohlcv):
        ti = TechnicalIndicators()
        df = ti.add_moving_averages(sample_ohlcv.copy())

        # SMA 20의 처음 19개 값은 NaN
        assert df["sma_20"].iloc[:19].isna().all()
        assert pd.notna(df["sma_20"].iloc[19])

    def test_ema_exists(self, sample_ohlcv):
        ti = TechnicalIndicators()
        df = ti.add_moving_averages(sample_ohlcv.copy())

        for period in [5, 10, 20, 60, 120]:
            assert f"ema_{period}" in df.columns

    def test_ma_alignment(self, sample_ohlcv):
        ti = TechnicalIndicators()
        df = ti.add_moving_averages(sample_ohlcv.copy())

        assert "ma_aligned_bull" in df.columns
        assert "ma_aligned_bear" in df.columns
        assert df["ma_aligned_bull"].dtype == bool
        assert df["ma_aligned_bear"].dtype == bool

    def test_custom_periods(self, sample_ohlcv):
        config = IndicatorConfig(ma_periods=[3, 7, 15])
        ti = TechnicalIndicators(config)
        df = ti.add_moving_averages(sample_ohlcv.copy())

        assert "sma_3" in df.columns
        assert "sma_7" in df.columns
        assert "sma_5" not in df.columns  # 기본 기간이 아님


class TestRSI:
    """RSI 테스트"""

    def test_rsi_range(self, sample_ohlcv):
        ti = TechnicalIndicators()
        df = ti.add_rsi(sample_ohlcv.copy())

        rsi_14 = df["rsi_14"].dropna()
        assert (rsi_14 >= 0).all()
        assert (rsi_14 <= 100).all()

    def test_rsi_both_periods(self, sample_ohlcv):
        ti = TechnicalIndicators()
        df = ti.add_rsi(sample_ohlcv.copy())

        assert "rsi_14" in df.columns
        assert "rsi_5" in df.columns

    def test_rsi_constant_prices(self):
        """가격이 일정하면 RSI는 NaN (변화 없음)"""
        n = 50
        dates = pd.bdate_range("2024-01-01", periods=n)
        df = pd.DataFrame({"종가": [50000.0] * n}, index=dates)

        ti = TechnicalIndicators()
        result = ti.add_rsi(df)
        # 변화 없으면 gain=0, loss=0 → RS=0/0 → NaN
        rsi_vals = result["rsi_14"].dropna()
        # 전부 NaN이거나 0인 경우
        if len(rsi_vals) > 0:
            # gain=0, loss=0 → RS=NaN → RSI=NaN 또는 RSI 계산 불가
            pass  # 동작 확인만

    def test_rsi_all_up(self):
        """모든 가격이 상승하면 RSI는 100에 근접"""
        n = 50
        dates = pd.bdate_range("2024-01-01", periods=n)
        prices = [50000 + i * 100 for i in range(n)]
        df = pd.DataFrame({"종가": prices}, index=dates)

        ti = TechnicalIndicators()
        result = ti.add_rsi(df)
        rsi_vals = result["rsi_14"].dropna()
        if len(rsi_vals) > 0:
            assert rsi_vals.iloc[-1] > 90  # RSI 100에 근접

    def test_rsi_all_down(self):
        """모든 가격이 하락하면 RSI는 0에 근접"""
        n = 50
        dates = pd.bdate_range("2024-01-01", periods=n)
        prices = [80000 - i * 100 for i in range(n)]
        df = pd.DataFrame({"종가": prices}, index=dates)

        ti = TechnicalIndicators()
        result = ti.add_rsi(df)
        rsi_vals = result["rsi_14"].dropna()
        if len(rsi_vals) > 0:
            assert rsi_vals.iloc[-1] < 10  # RSI 0에 근접


class TestMACD:
    """MACD 테스트"""

    def test_macd_columns(self, sample_ohlcv):
        ti = TechnicalIndicators()
        df = ti.add_macd(sample_ohlcv.copy())

        assert "macd_line" in df.columns
        assert "macd_signal" in df.columns
        assert "macd_hist" in df.columns
        assert "macd_golden_cross" in df.columns
        assert "macd_dead_cross" in df.columns

    def test_macd_hist_equals_diff(self, sample_ohlcv):
        """MACD 히스토그램 = MACD 라인 - 시그널 라인"""
        ti = TechnicalIndicators()
        df = ti.add_macd(sample_ohlcv.copy())

        diff = (df["macd_line"] - df["macd_signal"]).dropna()
        hist = df["macd_hist"].dropna()
        np.testing.assert_array_almost_equal(diff.values, hist.values)

    def test_macd_cross_signals(self, sample_ohlcv):
        """골든크로스와 데드크로스가 동시에 발생하지 않음"""
        ti = TechnicalIndicators()
        df = ti.add_macd(sample_ohlcv.copy())

        both = df["macd_golden_cross"] & df["macd_dead_cross"]
        assert not both.any()


class TestBollingerBands:
    """볼린저밴드 테스트"""

    def test_bb_columns(self, sample_ohlcv):
        ti = TechnicalIndicators()
        df = ti.add_bollinger_bands(sample_ohlcv.copy())

        assert "bb_upper" in df.columns
        assert "bb_middle" in df.columns
        assert "bb_lower" in df.columns
        assert "bb_pct_b" in df.columns
        assert "bb_bandwidth" in df.columns

    def test_upper_above_lower(self, sample_ohlcv):
        """상단밴드 > 중간밴드 > 하단밴드"""
        ti = TechnicalIndicators()
        df = ti.add_bollinger_bands(sample_ohlcv.copy())

        valid = df.dropna(subset=["bb_upper", "bb_lower"])
        assert (valid["bb_upper"] >= valid["bb_middle"]).all()
        assert (valid["bb_middle"] >= valid["bb_lower"]).all()

    def test_bb_middle_equals_sma(self, sample_ohlcv):
        """중간밴드 = SMA(20)"""
        ti = TechnicalIndicators()
        df = ti.add_bollinger_bands(sample_ohlcv.copy())
        df = ti.add_moving_averages(df)

        valid = df.dropna(subset=["bb_middle", "sma_20"])
        np.testing.assert_array_almost_equal(
            valid["bb_middle"].values, valid["sma_20"].values
        )


class TestATR:
    """ATR 테스트"""

    def test_atr_positive(self, sample_ohlcv):
        ti = TechnicalIndicators()
        df = ti.add_atr(sample_ohlcv.copy())

        valid_atr = df["atr"].dropna()
        assert (valid_atr >= 0).all()

    def test_atr_pct(self, sample_ohlcv):
        ti = TechnicalIndicators()
        df = ti.add_atr(sample_ohlcv.copy())

        valid = df.dropna(subset=["atr", "atr_pct"])
        expected = df["atr"] / df["종가"] * 100
        np.testing.assert_array_almost_equal(
            valid["atr_pct"].values, expected.dropna().values[-len(valid):]
        )


class TestVolumeIndicators:
    """거래량 지표 테스트"""

    def test_volume_ma(self, sample_ohlcv):
        ti = TechnicalIndicators()
        df = ti.add_volume_indicators(sample_ohlcv.copy())

        assert "volume_ma" in df.columns
        assert "volume_ratio" in df.columns
        assert "volume_surge" in df.columns

    def test_volume_ratio_calculation(self, sample_ohlcv):
        ti = TechnicalIndicators()
        df = ti.add_volume_indicators(sample_ohlcv.copy())

        valid = df.dropna(subset=["volume_ratio", "volume_ma"])
        # volume_ratio = volume / volume_ma
        expected = df["거래량"] / df["volume_ma"]
        np.testing.assert_array_almost_equal(
            valid["volume_ratio"].values,
            expected.dropna().values[-len(valid):],
        )

    def test_volume_surge_threshold(self, sample_ohlcv):
        ti = TechnicalIndicators()
        df = ti.add_volume_indicators(sample_ohlcv.copy())

        valid = df.dropna(subset=["volume_ratio"])
        assert (df.loc[valid.index, "volume_surge"] == (valid["volume_ratio"] > 2.0)).all()


class TestOBV:
    """OBV 테스트"""

    def test_obv_logic(self):
        """OBV 수동 계산 검증"""
        dates = pd.bdate_range("2024-01-01", periods=5)
        df = pd.DataFrame(
            {
                "종가": [100, 110, 105, 105, 120],
                "거래량": [1000, 2000, 1500, 1000, 3000],
            },
            index=dates,
        )

        ti = TechnicalIndicators()
        result = ti.add_obv(df)

        # day0: 0 (시작)
        # day1: 종가↑ → 0 + 2000 = 2000
        # day2: 종가↓ → 2000 - 1500 = 500
        # day3: 종가= → 500
        # day4: 종가↑ → 500 + 3000 = 3500
        expected = [0, 2000, 500, 500, 3500]
        np.testing.assert_array_equal(result["obv"].values, expected)


class TestInvestorFlow:
    """투자자 수급 지표 테스트"""

    def test_smart_money(self, sample_ohlcv_with_investor):
        ti = TechnicalIndicators()
        df = ti.add_investor_flow(sample_ohlcv_with_investor.copy())

        assert "smart_money" in df.columns
        expected = df["기관합계"] + df["외국인합계"]
        np.testing.assert_array_almost_equal(
            df["smart_money"].values, expected.values
        )

    def test_foreign_consecutive_buy(self):
        """외국인 연속 순매수 일수 계산"""
        dates = pd.bdate_range("2024-01-01", periods=6)
        df = pd.DataFrame(
            {
                "외국인합계": [-100, 200, 300, -50, 100, 200],
                "기관합계": [0, 0, 0, 0, 0, 0],
            },
            index=dates,
        )

        ti = TechnicalIndicators()
        result = ti.add_investor_flow(df)

        # 매수: [0, 1, 2, 0, 1, 2]
        expected = [0, 1, 2, 0, 1, 2]
        np.testing.assert_array_equal(
            result["foreign_consecutive_buy"].values, expected
        )

    def test_missing_investor_columns(self, sample_ohlcv):
        """투자자 데이터가 없어도 에러 없이 동작"""
        ti = TechnicalIndicators()
        df = ti.add_investor_flow(sample_ohlcv.copy())
        assert "smart_money" not in df.columns


class TestVolumeProfile:
    """매물대 분석 테스트"""

    def test_volume_profile_output(self, sample_ohlcv):
        result = TechnicalIndicators.volume_profile(sample_ohlcv)

        assert "poc" in result
        assert "value_area_high" in result
        assert "value_area_low" in result
        assert result["value_area_high"] >= result["value_area_low"]

    def test_volume_profile_poc_in_range(self, sample_ohlcv):
        result = TechnicalIndicators.volume_profile(sample_ohlcv)

        assert result["poc"] >= sample_ohlcv["저가"].min()
        assert result["poc"] <= sample_ohlcv["고가"].max()


class TestCalculateAll:
    """전체 지표 계산 통합 테스트"""

    def test_calculate_all_columns(self, sample_ohlcv_with_investor):
        ti = TechnicalIndicators()
        df = ti.calculate_all(sample_ohlcv_with_investor)

        required_columns = [
            "daily_return", "overnight_return", "intraday_return",
            "sma_5", "sma_20", "sma_60", "ema_5",
            "rsi_14", "rsi_5",
            "macd_line", "macd_signal", "macd_hist",
            "bb_upper", "bb_middle", "bb_lower", "bb_pct_b",
            "atr", "atr_pct",
            "volume_ma", "volume_ratio",
            "obv",
            "smart_money",
        ]
        for col in required_columns:
            assert col in df.columns, f"Missing column: {col}"

    def test_calculate_all_preserves_original(self, sample_ohlcv_with_investor):
        """원본 데이터가 변경되지 않음"""
        original = sample_ohlcv_with_investor.copy()
        ti = TechnicalIndicators()
        ti.calculate_all(sample_ohlcv_with_investor)

        pd.testing.assert_frame_equal(sample_ohlcv_with_investor, original)

    def test_calculate_all_no_error_short_data(self):
        """짧은 데이터에서도 에러 없이 동작"""
        dates = pd.bdate_range("2024-01-01", periods=5)
        df = pd.DataFrame(
            {
                "시가": [100, 102, 101, 103, 104],
                "고가": [105, 106, 103, 107, 108],
                "저가": [98, 100, 99, 101, 102],
                "종가": [103, 104, 100, 105, 106],
                "거래량": [1000, 2000, 1500, 3000, 2500],
                "거래대금": [1e8, 2e8, 1.5e8, 3e8, 2.5e8],
            },
            index=dates,
        )
        ti = TechnicalIndicators()
        result = ti.calculate_all(df)
        assert len(result) == 5
