# 데이터 소스 및 API 정보

## 1. 한국 주식 데이터 API 비교

### 1.1 무료 데이터 소스

| 라이브러리/API | 데이터 유형 | 실시간 | 한국시장 | 설치 |
|----------------|------------|--------|----------|------|
| FinanceDataReader | OHLCV, 지수, 환율 | ❌ | ✅ | `pip install finance-datareader` |
| pykrx | OHLCV, 투자자별, 지표 | ❌ | ✅ | `pip install pykrx` |
| yfinance | OHLCV (글로벌+한국) | ❌ | ⚠️ 제한적 | `pip install yfinance` |
| KRX Open API | 시세, 공시, 지수 | ❌ | ✅ | REST API |
| 공공데이터포털 | 각종 금융 데이터 | ❌ | ✅ | REST API |
| DART API | 공시, 재무제표 | ❌ | ✅ | REST API |

### 1.2 유료 데이터 소스

| 서비스 | 데이터 유형 | 실시간 | 비용(월) | 특징 |
|--------|------------|--------|----------|------|
| 한국투자증권 Open API | 시세, 주문, 체결 | ✅ | 무료 (계좌 필요) | 실매매 가능 |
| 키움증권 Open API | 시세, 주문, 체결 | ✅ | 무료 (계좌 필요) | 가장 많이 사용 |
| eBest (이베스트) API | 시세, 주문 | ✅ | 무료 (계좌 필요) | xingAPI |
| 대신증권 API | 시세, 주문 | ✅ | 무료 (계좌 필요) | CYBOS Plus |
| Bloomberg | 글로벌 금융 데이터 | ✅ | 고가 | 기관급 |
| 인포스탁 | 시세, 재무 | ✅ | ~5만원 | 개인 투자자용 |

---

## 2. 주요 Python 라이브러리 상세

### 2.1 FinanceDataReader

한국 주식 데이터 수집에 가장 많이 사용되는 라이브러리.

```python
import FinanceDataReader as fdr

# ===== 기본 사용법 =====

# 개별 종목 조회 (삼성전자: 005930)
df = fdr.DataReader('005930', '2024-01-01', '2024-12-31')
print(df.head())
# 컬럼: Open, High, Low, Close, Volume, Change

# KOSPI 지수
kospi = fdr.DataReader('KS11', '2024-01-01')

# KOSDAQ 지수
kosdaq = fdr.DataReader('KQ11', '2024-01-01')

# 환율 (USD/KRW)
usdkrw = fdr.DataReader('USD/KRW', '2024-01-01')

# ===== 종목 리스트 조회 =====

# KOSPI 종목 리스트
kospi_stocks = fdr.StockListing('KOSPI')
print(kospi_stocks.columns)
# Code, Name, Market, Dept, Close, ChangeCode, Changes, ...

# KOSDAQ 종목 리스트
kosdaq_stocks = fdr.StockListing('KOSDAQ')

# ETF 리스트
etf_list = fdr.StockListing('ETF/KR')

# ===== 종가 배팅 데이터 수집 예시 =====

def collect_closing_data(stock_code, start_date, end_date):
    """
    종가 배팅에 필요한 기본 데이터 수집
    """
    df = fdr.DataReader(stock_code, start_date, end_date)

    # 수익률 계산
    df['daily_return'] = df['Close'].pct_change()

    # 오버나이트 수익률 (전일 종가 → 당일 시가)
    df['overnight_return'] = (df['Open'] - df['Close'].shift(1)) / df['Close'].shift(1)

    # 장중 수익률 (당일 시가 → 당일 종가)
    df['intraday_return'] = (df['Close'] - df['Open']) / df['Open']

    # 거래량 비율
    df['volume_ratio'] = df['Volume'] / df['Volume'].rolling(20).mean()

    return df

# 사용 예시
samsung = collect_closing_data('005930', '2023-01-01', '2024-12-31')
print(f"평균 오버나이트 수익률: {samsung['overnight_return'].mean()*100:.3f}%")
print(f"평균 장중 수익률: {samsung['intraday_return'].mean()*100:.3f}%")
```

