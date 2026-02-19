# 종가 배팅 자동 종목 선정 모델 - 개선 가이드라인

**작성일**: 2026-02-19
**작성자**: Team4 (모델 개선)
**대상**: `/Users/wook/Documents/stock_model/src/`

---

## 1. 현재 모델의 한계점 정리

### 1.1 심각한 문제 (수정 완료)

| # | 모듈 | 문제 | 영향 |
|---|------|------|------|
| I1 | indicators.py | RSI 계산에서 `.iloc[]` 루프 사용 | 100종목 처리 시 O(n²) 수준 성능 저하, ChainedAssignment 경고 |
| S1 | signals.py | 복합 시그널 보너스 이중 적용 (`if` → `if`) | 3개 전략 동의 시 `×1.265` 의도하지 않은 과대 보너스 |
| B1 | backtester.py | 매수 당일에 매도 검토 가능 | 종가 매수 → 다음날 시가 매도 의도와 불일치 |

### 1.2 중간 수준 문제 (수정 완료)

| # | 모듈 | 문제 |
|---|------|------|
| I2 | indicators.py | OBV 루프 기반 계산 → 성능 병목 |
| I3 | indicators.py | volume_profile `iterrows()` → 성능 병목 |
| S2 | signals.py | 갭 전략 손절/익절 하드코딩 → `risk_cfg` 미사용 |
| R1 | risk_manager.py | 리스크 패리티 사이징이 고정 비율과 동일 |
| M1 | main.py | `setup_logging()` 시 logs 디렉토리 미생성 |

### 1.3 구조적 한계 (보완 모듈로 대응)

| 한계 | 설명 | 보완 |
|------|------|------|
| Walk-Forward 미구현 | 전체 기간 백테스팅만 → 오버피팅 검증 불가 | `backtester.py`에 `run_walk_forward()` 추가 |
| 단순 시장 국면 판단 | MA 2개만으로 상승/하락/횡보 분류 | `improvements/market_regime.py` 추가 |
| VaR/CVaR 미계산 | 포트폴리오 리스크 정량화 부족 | `improvements/advanced_risk.py` 추가 |
| 단일 전략 결합 | 고정 가중치 복합 시그널만 | `improvements/ensemble_model.py` 추가 |
| 성과 분석 미흡 | 전략별/시간별/국면별 분해 불가 | `improvements/performance_analyzer.py` 추가 |

---

## 2. 수행한 개선 사항 상세

### 2.1 기존 코드 수정

#### indicators.py - 성능 최적화

**RSI 벡터화** (`_calculate_rsi`)
- 변경 전: pandas `.iloc[]` 루프 → 매번 인덱스 변환으로 O(n²) 성능
- 변경 후: numpy 배열 직접 접근 (`avg_gain_arr[i]`) → O(n) 성능
- 초기값은 `np.nanmean()`으로 계산, 이후 Wilder smoothing `alpha=1/period` 적용
- 결과: 250일 × 100종목 기준 약 10~20배 성능 향상 예상

**OBV 벡터화** (`add_obv`)
- 변경 전: for 루프 + `.iloc[]`
- 변경 후: `np.where()`로 방향 결정 → `cumsum()`으로 누적
- 코드 라인 수: 8줄 → 5줄, 가독성 향상

**Volume Profile 벡터화** (`volume_profile`)
- 변경 전: `iterrows()` + 이중 for 루프
- 변경 후: `np.digitize()` + `np.add.at()` 벡터화
- 성능: O(n×bins) → O(n)

**외국인 연속 매수일 벡터화** (`add_investor_flow`)
- 변경 전: for 루프 + `.iloc[]`
- 변경 후: `groupby().cumsum()` 패턴으로 벡터화

#### signals.py - 로직 수정

**복합 시그널 보너스** (S1 수정)
```python
# 변경 전 (이중 보너스)
if len(sigs) >= 2:
    final_score = min(100, final_score * 1.15)
if len(sigs) >= 3:
    final_score = min(100, final_score * 1.10)
# → 3개 전략 동의 시: ×1.15 × 1.10 = ×1.265

# 변경 후 (단일 보너스)
if len(sigs) >= 3:
    final_score = min(100, final_score * 1.20)
elif len(sigs) >= 2:
    final_score = min(100, final_score * 1.10)
```

