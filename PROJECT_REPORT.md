# 종가 배팅 자동 투자 에이전트 - 프로젝트 리포트

**프로젝트명**: 종가 배팅 자동 종목 선정 모델 (Closing Price Betting Auto Trading Agent)
**작성일**: 2026-02-19
**작성자**: 프로젝트 팀 리더

---

## 1. 프로젝트 개요

### 1.1 목적
한국 주식시장(KOSPI/KOSDAQ)에서 **종가 배팅(Closing Price Betting)** 전략을 자동으로 수행하는 투자 에이전트를 개발한다. 장 마감 직전(동시호가 시간대) 시그널에 따라 종목을 선정하고, 종가 매수 → 다음날 시가 매도를 기본으로 하는 단기 매매 시스템이다.

### 1.2 핵심 기능
- 전체 상장 종목 중 조건에 부합하는 종목 자동 스크리닝
- 3가지 전략(모멘텀/리버설/갭)의 복합 시그널 생성 및 종목 랭킹
- 백테스팅을 통한 전략 검증 (Walk-Forward 포함)
- 다층적 리스크 관리 (포지션 사이징, 손절/익절, 드로다운 관리)
- 매일 15:00 자동 실행 스케줄링

### 1.3 기술 스택
- **언어**: Python 3.10+
- **데이터**: pykrx, FinanceDataReader (한국 주식 데이터 API)
- **분석**: pandas, numpy
- **시각화**: matplotlib
- **스케줄링**: APScheduler
- **테스트**: pytest

---

## 2. 팀 구성 및 작업 내역

### Team 1 - 리서치 (researcher)
**역할**: 종가 배팅 투자 전략 조사 및 문서화

**산출물** (`research/` 디렉토리, 총 8개 파일):

| 파일 | 내용 | 크기 |
|------|------|------|
| `01_closing_price_betting_overview.md` | 종가 배팅 정의, 시장 미시구조, 가격 형성 메커니즘 | 10KB |
| `02_strategies.md` | MOC, 모멘텀, 리버설, 갭, 동시호가 전략 상세 | 15KB |
| `03_technical_indicators.md` | 기술적 지표(RSI, MACD, BB, VWAP 등) 상세 가이드 | 19KB |
| `04_risk_management.md` | 손절/익절, 포지션 사이징, MDD 관리 | 21KB |
| `05_korean_market_specifics.md` | 한국 시장 특수성 (동시호가, VI 제도, 세금 구조) | 22KB |
| `06_data_sources_and_apis.md` | 데이터 소스 비교, API 사용법, 파이프라인 설계 | 26KB |
| `07_backtesting_results.md` | 백테스팅 결과, 성과 지표, 함정 분석 | 21KB |
| `08_implementation_guide.md` | 시스템 아키텍처, 기술 스택, 모듈 구성 | 37KB |

### Team 2 - 모델 개발 (model-developer)
**역할**: 종가 배팅 자동 종목 선정 모델 Python 구현

**산출물** (`src/` 디렉토리, 9개 모듈):

| 모듈 | 기능 | 크기 |
|------|------|------|
| `config.py` | 전략/리스크/데이터 설정 관리 (dataclass 기반) | 6KB |
| `data_collector.py` | pykrx 기반 KOSPI/KOSDAQ 데이터 수집, 캐싱 | 8KB |
| `indicators.py` | 12+ 기술적 지표 계산 (SMA, EMA, RSI, MACD, BB, ATR, OBV 등) | 12KB |
| `signals.py` | 3가지 전략 시그널 생성 + 복합 시그널 | 14KB |
| `screener.py` | 종목 필터링, 랭킹, 스크리닝 파이프라인 | 7KB |
| `backtester.py` | 전략 성과 측정 (수익률, 샤프, MDD, 승률, Walk-Forward) | 20KB |
| `risk_manager.py` | 포지션 사이징, 변동성 필터, 드로다운 관리, 서킷 브레이커 | 12KB |
| `main.py` | CLI 엔트리포인트, 스케줄링 | 9KB |
| `requirements.txt` | 의존성 패키지 목록 | 0.3KB |

