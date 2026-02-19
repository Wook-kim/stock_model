# 종가 배팅 자동화 시스템 구현 가이드

## 1. 시스템 아키텍처

### 1.1 전체 시스템 구조

```
┌─────────────────────────────────────────────────────────────────┐
│                    종가 배팅 자동화 시스템                          │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌──────────┐   ┌──────────┐   ┌──────────┐   ┌──────────┐    │
│  │ 데이터    │   │ 분석     │   │ 시그널   │   │ 실행     │    │
│  │ 수집     │──→│ 엔진     │──→│ 생성기   │──→│ 엔진     │    │
│  │ 모듈     │   │          │   │          │   │          │    │
│  └──────────┘   └──────────┘   └──────────┘   └──────────┘    │
│       │              │              │              │             │
│       ▼              ▼              ▼              ▼             │
│  ┌──────────────────────────────────────────────────────┐      │
│  │                    데이터베이스                         │      │
│  │         (SQLite / PostgreSQL / Parquet)                │      │
│  └──────────────────────────────────────────────────────┘      │
│       │              │              │              │             │
│       ▼              ▼              ▼              ▼             │
│  ┌──────────┐   ┌──────────┐   ┌──────────┐   ┌──────────┐    │
│  │ 스케줄러  │   │ 모니터링  │   │ 알림     │   │ 로깅     │    │
│  │          │   │ 대시보드  │   │ 시스템   │   │ 시스템   │    │
│  └──────────┘   └──────────┘   └──────────┘   └──────────┘    │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

### 1.2 모듈별 역할

| 모듈 | 역할 | 실행 시간 |
|------|------|-----------|
| 데이터 수집 | 일봉/실시간 시세, 투자자별 매매 | 14:00~15:30 |
| 분석 엔진 | 기술적 지표 계산, 시장 환경 분석 | 14:30~15:00 |
| 시그널 생성기 | 매수/매도 시그널 도출 | 15:00~15:20 |
| 실행 엔진 | 주문 제출, 체결 확인 | 15:20~15:30 |
| 스케줄러 | 각 모듈의 시간별 실행 관리 | 상시 |
| 모니터링 | 포트폴리오 현황, 성과 추적 | 상시 |
| 알림 시스템 | 매매 알림, 이상 상황 알림 | 이벤트 발생 시 |
| 로깅 | 매매 일지, 시스템 로그 | 상시 |

---

## 2. 프로젝트 구조

```
stock_model/
├── config/
│   ├── config.yaml            # 전략 설정 파일
│   ├── credentials.yaml       # API 키 (gitignore)
│   └── universe.yaml          # 투자 유니버스 설정
│
├── data/
│   ├── raw/                   # 원시 데이터
│   ├── processed/             # 가공 데이터
│   └── cache/                 # 캐시 데이터
│
├── src/
│   ├── __init__.py
│   ├── data/
│   │   ├── __init__.py
│   │   ├── collector.py       # 데이터 수집기
│   │   ├── processor.py       # 데이터 전처리
│   │   └── validator.py       # 데이터 검증
│   │
│   ├── analysis/
│   │   ├── __init__.py
│   │   ├── indicators.py      # 기술적 지표
│   │   ├── market_regime.py   # 시장 국면 분석
│   │   └── investor_flow.py   # 투자자 수급 분석
│   │
│   ├── strategy/
│   │   ├── __init__.py
│   │   ├── base.py            # 전략 기본 클래스
│   │   ├── momentum.py        # 모멘텀 전략
│   │   ├── reversal.py        # 리버설 전략
│   │   ├── gap.py             # 갭 전략
│   │   └── composite.py       # 복합 전략
│   │
│   ├── execution/
│   │   ├── __init__.py
│   │   ├── broker.py          # 증권사 API 래퍼
│   │   ├── order_manager.py   # 주문 관리
│   │   └── portfolio.py       # 포트폴리오 관리
│   │
│   ├── risk/
│   │   ├── __init__.py
│   │   ├── position_sizing.py # 포지션 사이징
│   │   ├── risk_manager.py    # 리스크 관리
│   │   └── drawdown.py        # 드로다운 관리
│   │
│   └── utils/
│       ├── __init__.py
│       ├── logger.py          # 로깅
│       ├── notifier.py        # 알림 (Telegram/Slack)
│       └── scheduler.py       # 스케줄러
│
├── backtest/
│   ├── __init__.py
│   ├── engine.py              # 백테스팅 엔진
│   ├── metrics.py             # 성과 지표
│   └── visualizer.py          # 시각화
│
├── notebooks/
│   ├── 01_data_exploration.ipynb
│   ├── 02_strategy_development.ipynb
│   └── 03_backtest_analysis.ipynb
│
├── tests/
│   ├── test_data.py
│   ├── test_strategy.py
│   └── test_execution.py
│
├── research/                  # 리서치 문서 (현재 디렉토리)
│   ├── 01_closing_price_betting_overview.md
│   ├── 02_strategies.md
│   └── ...
│
├── main.py                    # 메인 실행 파일
├── requirements.txt           # 의존성
└── README.md
```

---

## 3. 핵심 모듈 구현

### 3.1 설정 파일 (config.yaml)

```yaml
# config/config.yaml

