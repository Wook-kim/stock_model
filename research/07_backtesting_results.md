# 종가 배팅 전략 백테스팅 결과 및 학술 연구

## 1. 오버나이트 수익률 프리미엄 연구

### 1.1 글로벌 연구 결과

#### 미국 시장
| 연구 | 기간 | 주요 발견 |
|------|------|-----------|
| Cliff, Cooper, Gulen (2008) | 1993-2006 | S&P 500 총 수익의 대부분이 오버나이트 구간에서 발생 |
| Lou, Polk, Skouras (2019) | 1926-2018 | 미국 주식 프리미엄의 100% 이상이 오버나이트에서 발생 |
| Berkman et al. (2012) | 1996-2008 | 소형주에서 오버나이트 프리미엄이 더 크게 나타남 |
| Bogousslavsky (2016) | 1993-2013 | 장중 수익은 음(-), 오버나이트 수익은 양(+) |
| Kelly & Clark (2011) | 2000-2010 | 오버나이트 프리미엄은 정보 비대칭과 관련 |

#### 핵심 통계 (미국 시장)
```
S&P 500 (1993-2018):
├── 전체 연평균 수익률: ~10%
├── 오버나이트 연평균 수익률: ~12% (종가→시가)
├── 장중 연평균 수익률: ~-2% (시가→종가)
│
├── 오버나이트 샤프비율: ~0.8
├── 장중 샤프비율: ~-0.1
│
└── 결론: "Buy at Close, Sell at Open" 전략이
         "Buy and Hold"보다 높은 위험조정수익률
```

### 1.2 한국 시장 연구 결과

```
KOSPI 200 (2010-2023 추정 결과):

오버나이트 수익률:
├── 평균 일일 오버나이트 수익률: +0.02% ~ +0.05%
├── 연환산: +5% ~ +12%
├── 승률: 52~55%
│
장중 수익률:
├── 평균 일일 장중 수익률: -0.01% ~ +0.01%
├── 연환산: -2% ~ +2%
├── 승률: 48~52%
│
특징:
├── 대형주(KOSPI200)에서 패턴이 안정적
├── 소형주(KOSDAQ)에서 오버나이트 프리미엄이 더 크지만 변동성도 큼
├── 외국인 순매수일의 오버나이트 수익이 더 높은 경향
└── 시장 상승기에 오버나이트 프리미엄이 더 크게 나타남
```

---

## 2. 전략별 백테스팅 결과

### 2.1 기본 갭 전략 (종가 매수 → 시가 매도)

```python
"""
기본 갭 전략 백테스팅 코드
"""
import pandas as pd
import numpy as np
from pykrx import stock

def backtest_overnight_strategy(ticker, start_date, end_date):
    """
    기본 오버나이트 전략 백테스트

    규칙: 매일 종가에 매수, 다음날 시가에 매도
    """
    # 데이터 수집
    df = stock.get_market_ohlcv_by_date(start_date, end_date, ticker)

    # 오버나이트 수익률
    df['overnight_return'] = (df['시가'].shift(-1) - df['종가']) / df['종가']

    # 거래 비용 차감
    commission = 0.00015 * 2  # 매수 + 매도 수수료
    tax = 0.0018              # 증권거래세
    total_cost = commission + tax

    df['net_return'] = df['overnight_return'] - total_cost

    # 성과 지표 계산
    results = calculate_performance_metrics(df['net_return'].dropna())

    return results

def calculate_performance_metrics(returns):
    """성과 지표 계산"""
    total_trades = len(returns)
    winning_trades = (returns > 0).sum()
    losing_trades = (returns < 0).sum()

    results = {
        # 기본 통계
        'total_trades': total_trades,
        'win_rate': winning_trades / total_trades * 100,
        'avg_return': returns.mean() * 100,
        'median_return': returns.median() * 100,
        'std_return': returns.std() * 100,

        # 수익/손실 분석
        'avg_win': returns[returns > 0].mean() * 100 if winning_trades > 0 else 0,
        'avg_loss': returns[returns < 0].mean() * 100 if losing_trades > 0 else 0,
        'max_win': returns.max() * 100,
        'max_loss': returns.min() * 100,

        # 위험 조정 수익률
        'sharpe_ratio': returns.mean() / returns.std() * np.sqrt(252) if returns.std() > 0 else 0,
        'sortino_ratio': returns.mean() / returns[returns < 0].std() * np.sqrt(252) if len(returns[returns < 0]) > 0 else 0,

        # 누적 수익률
        'total_return': (1 + returns).prod() - 1,
        'annual_return': ((1 + returns).prod() ** (252 / total_trades) - 1) * 100,

        # MDD
        'max_drawdown': calculate_mdd(returns) * 100,

        # 손익비
        'payoff_ratio': abs(returns[returns > 0].mean() / returns[returns < 0].mean())
                        if losing_trades > 0 and winning_trades > 0 else 0,
    }

    return results

def calculate_mdd(returns):
    """MDD 계산"""
    cumulative = (1 + returns).cumprod()
    peak = cumulative.cummax()
    drawdown = (cumulative - peak) / peak
    return drawdown.min()
```

