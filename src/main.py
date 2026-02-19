"""
종가 배팅 자동 종목 선정 모델 - 메인 실행 파이프라인

전체 파이프라인 오케스트레이션, CLI 인터페이스, 스케줄링을 담당한다.

사용법:
    python -m src.main screen              # 오늘 종가 배팅 종목 스크리닝
    python -m src.main backtest            # 백테스팅 실행
    python -m src.main backtest --strategy momentum  # 모멘텀 전략 백테스팅
    python -m src.main schedule            # 스케줄러 실행 (매일 자동)
    python -m src.main trade               # 매매 사이클 실행 (dry run)
    python -m src.main trade --execute     # 매매 사이클 실행 (실전)
    python -m src.main balance             # 계좌 잔고 조회
    python -m src.main orders              # 체결 내역 조회
"""

import argparse
import logging
import sys
from datetime import datetime, timedelta
from typing import Dict, List

import pandas as pd

from .backtester import Backtester
from .config import Config, get_default_config, load_config_from_env
from .data_collector import DataCollector
from .indicators import TechnicalIndicators
from .risk_manager import RiskManager, MarketRegimeFilter
from .screener import StockScreener
from .signals import Signal


def setup_logging(level: str = "INFO") -> None:
    """로깅 설정"""
    import os
    os.makedirs("logs", exist_ok=True)

    log_format = (
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    )
    logging.basicConfig(
        level=getattr(logging, level.upper()),
        format=log_format,
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(
                f"logs/stock_model_{datetime.now().strftime('%Y%m%d')}.log",
                encoding="utf-8",
            ),
        ],
    )


logger = logging.getLogger(__name__)


def cmd_screen(config: Config, args: argparse.Namespace) -> None:
    """종목 스크리닝 명령"""
    logger.info("=" * 60)
    logger.info("  종가 배팅 자동 종목 스크리닝 시작")
    logger.info("=" * 60)

    screener = StockScreener(config)
    signals = screener.run_screening()

    report = screener.get_screening_report(signals)
    print(report)

    # 결과 저장
    if signals:
        today = datetime.now().strftime("%Y%m%d")
        result_data = []
        for sig in signals:
            result_data.append({
                "date": today,
                "ticker": sig.ticker,
                "name": sig.ticker_name,
                "strategy": sig.strategy,
                "score": sig.score,
                "entry_price": sig.entry_price,
                "stop_loss": sig.stop_loss,
                "take_profit": sig.take_profit,
                "reason": sig.reason,
            })
        df = pd.DataFrame(result_data)
        filepath = f"reports/screening_{today}.csv"
        df.to_csv(filepath, index=False, encoding="utf-8-sig")
        logger.info(f"스크리닝 결과 저장: {filepath}")


def cmd_backtest(config: Config, args: argparse.Namespace) -> None:
    """백테스팅 명령"""
    strategy = args.strategy
    start_date = args.start_date or config.backtest.start_date
    end_date = args.end_date or config.backtest.end_date

    logger.info("=" * 60)
    logger.info(f"  백테스팅 시작: {strategy} 전략")
    logger.info(f"  기간: {start_date} ~ {end_date}")
    logger.info("=" * 60)

    # 데이터 수집
    collector = DataCollector(config)
    indicators = TechnicalIndicators(config.indicators)

    logger.info("유니버스 선정 중...")
    universe = collector.get_universe(end_date)
    all_tickers = []
    for tickers in universe.values():
        all_tickers.extend(tickers)

    # 백테스트용으로 상위 종목만 선택 (시간 절약)
    max_tickers = args.max_tickers
    tickers = all_tickers[:max_tickers]
    logger.info(f"백테스팅 대상: {len(tickers)}개 종목")

    logger.info("데이터 수집 중...")
    raw_data = collector.collect_all(tickers, start_date, end_date)

    logger.info("기술적 지표 계산 중...")
    enriched_data = {}
    for ticker, df in raw_data.items():
        try:
            enriched_data[ticker] = indicators.calculate_all(df)
        except Exception as e:
            logger.debug(f"{ticker} 지표 계산 실패: {e}")

    logger.info(f"분석 대상: {len(enriched_data)}개 종목")

    # ticker_market_map 생성 (유니버스 정보 기반 KOSPI/KOSDAQ 구분)
    ticker_market_map = {}
    for market, market_tickers in universe.items():
        for t in market_tickers:
            ticker_market_map[t] = market

    # 백테스팅 실행
    backtester = Backtester(config)
    result = backtester.run(
        enriched_data,
        strategy=strategy,
        ticker_market_map=ticker_market_map,
    )

    # 결과 출력
    report = Backtester.print_report(result)
    print(report)

    # 차트 저장
    chart_path = f"reports/backtest_{strategy}_{start_date}_{end_date}.png"
    Backtester.plot_results(result, save_path=chart_path)

    # 전략별 비교 (composite 실행 시)
    if strategy == "composite" and not args.skip_comparison:
        print("\n--- 전략별 비교 ---")
        for strat in ["momentum", "reversal", "gap"]:
            sub_result = backtester.run(enriched_data, strategy=strat)
            print(f"\n[{strat.upper()}]")
            print(f"  수익률: {sub_result.total_return:+.2f}% | "
                  f"승률: {sub_result.win_rate:.1f}% | "
                  f"샤프: {sub_result.sharpe_ratio:.2f} | "
                  f"MDD: {sub_result.max_drawdown:.2f}%")


