# 한국 주식시장(KOSPI/KOSDAQ) 종가 배팅 특수성

## 1. 한국 시장 거래 시간 구조

### 1.1 일반 거래 시간

| 시간 | 구분 | 매매 방식 |
|------|------|-----------|
| 08:30~09:00 | 장 개시 전 동시호가 | 단일가매매 |
| 09:00~15:20 | 정규 거래 시간 | 접속매매(연속매매) |
| 15:20~15:30 | 장 마감 동시호가 | 단일가매매 |
| 15:40~16:00 | 시간외 종가매매 | 종가 기준 매매 |
| 16:00~18:00 | 시간외 단일가매매 | 10분 단위 단일가 |

### 1.2 종가 배팅 핵심 시간대

```
종가 배팅 타임라인 (한국 시장)

14:00  ┃ 분석 시작: 당일 시장 흐름, 종목별 수급 분석
       ┃
14:30  ┃ 종목 선정: 1차 후보군 선별
       ┃
14:50  ┃ 최종 선정: 최종 종목 확정, 주문 준비
       ┃
15:00  ┃ 주문 진입: 접속매매 시간에 지정가 주문
       ┃
15:20  ┃ 동시호가 시작: 예상 체결가 모니터링
       ┃    - 주문 수정/취소 가능
       ┃    - 예상 체결가 변동 관찰
       ┃
15:30  ┃ 종가 확정: 동시호가 체결
       ┃
15:40  ┃ 확인: 체결 결과 확인, 미체결 주문 처리
       ┃
※ 다음 거래일 09:00에 매도 주문 또는 사전 예약 주문 설정
```

---

## 2. 동시호가 시간(15:20~15:30) 활용법

### 2.1 동시호가 기본 원리

한국 시장의 종가는 **장 마감 동시호가(15:20~15:30)**를 통해 결정된다.

```
동시호가 특징:
1. 10분간 주문 접수 (신규 주문, 정정, 취소 모두 가능)
2. 예상 체결가가 실시간으로 공개 (HTS/MTS에서 확인)
3. 15:30 정각에 일괄 체결 (단일가매매)
4. 가격 우선 → 시간 우선 원칙 적용
5. 모든 주문은 15:30에 동시에 체결되므로 시간 우선은 무의미
```

### 2.2 동시호가 활용 전략

#### 전략 A: 예상 체결가 추적 매매

```python
def auction_price_tracking(stock, target_condition="gap_up"):
    """
    동시호가 예상 체결가를 추적하며 매매 결정

    15:20~15:28까지 예상가 변동을 관찰하고
    15:28~15:30 사이에 최종 주문 결정
    """
    # 15:20 예상 체결가 기록
    initial_expected = get_expected_price(stock, "15:20")
    # 현재가(접속매매 종료 직전 가격)
    last_traded = get_price_at(stock, "15:19:59")

    # 예상가 변동 추적 (15:20~15:28)
    expected_prices = []
    for minute in range(20, 29):
        expected = get_expected_price(stock, f"15:{minute}")
        expected_prices.append(expected)

    # 추세 분석
    trend = analyze_trend(expected_prices)

    if target_condition == "gap_up":
        # 예상가가 지속적으로 상승하면 매수
        if trend == "rising" and expected_prices[-1] > last_traded * 1.005:
            return "BUY", expected_prices[-1]

    elif target_condition == "reversal":
        # 예상가가 급락 후 안정화되면 매수
        if trend == "stabilizing_after_drop" and expected_prices[-1] < last_traded * 0.99:
            return "BUY", expected_prices[-1]

    return "SKIP", None
```

#### 전략 B: 대량 주문 감지

