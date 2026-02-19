"""
데이터 수집 모듈 - KIS 경로 테스트

KISClient를 mock하여 data_collector의 KIS 데이터 경로를 검증한다.
"""

from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from src.config import Config, KISConfig
from src.data_collector import DataCollector, INDEX_CODE_MAP_TO_KIS


@pytest.fixture
def kis_config():
    """KIS 데이터 소스용 Config"""
    config = Config()
    config.data.primary_source = "kis"
    config.kis = KISConfig(
        app_key="test_key",
        app_secret="test_secret",
        account_no="5012345601",
        is_production=False,
        rate_limit_delay=0,
    )
    return config


@pytest.fixture
def mock_kis_client():
    """mock KISClient"""
    return MagicMock()


@pytest.fixture
def collector(kis_config, mock_kis_client, tmp_path):
    """KIS 소스 DataCollector"""
    kis_config.data.data_cache_dir = str(tmp_path / "cache")
    with patch("src.data_collector.KISClient", return_value=mock_kis_client):
        dc = DataCollector(kis_config)
    dc._kis_client = mock_kis_client
    return dc


class TestIndexCodeMapping:
    """지수 코드 매핑 테스트"""

    def test_kospi_mapping(self):
        """pykrx KOSPI "1001" → KIS "0001" """
        assert INDEX_CODE_MAP_TO_KIS["1001"] == "0001"

    def test_kosdaq_mapping(self):
        """pykrx KOSDAQ "2001" → KIS "1001" """
        assert INDEX_CODE_MAP_TO_KIS["2001"] == "1001"


class TestGetUniverseKIS:
    """KIS 유니버스 테스트"""

    def test_universe_basic(self, collector, mock_kis_client):
        """기본 유니버스 조회"""
        mock_kis_client.get_market_cap_ranking.return_value = [
            {
                "mksc_shrn_iscd": "005930",
                "hts_kor_isnm": "삼성전자",
                "stck_avls": "11000000",   # 억원 단위
                "acml_vol": "15000000",
            },
            {
                "mksc_shrn_iscd": "000660",
                "hts_kor_isnm": "SK하이닉스",
                "stck_avls": "6500000",    # 억원 단위
                "acml_vol": "5000000",
            },
        ]

        universe = collector.get_universe()

        assert "KOSPI" in universe
        assert "005930" in universe["KOSPI"]
        assert "000660" in universe["KOSPI"]

    def test_universe_filters_preferred_stock(self, collector, mock_kis_client):
        """우선주 제외"""
        mock_kis_client.get_market_cap_ranking.return_value = [
            {
                "mksc_shrn_iscd": "005930",
                "hts_kor_isnm": "삼성전자",
                "stck_avls": "11000000",
                "acml_vol": "15000000",
            },
            {
                "mksc_shrn_iscd": "005935",  # 우선주
                "hts_kor_isnm": "삼성전자우",
                "stck_avls": "1100000",
                "acml_vol": "5000000",
            },
        ]

        universe = collector.get_universe()

        assert "005935" not in universe.get("KOSPI", [])

    def test_universe_filters_low_volume(self, collector, mock_kis_client):
        """거래량 미달 종목 제외"""
        mock_kis_client.get_market_cap_ranking.return_value = [
            {
                "mksc_shrn_iscd": "005930",
                "hts_kor_isnm": "삼성전자",
                "stck_avls": "11000000",
                "acml_vol": "15000000",
            },
            {
                "mksc_shrn_iscd": "099990",
                "hts_kor_isnm": "저거래종목",
                "stck_avls": "5000",
                "acml_vol": "100",  # 너무 적음
            },
        ]

        universe = collector.get_universe()

        assert "099990" not in universe.get("KOSPI", [])

    def test_universe_caches_names(self, collector, mock_kis_client):
        """유니버스 조회 시 종목명 캐시"""
        mock_kis_client.get_market_cap_ranking.return_value = [
            {
                "mksc_shrn_iscd": "005930",
                "hts_kor_isnm": "삼성전자",
                "stck_avls": "11000000",
                "acml_vol": "15000000",
            },
        ]

        collector.get_universe()

        assert collector._ticker_name_cache.get("005930") == "삼성전자"

    def test_universe_api_error(self, collector, mock_kis_client):
        """API 에러 시 빈 리스트"""
        mock_kis_client.get_market_cap_ranking.side_effect = Exception("API error")

        universe = collector.get_universe()

        for market_tickers in universe.values():
            assert market_tickers == []