def cmd_analyze(config: Config, args: argparse.Namespace) -> None:
    """시장 분석 명령"""
    logger.info("시장 환경 분석 중...")

    collector = DataCollector(config)
    end_date = datetime.now().strftime("%Y%m%d")
    start_date = (datetime.now() - timedelta(days=200)).strftime("%Y%m%d")

    # KOSPI 지수 데이터
    kospi = collector.collect_market_index("1001", start_date, end_date)
    if kospi is not None and len(kospi) >= 60:
        regime, info = MarketRegimeFilter.classify(kospi)
        print(f"\n시장 국면: {regime}")
        print(f"  모멘텀 전략 활성: {'O' if info['momentum'] else 'X'}")
        print(f"  리버설 전략 활성: {'O' if info['reversal'] else 'X'}")
        print(f"  포지션 배수: {info['position_multiplier']:.1f}x")

        # 최근 수익률
        close = kospi["종가"]
        ret_1d = (close.iloc[-1] / close.iloc[-2] - 1) * 100
        ret_5d = (close.iloc[-1] / close.iloc[-6] - 1) * 100 if len(close) > 5 else 0
        ret_20d = (close.iloc[-1] / close.iloc[-21] - 1) * 100 if len(close) > 20 else 0

        print(f"\nKOSPI 수익률:")
        print(f"  1일: {ret_1d:+.2f}%")
        print(f"  5일: {ret_5d:+.2f}%")
        print(f"  20일: {ret_20d:+.2f}%")
    else:
        print("시장 데이터를 가져올 수 없습니다.")


def cmd_schedule(config: Config, args: argparse.Namespace) -> None:
    """스케줄러 실행"""
    try:
        from apscheduler.schedulers.blocking import BlockingScheduler
    except ImportError:
        print("APScheduler가 필요합니다: pip install APScheduler")
        return

    scheduler = BlockingScheduler()

    def daily_job():
        logger.info("스케줄 작업 실행: 종가 배팅 스크리닝")
        screener = StockScreener(config)
        signals = screener.run_screening()
        report = screener.get_screening_report(signals)
        print(report)
        logger.info("스케줄 작업 완료")

    # 평일 15:00에 실행
    scheduler.add_job(
        daily_job,
        "cron",
        day_of_week="mon-fri",
        hour=15,
        minute=0,
        timezone="Asia/Seoul",
    )

    logger.info("스케줄러 시작 (평일 15:00 실행)")
    print("스케줄러 실행 중... (Ctrl+C로 종료)")

    try:
        scheduler.start()
    except KeyboardInterrupt:
        logger.info("스케줄러 종료")


def cmd_trade(config: Config, args: argparse.Namespace) -> None:
    """매매 사이클 실행 명령"""
    from .trader import LiveTrader

    # 실전 모드 확인
    if args.execute and not args.paper:
        if config.kis.is_production:
            confirm = input(
                "\n⚠ 실전투자 환경에서 실제 주문이 실행됩니다.\n"
                "계속하시겠습니까? (yes/no): "
            )
            if confirm.strip().lower() != "yes":
                print("취소되었습니다.")
                return

        config.live.dry_run = False
    else:
        config.live.dry_run = True

    if args.paper:
        config.kis.is_production = False

    # 스크리닝으로 시그널 생성
    logger.info("종목 스크리닝 중...")
    screener = StockScreener(config)
    signals = screener.run_screening()

    if signals:
        report = screener.get_screening_report(signals)
        print(report)

    # 매매 실행
    trader = LiveTrader(config)
    result = trader.run_daily_cycle(signals=signals)

    # 결과 출력
    print("\n--- 매매 사이클 결과 ---")
    print(f"모드: {result['mode']}")
    print(f"환경: {result['env']}")

    if result["exits"]:
        print(f"\n청산: {len(result['exits'])}건")
        for ex in result["exits"]:
            print(f"  {ex['ticker']} - {ex['message']}")

    if result["entries"]:
        print(f"\n신규 매수: {len(result['entries'])}건")
        for en in result["entries"]:
            status = "성공" if en["success"] else "실패"
            print(f"  {en['ticker']} {en['qty']}주 @ {en['price']:,}원 [{status}]")

    acct = result.get("account", {})
    if acct.get("total_eval"):
        print(f"\n계좌 평가금액: {acct['total_eval']:,}원")
        print(f"  예수금: {acct['total_deposit']:,}원")
        print(f"  평가손익: {acct['total_pnl']:,}원 ({acct['total_pnl_pct']:.2f}%)")