### Team 3 - 검증 (model-tester)
**역할**: 모델 코드 검증, 테스트 작성, 검증 리포트 작성

**산출물**:

| 항목 | 상세 |
|------|------|
| **테스트 파일** (`tests/`, 8개) | conftest.py + 7개 테스트 모듈 |
| **총 테스트 수** | 158개 (전체 통과) |
| **전체 커버리지** | 79% |
| **발견된 이슈** | 심각 2건, 중간 5건, 경미 4건 |
| **검증 리포트** | `reports/validation_report.md` (15KB) |

**주요 발견 사항**:
- [심각] RSI 계산의 `.iloc[]` 루프 → O(n^2) 성능 저하
- [심각] 복합 시그널 보너스 이중 적용 (if/if → if/elif 필요)
- [중간] 백테스터 매매 타이밍 혼동 (매수 당일 매도 검토 가능)
- [중간] 갭 전략 손절/익절 하드코딩
- Look-Ahead Bias: 지표/시그널 단계에서 미발견, 백테스터에서 부분적 주의 필요

### Team 4 - 개선 (model-improver)
**역할**: 검증 결과 기반 코드 수정 및 보완 모듈 개발

**수행한 개선**:

#### 기존 코드 수정 (5개 파일)
| 파일 | 수정 내용 |
|------|-----------|
| `indicators.py` | RSI/OBV/Volume Profile/외국인연속매수 벡터화 (10~20배 성능 향상) |
| `signals.py` | 복합 시그널 보너스 `if/elif` 수정, 갭 전략 손절/익절 설정 연동 |
| `backtester.py` | 매수 당일 매도 방지 로직 추가, Walk-Forward 백테스팅 구현 |
| `risk_manager.py` | 리스크 패리티 사이징 실제 구현 (역변동성 가중) |
| `main.py` | 로그 디렉토리 안정성 개선 |

#### 보완 모듈 신규 개발 (`src/improvements/`, 4개)
| 모듈 | 기능 |
|------|------|
| `market_regime.py` | 고급 시장 국면 판단 (5단계: STRONG_BULL ~ CRISIS) |
| `advanced_risk.py` | VaR/CVaR 계산, 동적 포지션 사이징, 일별 노출 관리 |
| `ensemble_model.py` | 앙상블 전략 (가중 투표, 적응형, 성과 기반 동적 가중치) |
| `performance_analyzer.py` | 상세 성과 분석 (전략별, 월별, 요일별, 연속 승패, 청산 사유별) |

**가이드라인**: `docs/improvement_guide.md` (17KB)

---

## 3. 시스템 아키텍처

### 3.1 전체 파이프라인

```
[데이터 수집] → [지표 계산] → [시그널 생성] → [종목 스크리닝] → [리스크 검증] → [종목 선정]
     ↑                                                                              ↓
data_collector.py  indicators.py  signals.py  screener.py  risk_manager.py    결과 출력
```

### 3.2 전략 구조

```
복합 시그널 (composite)
├── 모멘텀 전략 (가중치 0.30) - 강한 양봉 + 거래량 급증 + 상승 추세
├── 리버설 전략 (가중치 0.25) - 과매도 반등 + 볼린저밴드 하단 이탈
└── 갭 전략 (가중치 0.25) - 외국인/기관 매수 + 상승 추세 + 적정 RSI
```

### 3.3 리스크 관리 체계

```
레벨 1: 포지션 사이징 (고정 비율 / Kelly / 리스크 패리티)
레벨 2: 손절/익절 (3% 손절, 5% 익절, 2일 시간 손절)
레벨 3: 변동성 필터 (VKOSPI > 35 시 매매 중단)
레벨 4: 드로다운 관리 (MDD > 15% 시 서킷 브레이커)
레벨 5: 시장 국면 조건부 (하락장 시 포지션 축소)
```

### 3.4 디렉토리 구조

