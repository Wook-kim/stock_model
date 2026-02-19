# 종가 배팅 리스크 관리

## 1. 손절/익절 기준

### 1.1 고정 비율 손절/익절

가장 기본적인 리스크 관리 방법으로, **매수가 대비 고정 비율**로 손절/익절 라인을 설정한다.

```python
class FixedStopLoss:
    """고정 비율 손절/익절 관리"""

    def __init__(self, stop_loss_pct=-0.03, take_profit_pct=0.05, time_stop_days=2):
        """
        Parameters:
        - stop_loss_pct: 손절 비율 (기본 -3%)
        - take_profit_pct: 익절 비율 (기본 +5%)
        - time_stop_days: 시간 손절 (기본 2일)
        """
        self.stop_loss_pct = stop_loss_pct
        self.take_profit_pct = take_profit_pct
        self.time_stop_days = time_stop_days

    def check_exit(self, entry_price, current_price, days_held):
        """
        매도 시그널 확인
        """
        pnl_pct = (current_price - entry_price) / entry_price

        if pnl_pct <= self.stop_loss_pct:
            return "STOP_LOSS", pnl_pct
        elif pnl_pct >= self.take_profit_pct:
            return "TAKE_PROFIT", pnl_pct
        elif days_held >= self.time_stop_days:
            return "TIME_STOP", pnl_pct
        else:
            return "HOLD", pnl_pct
```

### 1.2 전략별 손절/익절 기준

| 전략 | 손절 | 익절 | 시간 손절 | 비고 |
|------|------|------|-----------|------|
| 갭 전략 (종가→시가) | -2% | 시가 매도 | 1일 | 시가에 무조건 매도 |
| 모멘텀 전략 | -3% | +5% 또는 트레일링 | 2일 | 트레일링 스탑 활용 |
| 리버설 전략 | -3% | +3% | 2일 | 보수적 익절 |
| 동시호가 전략 | -2% | +3% | 1일 | 빠른 청산 |
| 복합 전략 | -3% | +5% | 3일 | 유연한 관리 |

### 1.3 ATR 기반 동적 손절

**ATR(Average True Range)**을 활용하여 변동성에 따라 손절폭을 동적으로 조절한다.

```python
def atr_based_stop(df, entry_price, atr_multiplier=2.0, atr_period=14):
    """
    ATR 기반 동적 손절

    손절가 = 매수가 - ATR × 배수

    변동성이 큰 종목: ATR이 크므로 손절폭도 넓어짐
    변동성이 작은 종목: ATR이 작으므로 손절폭도 좁아짐
    """
    # ATR 계산
    high_low = df['high'] - df['low']
    high_close = abs(df['high'] - df['close'].shift(1))
    low_close = abs(df['low'] - df['close'].shift(1))
    true_range = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
    atr = true_range.rolling(window=atr_period).mean().iloc[-1]

    stop_loss_price = entry_price - (atr * atr_multiplier)
    stop_loss_pct = (stop_loss_price - entry_price) / entry_price * 100

    return {
        'atr': atr,
        'stop_loss_price': stop_loss_price,
        'stop_loss_pct': stop_loss_pct,
        'take_profit_price': entry_price + (atr * atr_multiplier * 1.5),  # 손익비 1.5:1
    }
```

### 1.4 트레일링 스탑 (Trailing Stop)

**수익이 나는 방향으로 손절가를 끌어올리는** 동적 손절 방법.