### 2.2 pykrx

KRX(한국거래소) 데이터를 직접 스크래핑하는 라이브러리. **투자자별 매매 데이터**를 제공하는 것이 강점.

```python
from pykrx import stock

# ===== 기본 시세 조회 =====

# 개별 종목 OHLCV
df = stock.get_market_ohlcv_by_date("20240101", "20241231", "005930")
print(df.head())
# 컬럼: 시가, 고가, 저가, 종가, 거래량, 거래대금, 등락률

# 특정일 전체 종목 시세
all_stocks = stock.get_market_ohlcv_by_ticker("20241215")
print(all_stocks.head())

# ===== 투자자별 매매 데이터 (종가 배팅 핵심!) =====

# 투자자별 순매수 (개인, 기관, 외국인)
investor_data = stock.get_market_trading_value_by_date(
    "20240101", "20241231", "005930"
)
print(investor_data.head())
# 컬럼: 기관합계, 기타법인, 개인, 외국인합계, 전체

# 투자자별 거래량
investor_volume = stock.get_market_trading_volume_by_date(
    "20240101", "20241231", "005930"
)

# ===== 펀더멘털 데이터 =====

# PER, PBR, 배당수익률
fundamental = stock.get_market_fundamental_by_date(
    "20240101", "20241231", "005930"
)
print(fundamental.head())
# 컬럼: BPS, PER, PBR, EPS, DIV, DPS

# ===== 시가총액 =====
market_cap = stock.get_market_cap_by_date("20240101", "20241231", "005930")

# ===== 종가 배팅 데이터 수집 파이프라인 =====

def collect_pykrx_data(ticker, start_date, end_date):
    """
    pykrx를 이용한 종가 배팅 데이터 수집
    """
    # 시세 데이터
    ohlcv = stock.get_market_ohlcv_by_date(start_date, end_date, ticker)

    # 투자자별 순매수
    investor = stock.get_market_trading_value_by_date(
        start_date, end_date, ticker
    )

    # 데이터 병합
    df = ohlcv.join(investor[['기관합계', '외국인합계', '개인']])

    # 외국인/기관 순매수 합계
    df['smart_money'] = df['기관합계'] + df['외국인합계']

    return df

# 전체 종목 스크리닝 (특정일)
def screen_all_stocks(date):
    """특정일 전체 종목 스크리닝"""
    # 전체 종목 시세
    all_ohlcv = stock.get_market_ohlcv_by_ticker(date)

    # 전체 종목 투자자별 순매수
    all_investor = stock.get_market_trading_value_by_ticker(date, "KOSPI")

    # 병합
    df = all_ohlcv.join(all_investor)

    return df
```

### 2.3 yfinance

글로벌 데이터 및 한국 종목 보조 데이터 수집용.

```python
import yfinance as yf

# 한국 종목 조회 (종목코드 뒤에 .KS 또는 .KQ 추가)
samsung = yf.Ticker("005930.KS")  # KOSPI
celltrion = yf.Ticker("068270.KQ")  # KOSDAQ (일부 작동하지 않을 수 있음)

# 과거 데이터
df = samsung.history(start="2024-01-01", end="2024-12-31")

# 기업 정보
info = samsung.info
print(info.get('marketCap'))
print(info.get('trailingPE'))

# 미국 시장 데이터 (한국 종가 배팅의 참고 지표)
spy = yf.download("SPY", start="2024-01-01")  # S&P 500 ETF
vix = yf.download("^VIX", start="2024-01-01")  # VIX 지수

# 미국 선물 데이터 (한국 장 마감 후 확인용)
es = yf.download("ES=F", start="2024-01-01")  # S&P 500 선물
nq = yf.download("NQ=F", start="2024-01-01")  # 나스닥 선물
```

---

## 3. 증권사 Open API (실시간 데이터 + 자동매매)