# 전략 설정
strategy:
  name: "closing_composite"
  active_strategies:
    - momentum
    - reversal
    - gap

# 유니버스 설정
universe:
  market: "KOSPI"
  min_market_cap: 5000  # 억원
  min_volume: 100000    # 주
  exclude_sectors:
    - "은행"
    - "보험"
  max_stocks: 200

# 매매 설정
trading:
  max_positions: 5          # 최대 동시 보유 종목
  max_position_pct: 0.10    # 단일 종목 최대 비중 (10%)
  max_total_exposure: 0.50  # 총 투자 비중 (50%)
  commission_rate: 0.00015  # 수수료
  tax_rate: 0.0018          # 증권거래세

# 리스크 관리
risk:
  max_daily_loss: 0.02      # 일일 최대 손실 (2%)
  max_drawdown: 0.15        # 최대 MDD (15%)
  stop_loss: 0.03           # 종목별 손절 (3%)
  take_profit: 0.05         # 종목별 익절 (5%)
  time_stop_days: 2         # 시간 손절 (2일)

# 스케줄 설정
schedule:
  data_collection: "14:00"
  analysis: "14:30"
  signal_generation: "15:00"
  order_execution: "15:20"
  portfolio_check: "09:05"  # 다음날 시가 매도 확인

# 알림 설정
notification:
  telegram:
    enabled: true
    bot_token: ""  # credentials.yaml에서 로드
    chat_id: ""
  slack:
    enabled: false
    webhook_url: ""
```

### 3.2 전략 기본 클래스

```python
# src/strategy/base.py

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Optional
import pandas as pd

@dataclass
class Signal:
    """매매 시그널"""
    ticker: str
    direction: str  # "BUY" or "SELL"
    strategy: str   # 전략 이름
    score: float    # 시그널 강도 (0~100)
    entry_price: Optional[float] = None
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    reason: str = ""

class BaseStrategy(ABC):
    """전략 기본 클래스"""

    def __init__(self, config: dict):
        self.config = config
        self.name = self.__class__.__name__

    @abstractmethod
    def generate_signals(self, data: dict) -> List[Signal]:
        """
        매매 시그널 생성

        Parameters:
        - data: {ticker: DataFrame} 형태의 데이터

        Returns:
        - Signal 리스트
        """
        pass

    @abstractmethod
    def calculate_score(self, df: pd.DataFrame) -> float:
        """
        종목별 스코어 계산 (0~100)
        """
        pass

    def filter_universe(self, data: dict) -> List[str]:
        """
        기본 유니버스 필터링
        """
        valid_tickers = []
        for ticker, df in data.items():
            if len(df) < 60:  # 최소 60일 데이터 필요
                continue
            if df['거래량'].iloc[-1] < self.config.get('min_volume', 100000):
                continue
            valid_tickers.append(ticker)
        return valid_tickers
```

### 3.3 모멘텀 전략 구현

```python
# src/strategy/momentum.py

from .base import BaseStrategy, Signal
import pandas as pd
import numpy as np
from typing import List

