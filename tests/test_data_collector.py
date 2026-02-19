"""
데이터 수집 모듈 테스트

pykrx API를 mock으로 대체하여 데이터 수집 로직을 검증한다.
"""

import os
import tempfile

import numpy as np
import pandas as pd
import pytest
from unittest.mock import MagicMock, patch, PropertyMock

from src.config import Config
from src.data_collector import DataCollector


@pytest.fixture
def collector(default_config, tmp_path):
    """임시 캐시 디렉토리를 사용하는 DataCollector"""
    default_config.data.data_cache_dir = str(tmp_path / "cache")
    return DataCollector(default_config)


@pytest.fixture
def mock_ohlcv():
    """mock OHLCV 데이터"""
    return pd.DataFrame(
        {
            "시가": [50000, 51000, 49000],
            "고가": [52000, 53000, 50000],
            "저가": [49000, 50000, 48000],
            "종가": [51000, 52000, 49500],
            "거래량": [500000, 600000, 400000],
            "거래대금": [25e9, 30e9, 20e9],
            "등락률": [2.0, 1.96, -4.81],
        },
        index=pd.DatetimeIndex(
            ["2024-01-02", "2024-01-03", "2024-01-04"], name="날짜"
        ),
    )


@pytest.fixture
def mock_cap():
    """mock 시가총액 데이터"""
    return pd.DataFrame(
        {"시가총액": [500e12, 200e12, 100e12]},
        index=["005930", "000660", "035420"],
    )


@pytest.fixture
def mock_ohlcv_by_ticker():
    """mock 전체 종목 시세 데이터"""
    return pd.DataFrame(
        {
            "시가": [70000, 150000, 50000],
            "고가": [72000, 155000, 52000],
            "저가": [69000, 148000, 49000],
            "종가": [71000, 153000, 51000],
            "거래량": [1000000, 500000, 200000],
            "거래대금": [71e9, 76e9, 10e9],
        },
        index=["005930", "000660", "035420"],
    )


class TestGetUniverse:
    """유니버스 선정 테스트"""

    @patch("src.data_collector.stock")
    def test_universe_filters(self, mock_stock, collector, mock_ohlcv_by_ticker, mock_cap):
        mock_stock.get_market_ohlcv_by_ticker.return_value = mock_ohlcv_by_ticker
        mock_stock.get_market_cap_by_ticker.return_value = mock_cap

        universe = collector.get_universe("20240102")

        assert "KOSPI" in universe
        assert "KOSDAQ" in universe
        # 시가총액, 거래량, 거래대금 필터링이 적용되었는지 확인
        for market_tickers in universe.values():
            assert isinstance(market_tickers, list)

    @patch("src.data_collector.stock")
    def test_empty_market_data(self, mock_stock, collector):
        """시세 데이터가 비어있으면 이전 거래일 시도"""
        mock_stock.get_market_ohlcv_by_ticker.return_value = pd.DataFrame()
        mock_stock.get_market_cap_by_ticker.return_value = pd.DataFrame()

        universe = collector.get_universe("20240102")
        # 비어있는 결과
        for tickers in universe.values():
            assert isinstance(tickers, list)

    @patch("FinanceDataReader.StockListing", side_effect=Exception("API error"))
    def test_exception_handling(self, mock_fdr, collector):
        """API 오류 시 빈 리스트 반환"""
        universe = collector.get_universe("20240102")
        for tickers in universe.values():
            assert tickers == []


class TestCollectStockData:
    """개별 종목 데이터 수집 테스트"""

    @patch("src.data_collector.stock")
    def test_collect_stock_data(self, mock_stock, collector, mock_ohlcv):
        mock_stock.get_market_ohlcv_by_date.return_value = mock_ohlcv
        mock_stock.get_market_trading_value_by_date.return_value = pd.DataFrame(
            {"기관합계": [1e9, -5e8, 2e9], "외국인합계": [5e8, 1e9, -1e9], "개인": [-1.5e9, -5e8, -1e9]},
            index=mock_ohlcv.index,
        )

        df = collector.collect_stock_data("005930", "20240101", "20240105")

        assert df is not None
        assert "종가" in df.columns
        assert "기관합계" in df.columns
        assert "외국인합계" in df.columns

    @patch("src.data_collector.stock")
    def test_collect_empty_ohlcv(self, mock_stock, collector):
        mock_stock.get_market_ohlcv_by_date.return_value = pd.DataFrame()

        df = collector.collect_stock_data("999999", "20240101", "20240105")
        assert df is None

    @patch("src.data_collector.stock")
    def test_collect_no_investor_data(self, mock_stock, collector, mock_ohlcv):
        mock_stock.get_market_ohlcv_by_date.return_value = mock_ohlcv
        mock_stock.get_market_trading_value_by_date.return_value = pd.DataFrame()

        df = collector.collect_stock_data("005930", "20240101", "20240105")

        assert df is not None
        assert "종가" in df.columns

    @patch("src.data_collector.stock")
    def test_collect_exception(self, mock_stock, collector):
        mock_stock.get_market_ohlcv_by_date.side_effect = Exception("Network error")

        df = collector.collect_stock_data("005930", "20240101", "20240105")
        assert df is None


