"""
KIS OpenAPI 클라이언트 테스트

requests.Session을 mock하여 모든 HTTP 호출을 검증한다.
"""

import json
import os
import tempfile
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch, PropertyMock

import pandas as pd
import pytest

from src.config import KISConfig
from src.kis_client import (
    KISClient,
    KISAPIError,
    OHLCV_MAP,
    INDEX_MAP,
    TR_IDS,
    BASE_URLS,
)


@pytest.fixture
def kis_config():
    """테스트용 KIS 설정"""
    return KISConfig(
        app_key="test_app_key",
        app_secret="test_app_secret",
        account_no="5012345601",
        is_production=False,
        token_cache_path=os.path.join(tempfile.mkdtemp(), "test_token.json"),
        rate_limit_delay=0,  # 테스트에서는 대기 없음
        max_retries=2,
        request_timeout=5,
    )


@pytest.fixture
def kis_config_prod():
    """실전 환경 KIS 설정"""
    return KISConfig(
        app_key="prod_key",
        app_secret="prod_secret",
        account_no="5012345601",
        is_production=True,
        token_cache_path=os.path.join(tempfile.mkdtemp(), "test_token.json"),
        rate_limit_delay=0,
        max_retries=2,
        request_timeout=5,
    )


@pytest.fixture
def client(kis_config):
    """모의투자 KIS 클라이언트"""
    return KISClient(kis_config)


@pytest.fixture
def client_prod(kis_config_prod):
    """실전투자 KIS 클라이언트"""
    return KISClient(kis_config_prod)


class TestKISClientInit:
    """클라이언트 초기화 테스트"""

    def test_mock_base_url(self, client):
        assert client.base_url == BASE_URLS["mock"]
        assert client.env == "mock"

    def test_prod_base_url(self, client_prod):
        assert client_prod.base_url == BASE_URLS["prod"]
        assert client_prod.env == "prod"


class TestTokenManagement:
    """토큰 발급/캐시/갱신 테스트"""

    def test_get_token_fresh(self, client):
        """신규 토큰 발급"""
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "access_token": "test_token_123",
            "token_type": "Bearer",
            "expires_in": 86400,
        }

        with patch.object(client.session, "post", return_value=mock_resp):
            token = client._get_token()

        assert token == "test_token_123"
        assert client._token == "test_token_123"
        assert client._token_expires is not None

    def test_get_token_memory_cache(self, client):
        """메모리 캐시 히트"""
        client._token = "cached_token"
        client._token_expires = datetime.now() + timedelta(hours=1)

        token = client._get_token()
        assert token == "cached_token"

    def test_get_token_expired_memory(self, client):
        """메모리 토큰 만료 시 재발급"""
        client._token = "expired_token"
        client._token_expires = datetime.now() - timedelta(hours=1)

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "access_token": "new_token",
            "token_type": "Bearer",
            "expires_in": 86400,
        }

        with patch.object(client.session, "post", return_value=mock_resp):
            token = client._get_token()

        assert token == "new_token"

    def test_get_token_file_cache(self, client):
        """파일 캐시 히트"""
        from pathlib import Path

        cache_path = Path(client.config.token_cache_path).expanduser()
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_data = {
            "token": "file_cached_token",
            "expires_at": (datetime.now() + timedelta(hours=10)).isoformat(),
            "env": "mock",
        }
        cache_path.write_text(json.dumps(cache_data))

        token = client._get_token()
        assert token == "file_cached_token"

    def test_get_token_file_cache_expired(self, client):
        """파일 캐시 만료 시 재발급"""
        from pathlib import Path

        cache_path = Path(client.config.token_cache_path).expanduser()
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_data = {
            "token": "expired_file_token",
            "expires_at": (datetime.now() - timedelta(hours=1)).isoformat(),
            "env": "mock",
        }
        cache_path.write_text(json.dumps(cache_data))

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "access_token": "fresh_token",
            "token_type": "Bearer",
            "expires_in": 86400,
        }

        with patch.object(client.session, "post", return_value=mock_resp):
            token = client._get_token()

        assert token == "fresh_token"


class TestBuildHeaders:
    """헤더 조합 테스트"""

    def test_headers_include_required_fields(self, client):
        client._token = "test_token"
        client._token_expires = datetime.now() + timedelta(hours=1)

        headers = client._build_headers("FHKST01010100")

        assert headers["authorization"] == "Bearer test_token"
        assert headers["appkey"] == "test_app_key"
        assert headers["appsecret"] == "test_app_secret"
        assert headers["tr_id"] == "FHKST01010100"

    def test_headers_with_tr_cont(self, client):
        client._token = "test_token"
        client._token_expires = datetime.now() + timedelta(hours=1)

        headers = client._build_headers("FHKST01010100", tr_cont="N")
        assert headers["tr_cont"] == "N"