```python
class TrailingStop:
    """트레일링 스탑"""

    def __init__(self, trail_pct=0.02, initial_stop_pct=-0.03):
        """
        Parameters:
        - trail_pct: 최고가 대비 하락 허용치 (기본 2%)
        - initial_stop_pct: 초기 손절 비율 (기본 -3%)
        """
        self.trail_pct = trail_pct
        self.initial_stop_pct = initial_stop_pct
        self.highest_price = None
        self.trailing_stop_price = None

    def update(self, entry_price, current_price):
        """
        트레일링 스탑 업데이트
        """
        # 초기 설정
        if self.highest_price is None:
            self.highest_price = entry_price
            self.trailing_stop_price = entry_price * (1 + self.initial_stop_pct)

        # 최고가 갱신
        if current_price > self.highest_price:
            self.highest_price = current_price
            new_stop = self.highest_price * (1 - self.trail_pct)
            self.trailing_stop_price = max(self.trailing_stop_price, new_stop)

        # 손절 체크
        if current_price <= self.trailing_stop_price:
            return "EXIT", (current_price - entry_price) / entry_price
        return "HOLD", (current_price - entry_price) / entry_price
```

---

## 2. 포지션 사이징 (Position Sizing)

### 2.1 Kelly Criterion (켈리 기준)

**수학적으로 최적의 베팅 크기**를 결정하는 공식.

```python
def kelly_criterion(win_rate, avg_win, avg_loss):
    """
    Kelly Criterion

    f* = (p × b - q) / b

    여기서:
    - f*: 투자 비중 (0~1)
    - p: 승률
    - q: 패률 (1 - p)
    - b: 손익비 (평균 수익 / 평균 손실)

    실전에서는 Half-Kelly (f*/2) 또는 Quarter-Kelly (f*/4) 사용 권장
    """
    b = avg_win / abs(avg_loss)  # 손익비
    p = win_rate
    q = 1 - win_rate

    kelly = (p * b - q) / b

    return {
        'full_kelly': max(0, kelly),
        'half_kelly': max(0, kelly / 2),
        'quarter_kelly': max(0, kelly / 4),
        'win_rate': win_rate,
        'payoff_ratio': b,
    }

# 예시:
# 승률 55%, 평균 수익 2%, 평균 손실 -1.5%
result = kelly_criterion(0.55, 0.02, -0.015)
# full_kelly ≈ 0.217 (자금의 21.7%)
# half_kelly ≈ 0.108 (자금의 10.8%) → 실전 추천
# quarter_kelly ≈ 0.054 (자금의 5.4%) → 보수적 추천
```

### 2.2 고정 비율법 (Fixed Fractional)

```python
def fixed_fractional_sizing(total_capital, risk_per_trade, stop_loss_pct):
    """
    고정 비율 포지션 사이징

    최대 손실 금액을 기준으로 포지션 크기 결정

    Parameters:
    - total_capital: 총 투자 자금
    - risk_per_trade: 거래당 리스크 비율 (보통 1~2%)
    - stop_loss_pct: 손절 비율 (예: 3%)
    """
    max_loss_amount = total_capital * risk_per_trade
    position_size = max_loss_amount / abs(stop_loss_pct)

    return {
        'position_size': position_size,
        'position_pct': position_size / total_capital,
        'max_loss_amount': max_loss_amount,
        'num_shares': None,  # 주가 필요
    }

# 예시:
# 총 자금 1억원, 거래당 리스크 2%, 손절 3%
result = fixed_fractional_sizing(100_000_000, 0.02, 0.03)
# position_size = 66,666,667원 (총 자금의 약 66.7%)
# max_loss_amount = 2,000,000원 (200만원)
```

### 2.3 리스크 패리티 (Risk Parity)

여러 종목에 투자할 때 **각 종목의 리스크 기여도가 동일**하도록 배분하는 방법.

```python
import numpy as np

def risk_parity_allocation(returns_df, total_capital):
    """
    리스크 패리티 배분

    각 종목의 변동성(표준편차)에 반비례하여 자금 배분
    → 변동성이 낮은 종목에 더 많은 자금 배분
    """
    # 각 종목의 변동성 계산
    volatilities = returns_df.std()

    # 역변동성 가중치
    inv_vol = 1 / volatilities
    weights = inv_vol / inv_vol.sum()

    allocation = {}
    for stock, weight in weights.items():
        allocation[stock] = {
            'weight': weight,
            'amount': total_capital * weight,
            'volatility': volatilities[stock],
        }

    return allocation

# 예시:
# 종목A (변동성 2%): 50% 배분
# 종목B (변동성 4%): 25% 배분
# 종목C (변동성 4%): 25% 배분
```