```python
def detect_large_orders(stock):
    """
    동시호가에서 대량 주문 유입 감지

    기관/외국인의 대량 주문이 유입되면
    해당 방향으로 편승
    """
    # 호가창 분석
    bid_volume = get_total_bid_volume(stock)   # 매수 호가 잔량
    ask_volume = get_total_ask_volume(stock)   # 매도 호가 잔량

    # 매수/매도 불균형
    imbalance = (bid_volume - ask_volume) / (bid_volume + ask_volume)

    if imbalance > 0.3:  # 매수 잔량이 30% 이상 우세
        return "BUY_SIGNAL", imbalance
    elif imbalance < -0.3:  # 매도 잔량이 30% 이상 우세
        return "SELL_SIGNAL", imbalance
    else:
        return "NEUTRAL", imbalance
```

### 2.3 동시호가 주의사항

```
⚠️ 동시호가 주의사항:

1. 허수 주문 (Spoofing)
   - 대량 매수/매도 주문을 넣어 예상가를 조작한 뒤 체결 직전 취소
   - 15:29~15:30에 대량 취소가 발생하면 허수 주문 가능성
   - 대응: 마지막 1분의 급격한 예상가 변동은 경계

2. 체결 불확실성
   - 시장가 주문도 가격 제한 내에서만 체결
   - 수량이 부족하면 부분 체결 가능
   - 대응: 지정가를 예상 체결가보다 약간 유리하게 설정

3. 주문 수정 시간
   - 15:30 직전 주문 수정이 접수되지 않을 수 있음
   - 대응: 최소 15:29:30 이전에 최종 주문 확정

4. 동시호가 체결 후 가격 변동
   - 시간외 거래에서 가격이 추가 변동할 수 있음
   - 대응: 시간외 거래 동향도 참고
```

---

## 3. VI(Volatility Interruption) 제도 영향

### 3.1 VI 제도 개요

VI(변동성 완화장치)는 **주가가 급격하게 변동할 때 일시적으로 매매를 중단**하는 제도이다.

```
VI 발동 조건:

정적 VI (Static VI):
- 전일 종가 대비 ±10% 이상 변동 시 발동 (KOSPI200)
- 전일 종가 대비 ±10% 이상 변동 시 발동 (KOSDAQ150)
- 기타 종목: 전일 종가 대비 ±15% 이상

동적 VI (Dynamic VI):
- 직전 체결가 대비 ±3~6% 이상 변동 시 발동
- 종목별, 가격대별 발동 기준 상이

VI 발동 시:
1. 2분간 단일가매매 전환
2. 냉각 기간 후 접속매매 재개
3. 하루 최대 발동 횟수 제한 없음
```

### 3.2 VI가 종가 배팅에 미치는 영향

```python
def vi_impact_analysis():
    """
    VI 제도가 종가 배팅에 미치는 영향
    """
    impacts = {
        '장점': [
            '급락 시 추가 하락 제한 → 리버설 전략 안정성 증가',
            '비정상적 가격 변동 방지 → 종가 왜곡 감소',
            '냉각 기간 동안 합리적 가격 형성 기회',
        ],
        '단점': [
            '급등 모멘텀 전략 시 VI 발동으로 매수 기회 상실',
            'VI 발동 종목의 동시호가 진입이 어려울 수 있음',
            'VI 해제 후 가격 급변동 가능성',
        ],
        '대응_전략': [
            'VI 발동 이력이 있는 종목은 종가 배팅 대상에서 제외',
            '정적 VI 근처 가격대의 종목은 신중하게 접근',
            'VI 발동 빈도가 높은 종목 = 변동성 과다 → 포지션 축소',
        ]
    }
    return impacts
```

### 3.3 VI 회피 필터

```python
def vi_filter(stock, daily_data):
    """
    VI 발동 가능성을 사전 체크하여 리스크 관리
    """
    prev_close = daily_data['close'].iloc[-2]
    current_price = daily_data['close'].iloc[-1]
    change_pct = (current_price - prev_close) / prev_close * 100

    # 정적 VI 기준 (KOSPI200 기준 ±10%)
    static_vi_threshold = 10.0

    # 현재 가격이 VI 발동 기준의 80% 이상에 도달했으면 경고
    if abs(change_pct) > static_vi_threshold * 0.8:
        return {
            'warning': True,
            'message': f'VI 발동 근접 ({change_pct:.1f}%, 기준: ±{static_vi_threshold}%)',
            'recommendation': 'AVOID',
        }

    # 당일 VI 발동 이력 확인
    if has_vi_triggered_today(stock):
        return {
            'warning': True,
            'message': '당일 VI 발동 이력 있음',
            'recommendation': 'CAUTION',
        }

    return {'warning': False, 'recommendation': 'OK'}
```