class TestOHLCV:
    """일봉 OHLCV 조회 테스트"""

    def test_get_daily_ohlcv_basic(self, client):
        """기본 OHLCV 조회"""
        client._token = "test_token"
        client._token_expires = datetime.now() + timedelta(hours=1)

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.headers = {"tr_cont": ""}
        mock_resp.json.return_value = {
            "rt_cd": "0",
            "output2": [
                {
                    "stck_bsop_date": "20240103",
                    "stck_oprc": "71000",
                    "stck_hgpr": "72000",
                    "stck_lwpr": "70000",
                    "stck_clpr": "71500",
                    "acml_vol": "15000000",
                    "acml_tr_pbmn": "1070000000000",
                    "prdy_ctrt": "1.50",
                },
                {
                    "stck_bsop_date": "20240102",
                    "stck_oprc": "70000",
                    "stck_hgpr": "71000",
                    "stck_lwpr": "69500",
                    "stck_clpr": "70500",
                    "acml_vol": "12000000",
                    "acml_tr_pbmn": "850000000000",
                    "prdy_ctrt": "0.50",
                },
            ],
        }

        with patch.object(client.session, "get", return_value=mock_resp):
            df = client.get_daily_ohlcv("005930", "20240102", "20240103")

        assert not df.empty
        assert "종가" in df.columns
        assert "시가" in df.columns
        assert "고가" in df.columns
        assert "저가" in df.columns
        assert "거래량" in df.columns
        assert "거래대금" in df.columns
        assert len(df) == 2
        # 날짜 오름차순 정렬 확인
        assert df.index[0] < df.index[1]

    def test_get_daily_ohlcv_column_types(self, client):
        """컬럼 타입 변환 확인"""
        client._token = "test_token"
        client._token_expires = datetime.now() + timedelta(hours=1)

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.headers = {"tr_cont": ""}
        mock_resp.json.return_value = {
            "rt_cd": "0",
            "output2": [
                {
                    "stck_bsop_date": "20240102",
                    "stck_oprc": "70000",
                    "stck_hgpr": "71000",
                    "stck_lwpr": "69500",
                    "stck_clpr": "70500",
                    "acml_vol": "12000000",
                    "acml_tr_pbmn": "850000000000",
                    "prdy_ctrt": "0.50",
                },
            ],
        }

        with patch.object(client.session, "get", return_value=mock_resp):
            df = client.get_daily_ohlcv("005930", "20240102", "20240102")

        # 숫자 타입 확인
        assert df["종가"].dtype in ["int64", "float64"]
        assert df["거래량"].dtype in ["int64", "float64"]
        assert df["종가"].iloc[0] == 70500

    def test_get_daily_ohlcv_empty(self, client):
        """빈 응답"""
        client._token = "test_token"
        client._token_expires = datetime.now() + timedelta(hours=1)

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.headers = {"tr_cont": ""}
        mock_resp.json.return_value = {"rt_cd": "0", "output2": []}

        with patch.object(client.session, "get", return_value=mock_resp):
            df = client.get_daily_ohlcv("999999", "20240102", "20240103")

        assert df.empty

    def test_get_daily_ohlcv_pagination(self, client):
        """페이징 (100건 날짜 시프트) 테스트"""
        client._token = "test_token"
        client._token_expires = datetime.now() + timedelta(hours=1)

        # 첫 번째 페이지: 정확히 100건 → 다음 페이지 시도
        # 실제 영업일을 사용하여 유효한 날짜 생성
        import pandas as pd
        bdays = pd.bdate_range("20230801", periods=100, freq="B")
        page1_rows = []
        for dt in reversed(bdays):  # 역순 (KIS 응답 형태)
            page1_rows.append({
                "stck_bsop_date": dt.strftime("%Y%m%d"),
                "stck_oprc": "72000",
                "stck_hgpr": "73000",
                "stck_lwpr": "71000",
                "stck_clpr": "72500",
                "acml_vol": "15000000",
                "acml_tr_pbmn": "1000000000000",
            })
        page1_resp = MagicMock()
        page1_resp.status_code = 200
        page1_resp.headers = {"tr_cont": ""}
        page1_resp.json.return_value = {"rt_cd": "0", "output2": page1_rows}

        # 두 번째 페이지: 2건 (< 100) → 마지막
        page2_resp = MagicMock()
        page2_resp.status_code = 200
        page2_resp.headers = {"tr_cont": ""}
        page2_resp.json.return_value = {
            "rt_cd": "0",
            "output2": [
                {
                    "stck_bsop_date": "20230731",
                    "stck_oprc": "70000",
                    "stck_hgpr": "71000",
                    "stck_lwpr": "69500",
                    "stck_clpr": "70500",
                    "acml_vol": "12000000",
                    "acml_tr_pbmn": "850000000000",
                },
                {
                    "stck_bsop_date": "20230728",
                    "stck_oprc": "69500",
                    "stck_hgpr": "70500",
                    "stck_lwpr": "69000",
                    "stck_clpr": "70000",
                    "acml_vol": "11000000",
                    "acml_tr_pbmn": "800000000000",
                },
            ],
        }

        with patch.object(client.session, "get", side_effect=[page1_resp, page2_resp]):
            df = client.get_daily_ohlcv("005930", "20230728", "20231218")

        # 첫 페이지 100건 + 두 번째 2건 = 102건 (중복 제거, start_date 필터 후)
        assert len(df) == 102
        # 날짜 오름차순 정렬
        dates = df.index.tolist()
        assert dates == sorted(dates)

    def test_get_daily_ohlcv_no_pagination_under_100(self, client):
        """100건 미만이면 페이징 없음"""
        client._token = "test_token"
        client._token_expires = datetime.now() + timedelta(hours=1)

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.headers = {"tr_cont": ""}
        mock_resp.json.return_value = {
            "rt_cd": "0",
            "output2": [
                {
                    "stck_bsop_date": "20240103",
                    "stck_oprc": "71000",
                    "stck_hgpr": "72000",
                    "stck_lwpr": "70000",
                    "stck_clpr": "71500",
                    "acml_vol": "15000000",
                    "acml_tr_pbmn": "1070000000000",
                },
                {
                    "stck_bsop_date": "20240102",
                    "stck_oprc": "70000",
                    "stck_hgpr": "71000",
                    "stck_lwpr": "69500",
                    "stck_clpr": "70500",
                    "acml_vol": "12000000",
                    "acml_tr_pbmn": "850000000000",
                },
            ],
        }

        with patch.object(client.session, "get", return_value=mock_resp) as mock_get:
            df = client.get_daily_ohlcv("005930", "20240102", "20240103")

        assert len(df) == 2
        # 한 번만 호출됨 (페이징 없음)
        assert mock_get.call_count == 1

    def test_ohlcv_api_error(self, client):
        """KIS 비즈니스 에러"""
        client._token = "test_token"
        client._token_expires = datetime.now() + timedelta(hours=1)

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.headers = {"tr_cont": ""}
        mock_resp.json.return_value = {
            "rt_cd": "1",
            "msg1": "잘못된 종목코드",
        }

        with patch.object(client.session, "get", return_value=mock_resp):
            with pytest.raises(KISAPIError) as exc_info:
                client.get_daily_ohlcv("BADCODE", "20240102", "20240103")

        assert "잘못된 종목코드" in str(exc_info.value)