class MomentumStrategy(BaseStrategy):
    """종가 모멘텀 전략"""

    def __init__(self, config: dict):
        super().__init__(config)
        self.min_return = config.get('min_return', 0.02)        # 최소 당일 수익률
        self.min_volume_ratio = config.get('min_volume_ratio', 1.5)  # 최소 거래량 비율
        self.rsi_range = config.get('rsi_range', (40, 70))       # RSI 범위
        self.max_signals = config.get('max_signals', 5)          # 최대 시그널 수

    def generate_signals(self, data: dict) -> List[Signal]:
        signals = []
        valid_tickers = self.filter_universe(data)

        for ticker in valid_tickers:
            df = data[ticker]
            score = self.calculate_score(df)

            if score >= 60:  # 최소 점수 기준
                latest = df.iloc[-1]
                entry_price = latest['종가']
                stop_loss = entry_price * (1 - self.config['risk']['stop_loss'])
                take_profit = entry_price * (1 + self.config['risk']['take_profit'])

                signal = Signal(
                    ticker=ticker,
                    direction="BUY",
                    strategy="momentum",
                    score=score,
                    entry_price=entry_price,
                    stop_loss=stop_loss,
                    take_profit=take_profit,
                    reason=self._get_reason(df),
                )
                signals.append(signal)

        # 점수 기준 상위 N개만 반환
        signals.sort(key=lambda s: s.score, reverse=True)
        return signals[:self.max_signals]

    def calculate_score(self, df: pd.DataFrame) -> float:
        """모멘텀 스코어 계산"""
        latest = df.iloc[-1]
        score = 0

        # 1. 당일 수익률 (25점)
        daily_return = (latest['종가'] - df['종가'].iloc[-2]) / df['종가'].iloc[-2]
        if daily_return >= self.min_return:
            score += min(25, daily_return * 500)  # 최대 25점

        # 2. 거래량 비율 (20점)
        volume_ratio = latest['거래량'] / df['거래량'].rolling(20).mean().iloc[-1]
        if volume_ratio >= self.min_volume_ratio:
            score += min(20, (volume_ratio - 1) * 20)  # 최대 20점

        # 3. RSI 위치 (15점)
        rsi = self._calculate_rsi(df, 14)
        if self.rsi_range[0] < rsi < self.rsi_range[1]:
            score += 15

        # 4. 이동평균 정배열 (15점)
        ma5 = df['종가'].rolling(5).mean().iloc[-1]
        ma20 = df['종가'].rolling(20).mean().iloc[-1]
        ma60 = df['종가'].rolling(60).mean().iloc[-1]
        if latest['종가'] > ma5 > ma20 > ma60:
            score += 15
        elif latest['종가'] > ma5 > ma20:
            score += 10
        elif latest['종가'] > ma5:
            score += 5

        # 5. 양봉 마감 (10점)
        if latest['종가'] > latest['시가']:
            score += 10

        # 6. 스마트머니 순매수 (15점)
        if 'smart_money' in df.columns and latest['smart_money'] > 0:
            score += 15
        elif '외국인합계' in df.columns and latest['외국인합계'] > 0:
            score += 10

        return min(100, score)

    def _calculate_rsi(self, df, period=14):
        delta = df['종가'].diff()
        gain = delta.where(delta > 0, 0).rolling(period).mean()
        loss = (-delta).where(delta < 0, 0).rolling(period).mean()
        rs = gain / loss
        rsi = 100 - (100 / (1 + rs))
        return rsi.iloc[-1]

    def _get_reason(self, df):
        latest = df.iloc[-1]
        daily_return = (latest['종가'] - df['종가'].iloc[-2]) / df['종가'].iloc[-2]
        vol_ratio = latest['거래량'] / df['거래량'].rolling(20).mean().iloc[-1]
        return f"수익률 {daily_return*100:.1f}%, 거래량비 {vol_ratio:.1f}x"
```

### 3.4 주문 관리자

```python
# src/execution/order_manager.py

from dataclasses import dataclass, field
from typing import List, Dict, Optional
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

@dataclass
class Order:
    """주문 정보"""
    ticker: str
    direction: str      # "BUY" or "SELL"
    quantity: int
    price: float
    order_type: str     # "limit", "market"
    strategy: str
    status: str = "pending"  # pending, submitted, filled, cancelled, rejected
    order_id: Optional[str] = None
    filled_price: Optional[float] = None
    filled_time: Optional[datetime] = None
    created_at: datetime = field(default_factory=datetime.now)