---

## 4. 투자자별 매매 패턴 분석

### 4.1 외국인 투자자

```
외국인 매매 패턴:

시간대별 특징:
- 09:00~10:00: 전일 미국/유럽 시장 반영, 대규모 주문 집중
- 10:00~14:00: 알고리즘 트레이딩 중심
- 14:00~15:30: MSCI 등 글로벌 지수 리밸런싱 관련 주문

종가 배팅 활용:
- 외국인 장 마감 시간대 순매수 → 다음날 갭업 확률 증가
- 외국인 연속 순매수 종목 → 모멘텀 지속 가능성
- 외국인 대량 순매도 종목 → 추가 하락 주의 (리버설 신중)
```

```python
def foreign_investor_signal(stock, days=5):
    """
    외국인 투자자 매매 신호 분석
    """
    # 최근 5일간 외국인 순매수 추이
    foreign_net_buys = get_foreign_net_buy_history(stock, days)

    # 연속 순매수 일수
    consecutive_buys = 0
    for nb in reversed(foreign_net_buys):
        if nb > 0:
            consecutive_buys += 1
        else:
            break

    # 장 마감 시간대(14:00~15:30) 외국인 순매수
    closing_net_buy = get_foreign_closing_net_buy(stock)

    signal = {
        'consecutive_buy_days': consecutive_buys,
        'today_closing_net_buy': closing_net_buy,
        'total_5day_net_buy': sum(foreign_net_buys),
    }

    if consecutive_buys >= 3 and closing_net_buy > 0:
        signal['action'] = 'STRONG_BUY'
    elif consecutive_buys >= 2:
        signal['action'] = 'BUY'
    elif consecutive_buys == 0 and closing_net_buy < 0:
        signal['action'] = 'CAUTION'
    else:
        signal['action'] = 'NEUTRAL'

    return signal
```

### 4.2 기관투자자

```
기관투자자 매매 패턴:

유형별 특징:
- 투신(자산운용사): 펀드 설정/환매에 따른 매매 → 종가 매매 비중 높음
- 연기금: 장기 투자, 종가 기반 벤치마크 매칭
- 보험: 포트폴리오 리밸런싱, 분기말 집중
- 은행: 제한적 자기자본 투자

종가 배팅 활용:
- 기관 종가 순매수 급증 → 펀드 설정 가능성 (추가 매수 예상)
- 기관 프로그램 매수 → 차익거래/비차익거래 구분 필요
- 월말/분기말 기관 매매 집중 → 윈도우 드레싱 효과
```

### 4.3 개인투자자

```
개인투자자 매매 패턴:

특징:
- 09:00~09:30: 가장 활발한 매매 (감정적 매매 경향)
- 점심시간: 거래량 감소
- 14:00~15:30: 종가 배팅 참여 증가

역발상 활용:
- 개인 대량 순매수 종목 → 단기 고점 가능성 (역지표)
- 개인 대량 순매도 종목 → 기관/외국인 매집 가능성
- 개인 매매 비중이 높은 종목 → 변동성 높음, 주의 필요

※ 개인투자자 매매는 종종 역지표로 활용됨
  (개인이 많이 사면 하락, 많이 팔면 상승하는 경향)
```

### 4.4 투자자별 복합 분석