```
stock_model/
├── PROJECT_REPORT.md          ← 이 문서
├── requirements.txt           ← 의존성
├── research/                  ← Team1 리서치 (8개 MD 파일)
│   ├── 01_closing_price_betting_overview.md
│   ├── 02_strategies.md
│   ├── 03_technical_indicators.md
│   ├── 04_risk_management.md
│   ├── 05_korean_market_specifics.md
│   ├── 06_data_sources_and_apis.md
│   ├── 07_backtesting_results.md
│   └── 08_implementation_guide.md
├── src/                       ← 소스 코드
│   ├── __init__.py
│   ├── config.py              ← 설정 관리
│   ├── data_collector.py      ← 데이터 수집
│   ├── indicators.py          ← 기술적 지표
│   ├── signals.py             ← 시그널 생성
│   ├── screener.py            ← 종목 스크리닝
│   ├── backtester.py          ← 백테스팅
│   ├── risk_manager.py        ← 리스크 관리
│   ├── main.py                ← CLI 엔트리포인트
│   └── improvements/          ← Team4 보완 모듈
│       ├── __init__.py
│       ├── market_regime.py   ← 고급 시장 국면 판단
│       ├── advanced_risk.py   ← VaR/CVaR, 동적 사이징
│       ├── ensemble_model.py  ← 앙상블 전략
│       └── performance_analyzer.py ← 상세 성과 분석
├── tests/                     ← 테스트 코드
│   ├── __init__.py
│   ├── conftest.py            ← 테스트 공통 fixture
│   ├── test_indicators.py
│   ├── test_signals.py
│   ├── test_screener.py
│   ├── test_backtester.py
│   ├── test_risk_manager.py
│   ├── test_data_collector.py
│   └── test_integration.py
├── reports/                   ← 리포트
│   └── validation_report.md   ← Team3 검증 리포트
└── docs/                      ← 문서
    └── improvement_guide.md   ← Team4 개선 가이드라인
```

---

## 4. 사용법

### 4.1 설치

```bash
cd /Users/wook/Documents/stock_model
pip install -r requirements.txt
```

### 4.2 CLI 명령어

```bash
# 오늘 종가 배팅 종목 스크리닝
python -m src.main screen

# 백테스팅 실행 (복합 전략)
python -m src.main backtest

# 특정 전략 백테스팅
python -m src.main backtest --strategy momentum
python -m src.main backtest --strategy reversal
python -m src.main backtest --strategy gap

# 기간 지정 백테스팅
python -m src.main backtest --start-date 20240101 --end-date 20251231

# 시장 분석
python -m src.main analyze

# 자동 스케줄러 (매일 15:00 실행)
python -m src.main schedule
```

### 4.3 Python API 활용

```python
from src.config import get_default_config
from src.backtester import Backtester
from src.data_collector import DataCollector
from src.indicators import TechnicalIndicators
from src.improvements.ensemble_model import EnsembleStrategy
from src.improvements.performance_analyzer import PerformanceAnalyzer

# 설정 로드
config = get_default_config()

# 데이터 수집 및 지표 계산
collector = DataCollector(config)
indicators = TechnicalIndicators(config.indicators)

# 백테스팅
backtester = Backtester(config)
result = backtester.run(enriched_data, strategy="composite")

# Walk-Forward 검증
wf_results = backtester.run_walk_forward(data, strategy="composite")

# 성과 분석
analyzer = PerformanceAnalyzer(result)
print(analyzer.full_report())
```

---

## 5. 모델 성능 요약

### 5.1 테스트 결과

| 항목 | 수치 |
|------|------|
| 전체 테스트 | 158개 (100% 통과) |
| 코드 커버리지 | 79% |
| 심각 버그 | 0건 (Team4가 전부 수정) |
| 잔여 경미 이슈 | 2건 (dead code, 시각화 미테스트) |

### 5.2 전략 특성