class TestCollectStockDataKIS:
    """KIS 종목 데이터 수집 테스트"""

    def test_collect_basic(self, collector, mock_kis_client):
        """기본 OHLCV 수집"""
        mock_df = pd.DataFrame(
            {
                "시가": [70000, 71000],
                "고가": [72000, 73000],
                "저가": [69000, 70000],
                "종가": [71000, 72000],
                "거래량": [15000000, 16000000],
                "거래대금": [1.07e12, 1.15e12],
                "등락률": [1.5, 1.41],
            },
            index=pd.DatetimeIndex(["2024-01-02", "2024-01-03"]),
        )
        mock_kis_client.get_daily_ohlcv.return_value = mock_df
        mock_kis_client.get_investor_data.return_value = []

        df = collector.collect_stock_data("005930", "20240102", "20240103")

        assert df is not None
        assert "종가" in df.columns
        assert "시가" in df.columns
        assert "고가" in df.columns
        assert "저가" in df.columns
        assert "거래량" in df.columns
        assert len(df) == 2

    def test_collect_empty_returns_none(self, collector, mock_kis_client):
        """빈 데이터 시 None 반환"""
        mock_kis_client.get_daily_ohlcv.return_value = pd.DataFrame()

        df = collector.collect_stock_data("999999", "20240102", "20240103")
        assert df is None

    def test_collect_adds_trade_value_if_missing(self, collector, mock_kis_client):
        """거래대금 컬럼 없으면 자동 생성"""
        mock_df = pd.DataFrame(
            {
                "시가": [70000],
                "고가": [72000],
                "저가": [69000],
                "종가": [71000],
                "거래량": [15000000],
                "등락률": [1.5],
            },
            index=pd.DatetimeIndex(["2024-01-02"]),
        )
        mock_kis_client.get_daily_ohlcv.return_value = mock_df
        mock_kis_client.get_investor_data.return_value = []

        df = collector.collect_stock_data("005930", "20240102", "20240102")

        assert "거래대금" in df.columns
        assert df["거래대금"].iloc[0] == 71000 * 15000000

    def test_collect_error_returns_none(self, collector, mock_kis_client):
        """API 에러 시 None 반환"""
        mock_kis_client.get_daily_ohlcv.side_effect = Exception("Network error")

        df = collector.collect_stock_data("005930", "20240102", "20240103")
        assert df is None


class TestCollectMarketIndexKIS:
    """KIS 시장 지수 수집 테스트"""

    def test_collect_index_with_code_mapping(self, collector, mock_kis_client):
        """지수 코드 매핑 적용 확인"""
        mock_df = pd.DataFrame(
            {"종가": [2650.5, 2640.0], "시가": [2640, 2630]},
            index=pd.DatetimeIndex(["2024-01-02", "2024-01-03"]),
        )
        mock_kis_client.get_index_daily_price.return_value = mock_df

        df = collector.collect_market_index("1001", "20240102", "20240103")

        # KIS에는 "0001"로 호출되어야 함
        mock_kis_client.get_index_daily_price.assert_called_once_with(
            "0001", "20240102", "20240103"
        )
        assert df is not None
        assert "종가" in df.columns

    def test_collect_kosdaq_index(self, collector, mock_kis_client):
        """KOSDAQ 지수 코드 매핑"""
        mock_df = pd.DataFrame(
            {"종가": [850.0]},
            index=pd.DatetimeIndex(["2024-01-02"]),
        )
        mock_kis_client.get_index_daily_price.return_value = mock_df

        collector.collect_market_index("2001", "20240102", "20240102")

        mock_kis_client.get_index_daily_price.assert_called_once_with(
            "1001", "20240102", "20240102"
        )

    def test_collect_index_empty(self, collector, mock_kis_client):
        """빈 지수 데이터"""
        mock_kis_client.get_index_daily_price.return_value = pd.DataFrame()

        df = collector.collect_market_index("1001", "20240102", "20240103")
        assert df is None

    def test_collect_index_error(self, collector, mock_kis_client):
        """지수 조회 에러"""
        mock_kis_client.get_index_daily_price.side_effect = Exception("API error")

        df = collector.collect_market_index("1001", "20240102", "20240103")
        assert df is None


