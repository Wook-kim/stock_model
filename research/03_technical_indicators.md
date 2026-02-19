# 종가 배팅에 유용한 기술적 지표

## 1. 거래량 분석

### 1.1 거래량 비율 (Volume Ratio)
당일 거래량을 과거 평균 거래량과 비교하여 **비정상적인 거래 활동을 감지**한다.

```python
import pandas as pd
import numpy as np

def volume_ratio(df, window=20):
    """
    거래량 비율 계산
    - df: OHLCV 데이터프레임
    - window: 평균 거래량 산출 기간 (기본 20일)
    """
    avg_volume = df['volume'].rolling(window=window).mean()
    vol_ratio = df['volume'] / avg_volume
    return vol_ratio

# 해석:
# vol_ratio > 2.0: 거래량 급증 (강한 시그널)
# vol_ratio > 1.5: 거래량 증가 (주의 관찰)
# vol_ratio < 0.5: 거래량 급감 (유동성 부족 주의)
```

### 1.2 체결강도 (Bid-Ask Strength)
매수 체결과 매도 체결의 비율로, **실시간 수급 상황을 파악**한다.

```python
def bid_ask_strength(buy_volume, sell_volume):
    """
    체결강도 = (매수 체결량 / 매도 체결량) × 100

    - > 100: 매수세 우위
    - = 100: 균형
    - < 100: 매도세 우위
    """
    if sell_volume == 0:
        return float('inf')
    return (buy_volume / sell_volume) * 100

# 종가 배팅 기준:
# 체결강도 > 120: 강한 매수 시그널
# 체결강도 > 100: 매수 우위
# 체결강도 < 80: 매도 우위 → 리버설 전략 검토
```

### 1.3 OBV (On Balance Volume)
거래량의 누적 흐름을 통해 **가격 움직임의 선행 지표**로 활용한다.

```python
def calculate_obv(df):
    """
    OBV 계산
    가격 상승일: OBV += 거래량
    가격 하락일: OBV -= 거래량
    """
    obv = [0]
    for i in range(1, len(df)):
        if df['close'].iloc[i] > df['close'].iloc[i-1]:
            obv.append(obv[-1] + df['volume'].iloc[i])
        elif df['close'].iloc[i] < df['close'].iloc[i-1]:
            obv.append(obv[-1] - df['volume'].iloc[i])
        else:
            obv.append(obv[-1])
    df['obv'] = obv
    return df

# 종가 배팅 활용:
# OBV 상승 + 가격 상승 → 상승 추세 확인 (모멘텀 전략)
# OBV 상승 + 가격 하락 → 매집 의심 (리버설 가능성)
# OBV 하락 + 가격 상승 → 분산 매도 의심 (하락 전환 가능)
```

### 1.4 장 마감 거래량 집중도
장 마감 시간대의 거래량 비중을 분석하여 **기관/외국인의 종가 매매 의도를 파악**한다.

```python
def closing_volume_concentration(intraday_volume_data):
    """
    장 마감 30분(14:50~15:20) 거래량이
    전체 일일 거래량에서 차지하는 비중
    """
    total_volume = sum(intraday_volume_data.values())
    closing_volume = sum(
        v for t, v in intraday_volume_data.items()
        if "14:50" <= t <= "15:20"
    )
    concentration = closing_volume / total_volume

    # 해석:
    # > 0.30: 종가 거래량 이상 집중 (기관 대량 주문 가능성)
    # 0.20~0.30: 정상 범위
    # < 0.15: 종가 시간대 관심 저조
    return concentration
```

---

## 2. 이동평균선 (Moving Averages)

### 2.1 단순 이동평균 (SMA) 설정
한국 시장에서 종가 배팅에 주로 사용되는 이동평균:

| 이동평균 | 의미 | 종가 배팅 활용 |
|----------|------|----------------|
| 5일 MA | 1주일 단기 추세 | 1차 지지/저항선 |
| 10일 MA | 2주일 추세 | 단기 추세 확인 |
| 20일 MA | 1개월 추세 | 중기 추세 방향 |
| 60일 MA | 분기 추세 | 대세 추세 확인 |
| 120일 MA | 반기 추세 | 장기 지지/저항선 |

### 2.2 이동평균 기반 종가 배팅 조건