### 2.4 종가 배팅 포지션 사이징 가이드

```
총 투자 자금 대비 종가 배팅 배분 권장:

보수적:
├── 종가 배팅 전체 자금: 총 자금의 20~30%
├── 단일 종목 최대: 전체 자금의 5%
├── 동시 보유 종목: 최대 3~5개
└── 거래당 최대 리스크: 총 자금의 1%

공격적:
├── 종가 배팅 전체 자금: 총 자금의 40~60%
├── 단일 종목 최대: 전체 자금의 10%
├── 동시 보유 종목: 최대 5~8개
└── 거래당 최대 리스크: 총 자금의 2%

※ 초보자는 보수적 배분으로 시작하여 점진적으로 증가
```

---

## 3. 분산 투자 전략

### 3.1 종목 분산

```python
def diversification_check(portfolio):
    """
    분산 투자 체크리스트
    """
    checks = {}

    # 1. 단일 종목 비중 제한
    max_weight = max(p['weight'] for p in portfolio.values())
    checks['single_stock_limit'] = max_weight <= 0.10  # 10% 이하

    # 2. 업종 집중도 제한
    sector_weights = {}
    for stock, info in portfolio.items():
        sector = info['sector']
        sector_weights[sector] = sector_weights.get(sector, 0) + info['weight']
    max_sector = max(sector_weights.values()) if sector_weights else 0
    checks['sector_concentration'] = max_sector <= 0.30  # 30% 이하

    # 3. 상관관계 체크
    # 종목 간 상관계수가 0.7 이상인 쌍이 있으면 경고
    checks['correlation_warning'] = check_high_correlation(portfolio)

    # 4. 시가총액 분산
    checks['market_cap_diversified'] = check_market_cap_diversity(portfolio)

    return checks
```

### 3.2 시간 분산 (Time Diversification)

```python
def time_diversification_rules():
    """
    시간 분산 규칙

    모든 자금을 한 번에 투입하지 않고 시간에 걸쳐 분산
    """
    rules = {
        # 일별 분산
        'daily_max_new_positions': 3,    # 하루 최대 신규 포지션 3개
        'daily_max_capital_pct': 0.15,    # 하루 최대 투입 15%

        # 주별 분산
        'weekly_max_new_positions': 10,   # 주간 최대 신규 포지션 10개
        'weekly_max_capital_pct': 0.50,   # 주간 최대 투입 50%

        # 월별 리밸런싱
        'monthly_review': True,           # 월 1회 포트폴리오 리뷰
    }
    return rules
```

---

## 4. 시장 상황별 대응 (변동성 필터)

### 4.1 변동성 필터

```python
class VolatilityFilter:
    """시장 변동성 기반 필터"""

    def __init__(self):
        self.regimes = {
            'low_vol': {'vkospi_range': (0, 15), 'position_multiplier': 1.2},
            'normal_vol': {'vkospi_range': (15, 25), 'position_multiplier': 1.0},
            'high_vol': {'vkospi_range': (25, 35), 'position_multiplier': 0.6},
            'extreme_vol': {'vkospi_range': (35, 100), 'position_multiplier': 0.0},
        }

    def get_regime(self, vkospi):
        """
        VKOSPI(코스피 변동성 지수) 기반 시장 국면 판단

        - VKOSPI < 15: 저변동성 → 포지션 확대 가능
        - VKOSPI 15~25: 정상 → 기본 포지션
        - VKOSPI 25~35: 고변동성 → 포지션 축소
        - VKOSPI > 35: 극단적 변동성 → 종가 배팅 중단
        """
        for regime, params in self.regimes.items():
            low, high = params['vkospi_range']
            if low <= vkospi < high:
                return regime, params['position_multiplier']
        return 'extreme_vol', 0.0

    def apply_filter(self, base_position_size, vkospi):
        """변동성 필터 적용"""
        regime, multiplier = self.get_regime(vkospi)
        adjusted_size = base_position_size * multiplier
        return adjusted_size, regime
```