### 3.1 한국투자증권 Open API (추천)

```python
"""
한국투자증권 Open API 사용 예시

장점:
- REST API 기반 (Python 친화적)
- 웹소켓 실시간 데이터 지원
- 모의투자 가능
- 공식 Python SDK 제공

설치: pip install mojito2 (비공식 래퍼) 또는 직접 REST API 호출
"""

import requests
import json

class KISApi:
    """한국투자증권 Open API 래퍼"""

    BASE_URL = "https://openapi.koreainvestment.com:9443"

    def __init__(self, app_key, app_secret, account_no):
        self.app_key = app_key
        self.app_secret = app_secret
        self.account_no = account_no
        self.access_token = self._get_token()

    def _get_token(self):
        """OAuth 토큰 발급"""
        url = f"{self.BASE_URL}/oauth2/tokenP"
        body = {
            "grant_type": "client_credentials",
            "appkey": self.app_key,
            "appsecret": self.app_secret,
        }
        res = requests.post(url, json=body)
        return res.json()['access_token']

    def _headers(self):
        return {
            "authorization": f"Bearer {self.access_token}",
            "appkey": self.app_key,
            "appsecret": self.app_secret,
            "Content-Type": "application/json; charset=utf-8",
        }

    def get_current_price(self, stock_code):
        """현재가 조회"""
        url = f"{self.BASE_URL}/uapi/domestic-stock/v1/quotations/inquire-price"
        headers = self._headers()
        headers["tr_id"] = "FHKST01010100"
        params = {
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_INPUT_ISCD": stock_code,
        }
        res = requests.get(url, headers=headers, params=params)
        return res.json()

    def get_daily_price(self, stock_code, period="D"):
        """일봉 데이터 조회"""
        url = f"{self.BASE_URL}/uapi/domestic-stock/v1/quotations/inquire-daily-price"
        headers = self._headers()
        headers["tr_id"] = "FHKST01010400"
        params = {
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_INPUT_ISCD": stock_code,
            "FID_PERIOD_DIV_CODE": period,
            "FID_ORG_ADJ_PRC": "0",
        }
        res = requests.get(url, headers=headers, params=params)
        return res.json()

    def place_order(self, stock_code, qty, price, order_type="00"):
        """
        매수 주문

        order_type:
        - "00": 지정가
        - "01": 시장가
        - "02": 조건부 지정가
        - "06": 장전 시간외
        - "07": 장후 시간외
        """
        url = f"{self.BASE_URL}/uapi/domestic-stock/v1/trading/order-cash"
        headers = self._headers()
        headers["tr_id"] = "TTTC0802U"  # 매수
        body = {
            "CANO": self.account_no[:8],
            "ACNT_PRDT_CD": self.account_no[8:],
            "PDNO": stock_code,
            "ORD_DVSN": order_type,
            "ORD_QTY": str(qty),
            "ORD_UNPR": str(price),
        }
        res = requests.post(url, headers=headers, json=body)
        return res.json()

    def place_sell_order(self, stock_code, qty, price, order_type="00"):
        """매도 주문"""
        url = f"{self.BASE_URL}/uapi/domestic-stock/v1/trading/order-cash"
        headers = self._headers()
        headers["tr_id"] = "TTTC0801U"  # 매도
        body = {
            "CANO": self.account_no[:8],
            "ACNT_PRDT_CD": self.account_no[8:],
            "PDNO": stock_code,
            "ORD_DVSN": order_type,
            "ORD_QTY": str(qty),
            "ORD_UNPR": str(price),
        }
        res = requests.post(url, headers=headers, json=body)
        return res.json()
```

### 3.2 키움증권 Open API (가장 많이 사용)