```python
def investor_composite_signal(stock):
    """
    투자자별 매매를 종합 분석하여 시그널 도출

    최적 시나리오: 외국인 + 기관 순매수 + 개인 순매도
    최악 시나리오: 외국인 + 기관 순매도 + 개인 순매수
    """
    foreign = get_foreign_net_buy(stock)
    institution = get_institutional_net_buy(stock)
    individual = get_individual_net_buy(stock)

    # 스마트머니 (외국인 + 기관) vs 개인
    smart_money = foreign + institution
    retail = individual

    if smart_money > 0 and retail < 0:
        return "STRONG_BUY"  # 스마트머니 매수, 개인 매도
    elif smart_money > 0 and retail > 0:
        return "MILD_BUY"   # 모두 매수 (과열 주의)
    elif smart_money < 0 and retail > 0:
        return "AVOID"      # 스마트머니 매도, 개인 매수 (위험)
    elif smart_money < 0 and retail < 0:
        return "NEUTRAL"    # 모두 매도 (공포 국면)
    else:
        return "NEUTRAL"
```

---

## 5. 신용거래/대차잔고 활용

### 5.1 신용잔고 분석

```python
def credit_balance_signal(stock):
    """
    신용잔고 분석

    신용잔고 = 신용으로 주식을 매수한 잔고
    - 신용잔고 급증 → 개인투자자 레버리지 매수 증가 → 반대매매 리스크
    - 신용잔고 비율이 높은 종목 → 변동성 확대 가능
    """
    credit_balance = get_credit_balance(stock)
    credit_ratio = get_credit_ratio(stock)  # 신용잔고 / 상장주식수

    # 신용잔고 변동 추이
    credit_change_5d = get_credit_change(stock, days=5)  # 5일간 변동

    signals = {}

    # 신용잔고 비율 경고
    if credit_ratio > 5.0:  # 5% 이상
        signals['high_credit'] = {
            'warning': True,
            'message': f'신용잔고 비율 높음: {credit_ratio:.1f}%',
            'risk': '반대매매 리스크 증가',
        }

    # 신용잔고 급증 경고
    if credit_change_5d > 20:  # 5일간 20% 이상 증가
        signals['credit_surge'] = {
            'warning': True,
            'message': f'신용잔고 5일간 {credit_change_5d:.0f}% 급증',
            'risk': '개인 과열 매수, 조정 가능성',
        }

    # 신용 만기일 접근 (보통 90일, 120일, 180일)
    signals['margin_call_risk'] = check_margin_call_dates(stock)

    return signals
```

### 5.2 대차잔고(공매도) 분석

```python
def short_selling_signal(stock):
    """
    대차잔고 및 공매도 분석

    대차잔고 = 공매도를 위해 빌린 주식 잔고
    공매도 비율 = 당일 공매도 거래량 / 총 거래량

    ※ 한국 시장 공매도 규제 현황 (2024년 기준):
    - 개인투자자 공매도 금지 (기관/외국인만 가능)
    - 2023년 11월~ 전면 금지 후 단계적 재개 예정
    - 무차입 공매도(Naked Short Selling) 금지
    """
    short_balance = get_short_balance(stock)
    short_ratio = get_short_ratio(stock)  # 대차잔고 / 상장주식수
    daily_short_ratio = get_daily_short_volume_ratio(stock)

    signals = {}

    # 대차잔고 비율이 높은 종목
    if short_ratio > 3.0:
        signals['high_short_interest'] = {
            'message': f'대차잔고 비율: {short_ratio:.1f}%',
            'implication': '숏스퀴즈 가능성 (급등 가능)',
        }

    # 대차잔고 감소 추세 (숏커버링)
    short_change_5d = get_short_balance_change(stock, days=5)
    if short_change_5d < -10:
        signals['short_covering'] = {
            'message': f'대차잔고 5일간 {abs(short_change_5d):.0f}% 감소',
            'implication': '숏커버링 진행 중 → 매수 시그널',
        }

    return signals
```

---

## 6. 한국 시장 거래 수수료 및 세금 구조

### 6.1 상세 비용 구조