### 4.2 시장 트렌드 필터

```python
def market_trend_filter(kospi_data):
    """
    시장 전체 추세를 확인하여 종가 배팅 여부 결정

    코스피 지수의 추세를 확인:
    - 상승 추세: 종가 배팅 활성화 (모멘텀 전략 우선)
    - 하락 추세: 종가 배팅 축소 또는 리버설 전략만 사용
    - 횡보: 리버설 전략 유리
    """
    ma20 = kospi_data['close'].rolling(20).mean().iloc[-1]
    ma60 = kospi_data['close'].rolling(60).mean().iloc[-1]
    current = kospi_data['close'].iloc[-1]

    if current > ma20 > ma60:
        return "UPTREND", {
            'momentum': True,
            'reversal': True,
            'position_multiplier': 1.0,
        }
    elif current < ma20 < ma60:
        return "DOWNTREND", {
            'momentum': False,  # 모멘텀 매수 중단
            'reversal': True,   # 선별적 리버설만
            'position_multiplier': 0.5,
        }
    else:
        return "SIDEWAYS", {
            'momentum': True,   # 약한 모멘텀만
            'reversal': True,   # 리버설 유리
            'position_multiplier': 0.8,
        }
```

### 4.3 일중 이벤트 필터

```python
def event_filter(date):
    """
    특정 이벤트 발생 시 종가 배팅 제한

    종가 배팅을 피해야 하는 날:
    """
    avoid_events = [
        'FOMC 회의 결과 발표일',
        '미국 고용지표 발표일 (Non-Farm Payrolls)',
        'MSCI 지수 리밸런싱일',
        'KOSPI200 선물/옵션 만기일 (매월 둘째 주 목요일)',
        'CPI(소비자물가지수) 발표일',
        '대규모 IPO 상장일',
        '연준 금리 결정일',
    ]

    caution_events = [
        '실적 시즌 (분기별)',
        '국내 공휴일 전날',
        '미국 공휴일 전날',
        '선거일',
    ]

    return {
        'avoid': check_events(date, avoid_events),
        'caution': check_events(date, caution_events),
    }
```

---

## 5. MDD(Maximum Drawdown) 관리

### 5.1 MDD 계산 및 모니터링

```python
def calculate_mdd(equity_curve):
    """
    MDD(최대 낙폭) 계산

    MDD = (고점 - 저점) / 고점 × 100

    - 종가 배팅 전략의 MDD 목표: -10% 이내
    - MDD -15% 도달 시: 전략 중단 및 재검토
    - MDD -20% 도달 시: 완전 청산
    """
    peak = equity_curve.cummax()
    drawdown = (equity_curve - peak) / peak
    mdd = drawdown.min()

    # 현재 드로다운 상태
    current_drawdown = drawdown.iloc[-1]

    return {
        'mdd': mdd,
        'current_drawdown': current_drawdown,
        'peak_value': peak.iloc[-1],
        'current_value': equity_curve.iloc[-1],
    }
```

### 5.2 드로다운 기반 포지션 조절