```python
"""
키움증권 Open API 사용 예시

장점:
- 가장 큰 사용자 커뮤니티
- 풍부한 시세 데이터
- 조건검색 기능
- 가장 많은 레퍼런스 코드

단점:
- Windows 전용 (COM 기반)
- 32비트 Python 필요
- OCX 컨트롤 사용 (PyQt5 필요)

설치: 키움증권 영웅문 + KOA Studio 설치 필요
"""

# 키움 API는 Windows + 32bit Python 환경에서만 동작
# 아래는 구조적 예시 (실제 실행은 Windows 환경 필요)

"""
from PyQt5.QAxContainer import QAxWidget

class KiwoomAPI:
    def __init__(self):
        self.ocx = QAxWidget("KHOPENAPI.KHOpenAPICtrl.1")
        self.ocx.OnEventConnect.connect(self.on_login)
        self.ocx.OnReceiveTrData.connect(self.on_receive_tr_data)

    def login(self):
        self.ocx.dynamicCall("CommConnect()")

    def get_current_price(self, stock_code):
        # TR: opt10001 (주식기본정보요청)
        self.ocx.dynamicCall("SetInputValue(QString, QString)", "종목코드", stock_code)
        self.ocx.dynamicCall("CommRqData(QString, QString, int, QString)",
                             "주식기본정보", "opt10001", 0, "0101")

    def place_order(self, order_type, stock_code, qty, price, hoga_type):
        # order_type: 1=신규매수, 2=신규매도, 3=매수취소, 4=매도취소
        # hoga_type: "00"=지정가, "03"=시장가
        self.ocx.dynamicCall(
            "SendOrder(QString, QString, QString, int, QString, int, int, QString, QString)",
            "종가매수", "0101", account_no, order_type,
            stock_code, qty, price, hoga_type, ""
        )
"""
```

---

## 4. DART API (공시 데이터)

```python
"""
DART(전자공시시스템) API

용도: 기업 공시, 재무제표, 대주주 변동 등
종가 배팅 활용: 장 마감 후 공시 확인 → 다음날 대응

API 키 발급: https://opendart.fss.or.kr/
"""

import requests

class DartAPI:
    BASE_URL = "https://opendart.fss.or.kr/api"

    def __init__(self, api_key):
        self.api_key = api_key

    def get_disclosure_list(self, corp_code=None, begin_date=None, end_date=None):
        """공시 목록 조회"""
        url = f"{self.BASE_URL}/list.json"
        params = {
            'crtfc_key': self.api_key,
            'bgn_de': begin_date,
            'end_de': end_date,
            'page_count': 100,
        }
        if corp_code:
            params['corp_code'] = corp_code
        res = requests.get(url, params=params)
        return res.json()

    def get_financial_statements(self, corp_code, year, report_code='11011'):
        """
        재무제표 조회

        report_code:
        - 11011: 사업보고서 (연간)
        - 11012: 반기보고서
        - 11013: 1분기보고서
        - 11014: 3분기보고서
        """
        url = f"{self.BASE_URL}/fnlttSinglAcntAll.json"
        params = {
            'crtfc_key': self.api_key,
            'corp_code': corp_code,
            'bsns_year': year,
            'reprt_code': report_code,
            'fs_div': 'OFS',  # OFS: 개별, CFS: 연결
        }
        res = requests.get(url, params=params)
        return res.json()

# 종가 배팅에서 DART 활용
# 1. 장 마감 후(15:30~) 공시 모니터링
# 2. 호재성 공시 → 다음날 갭업 기대
# 3. 악재성 공시 → 보유 종목 익일 매도 대응
# 4. 실적 발표 → 어닝 서프라이즈/쇼크 판단
```

---

## 5. 데이터 수집 파이프라인 설계

### 5.1 전체 아키텍처

```
종가 배팅 데이터 파이프라인:

[데이터 수집]          [데이터 처리]         [분석/시그널]       [실행]

FinanceDataReader ──┐
                    │  ┌──────────┐    ┌──────────┐    ┌──────────┐
pykrx ─────────────┤  │ 데이터    │    │ 기술적    │    │ 시그널   │
                    ├─→│ 정제/병합 │──→ │ 지표 계산 │──→ │ 생성    │──→ 매매 실행
증권사 API ─────────┤  │          │    │          │    │          │
                    │  └──────────┘    └──────────┘    └──────────┘
DART API ──────────┘

    ↓                     ↓                 ↓              ↓
  [저장]              [데이터베이스]     [모니터링]      [로깅]
 CSV/Parquet          SQLite/PostgreSQL   대시보드     매매일지
```