```python
def ma_signal(df):
    """
    이동평균 기반 종가 배팅 시그널
    """
    df['ma5'] = df['close'].rolling(5).mean()
    df['ma20'] = df['close'].rolling(20).mean()
    df['ma60'] = df['close'].rolling(60).mean()

    latest = df.iloc[-1]

    signals = {
        'golden_cross_5_20': latest['ma5'] > latest['ma20'],
        'price_above_ma5': latest['close'] > latest['ma5'],
        'price_above_ma20': latest['close'] > latest['ma20'],
        'price_above_ma60': latest['close'] > latest['ma60'],
        'ma_alignment': latest['ma5'] > latest['ma20'] > latest['ma60'],  # 정배열
    }

    # 종합 점수 (0~5)
    score = sum(signals.values())

    # 종가 배팅 시그널 해석
    if score >= 4:
        return "STRONG_BUY", score, signals
    elif score >= 3:
        return "BUY", score, signals
    elif score <= 1:
        return "AVOID", score, signals
    else:
        return "NEUTRAL", score, signals
```

### 2.3 이동평균 이격도
현재 가격이 이동평균에서 얼마나 떨어져 있는지 측정한다.

```python
def disparity_index(price, ma_value):
    """
    이격도(%) = (현재가 / 이동평균) × 100

    - > 105%: 과매수 (단기 조정 가능)
    - 100%: 이동평균 근처
    - < 95%: 과매도 (반등 가능)
    """
    return (price / ma_value) * 100

# 종가 배팅 활용:
# 5일 이격도 < 95% → 리버설 매수 시그널
# 5일 이격도 > 108% → 고점 경고 (모멘텀 전략 주의)
# 20일 이격도 95~105% → 안정적 추세 구간
```

---

## 3. VWAP (Volume Weighted Average Price)

### 3.1 개념
VWAP는 **거래량 가중 평균 가격**으로, 기관투자자가 매매 성과를 측정하는 핵심 지표이다.

```python
def calculate_vwap(intraday_df):
    """
    VWAP = Σ(가격 × 거래량) / Σ(거래량)

    - intraday_df: 분봉 데이터 (columns: close, high, low, volume)
    """
    typical_price = (intraday_df['high'] + intraday_df['low'] + intraday_df['close']) / 3
    vwap = (typical_price * intraday_df['volume']).cumsum() / intraday_df['volume'].cumsum()
    return vwap
```

### 3.2 VWAP 기반 종가 배팅

```python
def vwap_closing_signal(current_price, vwap_value, volume_ratio):
    """
    VWAP 기반 종가 배팅 시그널

    시나리오 1: 가격 > VWAP + 거래량 증가 → 강세 (모멘텀 매수)
    시나리오 2: 가격 < VWAP + 거래량 증가 → 약세 (리버설 검토)
    시나리오 3: 가격 ≈ VWAP → 방향성 부재 (관망)
    """
    vwap_diff = (current_price - vwap_value) / vwap_value * 100

    if vwap_diff > 1.0 and volume_ratio > 1.5:
        return "MOMENTUM_BUY"  # VWAP 위에서 거래량 동반 상승
    elif vwap_diff < -1.0 and volume_ratio > 1.5:
        return "REVERSAL_CANDIDATE"  # VWAP 아래에서 거래량 증가
    elif vwap_diff > 0.5:
        return "MILD_BULLISH"
    else:
        return "NEUTRAL"

# VWAP 활용 팁:
# - 종가가 VWAP 위에서 마감: 매수세 우위 → 다음날 갭업 확률 증가
# - 종가가 VWAP 아래에서 마감: 매도세 우위 → 다음날 갭다운 주의
# - VWAP를 지지/저항선으로 활용 가능
```

---

## 4. RSI (Relative Strength Index)

### 4.1 기본 RSI 계산

```python
def calculate_rsi(df, period=14):
    """
    RSI 계산 (Wilder 방식)
    """
    delta = df['close'].diff()
    gain = delta.where(delta > 0, 0)
    loss = (-delta).where(delta < 0, 0)

    avg_gain = gain.rolling(window=period, min_periods=period).mean()
    avg_loss = loss.rolling(window=period, min_periods=period).mean()

    # Wilder smoothing for subsequent values
    for i in range(period, len(df)):
        avg_gain.iloc[i] = (avg_gain.iloc[i-1] * (period - 1) + gain.iloc[i]) / period
        avg_loss.iloc[i] = (avg_loss.iloc[i-1] * (period - 1) + loss.iloc[i]) / period

    rs = avg_gain / avg_loss
    rsi = 100 - (100 / (1 + rs))
    return rsi
```

### 4.2 종가 배팅용 RSI 설정

