"""
종가 배팅 자동 종목 선정 모델 - 설정 관리 모듈

전략 파라미터, 리스크 관리 파라미터, 데이터 소스 설정을 관리한다.
"""

import os
from dataclasses import dataclass, field
from typing import List, Dict, Tuple


@dataclass
class KISConfig:
    """한국투자증권 Open API 설정"""
    app_key: str = ""
    app_secret: str = ""
    account_no: str = ""           # 예: "5012345601" (8자리+2자리)
    is_production: bool = False    # False=모의투자, True=실전
    token_cache_path: str = "~/.kis_token.json"
    rate_limit_delay: float = 0.05
    max_retries: int = 3
    request_timeout: int = 10


@dataclass
class LiveTradingConfig:
    """실전 매매 설정"""
    enabled: bool = False
    auto_execute: bool = False
    order_type: str = "market"       # "market" or "limit"
    limit_price_offset_pct: float = 0.001
    max_order_amount: int = 10_000_000
    dry_run: bool = True


@dataclass
class DataConfig:
    """데이터 수집 설정"""
    # 데이터 소스
    primary_source: str = "pykrx"  # "pykrx", "fdr", "kis", or "hybrid"

    # 유니버스 설정
    markets: List[str] = field(default_factory=lambda: ["KOSPI", "KOSDAQ"])
    min_market_cap: int = 3000          # 최소 시가총액 (억원)
    min_avg_volume: int = 100_000       # 최소 20일 평균 거래량 (주)
    min_avg_trade_value: int = 10       # 최소 20일 평균 거래대금 (억원)
    exclude_admin_stocks: bool = True   # 관리종목 제외

    # 데이터 기간
    lookback_days: int = 250            # 분석에 필요한 최소 과거 데이터 (거래일)

    # API 호출
    api_call_delay: float = 0.3         # API 호출 간 대기 시간 (초)
    data_cache_dir: str = "./data/cache"


@dataclass
class IndicatorConfig:
    """기술적 지표 설정"""
    # 이동평균
    ma_periods: List[int] = field(default_factory=lambda: [5, 10, 20, 60, 120])

    # RSI
    rsi_period: int = 14
    rsi_short_period: int = 5
    rsi_oversold: float = 30.0
    rsi_overbought: float = 70.0

    # MACD
    macd_fast: int = 12
    macd_slow: int = 26
    macd_signal: int = 9

    # 볼린저밴드
    bb_period: int = 20
    bb_std: float = 2.0

    # ATR
    atr_period: int = 14

    # 거래량
    volume_ma_period: int = 20


@dataclass
class MomentumConfig:
    """종가 모멘텀 전략 설정"""
    enabled: bool = True
    min_daily_return: float = 0.015         # 최소 당일 수익률 (1.5%) - 대형주 시그널 포착
    min_volume_ratio: float = 1.5           # 최소 거래량 비율 (150%)
    rsi_range: Tuple[float, float] = (40.0, 70.0)
    require_above_ma5: bool = True
    require_above_ma20: bool = True
    require_positive_candle: bool = True    # 양봉 마감 필수
    max_signals: int = 5
    weight: float = 0.50                    # 복합 시그널에서의 가중치 (그리드서치 최적: 모멘텀 중심)


@dataclass
class ReversalConfig:
    """종가 리버설 전략 설정"""
    enabled: bool = True
    min_daily_drop: float = -0.15           # 최소 당일 하락률 (-15%) - 큰 하락도 리버설 대상
    max_daily_drop: float = -0.015          # 최대 당일 하락률 (-1.5%) - 한국시장 현실화
    rsi_threshold: float = 35.0             # RSI 임계값
    require_bb_below: bool = False          # 볼린저밴드 하단 이탈 → 스코어 방식 전환
    market_drop_threshold: float = -0.02    # 시장 전체 하락 시 전략 비활성화
    max_signals: int = 3
    weight: float = 0.20                    # 그리드서치 기반 하향


@dataclass
class GapConfig:
    """갭(오버나이트) 전략 설정"""
    enabled: bool = True
    require_smart_money_buy: bool = False   # 투자자 데이터 미가용 시 대체 지표 사용
    require_uptrend: bool = True            # 상승 추세 필수
    min_volume_ratio: float = 1.3
    rsi_range: Tuple[float, float] = (40.0, 65.0)
    max_signals: int = 5
    weight: float = 0.10                    # 그리드서치 기반 대폭 하향


@dataclass
class CompositeConfig:
    """복합 시그널 설정"""
    enabled: bool = True
    min_score_strong_buy: float = 70.0
    min_score_buy: float = 55.0
    min_score_avoid: float = 30.0

    # 시그널 가중치
    momentum_weight: float = 0.25
    supply_demand_weight: float = 0.30
    technical_weight: float = 0.20
    market_regime_weight: float = 0.15
    event_weight: float = 0.10