class OrderManager:
    """주문 관리자"""

    def __init__(self, broker, config):
        self.broker = broker
        self.config = config
        self.pending_orders: List[Order] = []
        self.filled_orders: List[Order] = []
        self.cancelled_orders: List[Order] = []

    def create_buy_order(self, signal, quantity, price=None):
        """
        매수 주문 생성

        Parameters:
        - signal: Signal 객체
        - quantity: 주문 수량
        - price: 주문 가격 (None이면 시장가)
        """
        order = Order(
            ticker=signal.ticker,
            direction="BUY",
            quantity=quantity,
            price=price or signal.entry_price,
            order_type="limit" if price else "market",
            strategy=signal.strategy,
        )
        self.pending_orders.append(order)
        logger.info(f"매수 주문 생성: {order.ticker} {order.quantity}주 @{order.price}")
        return order

    def create_sell_order(self, ticker, quantity, price=None, reason=""):
        """매도 주문 생성"""
        order = Order(
            ticker=ticker,
            direction="SELL",
            quantity=quantity,
            price=price or 0,
            order_type="limit" if price else "market",
            strategy=reason,
        )
        self.pending_orders.append(order)
        logger.info(f"매도 주문 생성: {order.ticker} {order.quantity}주 @{order.price} ({reason})")
        return order

    def submit_all_pending(self):
        """대기 중인 모든 주문 제출"""
        for order in self.pending_orders:
            try:
                if order.direction == "BUY":
                    result = self.broker.place_buy_order(
                        order.ticker, order.quantity, order.price, order.order_type
                    )
                else:
                    result = self.broker.place_sell_order(
                        order.ticker, order.quantity, order.price, order.order_type
                    )

                order.order_id = result.get('order_id')
                order.status = "submitted"
                logger.info(f"주문 제출 완료: {order.ticker} (ID: {order.order_id})")

            except Exception as e:
                order.status = "rejected"
                logger.error(f"주문 제출 실패: {order.ticker} - {e}")

        # 제출된 주문을 대기 목록에서 제거
        submitted = [o for o in self.pending_orders if o.status == "submitted"]
        self.pending_orders = [o for o in self.pending_orders if o.status != "submitted"]

        return submitted

    def check_fills(self):
        """체결 확인"""
        for order in self.pending_orders:
            if order.status == "submitted":
                result = self.broker.check_order_status(order.order_id)
                if result['status'] == 'filled':
                    order.status = "filled"
                    order.filled_price = result['filled_price']
                    order.filled_time = datetime.now()
                    self.filled_orders.append(order)
                    logger.info(
                        f"체결 완료: {order.ticker} {order.quantity}주 @{order.filled_price}"
                    )

    def cancel_all_pending(self):
        """미체결 주문 전량 취소"""
        for order in self.pending_orders:
            if order.status == "submitted":
                self.broker.cancel_order(order.order_id)
                order.status = "cancelled"
                self.cancelled_orders.append(order)
                logger.info(f"주문 취소: {order.ticker} (ID: {order.order_id})")
```

### 3.5 포트폴리오 관리자

```python
# src/execution/portfolio.py

from dataclasses import dataclass, field
from typing import Dict, Optional
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

@dataclass
class Position:
    """포지션 정보"""
    ticker: str
    quantity: int
    entry_price: float
    entry_date: datetime
    strategy: str
    stop_loss: float
    take_profit: float
    current_price: Optional[float] = None

    @property
    def market_value(self):
        price = self.current_price or self.entry_price
        return price * self.quantity

    @property
    def unrealized_pnl(self):
        if self.current_price is None:
            return 0
        return (self.current_price - self.entry_price) * self.quantity

    @property
    def unrealized_pnl_pct(self):
        if self.current_price is None:
            return 0
        return (self.current_price - self.entry_price) / self.entry_price