| 전략 | RSI 설정 | 진입 조건 |
|------|----------|-----------|
| 모멘텀 매수 | RSI(14) | 50 < RSI < 70 (상승 구간) |
| 리버설 매수 | RSI(14) | RSI < 30 (과매도) |
| 과매수 회피 | RSI(14) | RSI > 75 → 매수 금지 |
| 단기 RSI | RSI(5) | RSI(5) < 20 → 강한 리버설 시그널 |

```python
def rsi_closing_signal(rsi_14, rsi_5, strategy="momentum"):
    """
    종가 배팅용 RSI 시그널
    """
    if strategy == "momentum":
        if 50 < rsi_14 < 70 and rsi_5 > 40:
            return "BUY"
        elif rsi_14 > 75:
            return "OVERBOUGHT_AVOID"
    elif strategy == "reversal":
        if rsi_14 < 30 and rsi_5 < 20:
            return "STRONG_REVERSAL_BUY"
        elif rsi_14 < 35:
            return "MILD_REVERSAL_BUY"
    return "NEUTRAL"
```

---

## 5. MACD (Moving Average Convergence Divergence)

### 5.1 기본 MACD 계산

```python
def calculate_macd(df, fast=12, slow=26, signal=9):
    """
    MACD 계산
    - MACD Line = EMA(12) - EMA(26)
    - Signal Line = EMA(9) of MACD Line
    - Histogram = MACD Line - Signal Line
    """
    ema_fast = df['close'].ewm(span=fast, adjust=False).mean()
    ema_slow = df['close'].ewm(span=slow, adjust=False).mean()
    macd_line = ema_fast - ema_slow
    signal_line = macd_line.ewm(span=signal, adjust=False).mean()
    histogram = macd_line - signal_line

    return macd_line, signal_line, histogram
```

### 5.2 종가 배팅용 MACD 시그널

```python
def macd_closing_signal(macd_line, signal_line, histogram):
    """
    MACD 기반 종가 배팅 시그널
    """
    current_macd = macd_line.iloc[-1]
    current_signal = signal_line.iloc[-1]
    current_hist = histogram.iloc[-1]
    prev_hist = histogram.iloc[-2]

    signals = {}

    # 1. MACD 골든크로스 (당일 발생 시 강한 시그널)
    if macd_line.iloc[-2] < signal_line.iloc[-2] and current_macd > current_signal:
        signals['golden_cross'] = True

    # 2. 히스토그램 방향 전환
    if prev_hist < 0 and current_hist > 0:
        signals['histogram_reversal'] = True

    # 3. 히스토그램 크기 증가 (모멘텀 가속)
    if current_hist > 0 and current_hist > prev_hist:
        signals['momentum_acceleration'] = True

    # 4. 0선 위 MACD (상승 추세)
    if current_macd > 0:
        signals['above_zero'] = True

    return signals
```

---

## 6. 볼린저밴드 (Bollinger Bands)

### 6.1 기본 계산

```python
def calculate_bollinger_bands(df, window=20, num_std=2):
    """
    볼린저밴드 계산
    - 중심선: SMA(20)
    - 상단: SMA(20) + 2 × 표준편차
    - 하단: SMA(20) - 2 × 표준편차
    """
    middle = df['close'].rolling(window=window).mean()
    std = df['close'].rolling(window=window).std()
    upper = middle + (std * num_std)
    lower = middle - (std * num_std)

    # %B (Percent B) - 밴드 내 위치
    percent_b = (df['close'] - lower) / (upper - lower)

    # 밴드폭 (Bandwidth) - 변동성 측정
    bandwidth = (upper - lower) / middle * 100

    return upper, middle, lower, percent_b, bandwidth
```

### 6.2 종가 배팅용 볼린저밴드 시그널

```python
def bb_closing_signal(price, upper, middle, lower, percent_b, bandwidth):
    """
    볼린저밴드 기반 종가 배팅 시그널
    """
    signals = {}

    # 1. 밴드 하단 이탈 → 리버설 후보
    if price < lower:
        signals['below_lower'] = True
        signals['action'] = "REVERSAL_BUY_CANDIDATE"

    # 2. 밴드 상단 근접 → 모멘텀 지속 또는 과매수
    elif price > upper * 0.99:
        signals['near_upper'] = True
        if bandwidth > 5:  # 밴드 확장 중
            signals['action'] = "MOMENTUM_CONTINUE"
        else:
            signals['action'] = "OVERBOUGHT_CAUTION"

    # 3. 밴드 수축 (Squeeze) → 큰 변동 임박
    if bandwidth < 3:  # 밴드폭 3% 미만
        signals['squeeze'] = True
        signals['action'] = "BREAKOUT_WATCH"

    # 4. %B 기반 판단
    if percent_b < 0:
        signals['oversold'] = True
    elif percent_b > 1:
        signals['overbought'] = True
    elif 0.4 < percent_b < 0.6:
        signals['neutral_zone'] = True

    return signals
```