### 5.2 데이터 수집 모듈

```python
import pandas as pd
import FinanceDataReader as fdr
from pykrx import stock
from datetime import datetime, timedelta
import time
import os

class DataCollector:
    """종가 배팅 데이터 수집기"""

    def __init__(self, data_dir="./data"):
        self.data_dir = data_dir
        os.makedirs(data_dir, exist_ok=True)

    def collect_daily_data(self, ticker_list, start_date, end_date):
        """
        일일 데이터 수집 (OHLCV + 투자자별 + 펀더멘털)

        Parameters:
        - ticker_list: 종목코드 리스트 ['005930', '000660', ...]
        - start_date: 시작일 'YYYYMMDD'
        - end_date: 종료일 'YYYYMMDD'
        """
        all_data = {}

        for ticker in ticker_list:
            try:
                # 1. OHLCV
                ohlcv = stock.get_market_ohlcv_by_date(start_date, end_date, ticker)

                # 2. 투자자별 순매수
                investor = stock.get_market_trading_value_by_date(
                    start_date, end_date, ticker
                )

                # 3. 데이터 병합
                df = ohlcv.join(investor[['기관합계', '외국인합계', '개인']])

                # 4. 파생 변수 계산
                df = self._calculate_features(df)

                all_data[ticker] = df

                # API 호출 제한 방지
                time.sleep(0.5)

            except Exception as e:
                print(f"Error collecting {ticker}: {e}")
                continue

        return all_data

    def _calculate_features(self, df):
        """파생 변수 계산"""
        # 수익률
        df['daily_return'] = df['종가'].pct_change()
        df['overnight_return'] = (df['시가'] - df['종가'].shift(1)) / df['종가'].shift(1)
        df['intraday_return'] = (df['종가'] - df['시가']) / df['시가']

        # 거래량 관련
        df['volume_ratio'] = df['거래량'] / df['거래량'].rolling(20).mean()
        df['volume_ma5'] = df['거래량'].rolling(5).mean()

        # 이동평균
        for period in [5, 10, 20, 60, 120]:
            df[f'ma{period}'] = df['종가'].rolling(period).mean()

        # 이격도
        df['disparity_5'] = df['종가'] / df['ma5'] * 100
        df['disparity_20'] = df['종가'] / df['ma20'] * 100

        # RSI
        delta = df['종가'].diff()
        gain = delta.where(delta > 0, 0).rolling(14).mean()
        loss = (-delta).where(delta < 0, 0).rolling(14).mean()
        rs = gain / loss
        df['rsi_14'] = 100 - (100 / (1 + rs))

        # 볼린저밴드
        df['bb_middle'] = df['종가'].rolling(20).mean()
        df['bb_std'] = df['종가'].rolling(20).std()
        df['bb_upper'] = df['bb_middle'] + 2 * df['bb_std']
        df['bb_lower'] = df['bb_middle'] - 2 * df['bb_std']
        df['bb_pct_b'] = (df['종가'] - df['bb_lower']) / (df['bb_upper'] - df['bb_lower'])

        # 투자자 수급
        df['smart_money'] = df['기관합계'] + df['외국인합계']

        return df

    def get_universe(self, market="KOSPI", min_volume=100000, min_market_cap=5000):
        """
        투자 유니버스 선정

        Parameters:
        - market: "KOSPI" 또는 "KOSDAQ"
        - min_volume: 최소 일일 거래량
        - min_market_cap: 최소 시가총액 (억원)
        """
        today = datetime.now().strftime("%Y%m%d")

        # 전체 종목 시세
        ohlcv = stock.get_market_ohlcv_by_ticker(today, market)

        # 시가총액
        cap = stock.get_market_cap_by_ticker(today, market)

        # 병합
        df = ohlcv.join(cap[['시가총액']])

        # 필터링
        df = df[df['거래량'] >= min_volume]
        df = df[df['시가총액'] >= min_market_cap * 100_000_000]  # 억원 → 원

        # 관리종목, 정리매매 종목 제외 (이름에 특수문자 포함 종목)
        # 실제 구현 시 추가 필터링 필요

        return df.index.tolist()

    def save_data(self, data_dict, prefix="daily"):
        """데이터 저장 (Parquet 형식)"""
        for ticker, df in data_dict.items():
            filepath = os.path.join(self.data_dir, f"{prefix}_{ticker}.parquet")
            df.to_parquet(filepath)
            print(f"Saved: {filepath}")

    def load_data(self, ticker, prefix="daily"):
        """데이터 로드"""
        filepath = os.path.join(self.data_dir, f"{prefix}_{ticker}.parquet")
        if os.path.exists(filepath):
            return pd.read_parquet(filepath)
        return None
```