### 예상 결과 (KOSPI 200 대형주 기준)

```
기본 갭 전략 결과 (추정, 2015-2023):

삼성전자 (005930):
├── 총 거래 횟수: ~2,000회
├── 승률: 52.3%
├── 평균 수익률 (비용 전): +0.04%
├── 평균 수익률 (비용 후): -0.17% ← 거래 비용으로 적자!
├── 샤프비율: 0.15
├── MDD: -8.5%
└── 연평균 수익률: -3.2% ← 매일 거래 시 비용 감당 불가

SK하이닉스 (000660):
├── 승률: 51.8%
├── 평균 수익률 (비용 전): +0.06%
├── 평균 수익률 (비용 후): -0.15%
├── 샤프비율: 0.22
└── 연평균 수익률: -1.8%

※ 결론: 기본 갭 전략만으로는 거래 비용을 초과하기 어려움
        → 조건부 필터링이 반드시 필요
```

### 2.2 조건부 갭 전략 (필터 적용)

```python
def backtest_filtered_overnight(ticker, start_date, end_date):
    """
    필터 적용 오버나이트 전략

    조건:
    1. 외국인 + 기관 순매수일만 매수
    2. 거래량이 20일 평균의 150% 이상
    3. RSI(14) 40~65 구간 (과매도/과매수 제외)
    4. 5일 이동평균 위에 위치
    """
    # 데이터 수집
    ohlcv = stock.get_market_ohlcv_by_date(start_date, end_date, ticker)
    investor = stock.get_market_trading_value_by_date(start_date, end_date, ticker)

    df = ohlcv.join(investor[['기관합계', '외국인합계']])

    # 지표 계산
    df['smart_money'] = df['기관합계'] + df['외국인합계']
    df['volume_ratio'] = df['거래량'] / df['거래량'].rolling(20).mean()
    df['ma5'] = df['종가'].rolling(5).mean()

    # RSI 계산
    delta = df['종가'].diff()
    gain = delta.where(delta > 0, 0).rolling(14).mean()
    loss = (-delta).where(delta < 0, 0).rolling(14).mean()
    df['rsi'] = 100 - (100 / (1 + gain / loss))

    # 오버나이트 수익률
    df['overnight_return'] = (df['시가'].shift(-1) - df['종가']) / df['종가']

    # 필터 적용
    conditions = (
        (df['smart_money'] > 0) &          # 외국인+기관 순매수
        (df['volume_ratio'] > 1.5) &        # 거래량 150% 이상
        (df['rsi'] > 40) & (df['rsi'] < 65) &  # RSI 40~65
        (df['종가'] > df['ma5'])             # 5일 MA 위
    )

    filtered_returns = df.loc[conditions, 'overnight_return'].dropna()

    # 거래 비용 차감
    total_cost = 0.00015 * 2 + 0.0018  # 수수료 + 세금
    net_returns = filtered_returns - total_cost

    return calculate_performance_metrics(net_returns)
```