```python
class DrawdownManager:
    """드로다운 기반 자동 포지션 조절"""

    def __init__(self):
        self.thresholds = {
            0.00: 1.0,     # 드로다운 0%: 100% 포지션
            -0.05: 0.7,    # 드로다운 -5%: 70% 포지션
            -0.10: 0.5,    # 드로다운 -10%: 50% 포지션
            -0.15: 0.2,    # 드로다운 -15%: 20% 포지션
            -0.20: 0.0,    # 드로다운 -20%: 완전 청산
        }

    def get_position_multiplier(self, current_drawdown):
        """
        현재 드로다운에 따른 포지션 배수 반환
        """
        for threshold in sorted(self.thresholds.keys(), reverse=True):
            if current_drawdown >= threshold:
                return self.thresholds[threshold]
        return 0.0

    def check_circuit_breaker(self, current_drawdown):
        """
        서킷 브레이커: MDD 초과 시 전략 완전 중단
        """
        if current_drawdown <= -0.20:
            return {
                'action': 'FULL_STOP',
                'message': 'MDD -20% 도달. 모든 포지션 청산 및 전략 중단.',
                'review_required': True,
            }
        elif current_drawdown <= -0.15:
            return {
                'action': 'REDUCE',
                'message': 'MDD -15% 도달. 포지션 대폭 축소.',
                'position_limit': 0.2,
            }
        return {'action': 'CONTINUE'}
```

### 5.3 회복 모드

```python
def recovery_protocol(current_drawdown, consecutive_losses):
    """
    드로다운 회복 프로토콜

    연패 또는 큰 손실 후 점진적으로 포지션을 복원
    """
    if consecutive_losses >= 5:
        return {
            'action': 'PAUSE',
            'pause_days': 3,
            'message': '5연패 발생. 3일간 매매 중단 후 전략 검토.',
        }

    if current_drawdown <= -0.10:
        return {
            'action': 'GRADUAL_RECOVERY',
            'initial_position': 0.3,   # 30%로 시작
            'increment_per_win': 0.1,   # 이길 때마다 10% 증가
            'max_position': 1.0,        # 최대 100%
            'message': '회복 모드 진입. 소규모로 시작하여 점진적 확대.',
        }

    return {'action': 'NORMAL'}
```

---

## 6. 거래 비용 관리

### 6.1 한국 시장 거래 비용 구조

```
종가 배팅 시 거래 비용 (2024년 기준):

매수 시:
├── 증권사 수수료: 0.015~0.20% (온라인 기준)
├── 유관기관 수수료: 0.004%
└── 소계: 약 0.02~0.20%

매도 시:
├── 증권사 수수료: 0.015~0.20%
├── 유관기관 수수료: 0.004%
├── 증권거래세: 0.18% (KOSPI), 0.18% (KOSDAQ)
│   ※ 농어촌특별세 0.15%는 KOSPI에만 적용 → KOSPI 총 0.18%
└── 소계: 약 0.20~0.38%

왕복 총 비용:
├── 최소 (저비용 증권사): 약 0.22%
├── 일반: 약 0.30~0.50%
└── 최대 (고비용): 약 0.60%

※ ETF는 증권거래세 면제 → 비용 절감 가능
```

### 6.2 손익분기점 계산

```python
def breakeven_analysis(commission_rate=0.00015, tax_rate=0.0018):
    """
    종가 배팅 손익분기점 계산

    왕복 거래 비용을 커버하기 위한 최소 수익률
    """
    # 왕복 수수료
    round_trip_commission = commission_rate * 2
    # 매도세
    sell_tax = tax_rate
    # 총 거래 비용
    total_cost = round_trip_commission + sell_tax

    # 일일 거래 시 연간 비용
    annual_cost = total_cost * 250  # 연간 약 250 거래일

    return {
        'round_trip_cost': total_cost * 100,  # 퍼센트
        'breakeven_return': total_cost * 100,  # 최소 수익률 (%)
        'annual_cost_if_daily': annual_cost * 100,  # 매일 거래 시 연간 비용 (%)
    }

# 결과:
# round_trip_cost ≈ 0.21% (저비용 증권사 기준)
# 매일 거래 시 연간 비용 ≈ 52.5%
# → 매일 종가 배팅 시 연간 52.5% 이상 수익률이 필요!
```

### 6.3 비용 효율적 종가 배팅