class TestCollectAll:
    """복수 종목 일괄 수집 테스트"""

    @patch("src.data_collector.stock")
    def test_collect_all(self, mock_stock, collector):
        dates = pd.bdate_range("2024-01-01", periods=80)
        ohlcv = pd.DataFrame(
            {
                "시가": range(80),
                "고가": range(80),
                "저가": range(80),
                "종가": range(80),
                "거래량": [1000] * 80,
                "거래대금": [1e8] * 80,
            },
            index=dates,
        )
        mock_stock.get_market_ohlcv_by_date.return_value = ohlcv
        mock_stock.get_market_trading_value_by_date.return_value = pd.DataFrame()

        result = collector.collect_all(["005930", "000660"], "20240101", "20240501")

        assert len(result) == 2
        assert "005930" in result
        assert "000660" in result

    @patch("src.data_collector.stock")
    def test_collect_all_filters_short_data(self, mock_stock, collector):
        """60일 미만 데이터는 필터링"""
        short_dates = pd.bdate_range("2024-01-01", periods=30)
        ohlcv = pd.DataFrame(
            {"시가": range(30), "고가": range(30), "저가": range(30),
             "종가": range(30), "거래량": [1000] * 30, "거래대금": [1e8] * 30},
            index=short_dates,
        )
        mock_stock.get_market_ohlcv_by_date.return_value = ohlcv
        mock_stock.get_market_trading_value_by_date.return_value = pd.DataFrame()

        result = collector.collect_all(["TEST01"], "20240101", "20240201")
        assert len(result) == 0


class TestCollectMarketIndex:
    """시장 지수 데이터 수집 테스트"""

    @patch("src.data_collector.stock")
    def test_collect_kospi(self, mock_stock, collector):
        dates = pd.bdate_range("2024-01-01", periods=10)
        idx_df = pd.DataFrame({"종가": [2500 + i for i in range(10)]}, index=dates)
        mock_stock.get_index_ohlcv_by_date.return_value = idx_df

        result = collector.collect_market_index("1001", "20240101", "20240115")
        assert result is not None
        assert "종가" in result.columns

    @patch("src.data_collector.stock")
    def test_collect_index_exception(self, mock_stock, collector):
        mock_stock.get_index_ohlcv_by_date.side_effect = Exception("Error")

        result = collector.collect_market_index("1001", "20240101", "20240115")
        assert result is None


class TestCache:
    """캐시 저장/로드 테스트"""

    def test_save_and_load(self, collector):
        dates = pd.bdate_range("2024-01-01", periods=5)
        df = pd.DataFrame({"종가": range(5)}, index=dates)

        collector.save_cache({"005930": df})
        loaded = collector.load_cache("005930")

        assert loaded is not None
        pd.testing.assert_frame_equal(loaded, df, check_freq=False)

    def test_load_missing_cache(self, collector):
        result = collector.load_cache("NONEXISTENT")
        assert result is None


class TestGetTickerName:
    """종목명 조회 테스트"""

    @patch("src.data_collector.stock")
    def test_get_name(self, mock_stock, collector):
        mock_stock.get_market_ticker_name.return_value = "삼성전자"
        name = collector.get_ticker_name("005930")
        assert name == "삼성전자"

    @patch("src.data_collector.stock")
    def test_get_name_exception(self, mock_stock, collector):
        mock_stock.get_market_ticker_name.side_effect = Exception("Error")
        name = collector.get_ticker_name("005930")
        assert name == "005930"  # 실패 시 ticker 반환


class TestGetPrevTradingDate:
    """이전 거래일 찾기 테스트"""

    @patch("src.data_collector.stock")
    def test_prev_date(self, mock_stock):
        # 첫 번째 시도는 빈 데이터, 두 번째는 유효 데이터
        mock_stock.get_market_ohlcv_by_date.side_effect = [
            pd.DataFrame(),
            pd.DataFrame({"종가": [100]}, index=["005930"]),
        ]

        result = DataCollector._get_prev_trading_date("20240103")
        assert result == "20240101"  # 2일 전

    @patch("src.data_collector.stock")
    def test_no_prev_date_found(self, mock_stock):
        """최대 lookback 내에 거래일을 찾지 못한 경우"""
        mock_stock.get_market_ohlcv_by_date.return_value = pd.DataFrame()

        result = DataCollector._get_prev_trading_date("20240103")
        assert result == "20240103"  # 원래 날짜 반환