def cmd_balance(config: Config, args: argparse.Namespace) -> None:
    """계좌 잔고/포지션 조회 명령"""
    from .trader import LiveTrader

    trader = LiveTrader(config)

    # 계좌 요약
    summary = trader.get_account_summary()
    print("\n--- 계좌 요약 ---")
    print(f"  총 평가금액: {summary['total_eval']:,}원")
    print(f"  예수금: {summary['total_deposit']:,}원")
    print(f"  평가손익: {summary['total_pnl']:,}원 ({summary['total_pnl_pct']:.2f}%)")

    # 보유 포지션
    positions = trader.get_positions()
    if positions:
        print(f"\n--- 보유 종목 ({len(positions)}개) ---")
        print(f"{'종목코드':>8} {'종목명':>10} {'수량':>6} {'평균가':>10} "
              f"{'현재가':>10} {'수익률':>8} {'평가손익':>12}")
        print("-" * 76)
        for pos in positions:
            print(
                f"{pos.ticker:>8} {pos.ticker_name:>10} {pos.qty:>6} "
                f"{pos.avg_price:>10,.0f} {pos.current_price:>10,.0f} "
                f"{pos.pnl_pct:>7.2f}% {pos.pnl:>12,.0f}"
            )
    else:
        print("\n보유 종목이 없습니다.")


def cmd_orders(config: Config, args: argparse.Namespace) -> None:
    """체결 내역 조회 명령"""
    from .kis_client import KISClient

    kis = KISClient(config.kis)
    try:
        orders = kis.get_orders()
    except Exception as e:
        print(f"체결 내역 조회 실패: {e}")
        return

    if not orders:
        print("\n오늘 체결 내역이 없습니다.")
        return

    print(f"\n--- 오늘 체결 내역 ({len(orders)}건) ---")
    for order in orders:
        ticker = order.get("pdno", "")
        name = order.get("prdt_name", "")
        side = "매수" if order.get("sll_buy_dvsn_cd", "") == "02" else "매도"
        qty = order.get("tot_ccld_qty", "0")
        price = order.get("avg_prvs", "0")
        amount = order.get("tot_ccld_amt", "0")
        print(f"  {ticker} {name} [{side}] {qty}주 @ {price}원 (금액: {amount}원)")


def main() -> None:
    """CLI 엔트리포인트"""
    import os

    # .env 로딩
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass

    os.makedirs("logs", exist_ok=True)
    os.makedirs("reports", exist_ok=True)
    os.makedirs("data/cache", exist_ok=True)

    parser = argparse.ArgumentParser(
        description="종가 배팅 자동 종목 선정 모델",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    subparsers = parser.add_subparsers(dest="command", help="명령어")

    # screen 명령
    sp_screen = subparsers.add_parser("screen", help="종목 스크리닝")

    # backtest 명령
    sp_backtest = subparsers.add_parser("backtest", help="백테스팅")
    sp_backtest.add_argument(
        "--strategy",
        default="composite",
        choices=["momentum", "reversal", "gap", "composite"],
        help="백테스팅 전략 (기본: composite)",
    )
    sp_backtest.add_argument("--start-date", default=None, help="시작일 (YYYYMMDD)")
    sp_backtest.add_argument("--end-date", default=None, help="종료일 (YYYYMMDD)")
    sp_backtest.add_argument("--max-tickers", type=int, default=50, help="최대 종목 수")
    sp_backtest.add_argument("--skip-comparison", action="store_true", help="전략별 비교 건너뛰기")

    # analyze 명령
    sp_analyze = subparsers.add_parser("analyze", help="시장 분석")

    # schedule 명령
    sp_schedule = subparsers.add_parser("schedule", help="스케줄러 실행")

    # trade 명령
    sp_trade = subparsers.add_parser("trade", help="매매 사이클 실행")
    sp_trade.add_argument(
        "--execute", action="store_true",
        help="실제 주문 실행 (미지정 시 dry run)",
    )
    sp_trade.add_argument(
        "--paper", action="store_true", default=True,
        help="모의투자 모드 (기본값)",
    )
    sp_trade.add_argument(
        "--prod", action="store_true",
        help="실전투자 모드",
    )

    # balance 명령
    sp_balance = subparsers.add_parser("balance", help="계좌 잔고 조회")

    # orders 명령
    sp_orders = subparsers.add_parser("orders", help="체결 내역 조회")

    # 공통 옵션
    parser.add_argument("--log-level", default="INFO", help="로그 레벨")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return

    setup_logging(args.log_level)

    # 환경변수에서 설정 로딩
    config = load_config_from_env()

    # trade --prod 시 실전 모드로 전환
    if args.command == "trade" and hasattr(args, "prod") and args.prod:
        config.kis.is_production = True
        args.paper = False

    commands = {
        "screen": cmd_screen,
        "backtest": cmd_backtest,
        "analyze": cmd_analyze,
        "schedule": cmd_schedule,
        "trade": cmd_trade,
        "balance": cmd_balance,
        "orders": cmd_orders,
    }

    handler = commands.get(args.command)
    if handler:
        handler(config, args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