class PortfolioManager:
    """포트폴리오 관리자"""

    def __init__(self, config, initial_capital=100_000_000):
        self.config = config
        self.initial_capital = initial_capital
        self.cash = initial_capital
        self.positions: Dict[str, Position] = {}
        self.trade_history = []

    @property
    def total_value(self):
        """총 포트폴리오 가치"""
        position_value = sum(p.market_value for p in self.positions.values())
        return self.cash + position_value

    @property
    def total_exposure(self):
        """총 투자 비중"""
        position_value = sum(p.market_value for p in self.positions.values())
        return position_value / self.total_value

    def add_position(self, ticker, quantity, price, strategy, stop_loss, take_profit):
        """포지션 추가"""
        cost = price * quantity
        if cost > self.cash:
            logger.warning(f"잔고 부족: 필요 {cost:,.0f}원, 잔고 {self.cash:,.0f}원")
            return False

        self.cash -= cost
        self.positions[ticker] = Position(
            ticker=ticker,
            quantity=quantity,
            entry_price=price,
            entry_date=datetime.now(),
            strategy=strategy,
            stop_loss=stop_loss,
            take_profit=take_profit,
            current_price=price,
        )
        logger.info(f"포지션 추가: {ticker} {quantity}주 @{price:,.0f}")
        return True

    def close_position(self, ticker, price, reason=""):
        """포지션 청산"""
        if ticker not in self.positions:
            logger.warning(f"포지션 없음: {ticker}")
            return False

        position = self.positions[ticker]
        proceeds = price * position.quantity

        # 거래 비용 차감
        commission = proceeds * self.config['trading']['commission_rate']
        tax = proceeds * self.config['trading']['tax_rate']
        net_proceeds = proceeds - commission - tax

        pnl = net_proceeds - (position.entry_price * position.quantity)
        pnl_pct = (price - position.entry_price) / position.entry_price

        self.cash += net_proceeds

        # 거래 기록
        self.trade_history.append({
            'ticker': ticker,
            'direction': 'SELL',
            'quantity': position.quantity,
            'entry_price': position.entry_price,
            'exit_price': price,
            'pnl': pnl,
            'pnl_pct': pnl_pct,
            'strategy': position.strategy,
            'reason': reason,
            'entry_date': position.entry_date,
            'exit_date': datetime.now(),
            'holding_days': (datetime.now() - position.entry_date).days,
        })

        del self.positions[ticker]
        logger.info(
            f"포지션 청산: {ticker} @{price:,.0f} "
            f"(PnL: {pnl:,.0f}원, {pnl_pct*100:.2f}%) [{reason}]"
        )
        return True

    def check_exit_conditions(self, current_prices: Dict[str, float]):
        """매도 조건 확인"""
        exit_signals = []

        for ticker, position in self.positions.items():
            if ticker not in current_prices:
                continue

            current_price = current_prices[ticker]
            position.current_price = current_price
            pnl_pct = (current_price - position.entry_price) / position.entry_price
            holding_days = (datetime.now() - position.entry_date).days

            # 손절
            if current_price <= position.stop_loss:
                exit_signals.append((ticker, "STOP_LOSS", pnl_pct))

            # 익절
            elif current_price >= position.take_profit:
                exit_signals.append((ticker, "TAKE_PROFIT", pnl_pct))

            # 시간 손절
            elif holding_days >= self.config['risk']['time_stop_days']:
                exit_signals.append((ticker, "TIME_STOP", pnl_pct))

        return exit_signals

    def get_summary(self):
        """포트폴리오 요약"""
        return {
            'total_value': self.total_value,
            'cash': self.cash,
            'positions_count': len(self.positions),
            'total_exposure': self.total_exposure,
            'unrealized_pnl': sum(p.unrealized_pnl for p in self.positions.values()),
            'total_return': (self.total_value - self.initial_capital) / self.initial_capital,
            'positions': {
                t: {
                    'quantity': p.quantity,
                    'entry_price': p.entry_price,
                    'current_price': p.current_price,
                    'pnl_pct': p.unrealized_pnl_pct,
                    'strategy': p.strategy,
                }
                for t, p in self.positions.items()
            }
        }
```

---

## 4. 메인 실행 파일

```python
# main.py

import yaml
import logging
from datetime import datetime
from apscheduler.schedulers.blocking import BlockingScheduler

from src.data.collector import DataCollector
from src.analysis.indicators import TechnicalIndicators
from src.analysis.market_regime import MarketRegimeAnalyzer
from src.strategy.momentum import MomentumStrategy
from src.strategy.reversal import ReversalStrategy
from src.strategy.gap import GapStrategy
from src.execution.order_manager import OrderManager
from src.execution.portfolio import PortfolioManager
from src.risk.risk_manager import RiskManager
from src.utils.notifier import TelegramNotifier
from src.utils.logger import setup_logger

# 설정 로드
with open('config/config.yaml', 'r') as f:
    config = yaml.safe_load(f)

# 로거 설정
logger = setup_logger('closing_betting')