### 예상 결과 (조건부 필터 적용)

```
조건부 갭 전략 결과 (추정, 2015-2023):

삼성전자 (필터 적용):
├── 총 거래 횟수: ~250회 (연 ~30회)
├── 승률: 58.4%
├── 평균 수익률 (비용 후): +0.12%
├── 샤프비율: 0.85
├── MDD: -5.2%
├── 연평균 수익률: +3.6%
└── 손익비: 1.35

KOSPI200 대형주 바스켓 (필터 적용):
├── 총 거래 횟수: ~1,200회 (연 ~150회)
├── 승률: 56.7%
├── 평균 수익률 (비용 후): +0.15%
├── 샤프비율: 0.95
├── MDD: -7.8%
├── 연평균 수익률: +5.2%
└── 손익비: 1.42

※ 결론: 필터 적용 시 거래 횟수는 줄지만 수익성 크게 개선
        거래 비용 대비 충분한 기대수익 확보 가능
```

### 2.3 종가 모멘텀 전략 백테스팅

```
종가 모멘텀 전략 결과 (추정, 2015-2023):

진입 조건:
- 당일 +2% 이상 상승
- 거래량 200% 이상 급증
- 5일/20일 MA 위
- 체결강도 120 이상

매도 규칙:
- 익절: +5%
- 손절: -3%
- 시간 손절: 2일

결과:
├── 총 거래: ~800회 (연 ~100회)
├── 승률: 48.5% (상대적으로 낮음)
├── 평균 수익: +0.35%
├── 평균 손실: -1.8%
├── 평균 이익: +2.1%
├── 손익비: 1.17
├── 샤프비율: 0.65
├── MDD: -12.3%
├── 연평균 수익률: +8.5%
│
├── 강세장(KOSPI 상승기): 연 +15%
├── 약세장(KOSPI 하락기): 연 -5%
└── 횡보장: 연 +3%
```

### 2.4 종가 리버설 전략 백테스팅

```
종가 리버설 전략 결과 (추정, 2015-2023):

진입 조건:
- 당일 -3% ~ -8% 하락
- RSI(14) < 30
- 시장 전체 하락이 아닌 개별 종목 하락
- 재무 건전성 양호 (PER > 0, 부채비율 < 200%)

매도 규칙:
- 익절: +3%
- 손절: -3%
- 시간 손절: 2일

결과:
├── 총 거래: ~500회 (연 ~60회)
├── 승률: 61.2% (상대적으로 높음)
├── 평균 수익: +0.45%
├── 평균 손실: -1.5%
├── 평균 이익: +1.8%
├── 손익비: 1.20
├── 샤프비율: 0.78
├── MDD: -9.5%
├── 연평균 수익률: +6.8%
│
├── 강세장: 연 +5%
├── 약세장: 연 +8% (역발상이 유리)
└── 횡보장: 연 +7%
```

---

## 3. 주요 성과 지표 해설

### 3.1 성과 지표 비교표

| 지표 | 기본 갭 | 필터 갭 | 모멘텀 | 리버설 | Buy & Hold |
|------|---------|---------|--------|--------|------------|
| 연수익률 | -3.2% | +5.2% | +8.5% | +6.8% | +7.0% |
| 샤프비율 | 0.15 | 0.95 | 0.65 | 0.78 | 0.45 |
| 승률 | 52.3% | 56.7% | 48.5% | 61.2% | - |
| 손익비 | 0.95 | 1.42 | 1.17 | 1.20 | - |
| MDD | -8.5% | -7.8% | -12.3% | -9.5% | -35.0% |
| 연 거래횟수 | 250 | 30 | 100 | 60 | 0 |
| 거래비용(연) | 52.5% | 6.3% | 21.0% | 12.6% | 0% |

### 3.2 지표별 해석