class TestColumnMapping:
    """컬럼 매핑 정확성 테스트"""

    def test_ohlcv_map_keys(self):
        """OHLCV 매핑에 필수 KIS 키가 포함"""
        required_kis_keys = [
            "stck_bsop_date", "stck_oprc", "stck_hgpr",
            "stck_lwpr", "stck_clpr", "acml_vol",
        ]
        for key in required_kis_keys:
            assert key in OHLCV_MAP

    def test_ohlcv_map_values(self):
        """OHLCV 매핑의 한국어 컬럼명 확인"""
        assert OHLCV_MAP["stck_clpr"] == "종가"
        assert OHLCV_MAP["stck_oprc"] == "시가"
        assert OHLCV_MAP["stck_hgpr"] == "고가"
        assert OHLCV_MAP["stck_lwpr"] == "저가"
        assert OHLCV_MAP["acml_vol"] == "거래량"

    def test_index_map_keys(self):
        """INDEX 매핑에 필수 KIS 키가 포함"""
        required_keys = ["bsop_date", "bstp_nmix_prpr", "bstp_nmix_oprc"]
        for key in required_keys:
            assert key in INDEX_MAP

    def test_index_map_values(self):
        """INDEX 매핑의 한국어 컬럼명 확인"""
        assert INDEX_MAP["bstp_nmix_prpr"] == "종가"
        assert INDEX_MAP["bstp_nmix_oprc"] == "시가"