**갭 전략 손절/익절** (S2 수정)
- 변경 전: `entry * (1 - 0.02)`, `entry * (1 + 0.03)` 하드코딩
- 변경 후: `risk_cfg.stop_loss_pct`와 `risk_cfg.take_profit_pct` 참조, 갭 전략 특성에 맞게 `min()` 적용

#### backtester.py - 매매 타이밍 수정 + Walk-Forward 추가

**매매 타이밍** (B1 수정)
- `current_date <= pos["entry_date"]` 조건 추가
- 매수 당일에는 매도를 검토하지 않음
- 종가 매수 → 최소 다음 거래일 시가에 매도 검토

**Walk-Forward 백테스팅** 추가
- `run_walk_forward(data, strategy, train_days=252, test_days=63)`
- 1년 학습 → 1분기 검증을 슬라이딩하며 반복
- 각 Fold별 BacktestResult 반환
- `print_walk_forward_report()` 요약 리포트 함수 포함

#### risk_manager.py - 리스크 패리티 실제 구현

- 변경 전: `_risk_parity_sizing()`이 `_fixed_fractional_sizing()`과 동일한 계산
- 변경 후: signal의 stop_loss에서 implied volatility를 역추정하여 역변동성 가중 포지션 사이징 수행

#### main.py - 안정성 개선

- `setup_logging()` 내에서 `os.makedirs("logs", exist_ok=True)` 호출
- 개별 명령(`cmd_screen` 등)이 직접 호출되어도 안전

### 2.2 보완 모듈 (`src/improvements/`)

#### market_regime.py - 시장 국면 판단

`AdvancedMarketRegime` 클래스:
- MA 기울기, 이격도, 실현 변동성, 다기간 수익률을 종합하여 5단계 국면 분류
  - `STRONG_BULL`, `BULL`, `SIDEWAYS`, `BEAR`, `CRISIS`
- 각 국면에 대해 전략 허용 여부 및 포지션 배수 제공
- `get_strategy_weights()`: 국면에 맞는 전략별 가중치 반환

#### advanced_risk.py - 고급 리스크 관리

`VaRCalculator`:
- Historical VaR (과거 수익률 분포 기반)
- Parametric VaR (정규분포 가정)
- CVaR/Expected Shortfall (VaR 초과 손실 평균)

`DynamicPositionSizer`:
- ATR 기반 동적 포지션 사이징 (변동성에 맞게 자동 조절)
- 역변동성 가중 배분 (리스크 패리티)

`DailyExposureManager`:
- 일별 신규 포지션 수 제한
- 일별 자본 투입 한도
- 총 노출 한도 관리

#### ensemble_model.py - 앙상블 전략

`EnsembleStrategy` 클래스:
- 3가지 결합 방식:
  1. `weighted_vote`: 고정 가중 투표
  2. `adaptive`: 시장 국면 적응형 (market_regime 연동)
  3. `performance`: 최근 승률/수익률 기반 동적 가중치
- 다중 전략 동의 보너스 (elif 구조)
- 손절/익절: 보수적 값 선택 (max SL, min TP)
- 성과 추적 및 자동 가중치 조정

#### performance_analyzer.py - 상세 성과 분석

`PerformanceAnalyzer` 클래스:
- `by_strategy()`: 전략별 성과 분해
- `by_month()`: 월별 성과 패턴
- `by_day_of_week()`: 요일별 성과 (어떤 요일에 매수가 유리한지)
- `streak_analysis()`: 연속 승/패 분석
- `by_exit_reason()`: 청산 사유별 분석 (STOP_LOSS, TAKE_PROFIT, TIME_STOP)
- `risk_adjusted_metrics()`: Calmar Ratio, Tail Ratio, 수익률 왜도/첨도
- `full_report()`: 종합 리포트 출력

---

## 3. 향후 추가 개선 방향

### 3.1 단기 개선 (1~2주)