# 모듈 초기화
collector = DataCollector(config)
indicators = TechnicalIndicators()
market_analyzer = MarketRegimeAnalyzer()
risk_manager = RiskManager(config)
portfolio = PortfolioManager(config)
notifier = TelegramNotifier(config)

# 전략 초기화
strategies = {
    'momentum': MomentumStrategy(config),
    'reversal': ReversalStrategy(config),
    'gap': GapStrategy(config),
}

def daily_workflow():
    """일일 종가 배팅 워크플로우"""
    logger.info("="*50)
    logger.info(f"종가 배팅 워크플로우 시작: {datetime.now()}")
    logger.info("="*50)

    try:
        # 1. 데이터 수집
        logger.info("[1/6] 데이터 수집 중...")
        universe = collector.get_universe()
        data = collector.collect_daily_data(universe)
        logger.info(f"  수집 완료: {len(data)}개 종목")

        # 2. 시장 환경 분석
        logger.info("[2/6] 시장 환경 분석 중...")
        market_regime = market_analyzer.analyze(data)
        logger.info(f"  시장 국면: {market_regime['regime']}")

        # 3. 리스크 체크
        logger.info("[3/6] 리스크 체크 중...")
        risk_check = risk_manager.pre_trade_check(portfolio, market_regime)
        if not risk_check['can_trade']:
            logger.warning(f"  매매 불가: {risk_check['reason']}")
            notifier.send(f"⚠️ 매매 중단: {risk_check['reason']}")
            return

        # 4. 시그널 생성
        logger.info("[4/6] 시그널 생성 중...")
        all_signals = []
        for name, strategy in strategies.items():
            if name in config['strategy']['active_strategies']:
                signals = strategy.generate_signals(data)
                all_signals.extend(signals)
                logger.info(f"  {name}: {len(signals)}개 시그널")

        # 5. 포지션 사이징 및 주문 생성
        logger.info("[5/6] 주문 생성 중...")
        if all_signals:
            # 점수 기준 정렬
            all_signals.sort(key=lambda s: s.score, reverse=True)

            # 상위 시그널만 선택
            max_new_positions = config['trading']['max_positions'] - len(portfolio.positions)
            selected = all_signals[:max_new_positions]

            for signal in selected:
                # 포지션 사이징
                position_size = risk_manager.calculate_position_size(
                    portfolio, signal, market_regime
                )
                if position_size > 0:
                    quantity = int(position_size / signal.entry_price)
                    if quantity > 0:
                        portfolio.add_position(
                            ticker=signal.ticker,
                            quantity=quantity,
                            price=signal.entry_price,
                            strategy=signal.strategy,
                            stop_loss=signal.stop_loss,
                            take_profit=signal.take_profit,
                        )
                        logger.info(
                            f"  매수: {signal.ticker} {quantity}주 "
                            f"@{signal.entry_price:,.0f} [{signal.strategy}]"
                        )

        # 6. 결과 보고
        logger.info("[6/6] 결과 보고...")
        summary = portfolio.get_summary()
        report = format_daily_report(summary, all_signals)
        logger.info(report)
        notifier.send(report)

    except Exception as e:
        logger.error(f"워크플로우 오류: {e}", exc_info=True)
        notifier.send(f"❌ 시스템 오류: {e}")

def morning_check():
    """아침 포지션 확인 및 매도"""
    logger.info("아침 포지션 확인 시작...")

    try:
        # 현재가 조회
        current_prices = {}
        for ticker in portfolio.positions:
            current_prices[ticker] = collector.get_current_price(ticker)

        # 매도 조건 확인
        exit_signals = portfolio.check_exit_conditions(current_prices)

        for ticker, reason, pnl_pct in exit_signals:
            portfolio.close_position(ticker, current_prices[ticker], reason)
            logger.info(f"매도 실행: {ticker} ({reason}, PnL: {pnl_pct*100:.2f}%)")

        if exit_signals:
            summary = portfolio.get_summary()
            notifier.send(format_exit_report(exit_signals, summary))

    except Exception as e:
        logger.error(f"아침 체크 오류: {e}", exc_info=True)
        notifier.send(f"❌ 아침 체크 오류: {e}")