class TestGetTickerNameKIS:
    """KIS 종목명 조회 테스트"""

    def test_get_name_from_cache(self, collector):
        """캐시에서 종목명 반환"""
        collector._ticker_name_cache["005930"] = "삼성전자"

        name = collector.get_ticker_name("005930")
        assert name == "삼성전자"

    def test_get_name_from_kis(self, collector, mock_kis_client):
        """KIS API에서 종목명 조회"""
        mock_kis_client.get_current_price.return_value = {
            "hts_kor_isnm": "SK하이닉스",
            "stck_prpr": "150000",
        }

        name = collector.get_ticker_name("000660")

        assert name == "SK하이닉스"
        assert collector._ticker_name_cache["000660"] == "SK하이닉스"

    def test_get_name_error_returns_ticker(self, collector, mock_kis_client):
        """API 에러 시 ticker 코드 반환"""
        mock_kis_client.get_current_price.side_effect = Exception("Error")

        name = collector.get_ticker_name("000660")
        assert name == "000660"


class TestColumnConsistency:
    """KIS/pykrx 경로 간 컬럼 일관성 테스트"""

    def test_kis_ohlcv_has_required_columns(self, collector, mock_kis_client):
        """KIS 경로에서 필수 컬럼이 존재"""
        mock_df = pd.DataFrame(
            {
                "시가": [70000],
                "고가": [72000],
                "저가": [69000],
                "종가": [71000],
                "거래량": [15000000],
                "거래대금": [1.07e12],
                "등락률": [1.5],
            },
            index=pd.DatetimeIndex(["2024-01-02"]),
        )
        mock_kis_client.get_daily_ohlcv.return_value = mock_df
        mock_kis_client.get_investor_data.return_value = []

        df = collector.collect_stock_data("005930", "20240102", "20240102")

        required_cols = ["시가", "고가", "저가", "종가", "거래량"]
        for col in required_cols:
            assert col in df.columns, f"필수 컬럼 '{col}' 누락"


class TestDataSourceRouting:
    """데이터 소스 분기 라우팅 테스트"""

    def test_kis_source_uses_kis_client(self, collector, mock_kis_client):
        """primary_source='kis' 시 KISClient 사용"""
        mock_df = pd.DataFrame(
            {"시가": [70000], "고가": [72000], "저가": [69000],
             "종가": [71000], "거래량": [15000000], "거래대금": [1e12]},
            index=pd.DatetimeIndex(["2024-01-02"]),
        )
        mock_kis_client.get_daily_ohlcv.return_value = mock_df
        mock_kis_client.get_investor_data.return_value = []

        collector.collect_stock_data("005930", "20240102", "20240102")

        mock_kis_client.get_daily_ohlcv.assert_called_once()

    def test_pykrx_source_does_not_use_kis(self, tmp_path):
        """primary_source='pykrx' 시 KISClient 미사용"""
        config = Config()
        config.data.primary_source = "pykrx"
        config.data.data_cache_dir = str(tmp_path / "cache")

        dc = DataCollector(config)
        assert dc._kis_client is None


