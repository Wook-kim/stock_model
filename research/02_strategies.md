# 종가 배팅 전략 유형

## 1. MOC(Market on Close) 주문 전략

### 개념
MOC(Market on Close) 주문은 **장 마감 시 종가로 체결되도록 하는 주문 유형**이다. 주로 기관투자자들이 사용하며, 종가를 벤치마크로 하는 펀드의 리밸런싱에 핵심적인 역할을 한다.

### 한국 시장에서의 적용
한국 시장에서는 공식적인 MOC 주문 유형이 없으므로, **동시호가 시간(15:20~15:30)에 시장가 또는 제한 호가로 주문**을 내어 종가에 체결을 노린다.

### 전략 로직
```python
# MOC 스타일 종가 매수 전략 (기본 로직)
def moc_strategy(stock, current_time, market_data):
    """
    15:20 이후 동시호가에 매수 주문 진입
    다음 거래일 09:00~09:30 사이 매도
    """
    if current_time >= "15:20":
        # 동시호가 진입 조건 확인
        if check_entry_conditions(stock, market_data):
            # 예상 체결가 근처에서 지정가 주문
            expected_price = get_expected_closing_price(stock)
            place_buy_order(stock, price=expected_price * 1.005)  # 0.5% 마진

    # 다음날 시가 매도
    if is_next_trading_day() and current_time <= "09:30":
        if has_position(stock):
            place_sell_order(stock, type="market")  # 시장가 매도
```

### 장단점
| 장점 | 단점 |
|------|------|
| 종가 근처에서 체결 보장성 높음 | 동시호가 체결 불확실성 |
| 벤치마크 추적에 유리 | 슬리피지 발생 가능 |
| 체계적 실행 가능 | 종가 왜곡 가능성 |

---

## 2. 종가 모멘텀(Closing Momentum) 전략

### 개념
장 마감 전 **강한 상승 모멘텀을 보이는 종목에 편승**하여 매수하는 전략. "강한 종목은 더 강해진다"는 모멘텀 이론에 기반한다.

### 종목 선정 기준
1. **당일 상승률**: 장 마감 30분 전 기준 +2% 이상 상승
2. **거래량 증가**: 20일 평균 대비 거래량 150% 이상
3. **체결강도**: 100 이상 (매수 체결 > 매도 체결)
4. **이동평균 위치**: 5일, 20일 이동평균 위에 위치
5. **업종 모멘텀**: 해당 업종 전체가 강세인지 확인

### 전략 로직
```python
def closing_momentum_strategy(universe, market_data):
    """
    종가 모멘텀 전략
    - 장 마감 30분 전 강한 상승 종목 필터링
    - 조건 충족 시 매수
    - 다음날 목표가/손절가 도달 시 매도
    """
    candidates = []

    for stock in universe:
        # 1. 당일 수익률 확인
        daily_return = get_daily_return(stock)
        if daily_return < 0.02:  # 2% 이상 상승
            continue

        # 2. 거래량 확인
        volume_ratio = get_volume(stock) / get_avg_volume(stock, 20)
        if volume_ratio < 1.5:  # 150% 이상
            continue

        # 3. 체결강도 확인
        bid_ask_strength = get_bid_ask_strength(stock)
        if bid_ask_strength < 100:
            continue

        # 4. 이동평균 확인
        price = get_current_price(stock)
        ma5 = get_moving_average(stock, 5)
        ma20 = get_moving_average(stock, 20)
        if price < ma5 or price < ma20:
            continue

        # 5. 점수 산출
        score = (daily_return * 0.3 +
                 volume_ratio * 0.2 +
                 bid_ask_strength / 200 * 0.2 +
                 momentum_score(stock) * 0.3)
        candidates.append((stock, score))

    # 상위 N개 종목 선정
    candidates.sort(key=lambda x: x[1], reverse=True)
    return candidates[:5]  # Top 5 선정
```

### 모멘텀 전략의 변형

#### A. 장중 모멘텀 가속 전략
- 14:00 이후 가격이 지속 상승하는 종목
- 거래량이 시간이 갈수록 증가하는 패턴
- 장 막판 "물량 공세"가 들어오는 종목

#### B. 상한가 근접 전략
- 상한가(+30%)에 가까운 종목 (25% 이상 상승)
- 다음날에도 상승 갭 가능성이 높음
- 단, 상한가 직전 매수는 리스크가 매우 높음