def format_daily_report(summary, signals):
    """일일 보고서 포맷"""
    report = f"""
📊 종가 배팅 일일 보고서 ({datetime.now().strftime('%Y-%m-%d')})
━━━━━━━━━━━━━━━━━━━━
💰 총 자산: {summary['total_value']:,.0f}원
💵 현금: {summary['cash']:,.0f}원
📈 투자 비중: {summary['total_exposure']*100:.1f}%
📊 보유 종목: {summary['positions_count']}개
📉 미실현 손익: {summary['unrealized_pnl']:,.0f}원
🎯 총 수익률: {summary['total_return']*100:.2f}%
━━━━━━━━━━━━━━━━━━━━
🔔 오늘 시그널: {len(signals)}개
"""
    for s in signals[:5]:
        report += f"  • {s.ticker} [{s.strategy}] 점수:{s.score:.0f}\n"

    return report

def format_exit_report(exit_signals, summary):
    """매도 보고서"""
    report = f"🔔 매도 실행 ({len(exit_signals)}건)\n"
    for ticker, reason, pnl_pct in exit_signals:
        emoji = "📈" if pnl_pct > 0 else "📉"
        report += f"  {emoji} {ticker}: {pnl_pct*100:.2f}% ({reason})\n"
    report += f"\n💰 잔고: {summary['cash']:,.0f}원"
    return report

# 스케줄러 설정
if __name__ == "__main__":
    scheduler = BlockingScheduler()

    # 종가 배팅 워크플로우 (평일 15:00)
    scheduler.add_job(
        daily_workflow,
        'cron',
        day_of_week='mon-fri',
        hour=15,
        minute=0,
        timezone='Asia/Seoul',
    )

    # 아침 포지션 확인 (평일 09:05)
    scheduler.add_job(
        morning_check,
        'cron',
        day_of_week='mon-fri',
        hour=9,
        minute=5,
        timezone='Asia/Seoul',
    )

    logger.info("종가 배팅 시스템 시작")
    notifier.send("🚀 종가 배팅 시스템이 시작되었습니다.")

    try:
        scheduler.start()
    except KeyboardInterrupt:
        logger.info("시스템 종료")
        notifier.send("🛑 종가 배팅 시스템이 종료되었습니다.")
```

---

## 5. 알림 시스템

### 5.1 Telegram 알림

```python
# src/utils/notifier.py

import requests
import logging

logger = logging.getLogger(__name__)

class TelegramNotifier:
    """텔레그램 알림"""

    def __init__(self, config):
        self.bot_token = config['notification']['telegram']['bot_token']
        self.chat_id = config['notification']['telegram']['chat_id']
        self.enabled = config['notification']['telegram']['enabled']
        self.base_url = f"https://api.telegram.org/bot{self.bot_token}"

    def send(self, message):
        """메시지 전송"""
        if not self.enabled:
            return

        try:
            url = f"{self.base_url}/sendMessage"
            data = {
                'chat_id': self.chat_id,
                'text': message,
                'parse_mode': 'HTML',
            }
            response = requests.post(url, data=data, timeout=10)
            if response.status_code != 200:
                logger.error(f"Telegram 전송 실패: {response.text}")
        except Exception as e:
            logger.error(f"Telegram 오류: {e}")
```

---

## 6. 스케줄링 및 자동 실행

### 6.1 APScheduler (Python 내장)

위 main.py에서 사용한 방식.

### 6.2 cron (Linux/Mac)

```bash
# crontab 설정
# 평일 15:00 종가 배팅 실행
0 15 * * 1-5 cd /path/to/stock_model && /path/to/python main.py --mode closing

# 평일 09:05 아침 매도 확인
5 9 * * 1-5 cd /path/to/stock_model && /path/to/python main.py --mode morning
```

### 6.3 launchd (macOS)

```xml
<!-- ~/Library/LaunchAgents/com.stockmodel.closing.plist -->
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.stockmodel.closing</string>
    <key>ProgramArguments</key>
    <array>
        <string>/usr/local/bin/python3</string>
        <string>/Users/wook/Documents/stock_model/main.py</string>
        <string>--mode</string>
        <string>closing</string>
    </array>
    <key>StartCalendarInterval</key>
    <dict>
        <key>Hour</key>
        <integer>15</integer>
        <key>Minute</key>
        <integer>0</integer>
    </dict>
    <key>StandardOutPath</key>
    <string>/Users/wook/Documents/stock_model/logs/stdout.log</string>
    <key>StandardErrorPath</key>
    <string>/Users/wook/Documents/stock_model/logs/stderr.log</string>