class TestOrderTRID:
    """주문 TR_ID 분기 (실전/모의 × 매수/매도) 테스트"""

    def test_mock_buy_tr_id(self):
        assert TR_IDS["order_buy"]["mock"] == "VTTC0012U"

    def test_mock_sell_tr_id(self):
        assert TR_IDS["order_sell"]["mock"] == "VTTC0011U"

    def test_prod_buy_tr_id(self):
        assert TR_IDS["order_buy"]["prod"] == "TTTC0012U"

    def test_prod_sell_tr_id(self):
        assert TR_IDS["order_sell"]["prod"] == "TTTC0011U"

    def test_mock_balance_tr_id(self):
        assert TR_IDS["balance"]["mock"] == "VTTC8434R"

    def test_prod_balance_tr_id(self):
        assert TR_IDS["balance"]["prod"] == "TTTC8434R"

    def test_mock_orders_tr_id(self):
        assert TR_IDS["orders"]["mock"] == "VTTC0081R"

    def test_prod_orders_tr_id(self):
        assert TR_IDS["orders"]["prod"] == "TTTC0081R"


class TestCurrentPrice:
    """현재가 조회 테스트"""

    def test_get_current_price(self, client):
        client._token = "test_token"
        client._token_expires = datetime.now() + timedelta(hours=1)

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "rt_cd": "0",
            "output": {
                "stck_prpr": "71000",
                "hts_kor_isnm": "삼성전자",
                "prdy_ctrt": "1.50",
            },
        }

        with patch.object(client.session, "get", return_value=mock_resp):
            result = client.get_current_price("005930")

        assert result["hts_kor_isnm"] == "삼성전자"
        assert result["stck_prpr"] == "71000"


class TestOrderCash:
    """현금 주문 테스트"""

    def test_order_buy_mock(self, client):
        """모의 매수 주문"""
        client._token = "test_token"
        client._token_expires = datetime.now() + timedelta(hours=1)

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "rt_cd": "0",
            "output": {"ODNO": "0000012345"},
        }

        with patch.object(client.session, "post", return_value=mock_resp) as mock_post:
            result = client.order_cash("005930", "buy", 10, 0)

        assert result["ODNO"] == "0000012345"
        # TR_ID 확인
        call_kwargs = mock_post.call_args
        headers = call_kwargs.kwargs.get("headers", call_kwargs[1].get("headers", {}))
        assert headers["tr_id"] == "VTTC0012U"

    def test_order_sell_mock(self, client):
        """모의 매도 주문"""
        client._token = "test_token"
        client._token_expires = datetime.now() + timedelta(hours=1)

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "rt_cd": "0",
            "output": {"ODNO": "0000012346"},
        }

        with patch.object(client.session, "post", return_value=mock_resp) as mock_post:
            result = client.order_cash("005930", "sell", 10, 0)

        assert result["ODNO"] == "0000012346"
        call_kwargs = mock_post.call_args
        headers = call_kwargs.kwargs.get("headers", call_kwargs[1].get("headers", {}))
        assert headers["tr_id"] == "VTTC0011U"

    def test_order_buy_prod(self, client_prod):
        """실전 매수 주문 TR_ID"""
        client_prod._token = "test_token"
        client_prod._token_expires = datetime.now() + timedelta(hours=1)

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "rt_cd": "0",
            "output": {"ODNO": "0000012347"},
        }

        with patch.object(client_prod.session, "post", return_value=mock_resp) as mock_post:
            client_prod.order_cash("005930", "buy", 5, 70000)

        call_kwargs = mock_post.call_args
        headers = call_kwargs.kwargs.get("headers", call_kwargs[1].get("headers", {}))
        assert headers["tr_id"] == "TTTC0012U"

    def test_order_limit_price(self, client):
        """지정가 주문"""
        client._token = "test_token"
        client._token_expires = datetime.now() + timedelta(hours=1)

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "rt_cd": "0",
            "output": {"ODNO": "0000012348"},
        }

        with patch.object(client.session, "post", return_value=mock_resp) as mock_post:
            client.order_cash("005930", "buy", 10, 70000)

        call_kwargs = mock_post.call_args
        body = call_kwargs.kwargs.get("json", call_kwargs[1].get("json", {}))
        assert body["ORD_DVSN"] == "00"  # 지정가
        assert body["ORD_UNPR"] == "70000"