### 5.3 실시간 데이터 수집 (증권사 API 활용)

```python
"""
실시간 데이터 수집 (한국투자증권 웹소켓 예시)

종가 배팅에서 실시간 데이터가 필요한 시점:
1. 14:50~15:20: 장 마감 전 실시간 시세 모니터링
2. 15:20~15:30: 동시호가 예상 체결가 모니터링
"""

import websocket
import json
import threading

class RealtimeDataCollector:
    """실시간 데이터 수집기 (웹소켓)"""

    WS_URL = "ws://ops.koreainvestment.com:21000"  # 실전
    # WS_URL = "ws://ops.koreainvestment.com:31000"  # 모의

    def __init__(self, app_key, app_secret):
        self.app_key = app_key
        self.app_secret = app_secret
        self.ws = None
        self.data_buffer = {}

    def connect(self):
        """웹소켓 연결"""
        self.ws = websocket.WebSocketApp(
            self.WS_URL,
            on_message=self._on_message,
            on_error=self._on_error,
            on_close=self._on_close,
            on_open=self._on_open,
        )
        thread = threading.Thread(target=self.ws.run_forever)
        thread.daemon = True
        thread.start()

    def subscribe_stock(self, stock_code):
        """종목 실시간 시세 구독"""
        subscribe_data = {
            "header": {
                "approval_key": self._get_approval_key(),
                "custtype": "P",
                "tr_type": "1",  # 1: 등록, 2: 해제
                "content-type": "utf-8",
            },
            "body": {
                "input": {
                    "tr_id": "H0STCNT0",  # 실시간 체결
                    "tr_key": stock_code,
                }
            }
        }
        self.ws.send(json.dumps(subscribe_data))

    def _on_message(self, ws, message):
        """실시간 데이터 수신"""
        data = json.loads(message)
        # 체결 데이터 파싱 및 버퍼에 저장
        if 'body' in data:
            stock_code = data['body'].get('tr_key', '')
            self.data_buffer[stock_code] = data['body']

    def _on_error(self, ws, error):
        print(f"WebSocket Error: {error}")

    def _on_close(self, ws, close_status_code, close_msg):
        print("WebSocket Closed")

    def _on_open(self, ws):
        print("WebSocket Connected")

    def _get_approval_key(self):
        """웹소켓 인증키 발급"""
        import requests
        url = "https://openapi.koreainvestment.com:9443/oauth2/Approval"
        body = {
            "grant_type": "client_credentials",
            "appkey": self.app_key,
            "secretkey": self.app_secret,
        }
        res = requests.post(url, json=body)
        return res.json()['approval_key']
```

---

## 6. 데이터 품질 관리

### 6.1 데이터 검증