#### C. 52주 신고가 돌파 전략
- 장 마감 근처에서 52주 신고가를 돌파하는 종목
- 강한 매수세의 표시
- 기술적 저항선 돌파 시그널

### 매도 규칙
| 조건 | 매도 |
|------|------|
| 다음날 시가 +3% 이상 갭업 | 시가 즉시 매도 |
| 다음날 시가 -2% 이하 갭다운 | 시가 즉시 손절 |
| 다음날 장중 +5% 도달 | 목표가 도달 매도 |
| 다음날 장중 -3% 도달 | 손절가 도달 매도 |
| 매수 후 2일 경과 | 시간 손절 (무조건 청산) |

---

## 3. 종가 리버설(Mean Reversion) 전략

### 개념
**당일 과도하게 하락한 종목이 다음날 반등(평균 회귀)하는 경향**을 이용하는 전략. 공포에 의한 과매도 후 자연스러운 가격 회복을 기대한다.

### 종목 선정 기준
1. **당일 하락률**: -3% ~ -10% 하락 (너무 큰 하락은 제외)
2. **하락 원인**: 시장 전반적 하락(시스템 리스크)이 아닌 개별 종목 요인
3. **기본적 분석**: 재무 건전성이 양호한 종목 (부채비율, 영업이익 등)
4. **과매도 지표**: RSI 30 미만, 볼린저밴드 하단 이탈
5. **거래량**: 평균 이상의 거래량 (패닉셀 후 거래량 감소 확인)

### 전략 로직
```python
def closing_reversal_strategy(universe, market_data):
    """
    종가 리버설 전략
    - 과매도 종목을 종가에 매수
    - 반등 시 매도
    """
    candidates = []

    # 시장 전체 하락인지 확인 (시장 전체 하락 시 전략 비활성화)
    market_return = get_market_return("KOSPI")
    if market_return < -0.02:  # 시장이 -2% 이상 하락하면 스킵
        return []

    for stock in universe:
        daily_return = get_daily_return(stock)

        # 1. 적정 범위의 하락 (-3% ~ -10%)
        if not (-0.10 <= daily_return <= -0.03):
            continue

        # 2. 과매도 확인
        rsi = get_rsi(stock, 14)
        if rsi > 35:
            continue

        # 3. 볼린저밴드 하단 이탈
        bb_lower = get_bollinger_lower(stock, 20, 2)
        price = get_current_price(stock)
        if price > bb_lower:
            continue

        # 4. 재무 건전성 확인
        if not is_financially_sound(stock):
            continue

        # 5. 악재 뉴스 필터링 (중대한 기업 뉴스 제외)
        if has_critical_news(stock):
            continue

        # 점수 산출 (하락이 클수록, RSI가 낮을수록 높은 점수)
        score = abs(daily_return) * 0.4 + (35 - rsi) / 35 * 0.3 + volume_score(stock) * 0.3
        candidates.append((stock, score))

    candidates.sort(key=lambda x: x[1], reverse=True)
    return candidates[:3]  # Top 3 선정
```

### 리버설 전략의 핵심 필터

#### "죽은 고양이의 반등(Dead Cat Bounce)" 회피
- 대규모 악재(횡령, 분식회계, 상장폐지 사유) → 제외
- 3일 연속 하락 종목 → 신중하게 접근
- 하락 이유가 불명확한 종목 → 제외

#### 반등 확률이 높은 패턴
- 시장 전체 조정으로 인한 동반 하락 → 반등 확률 높음
- 실적 발표 후 과도한 하락 → 어닝 서프라이즈 미스 시 반등 가능
- 수급 요인(기관 대량 매도) → 일시적 수급 불균형 해소 후 반등

### 매도 규칙
| 조건 | 매도 |
|------|------|
| 매수가 대비 +2~3% 반등 | 목표가 도달 매도 |
| 매수가 대비 -3% 추가 하락 | 손절 |
| 2거래일 경과 | 시간 손절 |
| 시장 급락 시작 | 즉시 전량 매도 |

---

## 4. 갭(Gap) 전략: 종가 매수 → 다음날 시가 매도

### 개념
**종가에 매수하여 다음날 시가에 매도하는 가장 순수한 형태의 오버나이트 전략**. 오버나이트 수익률 프리미엄을 직접적으로 추구한다.