@dataclass
class RiskConfig:
    """리스크 관리 설정"""
    # 포지션 관리
    max_positions: int = 5                  # 최대 동시 보유 종목 수
    max_position_pct: float = 0.10          # 단일 종목 최대 비중 (10%)
    max_total_exposure: float = 0.50        # 총 투자 비중 (50%)
    max_sector_pct: float = 0.30            # 단일 업종 최대 비중 (30%)

    # 손절/익절
    stop_loss_pct: float = 0.03             # 손절 비율 (3%)
    take_profit_pct: float = 0.05           # 익절 비율 (5%)
    time_stop_days: int = 6                 # 시간 손절 (6일) - 그리드서치 최적
    use_trailing_stop: bool = True
    trailing_stop_pct: float = 0.02         # 트레일링 스탑 (2%)

    # 포지션 사이징
    sizing_method: str = "fixed_fractional"  # "kelly", "fixed_fractional", "risk_parity"
    risk_per_trade: float = 0.02            # 거래당 리스크 비율 (2%)
    kelly_fraction: float = 0.25            # Quarter-Kelly

    # 드로다운 관리
    max_drawdown: float = 0.15              # 최대 MDD (15%)
    drawdown_reduce_threshold: float = 0.10  # 포지션 축소 시작 MDD (10%)
    pause_consecutive_losses: int = 5       # 연속 손실 시 매매 중단

    # 변동성 필터
    max_vkospi: float = 35.0               # VKOSPI 초과 시 매매 중단
    high_vol_reduce_pct: float = 0.6       # 고변동성 시 포지션 축소 비율


@dataclass
class TradingConfig:
    """매매 비용 설정"""
    commission_rate: float = 0.00015        # 증권사 수수료 (0.015%)
    tax_rate_kospi: float = 0.0018          # KOSPI 증권거래세 (0.18%)
    tax_rate_kosdaq: float = 0.0018         # KOSDAQ 증권거래세 (0.18%)
    slippage: float = 0.002                 # 슬리피지 (0.2%) - 한국 동시호가 현실화
    initial_capital: int = 100_000_000      # 초기 자본 (1억원)


@dataclass
class ClosingBetConfig:
    """종가배팅 실전 기법 설정 (유튜브/블로그 리서치 기반)"""
    # 요일 필터 (mentalhedge 백테스트: 월~수만 거래 시 MDD -21%→-13%)
    enabled_weekdays: List[int] = field(default_factory=lambda: [0, 1, 2])  # 0=월,1=화,2=수
    use_weekday_filter: bool = True

    # Range Position 필터 (종가가 캔들 상단에 위치)
    min_range_position: float = 50.0        # 최소 Range Position (%)

    # 거래대금 필터 (HTS 조건검색식 기준)
    min_trade_value: float = 100.0          # 최소 거래대금 (억원)

    # 과열 필터 (장대양봉 연속 시 진입 자제)
    max_consecutive_large_candle: int = 1   # 장대양봉 연속 허용 수

    # 전일 고가 돌파 보너스
    prev_high_breakout_bonus: float = 5.0   # 전일 고가 돌파 시 보너스 점수

    # 30일 신고가 근접 보너스
    high_30d_threshold: float = 95.0        # 30일 고가 대비 %
    high_30d_bonus: float = 5.0


@dataclass
class BacktestConfig:
    """백테스팅 설정"""
    start_date: str = "20230101"
    end_date: str = "20251231"
    walk_forward_train_days: int = 252      # Walk-Forward 학습 기간 (1년)
    walk_forward_test_days: int = 63        # Walk-Forward 검증 기간 (1분기)
    min_trades_for_validity: int = 30       # 유효 결과 최소 거래 횟수


@dataclass
class Config:
    """전체 설정"""
    data: DataConfig = field(default_factory=DataConfig)
    indicators: IndicatorConfig = field(default_factory=IndicatorConfig)
    momentum: MomentumConfig = field(default_factory=MomentumConfig)
    reversal: ReversalConfig = field(default_factory=ReversalConfig)
    gap: GapConfig = field(default_factory=GapConfig)
    composite: CompositeConfig = field(default_factory=CompositeConfig)
    risk: RiskConfig = field(default_factory=RiskConfig)
    trading: TradingConfig = field(default_factory=TradingConfig)
    closing_bet: ClosingBetConfig = field(default_factory=ClosingBetConfig)
    backtest: BacktestConfig = field(default_factory=BacktestConfig)
    kis: KISConfig = field(default_factory=KISConfig)
    live: LiveTradingConfig = field(default_factory=LiveTradingConfig)


def get_default_config() -> Config:
    """기본 설정 반환"""
    return Config()


def load_config_from_env() -> Config:
    """환경변수(.env)에서 KIS 설정 로드하여 Config 반환"""
    config = Config()

    # KIS 설정
    config.kis.app_key = os.environ.get("KIS_APP_KEY", "")
    config.kis.app_secret = os.environ.get("KIS_APP_SECRET", "")
    config.kis.account_no = os.environ.get("KIS_ACCOUNT_NO", "")
    config.kis.is_production = os.environ.get("KIS_IS_PRODUCTION", "false").lower() == "true"

    # 데이터 소스 설정
    data_source = os.environ.get("DATA_SOURCE", "pykrx")
    if data_source in ("kis", "pykrx", "fdr", "hybrid"):
        config.data.primary_source = data_source

    # 실전 매매 설정
    config.live.dry_run = os.environ.get("LIVE_DRY_RUN", "true").lower() == "true"
    max_order = os.environ.get("LIVE_MAX_ORDER_AMOUNT", "")
    if max_order.isdigit():
        config.live.max_order_amount = int(max_order)

    return config