</dict>
</plist>
```

---

## 7. 모니터링 및 대시보드

### 7.1 간단한 CLI 대시보드

```python
# src/utils/dashboard.py

def print_dashboard(portfolio, market_data):
    """CLI 기반 간단한 대시보드"""
    summary = portfolio.get_summary()

    print("\n" + "="*60)
    print(f"  종가 배팅 시스템 대시보드  |  {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("="*60)
    print(f"  총 자산:     {summary['total_value']:>15,.0f} 원")
    print(f"  현금:        {summary['cash']:>15,.0f} 원")
    print(f"  투자 비중:   {summary['total_exposure']*100:>14.1f} %")
    print(f"  총 수익률:   {summary['total_return']*100:>14.2f} %")
    print("-"*60)

    if summary['positions']:
        print("  보유 종목:")
        print(f"  {'종목':>10} {'수량':>8} {'매수가':>10} {'현재가':>10} {'손익':>8}")
        print("  " + "-"*50)
        for ticker, pos in summary['positions'].items():
            pnl_str = f"{pos['pnl_pct']*100:+.2f}%"
            print(
                f"  {ticker:>10} {pos['quantity']:>8} "
                f"{pos['entry_price']:>10,.0f} {pos['current_price']:>10,.0f} "
                f"{pnl_str:>8}"
            )
    else:
        print("  보유 종목 없음")

    print("="*60)
```

---

## 8. 의존성 및 설치

### requirements.txt

```
# 데이터 수집
finance-datareader>=0.9.0
pykrx>=1.0.0
yfinance>=0.2.0
requests>=2.28.0
websocket-client>=1.0.0

# 데이터 처리
pandas>=2.0.0
numpy>=1.24.0
scipy>=1.10.0

# 기술적 분석
pandas-ta>=0.3.0
# ta-lib (별도 설치 필요: conda install -c conda-forge ta-lib)

# 백테스팅
# backtrader>=1.9.0 (선택)
# vectorbt>=0.24.0 (선택)

# 시각화
matplotlib>=3.7.0
mplfinance>=0.12.0
plotly>=5.13.0

# 스케줄링
APScheduler>=3.10.0

# 설정
PyYAML>=6.0

# 데이터 저장
pyarrow>=11.0.0  # Parquet 지원

# 알림
python-telegram-bot>=20.0  # 선택

# 로깅
loguru>=0.7.0  # 선택

# 테스트
pytest>=7.0.0
pytest-cov>=4.0.0
```

### 설치 명령

```bash
# 가상환경 생성
python -m venv venv
source venv/bin/activate  # macOS/Linux
# venv\Scripts\activate   # Windows

# 의존성 설치
pip install -r requirements.txt

# TA-Lib 설치 (선택, macOS)
brew install ta-lib
pip install TA-Lib

# 설정 파일 복사
cp config/config.yaml.example config/config.yaml
cp config/credentials.yaml.example config/credentials.yaml

# 설정 편집
# config/credentials.yaml에 API 키 입력
```

---

## 9. 개발 로드맵

### Phase 1: 기초 (1~2주)
- [x] 리서치 문서 작성
- [ ] 프로젝트 구조 생성
- [ ] 데이터 수집 모듈 구현
- [ ] 기본 기술적 지표 계산

### Phase 2: 전략 (2~3주)
- [ ] 모멘텀 전략 구현
- [ ] 리버설 전략 구현
- [ ] 갭 전략 구현
- [ ] 복합 전략 구현

### Phase 3: 백테스팅 (1~2주)
- [ ] 백테스팅 엔진 구현
- [ ] 전략별 백테스팅 실행
- [ ] Walk-Forward 검증
- [ ] 성과 분석 및 시각화

### Phase 4: 자동화 (2~3주)
- [ ] 증권사 API 연동
- [ ] 주문 관리자 구현
- [ ] 포트폴리오 관리자 구현
- [ ] 스케줄러 설정

### Phase 5: 실전 (지속)
- [ ] 모의투자 테스트 (최소 1개월)
- [ ] 소액 실전 투자
- [ ] 성과 모니터링 및 전략 개선
- [ ] 알림 시스템 구축