```
비용 절감 전략:

1. 증권사 선택
   - 온라인 전용 증권사 활용 (키움증권, NH나무 등)
   - 수수료 우대 이벤트 활용
   - 수수료 0.015% 이하 증권사 사용

2. 거래 빈도 조절
   - 매일 거래 → 격일 또는 주 2~3회로 제한
   - 승률이 높은 시그널만 선별 거래
   - 거래 비용 대비 기대 수익이 2배 이상인 경우만 진입

3. ETF 활용
   - 개별 종목 대신 섹터 ETF로 종가 배팅
   - 증권거래세 면제로 비용 절감
   - 레버리지 ETF 활용 시 1회 매매로 높은 수익 가능 (단, 리스크도 증가)

4. 세금 최적화
   - KOSDAQ 종목의 경우 농어촌특별세 미적용
   - 손실 종목과의 동시 청산으로 세금 관리
```

---

## 7. 리스크 관리 체크리스트

### 매매 전 체크리스트

```
□ 시장 환경 확인
  □ KOSPI/KOSDAQ 지수 방향 확인
  □ VKOSPI(변동성 지수) 확인
  □ 해외 시장(미국 선물, 유럽 시장) 확인
  □ 주요 경제 지표 발표 일정 확인

□ 포지션 관리
  □ 현재 포트폴리오 드로다운 확인
  □ 오늘 투입 가능한 최대 자금 확인
  □ 기존 보유 종목 상태 확인
  □ 업종 집중도 확인

□ 종목별 확인
  □ 기술적 지표 확인 (RSI, MACD, BB)
  □ 거래량 확인
  □ 뉴스/공시 확인
  □ 손절/익절 가격 사전 설정

□ 매매 실행
  □ 지정가/시장가 주문 방식 결정
  □ 주문 수량 확인 (포지션 사이징)
  □ 동시호가 주문 시 예상 체결가 확인
```

### 매매 후 체크리스트

```
□ 체결 확인
  □ 체결 가격 및 수량 확인
  □ 미체결 주문 처리

□ 포지션 관리
  □ 손절/익절 주문 설정 (다음날 자동 주문)
  □ 포트폴리오 현황 업데이트
  □ 총 리스크 노출 확인

□ 기록
  □ 매매 일지 작성
  □ 진입 근거 기록
  □ 목표가/손절가 기록
```

---

## 8. 심리적 리스크 관리

### 8.1 행동 편향 주의

| 편향 | 설명 | 대응 |
|------|------|------|
| 손실 회피(Loss Aversion) | 손절을 못하고 버티는 경향 | 기계적 손절 규칙 준수 |
| 과신(Overconfidence) | 연승 후 포지션 과도하게 확대 | Kelly Criterion 준수 |
| 매몰 비용(Sunk Cost) | 이미 투입한 자금 때문에 추가 투입 | 독립적 의사결정 |
| 확증 편향(Confirmation Bias) | 자신에게 유리한 정보만 수집 | 반대 시나리오 분석 |
| FOMO | 기회를 놓칠까 봐 무리하게 진입 | 기회는 항상 온다는 마인드 |

### 8.2 매매 일지의 중요성

```python
# 매매 일지 기록 템플릿
trade_journal_template = {
    'date': '2024-01-15',
    'stock': '삼성전자',
    'strategy': 'closing_momentum',
    'entry_price': 72500,
    'entry_time': '15:22',
    'entry_reason': '5일 MA 위, 거래량 급증, RSI 58',
    'exit_price': 73200,
    'exit_time': '09:05 (다음날)',
    'exit_reason': '갭업 시가 매도',
    'pnl_pct': 0.97,  # +0.97%
    'pnl_amount': 97000,
    'mistakes': '포지션 사이즈가 약간 컸음',
    'lessons': '거래량 급증 패턴이 유효함을 재확인',
    'market_condition': 'KOSPI +0.5%, VKOSPI 17',
    'emotion': '침착하게 규칙대로 매매함',
}
```