```python
def validate_stock_data(df, ticker):
    """
    주식 데이터 품질 검증

    종가 배팅에서 잘못된 데이터는 잘못된 시그널 → 손실 직결
    """
    issues = []

    # 1. 결측치 확인
    null_counts = df.isnull().sum()
    if null_counts.any():
        issues.append(f"결측치 발견: {null_counts[null_counts > 0].to_dict()}")

    # 2. 가격 이상치 확인 (전일 대비 ±30% 초과 변동)
    if '종가' in df.columns:
        daily_change = df['종가'].pct_change().abs()
        extreme_moves = daily_change[daily_change > 0.30]
        if len(extreme_moves) > 0:
            issues.append(f"극단적 가격 변동 {len(extreme_moves)}건 (±30% 초과)")

    # 3. 거래량 0인 날 확인
    if '거래량' in df.columns:
        zero_vol = df[df['거래량'] == 0]
        if len(zero_vol) > 0:
            issues.append(f"거래량 0인 날: {len(zero_vol)}건")

    # 4. 날짜 연속성 확인
    if isinstance(df.index, pd.DatetimeIndex):
        expected_dates = pd.bdate_range(df.index[0], df.index[-1])
        missing_dates = expected_dates.difference(df.index)
        # 공휴일 제외 (한국 공휴일은 별도 처리 필요)
        if len(missing_dates) > 10:
            issues.append(f"누락 거래일: {len(missing_dates)}건 (공휴일 제외 확인 필요)")

    # 5. OHLC 관계 확인
    if all(col in df.columns for col in ['시가', '고가', '저가', '종가']):
        invalid = df[(df['고가'] < df['시가']) | (df['고가'] < df['종가']) |
                     (df['저가'] > df['시가']) | (df['저가'] > df['종가'])]
        if len(invalid) > 0:
            issues.append(f"OHLC 관계 오류: {len(invalid)}건")

    return {
        'ticker': ticker,
        'total_rows': len(df),
        'issues': issues,
        'is_valid': len(issues) == 0,
    }
```

### 6.2 수정주가 처리

```python
def adjust_price_for_splits(df, split_info):
    """
    액면분할/병합 등 수정주가 처리

    종가 배팅에서 수정주가를 사용하지 않으면
    이동평균, RSI 등 모든 지표가 왜곡됨

    대부분의 데이터 소스(FinanceDataReader, pykrx)는
    수정주가를 자동 적용하지만, 확인 필요
    """
    # FinanceDataReader는 수정주가 자동 적용
    # pykrx는 기본적으로 수정주가 제공

    # 수동 조정이 필요한 경우
    for date, ratio in split_info.items():
        mask = df.index < date
        for col in ['시가', '고가', '저가', '종가']:
            df.loc[mask, col] = df.loc[mask, col] / ratio
        df.loc[mask, '거래량'] = df.loc[mask, '거래량'] * ratio

    return df
```

---

## 7. 추천 기술 스택

### 종가 배팅 시스템 기술 스택

```
데이터 수집:
├── pykrx (한국 시장 일봉 + 투자자별)
├── FinanceDataReader (보조 데이터)
├── 한국투자증권 API (실시간 + 주문)
└── DART API (공시)

데이터 처리:
├── pandas (데이터프레임)
├── numpy (수치 계산)
└── scipy (통계 분석)

기술적 분석:
├── ta-lib (기술적 지표 라이브러리)
│   └── pip install TA-Lib
├── pandas-ta (pandas 기반 기술적 지표)
│   └── pip install pandas-ta
└── 직접 구현 (커스텀 지표)

백테스팅:
├── backtrader
├── zipline-reloaded
└── vectorbt (벡터화 백테스팅)

시각화:
├── matplotlib
├── plotly (인터랙티브)
└── mplfinance (캔들차트)

자동화:
├── APScheduler (스케줄링)
├── cron (리눅스)
└── Windows Task Scheduler

알림:
├── Telegram Bot API
├── Slack Webhook
└── Email (smtplib)

데이터 저장:
├── SQLite (경량)
├── PostgreSQL (확장성)
└── Parquet 파일 (분석용)
```