```
한국 주식 거래 비용 구조 (2024년 기준):

┌─────────────────────────────────────────────────────────┐
│                      매수 시                              │
├─────────────────────────────────────────────────────────┤
│ 증권사 수수료    : 0.015% ~ 0.50% (증권사별 상이)         │
│ 유관기관 수수료   : 약 0.004%                             │
│                                                          │
│ 총 매수 비용     : 약 0.02% ~ 0.50%                      │
├─────────────────────────────────────────────────────────┤
│                      매도 시                              │
├─────────────────────────────────────────────────────────┤
│ 증권사 수수료    : 0.015% ~ 0.50%                        │
│ 유관기관 수수료   : 약 0.004%                             │
│ 증권거래세       :                                       │
│   - KOSPI       : 0.03% (거래세) + 0.15% (농특세) = 0.18%│
│   - KOSDAQ      : 0.18% (거래세만)                       │
│   - K-OTC       : 0.18%                                 │
│   - ETF         : 면제                                   │
│                                                          │
│ 총 매도 비용     : 약 0.20% ~ 0.68%                      │
├─────────────────────────────────────────────────────────┤
│               왕복 비용 합계                              │
├─────────────────────────────────────────────────────────┤
│ 최소 (온라인)    : 약 0.22%                              │
│ 일반             : 약 0.40%                              │
│ 최대 (오프라인)  : 약 1.0% 이상                          │
│ ETF 최소         : 약 0.04% (수수료만)                   │
└─────────────────────────────────────────────────────────┘

※ 양도소득세 (2024년 기준):
- 대주주: 양도차익의 20% (3억 초과 시 25%)
- 소액주주: 비과세 (코스피), 비과세 (코스닥)
- 2025년~ 금융투자소득세 도입 예정이었으나 유예
```

### 6.2 수수료 비교 (주요 증권사)

| 증권사 | 온라인 수수료 | 모바일 수수료 | 비고 |
|--------|---------------|---------------|------|
| 키움증권 | 0.015% | 0.015% | 최저 수수료 |
| NH투자증권(나무) | 0.01~0.03% | 0.01~0.03% | 이벤트별 상이 |
| 삼성증권 | 0.05~0.10% | 0.03~0.05% | |
| 미래에셋증권 | 0.03~0.05% | 0.02~0.03% | |
| 한국투자증권 | 0.05~0.10% | 0.03~0.05% | |
| 토스증권 | 무료 이벤트 | 무료 이벤트 | 한시적 |
| 카카오페이증권 | 0.015% | 0.015% | |

> **종가 배팅 추천**: 수수료가 가장 낮은 증권사 사용 (키움, 카카오페이 등)

### 6.3 비용 최적화 전략

```python
def calculate_net_return(gross_return_pct, buy_commission=0.00015,
                         sell_commission=0.00015, transaction_tax=0.0018):
    """
    거래 비용 차감 후 순수익률 계산

    Parameters:
    - gross_return_pct: 명목 수익률 (예: 0.01 = 1%)
    - buy_commission: 매수 수수료 (예: 0.015%)
    - sell_commission: 매도 수수료 (예: 0.015%)
    - transaction_tax: 증권거래세 (예: 0.18%)
    """
    total_cost = buy_commission + sell_commission + transaction_tax
    net_return = gross_return_pct - total_cost

    return {
        'gross_return': gross_return_pct * 100,
        'total_cost': total_cost * 100,
        'net_return': net_return * 100,
        'cost_ratio': (total_cost / gross_return_pct * 100) if gross_return_pct > 0 else float('inf'),
    }

# 예시: 명목 수익률 0.5%일 때
result = calculate_net_return(0.005)
# gross_return: 0.50%
# total_cost: 0.21%
# net_return: 0.29%
# cost_ratio: 42% ← 수익의 42%가 비용!
```

---

## 7. 한국 시장 특수 이벤트

### 7.1 선물/옵션 만기일 (매월 둘째 주 목요일)

```
선물/옵션 만기일 영향:

- 만기일에 프로그램 매매가 대폭 증가
- 종가에 대규모 프로그램 주문 집중
- 종가 왜곡 가능성 높음
- 만기 주 수요일~목요일: 변동성 확대

종가 배팅 대응:
→ 만기일 당일: 종가 배팅 회피 또는 포지션 축소
→ 만기 주간: 프로그램 매매 방향 확인 후 편승
→ 쿼드러플 위칭데이 (3,6,9,12월): 특히 주의
```