---

## 7. 매물대(Volume Profile) 분석

### 7.1 개념
일정 기간 동안 **가격대별 거래량 분포**를 분석하여 지지/저항선을 파악한다.

```python
def volume_profile(df, bins=50):
    """
    매물대(Volume Profile) 계산

    가격을 bins개 구간으로 나누고
    각 가격대에서의 거래량을 집계
    """
    price_range = np.linspace(df['low'].min(), df['high'].max(), bins + 1)
    volume_by_price = np.zeros(bins)

    for _, row in df.iterrows():
        for i in range(bins):
            if price_range[i] <= row['close'] <= price_range[i + 1]:
                volume_by_price[i] += row['volume']
                break

    # 최대 거래량 가격대 (POC: Point of Control)
    poc_idx = np.argmax(volume_by_price)
    poc_price = (price_range[poc_idx] + price_range[poc_idx + 1]) / 2

    # Value Area (거래량 70% 집중 구간)
    total_vol = volume_by_price.sum()
    sorted_indices = np.argsort(volume_by_price)[::-1]
    cum_vol = 0
    value_area_indices = []
    for idx in sorted_indices:
        cum_vol += volume_by_price[idx]
        value_area_indices.append(idx)
        if cum_vol >= total_vol * 0.70:
            break

    va_high = price_range[max(value_area_indices) + 1]
    va_low = price_range[min(value_area_indices)]

    return {
        'poc': poc_price,
        'value_area_high': va_high,
        'value_area_low': va_low,
        'volume_by_price': volume_by_price,
        'price_range': price_range
    }

# 종가 배팅 활용:
# 종가가 POC 아래: 매수 후 POC 회귀 기대 (리버설)
# 종가가 VA High 돌파: 새로운 가격대로 이동 (모멘텀)
# 종가가 VA Low 이탈: 하방 압력 (종가 매수 회피)
```

---

## 8. 종합 지표 조합 전략

### 8.1 종가 모멘텀 전략 지표 조합

```python
def momentum_indicator_combo(df, intraday_df=None):
    """
    종가 모멘텀 전략을 위한 지표 조합

    최적 조합:
    1. 5일 이동평균 위 + RSI 50~70 + 거래량 증가
    2. MACD 히스토그램 양전환 + VWAP 위 종가
    3. 볼린저밴드 상단 근접 + 밴드 확장
    """
    latest = df.iloc[-1]

    # 지표 계산
    rsi = calculate_rsi(df, 14).iloc[-1]
    macd_line, signal_line, hist = calculate_macd(df)
    upper, middle, lower, pct_b, bw = calculate_bollinger_bands(df)
    vol_ratio = volume_ratio(df).iloc[-1]

    score = 0
    max_score = 7

    # 1. 가격 > 5일 MA
    if latest['close'] > df['close'].rolling(5).mean().iloc[-1]:
        score += 1

    # 2. RSI 50~70
    if 50 < rsi < 70:
        score += 1

    # 3. 거래량 150% 이상
    if vol_ratio > 1.5:
        score += 1

    # 4. MACD 히스토그램 양(+)
    if hist.iloc[-1] > 0:
        score += 1

    # 5. MACD 골든크로스 (최근 3일 이내)
    for i in range(-3, 0):
        if macd_line.iloc[i-1] < signal_line.iloc[i-1] and macd_line.iloc[i] > signal_line.iloc[i]:
            score += 1
            break

    # 6. 볼린저밴드 %B > 0.5
    if pct_b.iloc[-1] > 0.5:
        score += 1

    # 7. 양봉 마감
    if latest['close'] > latest['open']:
        score += 1

    return {
        'score': score,
        'max_score': max_score,
        'signal': 'BUY' if score >= 5 else 'NEUTRAL' if score >= 3 else 'AVOID',
        'details': {
            'rsi': rsi,
            'macd_hist': hist.iloc[-1],
            'volume_ratio': vol_ratio,
            'bb_percent_b': pct_b.iloc[-1],
        }
    }
```

### 8.2 종가 리버설 전략 지표 조합