1. **머신러닝 기반 시그널 필터링**
   - 간단한 Gradient Boosting/Random Forest로 시그널 유효성 사전 필터링
   - 피처: RSI, 거래량비, MA 이격도, MACD, 수급 → 다음날 수익률 예측
   - 주의: 과적합 방지를 위해 반드시 Walk-Forward로 검증

2. **슬리피지 모델 정교화**
   - 현재: 고정 0.1%
   - 개선: 거래량 대비 주문 규모, 스프레드, 동시호가 체결 특성 반영
   - `slippage = base_slippage + market_impact(order_size / avg_volume)`

3. **업종 분산 로직 추가**
   - `screener.py`에 업종별 최대 비중 제한 (config의 `max_sector_pct` 활용)
   - 동일 업종 종목 2개 이상 선정 시 후순위 종목 교체

### 3.2 중기 개선 (1~2개월)

4. **실시간 데이터 연동**
   - 현재: pykrx 일봉 데이터 (장 마감 후)
   - 개선: 장중 실시간 데이터 연동으로 14:50 기준 시그널 생성
   - 증권사 API (키움 OpenAPI+, 한투 OpenAPI 등) 연동

5. **텔레그램/슬랙 알림**
   - 시그널 발생 시 즉시 알림
   - 포지션 변경, 손절/익절 트리거 알림
   - 일일 성과 요약 리포트 자동 발송

6. **Monte Carlo 시뮬레이션**
   - 수익률 순서를 무작위로 섞어 1,000~10,000회 시뮬레이션
   - 5% 하위 VaR, 기대 MDD 분포 산출
   - 전략의 통계적 유의성 검증

### 3.3 장기 개선 (3개월+)

7. **딥러닝 시그널**
   - LSTM/Transformer 기반 단기 수익률 예측
   - 주의: 과적합 리스크가 매우 높으므로 충분한 데이터와 검증 필요

8. **대체 데이터 활용**
   - 뉴스 센티먼트, 공시 분석
   - 소셜 미디어 언급량/감성
   - 옵션 데이터 (풋/콜 비율)

9. **자동 매매 연동**
   - 시그널 → 자동 주문 파이프라인
   - 장 마감 동시호가 자동 주문
   - 다음날 시가 자동 청산

---

## 4. 실전 배포 시 주의사항

### 4.1 사전 준비

- [ ] Walk-Forward 백테스팅으로 최소 8개 Fold 이상 검증
- [ ] 각 Fold의 Out-of-Sample 승률이 50% 이상인지 확인
- [ ] 모의투자(페이퍼 트레이딩)로 최소 1개월 실전 검증
- [ ] 소액(총 자금의 10% 이하)으로 시작

### 4.2 배포 체크리스트

```
□ API 키 및 환경 설정
  □ pykrx 정상 동작 확인
  □ 데이터 캐시 디렉토리 준비
  □ 로그 디렉토리 준비

□ 파라미터 검증
  □ 거래 비용 설정이 실제와 일치 (수수료, 세금, 슬리피지)
  □ 포지션 사이징 한도가 적절한지 확인
  □ 손절/익절 비율이 전략 의도에 맞는지 확인

□ 리스크 설정
  □ max_positions (최대 동시 보유): 3~5개 권장
  □ max_position_pct (단일 종목 비중): 10% 이하
  □ max_total_exposure (총 투자 비중): 30~50%
  □ max_drawdown (MDD 한도): 15% 이하
  □ pause_consecutive_losses (연패 중단): 5회

□ 스케줄링
  □ 평일 15:00 자동 실행 (장 마감 전)
  □ 결과 알림 채널 설정
  □ 에러 발생 시 알림 설정
```

### 4.3 주의 사항

1. **종가 = 매수가 가정의 한계**
   - 실제로는 동시호가(15:20~15:30) 체결가가 종가와 다를 수 있음
   - 호가 스프레드, 시장 충격(market impact) 발생 가능
   - 백테스팅 수익률에서 0.1~0.3%p 할인하여 실전 기대수익 산정