### 갭업 확률이 높은 조건
1. **종가에 거래량 급증**: 기관/외국인의 종가 매수세
2. **미국 시장 선물 상승**: 장 마감 후 미국 선물이 상승 중
3. **호재성 뉴스**: 장 마감 후 공시 또는 뉴스
4. **상승 추세 종목**: 5일, 20일 이동평균 위에서 거래

### 전략 로직
```python
def overnight_gap_strategy(universe, market_data):
    """
    오버나이트 갭 전략
    종가 매수 → 다음날 시가 매도
    """
    candidates = []

    for stock in universe:
        # 외국인/기관 종가 순매수 확인
        inst_net_buy = get_institutional_net_buy(stock, time_range="14:00-15:30")
        foreign_net_buy = get_foreign_net_buy(stock, time_range="14:00-15:30")

        # 상승 추세 확인
        price = get_current_price(stock)
        ma5 = get_moving_average(stock, 5)
        ma20 = get_moving_average(stock, 20)
        in_uptrend = price > ma5 > ma20

        # 거래량 확인
        vol_ratio = get_afternoon_volume_ratio(stock)  # 오후 거래량 비중

        if (inst_net_buy > 0 or foreign_net_buy > 0) and in_uptrend and vol_ratio > 0.4:
            score = (inst_net_buy + foreign_net_buy) * 0.4 + vol_ratio * 0.3
            if in_uptrend:
                score += 0.3
            candidates.append((stock, score))

    candidates.sort(key=lambda x: x[1], reverse=True)
    return candidates[:5]
```

### 갭 전략의 수익률 분포 (일반적)
```
수익률 분포 (갭업/갭다운 비율)

+3% 이상      ██           ~5%
+2% ~ +3%    ████          ~10%
+1% ~ +2%    ████████      ~15%
 0% ~ +1%    ████████████  ~25%  ← 가장 빈번
-1% ~  0%    ██████████    ~20%
-2% ~ -1%    ██████        ~12%
-3% 미만      ████████      ~13%

기대 수익률: 약 +0.1% ~ +0.3% (조건부 필터링 시)
```

---

## 5. 동시호가(Closing Auction) 전략

### 개념
한국 시장의 **동시호가 시간(15:20~15:30)**에 집중적으로 매매하는 전략. 동시호가의 가격 형성 메커니즘을 이해하고 활용한다.

### 동시호가의 특성
- 10분간 주문 접수, 단일가 체결
- 예상 체결가가 실시간으로 변동
- 마지막 1~2분에 대량 주문이 집중되는 경향
- **허수 주문**에 의한 예상가 왜곡 가능성

### 전략 유형

#### A. 동시호가 모멘텀
```python
def auction_momentum(stock):
    """
    동시호가 시작 시점의 예상 체결가가
    현재가 대비 상승하면 매수
    """
    current_price = get_price_at("15:19")  # 동시호가 직전 가격
    expected_close = get_expected_closing_price(stock)  # 예상 체결가

    premium = (expected_close - current_price) / current_price

    if premium > 0.005:  # 0.5% 이상 프리미엄
        # 매수 (예상 체결가 약간 위에 지정가)
        place_buy_order(stock, price=expected_close * 1.003)
        return True
    return False
```

#### B. 동시호가 리버설
```python
def auction_reversal(stock):
    """
    동시호가에서 예상 체결가가 급락하면
    과매도로 판단하고 매수
    """
    current_price = get_price_at("15:19")
    expected_close = get_expected_closing_price(stock)

    discount = (current_price - expected_close) / current_price

    if discount > 0.01:  # 1% 이상 할인
        # 급락이 일시적 수급 불균형인지 확인
        if not has_critical_news(stock):
            place_buy_order(stock, price=expected_close)
            return True
    return False
```

#### C. 동시호가 수급 분석
```
동시호가 시간대 주문 흐름 분석:

15:20  예상가: 10,000 (기준가)
15:22  예상가: 10,050 (+0.5%)  → 매수 우세
15:25  예상가: 10,100 (+1.0%)  → 매수세 강화
15:27  예상가: 10,200 (+2.0%)  → 기관 대량 매수 유입
15:29  예상가: 10,150 (+1.5%)  → 일부 차익 매물
15:30  체결:   10,180 (+1.8%)  → 종가 확정

→ 동시호가 중 예상가가 지속 상승하면 강한 매수세 시그널
→ 마지막 1분에 급변하는 경우 허수 주문 가능성 고려
```