class TestHybridMode:
    """hybrid 모드 테스트: 유니버스=FDR, OHLCV=KIS"""

    @pytest.fixture
    def hybrid_config(self):
        config = Config()
        config.data.primary_source = "hybrid"
        config.kis = KISConfig(
            app_key="test_key",
            app_secret="test_secret",
            account_no="5012345601",
            is_production=False,
            rate_limit_delay=0,
        )
        return config

    @pytest.fixture
    def hybrid_collector(self, hybrid_config, tmp_path):
        hybrid_config.data.data_cache_dir = str(tmp_path / "cache")
        with patch("src.data_collector.KISClient") as mock_cls:
            mock_client = MagicMock()
            mock_cls.return_value = mock_client
            dc = DataCollector(hybrid_config)
        dc._kis_client = mock_client
        return dc

    def test_hybrid_creates_kis_client(self, hybrid_config, tmp_path):
        """hybrid 모드에서 KISClient가 생성된다"""
        hybrid_config.data.data_cache_dir = str(tmp_path / "cache")
        with patch("src.data_collector.KISClient") as mock_cls:
            dc = DataCollector(hybrid_config)
            mock_cls.assert_called_once()
        assert dc._kis_client is not None

    @patch("src.data_collector.fdr_module", create=True)
    def test_hybrid_universe_uses_fdr(self, mock_fdr_mod, hybrid_collector):
        """hybrid 모드 유니버스는 FDR을 사용한다 (KIS 랭킹 아님)"""
        # get_universe 내부에서 _get_universe_fdr이 호출되는지 확인
        # KIS 랭킹 API는 호출되지 않아야 함
        hybrid_collector._kis_client.get_market_cap_ranking.return_value = []

        with patch.object(hybrid_collector, "_get_universe_fdr") as mock_fdr:
            mock_fdr.return_value = {
                "KOSPI": ["005930", "000660"],
                "KOSDAQ": ["068270", "035720"],
            }
            universe = hybrid_collector.get_universe()

        mock_fdr.assert_called_once()
        hybrid_collector._kis_client.get_market_cap_ranking.assert_not_called()
        assert "005930" in universe["KOSPI"]
        assert "068270" in universe["KOSDAQ"]

    def test_hybrid_ohlcv_uses_kis(self, hybrid_collector):
        """hybrid 모드 OHLCV는 KIS를 사용한다"""
        mock_df = pd.DataFrame(
            {"시가": [70000], "고가": [72000], "저가": [69000],
             "종가": [71000], "거래량": [15000000], "거래대금": [1e12]},
            index=pd.DatetimeIndex(["2024-01-02"]),
        )
        hybrid_collector._kis_client.get_daily_ohlcv.return_value = mock_df
        hybrid_collector._kis_client.get_investor_data.return_value = []

        df = hybrid_collector.collect_stock_data("005930", "20240102", "20240102")

        hybrid_collector._kis_client.get_daily_ohlcv.assert_called_once()
        assert df is not None
        assert "종가" in df.columns

    def test_hybrid_index_uses_kis(self, hybrid_collector):
        """hybrid 모드 지수 데이터는 KIS를 사용한다"""
        mock_df = pd.DataFrame(
            {"종가": [2650.5]},
            index=pd.DatetimeIndex(["2024-01-02"]),
        )
        hybrid_collector._kis_client.get_index_daily_price.return_value = mock_df

        df = hybrid_collector.collect_market_index("1001", "20240102", "20240103")

        hybrid_collector._kis_client.get_index_daily_price.assert_called_once_with(
            "0001", "20240102", "20240103"
        )
        assert df is not None

    def test_hybrid_ticker_name_uses_pykrx(self, hybrid_collector):
        """hybrid 모드 종목명은 pykrx를 사용한다"""
        with patch("src.data_collector.stock") as mock_stock:
            mock_stock.get_market_ticker_name.return_value = "삼성전자"
            name = hybrid_collector.get_ticker_name("005930")

        mock_stock.get_market_ticker_name.assert_called_once_with("005930")
        assert name == "삼성전자"
        # KIS API는 호출되지 않아야 함
        hybrid_collector._kis_client.get_current_price.assert_not_called()