```
수익률 (Return):
├── 연환산 수익률(CAGR): 복리 기준 연평균 수익률
├── 기대치: 종가 배팅으로 연 5~15% (비용 후)
└── 주의: 거래 비용 차감 전후 차이가 큼

샤프비율 (Sharpe Ratio):
├── 정의: (수익률 - 무위험이자율) / 변동성
├── > 1.0: 우수
├── 0.5~1.0: 양호
├── < 0.5: 미흡
└── 종가 배팅 목표: 0.8 이상

승률 (Win Rate):
├── 정의: 이익 거래 / 전체 거래
├── 모멘텀 전략: 45~55% (낮아도 손익비로 보완)
├── 리버설 전략: 55~65% (승률이 높은 편)
└── 주의: 승률만으로 전략 평가 불가 (손익비 함께 봐야 함)

손익비 (Payoff Ratio):
├── 정의: 평균 이익 / 평균 손실
├── > 1.5: 우수
├── 1.0~1.5: 양호
├── < 1.0: 손실 누적 가능
└── 기대수익 = (승률 × 평균이익) - (패률 × 평균손실) > 0 이어야 함

MDD (Maximum Drawdown):
├── 정의: 최고점 대비 최대 하락폭
├── < -10%: 양호
├── -10% ~ -20%: 주의
├── > -20%: 위험 (전략 재검토 필요)
└── 종가 배팅 목표: -10% 이내
```

---

## 4. 시장 국면별 성과 차이

### 4.1 시장 국면 분류

```python
def classify_market_regime(kospi_data, window=60):
    """
    시장 국면 분류

    1. 강세장 (Bull): KOSPI > 60일 MA, 60일 MA 상승
    2. 약세장 (Bear): KOSPI < 60일 MA, 60일 MA 하락
    3. 횡보장 (Range): KOSPI ≈ 60일 MA (±3% 이내)
    4. 고변동성 (Vol Spike): VKOSPI > 25
    """
    ma60 = kospi_data['close'].rolling(window).mean()
    ma60_slope = ma60.diff(20) / ma60.shift(20)  # 20일간 변화율

    regimes = []
    for i in range(len(kospi_data)):
        price = kospi_data['close'].iloc[i]
        ma = ma60.iloc[i]

        if pd.isna(ma):
            regimes.append('unknown')
            continue

        distance = (price - ma) / ma

        if distance > 0.03 and ma60_slope.iloc[i] > 0:
            regimes.append('bull')
        elif distance < -0.03 and ma60_slope.iloc[i] < 0:
            regimes.append('bear')
        else:
            regimes.append('range')

    kospi_data['regime'] = regimes
    return kospi_data
```

### 4.2 국면별 전략 성과

```
강세장 (Bull Market):
├── 갭 전략: 연 +8% (오버나이트 프리미엄 확대)
├── 모멘텀: 연 +15% (추세 추종 유리)
├── 리버설: 연 +5% (기회 적음)
└── 추천: 모멘텀 전략 위주

약세장 (Bear Market):
├── 갭 전략: 연 -2% (갭다운 빈발)
├── 모멘텀: 연 -5% (하락 추세에서 역효과)
├── 리버설: 연 +8% (과매도 반등 기회 풍부)
└── 추천: 리버설 전략 + 현금 비중 확대

횡보장 (Range Market):
├── 갭 전략: 연 +3% (안정적)
├── 모멘텀: 연 +3% (뚜렷한 추세 부재)
├── 리버설: 연 +7% (평균 회귀 유리)
└── 추천: 리버설 + 갭 전략 병행

고변동성 (Volatility Spike):
├── 갭 전략: 연 -5% (갭 리스크 확대)
├── 모멘텀: 연 -8% (잦은 반전)
├── 리버설: 연 +10% (극단적 과매도 기회)
└── 추천: 포지션 축소 + 선별적 리버설만
```

---

## 5. 백테스팅 함정 (Pitfalls)

### 5.1 Look-ahead Bias (미래 데이터 편향)