```python
def reversal_indicator_combo(df):
    """
    종가 리버설 전략을 위한 지표 조합

    최적 조합:
    1. RSI < 30 + 볼린저밴드 하단 이탈
    2. 거래량 급증 + OBV 다이버전스
    3. 5일 이격도 < 95%
    """
    latest = df.iloc[-1]

    rsi = calculate_rsi(df, 14).iloc[-1]
    rsi_5 = calculate_rsi(df, 5).iloc[-1]
    upper, middle, lower, pct_b, bw = calculate_bollinger_bands(df)
    vol_ratio = volume_ratio(df).iloc[-1]

    # 이격도
    ma5 = df['close'].rolling(5).mean().iloc[-1]
    disparity = (latest['close'] / ma5) * 100

    score = 0
    max_score = 6

    # 1. RSI(14) < 30
    if rsi < 30:
        score += 1

    # 2. RSI(5) < 20
    if rsi_5 < 20:
        score += 1

    # 3. 볼린저밴드 하단 이탈
    if latest['close'] < lower.iloc[-1]:
        score += 1

    # 4. 거래량 급증 (매도 클라이맥스 가능성)
    if vol_ratio > 2.0:
        score += 1

    # 5. 5일 이격도 < 95%
    if disparity < 95:
        score += 1

    # 6. 당일 하락률 -3% ~ -10%
    daily_return = (latest['close'] - df['close'].iloc[-2]) / df['close'].iloc[-2] * 100
    if -10 < daily_return < -3:
        score += 1

    return {
        'score': score,
        'max_score': max_score,
        'signal': 'BUY' if score >= 4 else 'NEUTRAL' if score >= 2 else 'AVOID',
        'details': {
            'rsi_14': rsi,
            'rsi_5': rsi_5,
            'disparity_5': disparity,
            'volume_ratio': vol_ratio,
            'daily_return': daily_return,
        }
    }
```

---

## 9. 한국 시장에 적합한 지표 설정값

### 권장 파라미터

| 지표 | 글로벌 기본값 | 한국 시장 권장값 | 비고 |
|------|---------------|-------------------|------|
| RSI 기간 | 14 | 14 (동일) | 표준 설정 유지 |
| RSI 과매도 | 30 | 25~30 | 한국 시장 변동성 고려 |
| RSI 과매수 | 70 | 70~75 | 상승 모멘텀 강할 때 |
| MACD (fast) | 12 | 12 | 표준 유지 |
| MACD (slow) | 26 | 26 | 표준 유지 |
| MACD (signal) | 9 | 9 | 표준 유지 |
| BB 기간 | 20 | 20 | 표준 유지 |
| BB 표준편차 | 2.0 | 2.0~2.5 | 변동성 높은 종목은 2.5 |
| 단기 MA | 5일 | 5일 | 한국 주간 거래일 기준 |
| 중기 MA | 20일 | 20일 | 월간 거래일 기준 |
| 장기 MA | 200일 | 120일 | 한국 시장은 120일 선호 |
| 거래량 MA | 20일 | 20일 | 표준 유지 |
| VWAP | 일중 | 일중 | 분봉 데이터 필요 |

### 한국 시장 특화 지표

1. **투자자별 순매수 지표**: 외국인/기관/개인 순매수 금액
2. **프로그램 매매 수량**: 차익/비차익 프로그램 매매
3. **신용잔고 비율**: 해당 종목의 신용거래 잔고
4. **대차잔고**: 공매도를 위한 대차 잔고
5. **공매도 비율**: 일일 거래량 대비 공매도 비율

```python
# 한국 시장 특화 지표 예시
def korean_market_indicators(stock_code):
    """
    한국 시장 특화 지표 조회
    """
    indicators = {
        'foreign_net_buy': get_foreign_net_buy(stock_code),       # 외국인 순매수
        'inst_net_buy': get_institutional_net_buy(stock_code),     # 기관 순매수
        'program_buy': get_program_trading(stock_code),            # 프로그램 매매
        'credit_ratio': get_credit_ratio(stock_code),              # 신용잔고 비율
        'short_ratio': get_short_selling_ratio(stock_code),        # 공매도 비율
        'loan_balance': get_stock_loan_balance(stock_code),        # 대차잔고
    }
    return indicators
```

---

## 10. 지표 활용 시 주의사항

1. **단일 지표에 의존하지 말 것**: 최소 2~3개 지표의 교차 확인(Confirmation) 필요
2. **과최적화 주의**: 과거 데이터에 완벽하게 맞춘 지표 설정은 미래에 작동하지 않을 수 있음
3. **시장 국면 인식**: 추세장과 횡보장에서 지표의 유효성이 다름
4. **시간 프레임 일관성**: 일봉 기반 지표와 분봉 기반 지표를 혼용할 때 주의
5. **지표 후행성**: 대부분의 기술적 지표는 후행 지표이므로 선행 시그널로 과신하지 말 것