class TestBalance:
    """잔고 조회 테스트"""

    def test_get_balance(self, client):
        client._token = "test_token"
        client._token_expires = datetime.now() + timedelta(hours=1)

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "rt_cd": "0",
            "output1": [
                {
                    "pdno": "005930",
                    "prdt_name": "삼성전자",
                    "hldg_qty": "10",
                    "pchs_avg_pric": "70000",
                    "prpr": "71000",
                    "evlu_pfls_amt": "10000",
                    "evlu_pfls_rt": "1.43",
                },
            ],
            "output2": [
                {
                    "tot_evlu_amt": "10710000",
                    "dnca_tot_amt": "10000000",
                    "evlu_pfls_smtl_amt": "10000",
                    "evlu_pfls_rt": "0.09",
                },
            ],
        }

        with patch.object(client.session, "get", return_value=mock_resp):
            positions, summary = client.get_balance()

        assert len(positions) == 1
        assert positions[0]["pdno"] == "005930"
        assert summary["tot_evlu_amt"] == "10710000"


class TestErrorHandling:
    """에러 처리 테스트"""

    def test_401_token_refresh(self, client):
        """401 시 토큰 갱신 후 재시도"""
        client._token = "old_token"
        client._token_expires = datetime.now() + timedelta(hours=1)

        # 첫 번째: 401, 토큰 재발급, 두 번째: 성공
        resp_401 = MagicMock()
        resp_401.status_code = 401

        resp_ok = MagicMock()
        resp_ok.status_code = 200
        resp_ok.json.return_value = {
            "rt_cd": "0",
            "output": {"stck_prpr": "70000"},
        }

        # 토큰 재발급 응답
        token_resp = MagicMock()
        token_resp.status_code = 200
        token_resp.json.return_value = {
            "access_token": "new_token",
            "token_type": "Bearer",
            "expires_in": 86400,
        }

        with patch.object(client.session, "get", side_effect=[resp_401, resp_ok]):
            with patch.object(client.session, "post", return_value=token_resp):
                result = client._request(
                    "GET",
                    "/uapi/domestic-stock/v1/quotations/inquire-price",
                    tr_id="FHKST01010100",
                    params={"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": "005930"},
                )

        assert result["output"]["stck_prpr"] == "70000"

    def test_kis_business_error(self, client):
        """rt_cd != "0" 비즈니스 에러"""
        client._token = "test_token"
        client._token_expires = datetime.now() + timedelta(hours=1)

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "rt_cd": "1",
            "msg1": "유효하지 않은 요청",
        }

        with patch.object(client.session, "get", return_value=mock_resp):
            with pytest.raises(KISAPIError) as exc_info:
                client._request(
                    "GET", "/test", tr_id="TEST",
                    params={},
                )

        assert exc_info.value.code == "1"
        assert "유효하지 않은 요청" in exc_info.value.message


class TestIndexPrice:
    """지수 일봉 조회 테스트"""

    def test_get_index_daily_price(self, client):
        client._token = "test_token"
        client._token_expires = datetime.now() + timedelta(hours=1)

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.headers = {"tr_cont": ""}
        mock_resp.json.return_value = {
            "rt_cd": "0",
            "output2": [
                {
                    "bsop_date": "20240103",
                    "bstp_nmix_prpr": "2650.50",
                    "bstp_nmix_oprc": "2640.00",
                    "bstp_nmix_hgpr": "2660.00",
                    "bstp_nmix_lwpr": "2635.00",
                    "acml_vol": "500000000",
                    "acml_tr_pbmn": "10000000000000",
                },
                {
                    "bsop_date": "20240102",
                    "bstp_nmix_prpr": "2640.00",
                    "bstp_nmix_oprc": "2630.00",
                    "bstp_nmix_hgpr": "2645.00",
                    "bstp_nmix_lwpr": "2625.00",
                    "acml_vol": "450000000",
                    "acml_tr_pbmn": "9000000000000",
                },
            ],
        }

        with patch.object(client.session, "get", return_value=mock_resp) as mock_get:
            df = client.get_index_daily_price("0001", "20240102", "20240103")

        assert not df.empty
        assert "종가" in df.columns
        assert len(df) == 2

        # FID_INPUT_DATE_2가 전송되지 않아야 함 (API가 지원하지 않음)
        call_kwargs = mock_get.call_args
        params = call_kwargs.kwargs.get("params", call_kwargs[1].get("params", {}))
        assert "FID_INPUT_DATE_2" not in params
        assert "FID_INPUT_DATE_1" in params