2. **생존자 편향**
   - 현재 상장된 종목으로만 유니버스를 구성하면 과거 상장폐지 종목이 빠짐
   - pykrx로 과거 시점의 종목 리스트를 사용해야 정확한 백테스팅 가능

3. **시장 구조 변화**
   - 2025년 이후 KOSPI 거래세 변경, 공매도 재개 등 제도 변화 가능
   - 정기적으로 전략 파라미터 재검증 필요

4. **과최적화 경계**
   - 파라미터를 조금 변경해도 결과가 크게 달라지면 과최적화 신호
   - Walk-Forward OOS 성과가 In-Sample의 60% 이상이어야 유효

---

## 5. 모니터링 체크리스트

### 일일 모니터링

```
□ 시그널 수와 질
  □ 오늘 생성된 시그널 수 (0개인 날이 많으면 정상)
  □ 평균 시그널 점수 (60점 미만이면 시장 환경 확인)

□ 포지션 현황
  □ 보유 종목 수 / 최대 한도
  □ 각 포지션의 현재 수익률
  □ 총 포트폴리오 노출 비중

□ 리스크 지표
  □ 현재 드로다운 (MDD 한도의 50% 이상이면 주의)
  □ 연속 손실 횟수 (3회 이상이면 주의)
  □ 당일 VaR 대비 실제 손익
```

### 주간 모니터링

```
□ 성과 추이
  □ 주간 승률과 평균 수익률
  □ 전략별 성과 비교 (특정 전략이 계속 실패하면 가중치 조정)
  □ 에쿼티 커브 추세

□ 시장 환경
  □ 시장 국면 변화 여부
  □ VKOSPI 추이
  □ 해외 시장 영향
```

### 월간 모니터링

```
□ 종합 성과 리뷰
  □ 월간 수익률 vs 벤치마크 (KOSPI)
  □ 샤프비율 추이
  □ MDD 추이
  □ Profit Factor

□ 전략 검증
  □ 각 전략의 OOS 성과가 허용 범위 내인지
  □ 파라미터 민감도 재검증
  □ Walk-Forward 재실행 (분기별 권장)

□ 비용 분석
  □ 총 거래 비용 (수수료 + 세금 + 슬리피지)
  □ 거래 횟수 대비 수익성
  □ 불필요한 거래(TIME_STOP으로 청산된 비율) 분석
```

---

## 6. 파라미터 튜닝 가이드

### 6.1 핵심 파라미터와 권장 범위

#### 전략 파라미터

| 파라미터 | 현재값 | 권장 범위 | 설명 |
|----------|--------|-----------|------|
| `momentum.min_daily_return` | 0.02 | 0.015~0.03 | 너무 높으면 거래 부족, 너무 낮으면 잡음 |
| `momentum.min_volume_ratio` | 1.5 | 1.2~2.0 | 낮으면 거래량 확인 약화, 높으면 기회 감소 |
| `reversal.min_daily_drop` | -0.10 | -0.12~-0.08 | 너무 좁으면 기회 부족 |
| `reversal.max_daily_drop` | -0.03 | -0.05~-0.02 | 너무 넓으면 약한 하락도 포함 |
| `reversal.rsi_threshold` | 35.0 | 25~40 | 낮을수록 보수적 |
| `gap.min_volume_ratio` | 1.3 | 1.1~1.5 | 갭 전략은 거래량 기준을 약간 낮춰도 됨 |

#### 리스크 파라미터

| 파라미터 | 현재값 | 권장 범위 | 설명 |
|----------|--------|-----------|------|
| `risk.stop_loss_pct` | 0.03 | 0.02~0.05 | 너무 좁으면 잦은 손절, 너무 넓으면 큰 손실 |
| `risk.take_profit_pct` | 0.05 | 0.03~0.08 | 손익비 1.5:1 이상 유지 권장 |
| `risk.time_stop_days` | 2 | 1~3 | 종가 배팅은 짧은 보유가 핵심 |
| `risk.max_positions` | 5 | 3~8 | 분산과 관리 편의성 균형 |
| `risk.risk_per_trade` | 0.02 | 0.01~0.03 | 보수적 시작 권장 |
| `risk.max_drawdown` | 0.15 | 0.10~0.20 | 자금 규모에 따라 조정 |