---

## 6. 복합 전략: 다중 시그널 조합

### 개념
단일 전략이 아닌 **여러 시그널을 조합하여 높은 확률의 매매 기회를 포착**하는 전략.

### 시그널 조합 매트릭스
```python
def composite_signal(stock, market_data):
    """
    복합 시그널 기반 종가 배팅 전략
    각 시그널에 가중치를 부여하여 종합 점수 산출
    """
    signals = {}

    # 1. 모멘텀 시그널 (가중치: 25%)
    signals['momentum'] = calculate_momentum_signal(stock)

    # 2. 수급 시그널 (가중치: 30%)
    signals['supply_demand'] = calculate_supply_demand_signal(stock)

    # 3. 기술적 시그널 (가중치: 20%)
    signals['technical'] = calculate_technical_signal(stock)

    # 4. 시장 환경 시그널 (가중치: 15%)
    signals['market_regime'] = calculate_market_regime_signal(market_data)

    # 5. 이벤트 시그널 (가중치: 10%)
    signals['event'] = calculate_event_signal(stock)

    # 종합 점수 (0~100)
    weights = {'momentum': 0.25, 'supply_demand': 0.30, 'technical': 0.20,
               'market_regime': 0.15, 'event': 0.10}

    total_score = sum(signals[k] * weights[k] for k in signals)

    # 매매 결정
    if total_score >= 70:
        return "STRONG_BUY"
    elif total_score >= 55:
        return "BUY"
    elif total_score <= 30:
        return "AVOID"
    else:
        return "NEUTRAL"
```

### 시그널별 세부 기준

| 시그널 | 기준 | 점수 (0~100) |
|--------|------|---------------|
| 모멘텀 | 당일 수익률, 장 마감 30분 추세 | 0: 하락세, 100: 강한 상승세 |
| 수급 | 기관/외국인 순매수, 체결강도 | 0: 매도 우세, 100: 매수 우세 |
| 기술적 | RSI, MACD, 볼린저밴드, 이동평균 | 0: 과매도/약세, 100: 강세 |
| 시장 환경 | KOSPI 방향, 변동성, 글로벌 시장 | 0: 약세장, 100: 강세장 |
| 이벤트 | 실적 발표, 공시, 뉴스 | 0: 악재, 100: 호재 |

---

## 7. 전략별 비교 요약

| 전략 | 승률 (추정) | 평균 수익률 | 리스크 | 난이도 | 적합 시장 |
|------|-------------|-------------|--------|--------|-----------|
| MOC 주문 | 55~60% | +0.2~0.5% | 중 | 하 | 대형주 |
| 종가 모멘텀 | 50~55% | +0.5~1.5% | 고 | 중 | 강세장 |
| 종가 리버설 | 55~65% | +0.3~1.0% | 중 | 중상 | 횡보장 |
| 갭 전략 | 52~58% | +0.1~0.3% | 중 | 하 | 전 시장 |
| 동시호가 | 50~55% | +0.2~0.8% | 고 | 상 | 변동성 높은 시장 |
| 복합 전략 | 60~70% | +0.3~1.0% | 중 | 상 | 전 시장 |

> **주의**: 위 수치는 일반적인 추정치이며, 실제 성과는 시장 상황, 종목 선정, 실행 능력에 따라 크게 달라질 수 있다.

---

## 8. 전략 선택 가이드

### 초보자 추천
1. **갭 전략** (간단하고 규칙이 명확)
2. **MOC 주문 전략** (실행이 간단)

### 중급자 추천
1. **종가 모멘텀 전략** (시장 분석 능력 필요)
2. **종가 리버설 전략** (종목 분석 능력 필요)

### 고급자 추천
1. **복합 전략** (다중 시그널 분석 및 통합 능력 필요)
2. **동시호가 전략** (시장 미시구조 이해 필요)

### 시장 상황별 전략 선택
```
강세장 → 종가 모멘텀 + 갭 전략
약세장 → 종가 리버설 (선별적) + 현금 비중 확대
횡보장 → 복합 전략 + 리버설 전략
고변동성 → 전략 축소 + 포지션 사이즈 줄이기
```