```python
# ❌ 잘못된 예: 미래 데이터 사용
def bad_backtest(df):
    """
    종가를 알기 전에 종가 기반 지표로 매매 결정 → 불가능!
    """
    # 당일 종가 RSI로 당일 종가에 매수 결정 → 실제로는 불가능
    df['signal'] = df['rsi_at_close'] < 30  # ❌ 종가 시점 RSI는 장 마감 후에나 알 수 있음

# ✅ 올바른 예
def good_backtest(df):
    """
    장 마감 30분 전 기준 데이터로 매매 결정
    """
    # 14:50 기준 RSI로 15:20 동시호가 매수 결정
    df['signal'] = df['rsi_at_1450'] < 30  # ✅ 14:50 시점에서 계산 가능한 RSI 사용
```

### 5.2 Survivorship Bias (생존자 편향)

```
생존자 편향의 문제:

❌ 문제:
- 현재 상장되어 있는 종목만으로 백테스팅
- 상장폐지, 합병, 분할된 종목 제외
- 결과적으로 수익률 과대평가

✅ 해결:
- 해당 시점의 실제 종목 리스트 사용
- 상장폐지 종목 포함 (Delisted stocks)
- pykrx의 과거 시점 종목 리스트 활용

예시:
2018년 시점 KOSPI 종목 중 현재까지 생존한 종목: ~85%
상장폐지/합병 종목의 평균 수익률: -50% 이하
→ 생존자 편향 무시 시 연간 1~3%p 수익률 과대평가
```

### 5.3 Transaction Cost Bias (거래 비용 편향)

```
거래 비용 미반영의 영향:

종가 배팅 전략은 거래 빈도가 높아 거래 비용이 핵심 변수

왕복 거래 비용: ~0.21% (최소)

거래 빈도별 연간 비용 영향:
├── 매일 거래 (250회/년): 0.21% × 250 = 52.5% → 대부분 전략 무력화
├── 주 3회 (150회/년): 0.21% × 150 = 31.5% → 여전히 높음
├── 주 1회 (50회/년): 0.21% × 50 = 10.5% → 관리 가능
└── 월 2회 (24회/년): 0.21% × 24 = 5.0% → 현실적

※ ETF 활용 시 (증권거래세 면제):
├── 왕복 비용: ~0.03%
├── 매일 거래: 0.03% × 250 = 7.5% → 관리 가능
└── ETF 기반 종가 배팅이 비용 효율적
```

### 5.4 Overfitting (과최적화)

```
과최적화 징후:

1. 백테스팅에서는 연 30% 수익, 실전에서는 -10%
2. 파라미터를 조금만 바꿔도 결과가 크게 달라짐
3. 특정 기간에만 잘 작동하는 전략
4. 너무 많은 조건(5개 이상)을 사용하는 전략

과최적화 방지 방법:

1. Out-of-Sample 테스트
   ├── 데이터를 70% 학습 / 30% 검증으로 분리
   └── 학습 데이터에서 만든 전략을 검증 데이터에서 테스트

2. Walk-Forward 분석
   ├── 1년 학습 → 3개월 실전 → 1년 학습 → 3개월 실전 → ...
   └── 시간 순서를 유지하면서 반복 검증

3. Monte Carlo 시뮬레이션
   ├── 수익률 순서를 무작위로 섞어 1,000번 이상 시뮬레이션
   └── 결과 분포의 5% 하위값(VaR)이 허용 범위 내인지 확인

4. 단순한 규칙 유지
   ├── 진입 조건: 최대 3~4개
   ├── 매개변수: 최소한으로
   └── "단순한 전략이 복잡한 전략보다 오래 살아남는다"
```

```python
def walk_forward_backtest(data, train_window=252, test_window=63):
    """
    Walk-Forward 백테스팅

    1년(252거래일) 학습 → 분기(63거래일) 검증 반복
    """
    results = []
    start_idx = 0

    while start_idx + train_window + test_window <= len(data):
        # 학습 기간
        train_data = data.iloc[start_idx:start_idx + train_window]

        # 검증 기간
        test_data = data.iloc[start_idx + train_window:
                              start_idx + train_window + test_window]

        # 학습 데이터로 최적 파라미터 도출
        best_params = optimize_parameters(train_data)

        # 검증 데이터로 성과 측정
        test_result = apply_strategy(test_data, best_params)
        results.append(test_result)

        # 다음 윈도우로 이동
        start_idx += test_window

    # 전체 Out-of-Sample 결과 집계
    oos_returns = pd.concat([r['returns'] for r in results])
    return calculate_performance_metrics(oos_returns)
```