### 6.2 튜닝 절차

1. **기본값으로 Walk-Forward 실행**
   - 기본 설정으로 전체 기간 Walk-Forward 수행
   - 기준 성과 (baseline) 기록

2. **한 번에 하나의 파라미터만 변경**
   - 한 파라미터를 3~5개 값으로 변경하며 테스트
   - 나머지 파라미터는 고정

3. **OOS 성과 비교**
   - Walk-Forward의 Out-of-Sample 구간 성과만 비교
   - In-Sample 성과가 아무리 좋아도 OOS에서 나쁘면 과적합

4. **안정성 확인**
   - 최적 파라미터 근처에서 약간의 변동에도 성과가 유지되는지 확인
   - ±10% 범위에서 성과가 급변하면 불안정한 파라미터

5. **실전 적용**
   - OOS에서 검증된 파라미터만 실전 적용
   - 첫 1~2주는 소액으로 실전 테스트

### 6.3 주의사항

- **절대 In-Sample 성과를 기준으로 파라미터를 선택하지 말 것**
- 파라미터 수가 많을수록 과적합 위험 증가 → 최소한의 파라미터만 튜닝
- 시장 환경이 바뀌면 파라미터도 재검증 필요 (분기별 권장)
- Kelly Criterion의 하드코딩 통계(`risk_manager.py:66-71`)는 실제 백테스팅 결과로 대체해야 함

---

## 7. 파일 구조 요약

```
src/
├── config.py               # 설정 관리 (변경 없음)
├── data_collector.py        # 데이터 수집 (변경 없음)
├── indicators.py            # 기술적 지표 (성능 최적화 ✅)
├── signals.py               # 시그널 생성 (로직 수정 ✅)
├── screener.py              # 스크리닝 (변경 없음)
├── backtester.py            # 백테스팅 (타이밍 수정 + Walk-Forward 추가 ✅)
├── risk_manager.py          # 리스크 관리 (리스크 패리티 수정 ✅)
├── main.py                  # CLI (안정성 개선 ✅)
└── improvements/
    ├── __init__.py           # 패키지 초기화
    ├── market_regime.py      # 고급 시장 국면 판단 🆕
    ├── advanced_risk.py      # VaR/CVaR, 동적 사이징 🆕
    ├── ensemble_model.py     # 앙상블 전략 🆕
    └── performance_analyzer.py # 상세 성과 분석 🆕

docs/
└── improvement_guide.md     # 이 문서 🆕
```

---

## 8. 사용 예시

### Walk-Forward 백테스팅

```python
from src.config import get_default_config
from src.backtester import Backtester

config = get_default_config()
backtester = Backtester(config)

# data: {ticker: enriched DataFrame} (지표 계산 완료된 데이터)
wf_results = backtester.run_walk_forward(
    data, strategy="composite",
    train_days=252, test_days=63
)

print(Backtester.print_walk_forward_report(wf_results))
```

### 앙상블 전략 + 시장 국면 연동

```python
from src.improvements.market_regime import AdvancedMarketRegime
from src.improvements.ensemble_model import EnsembleStrategy

regime = AdvancedMarketRegime()
regime_info = regime.classify(kospi_data)
regime_weights = regime.get_strategy_weights(regime_info)

ensemble = EnsembleStrategy(config)
signals = ensemble.generate(
    data, market_return=0.005,
    regime_weights=regime_weights,
    method="adaptive"
)
```

### 상세 성과 분석

```python
from src.improvements.performance_analyzer import PerformanceAnalyzer

result = backtester.run(data, strategy="composite")
analyzer = PerformanceAnalyzer(result)
print(analyzer.full_report())
```

### 포트폴리오 VaR 점검

```python
from src.improvements.advanced_risk import AdvancedRiskManager

risk_mgr = AdvancedRiskManager(max_portfolio_var=0.05)
check = risk_mgr.portfolio_risk_check(portfolio_returns, total_capital)
print(f"VaR(95%): {check['var_95']*100:.2f}%")
print(f"CVaR(95%): {check['cvar_95']*100:.2f}%")
```