| 전략 | 진입 조건 | 기대 보유 기간 | 리스크 수준 |
|------|-----------|---------------|-------------|
| 모멘텀 | 강한 양봉 + 거래량 급증 + 상승추세 | 1~2일 | 중간 |
| 리버설 | 과매도 + 볼린저 하단 이탈 + 시장 안정 | 1~2일 | 높음 |
| 갭 | 스마트머니 매수 + 상승추세 + 적정 RSI | 1일 (오버나이트) | 중간 |
| 복합 | 3전략 가중 합산 | 1~2일 | 낮음 (분산) |

---

## 6. 향후 개발 로드맵

### Phase 1: 실전 준비 (단기)
- [ ] 실제 데이터로 Walk-Forward 백테스팅 수행 및 결과 분석
- [ ] 파라미터 최적화 (OOS 기반)
- [ ] 모의투자 1개월 실행
- [ ] 텔레그램/슬랙 알림 연동

### Phase 2: 고도화 (중기)
- [ ] 실시간 데이터 연동 (증권사 API)
- [ ] 머신러닝 시그널 필터 (Gradient Boosting)
- [ ] 업종 분산 로직 강화
- [ ] Monte Carlo 시뮬레이션
- [ ] 슬리피지 모델 정교화

### Phase 3: 자동매매 (장기)
- [ ] 자동 주문 파이프라인 (동시호가 자동 주문)
- [ ] 딥러닝 시그널 (LSTM/Transformer)
- [ ] 대체 데이터 (뉴스 센티먼트, 공시)
- [ ] 웹 대시보드

---

## 7. 빠른 추가 개발 온보딩 가이드

### 7.1 코드 이해 순서 (권장)
1. `config.py` → 전체 설정 구조 파악
2. `data_collector.py` → 데이터 흐름 이해
3. `indicators.py` → 기술적 지표 계산 방식
4. `signals.py` → 시그널 생성 로직 (핵심)
5. `screener.py` → 종목 선정 파이프라인
6. `backtester.py` → 전략 검증 방법
7. `risk_manager.py` → 리스크 관리 체계
8. `improvements/` → 보완 모듈

### 7.2 새로운 전략 추가 방법
1. `config.py`에 새 전략 설정 dataclass 추가
2. `signals.py`에 새 시그널 생성 메서드 추가
3. `_composite_signals()`의 가중치에 새 전략 포함
4. `tests/test_signals.py`에 테스트 추가
5. `backtester.py`의 strategy 선택지에 추가

### 7.3 파라미터 수정 방법
- `config.py`의 각 dataclass 기본값 수정
- 또는 코드에서 `config = get_default_config()` 후 개별 속성 변경

### 7.4 주요 참조 문서
| 문서 | 용도 |
|------|------|
| `research/02_strategies.md` | 전략 이론 배경 |
| `research/03_technical_indicators.md` | 지표 상세 설명 |
| `research/05_korean_market_specifics.md` | 한국 시장 특수성 |
| `reports/validation_report.md` | 코드 품질 검증 결과 |
| `docs/improvement_guide.md` | 개선 이력 및 튜닝 가이드 |

### 7.5 디버깅 팁
- 로그 확인: `logs/stock_model_YYYYMMDD.log`
- 데이터 캐시: `data/cache/` (삭제 시 재수집)
- 테스트 실행: `pytest tests/ -v --tb=short`
- 특정 모듈 테스트: `pytest tests/test_signals.py -v`

---

## 8. 주의사항

1. **이 모델은 투자 조언이 아닙니다** - 교육 및 연구 목적의 자동화 도구입니다
2. **실전 적용 전 반드시 Walk-Forward 검증 필요** - `backtester.run_walk_forward()` 활용
3. **소액부터 시작** - 모의투자 최소 1개월, 실전은 총 자금의 10% 이하로 시작
4. **정기적 파라미터 재검증** - 분기별 Walk-Forward 재실행 권장
5. **시장 구조 변화 모니터링** - 세제 변경, 공매도 제도 변화 등 반영

---

*본 리포트는 프로젝트의 전체 구성과 결과를 기록하여, 향후 추가 개발 시 빠르게 맥락을 파악하고 개발을 이어갈 수 있도록 작성되었습니다.*