### 7.2 MSCI/FTSE 리밸런싱

```
글로벌 지수 리밸런싱 영향:

MSCI:
- 분기별 리뷰 (2, 5, 8, 11월)
- 반기별 리밸런싱 (5, 11월)
- 편입/제외 종목의 종가에 대규모 수급 발생

FTSE:
- 분기별 리뷰 (3, 6, 9, 12월)

종가 배팅 활용:
→ 리밸런싱 편입 예상 종목: 종가 매수 기회
→ 리밸런싱 제외 예상 종목: 종가 매도 압력 회피
→ 리밸런싱 당일: 종가 직전 대규모 매수/매도 발생
```

### 7.3 배당 기준일

```
배당 관련 종가 배팅:

배당 기준일 전:
- 배당 수취를 위한 매수세 증가
- 종가가 상대적으로 높게 형성되는 경향

배당 기준일 당일:
- 배당 수취 목적의 마지막 매수 기회
- 종가에 매수 집중

배당 기준일 다음 날 (배당락):
- 배당금만큼 주가 조정 (갭다운)
- 배당락 매수 전략 가능

연말 배당:
- 12월 마지막 거래일 전 2~3일: 배당 매수세 극대화
- 고배당주 종가 배팅 기회
```

---

## 8. 한국 시장 종가 배팅 실전 팁

### 8.1 시간외 거래 활용

```python
def after_hours_analysis(stock):
    """
    시간외 거래 분석을 통한 다음날 예측

    시간외 종가매매 (15:40~16:00):
    - 당일 종가로 매매 → 종가 매수 대안으로 활용 가능
    - 체결 가능 여부 확인 필요

    시간외 단일가매매 (16:00~18:00):
    - 10분 단위 단일가 체결
    - 종가 대비 ±10% 범위 내에서 거래
    - 거래량 매우 적음 → 유동성 리스크
    """
    # 시간외 거래 동향
    after_hours_price = get_after_hours_price(stock)
    closing_price = get_closing_price(stock)

    if after_hours_price:
        change = (after_hours_price - closing_price) / closing_price * 100
        if change > 1:
            return "POSITIVE_AFTER_HOURS", change
        elif change < -1:
            return "NEGATIVE_AFTER_HOURS", change

    return "NO_SIGNIFICANT_CHANGE", 0
```

### 8.2 프로그램 매매 분석

```
프로그램 매매 유형:

차익거래:
- 선물과 현물 간 가격 차이를 이용
- 베이시스(선물-현물 스프레드) 변동에 따라 자동 매매
- 종가에 대량 차익거래 유입 가능

비차익거래:
- 기관의 바스켓 매매 (다수 종목 일괄 매수/매도)
- 펀드 설정/환매에 따른 프로그램 매매
- ETF 설정/환매

종가 배팅 활용:
- 프로그램 순매수 금액 확인 (HTS에서 실시간 조회)
- 비차익 순매수 증가 → 기관 자금 유입 시그널
- 차익 순매도 증가 → 베이시스 악화, 시장 약세 신호
```

### 8.3 KOSPI vs KOSDAQ 비교

| 항목 | KOSPI | KOSDAQ |
|------|-------|--------|
| 종목 특성 | 대형주 중심, 안정적 | 중소형주 중심, 변동성 높음 |
| 종가 배팅 적합성 | 갭 전략, MOC 전략 | 모멘텀 전략, 리버설 전략 |
| 외국인 영향 | 높음 | 상대적으로 낮음 |
| 유동성 | 풍부 | 종목별 편차 큼 |
| 증권거래세 | 0.03% + 0.15%(농특세) | 0.18% |
| VI 발동 빈도 | 낮음 | 높음 |
| 권장 포지션 크기 | 비교적 큰 포지션 가능 | 소규모 포지션 권장 |
| 오버나이트 리스크 | 중 | 고 |