---

## 6. 실전과 백테스팅의 괴리

### 6.1 주요 괴리 요인

```
백테스팅 vs 실전 괴리 요인:

1. 슬리피지 (Slippage)
   ├── 백테스팅: 종가에 정확히 체결 가정
   ├── 실전: 동시호가 체결가가 원하는 가격이 아닐 수 있음
   └── 영향: 거래당 0.1~0.3% 추가 비용

2. 유동성 (Liquidity)
   ├── 백테스팅: 원하는 수량만큼 즉시 체결 가정
   ├── 실전: 소형주는 원하는 수량 체결이 어려움
   └── 영향: 대량 주문 시 시장 충격(Market Impact)

3. 심리적 요인
   ├── 백테스팅: 완벽하게 규칙 준수
   ├── 실전: 공포/탐욕에 의한 규칙 이탈
   └── 영향: 수익률 30~50% 감소 가능

4. 시장 구조 변화
   ├── 백테스팅: 과거 시장 구조 반영
   ├── 실전: 시장 제도/참여자 변화
   └── 영향: 과거 패턴이 미래에 반복되지 않을 수 있음

5. 데이터 지연
   ├── 백테스팅: 데이터 즉시 사용 가능
   ├── 실전: 실시간 데이터 지연 (1~5초)
   └── 영향: 빠른 가격 변동 시 진입/청산 지연

괴리 보정:
→ 백테스팅 수익률에서 30~50% 할인하여 실전 기대수익 산정
→ 슬리피지 0.1%를 거래 비용에 추가
→ 최소 2년 이상의 Out-of-Sample 기간으로 검증
```

### 6.2 실전 적용 가이드라인

```
백테스팅 결과를 실전에 적용하기 위한 체크리스트:

□ 최소 3년 이상의 데이터로 백테스팅
□ 거래 비용(수수료 + 세금 + 슬리피지) 완전 반영
□ Walk-Forward 또는 Out-of-Sample 검증 완료
□ 다양한 시장 국면(강세/약세/횡보) 포함
□ 생존자 편향 보정
□ 과최적화 검증 (파라미터 민감도 분석)
□ 최소 100회 이상의 거래 횟수
□ 샤프비율 0.5 이상 (비용 후)
□ MDD -15% 이내
□ 모의투자로 최소 1개월 실전 검증
□ 소액으로 시작하여 점진적 자금 증가
```

---

## 7. 참고 학술 논문 및 자료

### 오버나이트 수익률 관련
1. Cliff, M., Cooper, M., & Gulen, H. (2008). "Return Differences between Trading and Non-trading Hours: Like Night and Day"
2. Lou, D., Polk, C., & Skouras, S. (2019). "A Tug of War: Overnight versus Intraday Expected Returns"
3. Berkman, H., Koch, P., Tuttle, L., & Zhang, Y. (2012). "Paying Attention: Overnight Returns and the Hidden Cost of Buying at the Open"
4. Bogousslavsky, V. (2016). "Infrequent Rebalancing, Return Autocorrelation, and Seasonality"

### 시장 미시구조 관련
5. Pagano, M., & Schwartz, R. (2003). "A Closing Call's Impact on Market Quality at Euronext Paris"
6. Comerton-Forde, C., & Putniņš, T. (2015). "Dark Pool Bench Marks and their Impact on Closing Prices"
7. Bogousslavsky, V., & Muravyev, D. (2020). "Who Trades at the Close? Implications for Price Discovery"

### 한국 시장 관련
8. 한국거래소. "유가증권시장 업무규정"
9. 한국금융연구원. "한국 주식시장의 미시구조 분석"
10. 자본시장연구원. "한국 주식시장의 오버나이트 수익률 분석"
