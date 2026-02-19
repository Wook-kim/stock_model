"""
공통 테스트 픽스처 모음
"""

import numpy as np
import pandas as pd
import pytest

from src.config import (
    Config,
    DataConfig,
    IndicatorConfig,
    MomentumConfig,
    ReversalConfig,
    GapConfig,
    CompositeConfig,
    RiskConfig,
    TradingConfig,
    ClosingBetConfig,
    BacktestConfig,
    KISConfig,
    LiveTradingConfig,
)


@pytest.fixture
def default_config():
    """기본 설정"""
    return Config()


@pytest.fixture
def sample_ohlcv():
    """기본 OHLCV 데이터 (100일)"""
    np.random.seed(42)
    n = 100
    dates = pd.bdate_range("2024-01-01", periods=n)
    base_price = 50000
    prices = base_price + np.cumsum(np.random.randn(n) * 500)
    prices = np.maximum(prices, 1000)  # 양수 보장

    df = pd.DataFrame(
        {
            "시가": prices + np.random.randn(n) * 200,
            "고가": prices + abs(np.random.randn(n) * 500),
            "저가": prices - abs(np.random.randn(n) * 500),
            "종가": prices,
            "거래량": np.random.randint(100000, 5000000, n).astype(float),
            "거래대금": np.random.randint(10, 500, n).astype(float) * 1e8,
        },
        index=dates,
    )
    # 고가 >= 종가, 시가 보장
    df["고가"] = df[["시가", "고가", "종가"]].max(axis=1)
    df["저가"] = df[["시가", "저가", "종가"]].min(axis=1)
    return df


@pytest.fixture
def sample_ohlcv_with_investor(sample_ohlcv):
    """투자자별 순매수 포함 OHLCV"""
    n = len(sample_ohlcv)
    sample_ohlcv["기관합계"] = np.random.randn(n) * 1e9
    sample_ohlcv["외국인합계"] = np.random.randn(n) * 1e9
    sample_ohlcv["개인"] = -(sample_ohlcv["기관합계"] + sample_ohlcv["외국인합계"])
    return sample_ohlcv


@pytest.fixture
def sample_ohlcv_uptrend():
    """상승 추세 데이터 (모멘텀 시그널 생성용)"""
    np.random.seed(10)
    n = 100
    dates = pd.bdate_range("2024-01-01", periods=n)
    # 강한 상승 추세
    prices = 50000 + np.arange(n) * 300 + np.random.randn(n) * 100

    df = pd.DataFrame(
        {
            "시가": prices - 100,
            "고가": prices + 500,
            "저가": prices - 500,
            "종가": prices,
            "거래량": np.random.randint(500000, 3000000, n).astype(float),
            "거래대금": np.random.randint(50, 300, n).astype(float) * 1e8,
        },
        index=dates,
    )
    df["고가"] = df[["시가", "고가", "종가"]].max(axis=1)
    df["저가"] = df[["시가", "저가", "종가"]].min(axis=1)
    # 투자자 데이터
    df["기관합계"] = abs(np.random.randn(n) * 5e8)
    df["외국인합계"] = abs(np.random.randn(n) * 5e8)
    df["개인"] = -(df["기관합계"] + df["외국인합계"])
    return df


@pytest.fixture
def sample_ohlcv_downtrend():
    """하락 추세 데이터 (리버설 시그널 생성용)"""
    np.random.seed(20)
    n = 100
    dates = pd.bdate_range("2024-01-01", periods=n)
    # 강한 하락 추세
    prices = 80000 - np.arange(n) * 200 + np.random.randn(n) * 100
    prices = np.maximum(prices, 1000)

    df = pd.DataFrame(
        {
            "시가": prices + 200,
            "고가": prices + 600,
            "저가": prices - 600,
            "종가": prices,
            "거래량": np.random.randint(500000, 5000000, n).astype(float),
            "거래대금": np.random.randint(50, 300, n).astype(float) * 1e8,
        },
        index=dates,
    )
    df["고가"] = df[["시가", "고가", "종가"]].max(axis=1)
    df["저가"] = df[["시가", "저가", "종가"]].min(axis=1)
    df["기관합계"] = np.random.randn(n) * 1e9
    df["외국인합계"] = np.random.randn(n) * 1e9
    df["개인"] = -(df["기관합계"] + df["외국인합계"])
    return df


@pytest.fixture
def enriched_data(sample_ohlcv_with_investor):
    """기술적 지표가 계산된 데이터"""
    from src.indicators import TechnicalIndicators

    ti = TechnicalIndicators()
    return ti.calculate_all(sample_ohlcv_with_investor)


@pytest.fixture
def enriched_uptrend(sample_ohlcv_uptrend):
    """기술적 지표가 계산된 상승 추세 데이터"""
    from src.indicators import TechnicalIndicators

    ti = TechnicalIndicators()
    return ti.calculate_all(sample_ohlcv_uptrend)


@pytest.fixture
def enriched_downtrend(sample_ohlcv_downtrend):
    """기술적 지표가 계산된 하락 추세 데이터"""
    from src.indicators import TechnicalIndicators

    ti = TechnicalIndicators()
    return ti.calculate_all(sample_ohlcv_downtrend)


@pytest.fixture
def multi_stock_data(sample_ohlcv_with_investor):
    """여러 종목 데이터"""
    from src.indicators import TechnicalIndicators

    ti = TechnicalIndicators()
    base = ti.calculate_all(sample_ohlcv_with_investor)
    return {
        "005930": base.copy(),
        "000660": base.copy(),
        "035420": base.copy(),
    }
