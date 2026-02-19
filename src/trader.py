"""
종가 배팅 자동 종목 선정 모델 - 실전/모의 매매 실행 엔진

KIS OpenAPI를 통한 매수/매도 주문 실행,
포지션 관리, 일간 매매 사이클 오케스트레이션을 담당한다.
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional

import pandas as pd

from .config import Config
from .kis_client import KISClient
from .risk_manager import RiskManager
from .signals import Signal

logger = logging.getLogger(__name__)


@dataclass
class OrderResult:
    """주문 결과"""
    ticker: str
    side: str           # "buy" or "sell"
    qty: int
    price: int
    success: bool
    message: str = ""
    order_no: str = ""


@dataclass
class Position:
    """보유 포지션"""
    ticker: str
    ticker_name: str
    qty: int
    avg_price: float
    current_price: float
    pnl: float
    pnl_pct: float
    holding_days: int = 0


class LiveTrader:
    """실전/모의 매매 실행 엔진"""

    def __init__(self, config: Config):
        self.config = config
        self.kis = KISClient(config.kis)
        self.risk_manager = RiskManager(config)

    def execute_signals(self, signals: List[Signal]) -> List[OrderResult]:
        """
        시그널 → 주문 변환 및 실행

        dry_run 모드에서는 로그만 남기고 실제 주문을 실행하지 않는다.
        """
        results = []
        positions = self.get_positions()
        current_count = len(positions)

        for signal in signals:
            # 최대 포지션 수 확인
            if current_count >= self.config.risk.max_positions:
                logger.warning(
                    f"최대 포지션 수({self.config.risk.max_positions}) 도달, "
                    f"추가 매수 중단"
                )
                break

            # 이미 보유 중인 종목 스킵
            held_tickers = {p.ticker for p in positions}
            if signal.ticker in held_tickers:
                logger.info(f"{signal.ticker} 이미 보유 중, 스킵")
                continue

            # 포지션 사이징
            account_summary = self.get_account_summary()
            total_capital = account_summary.get("total_eval", 0)
            if total_capital <= 0:
                total_capital = self.config.trading.initial_capital

            position_value = self.risk_manager.calculate_position_size(
                signal, total_capital, current_count,
            )

            # 최대 주문 금액 제한
            position_value = min(position_value, self.config.live.max_order_amount)

            if position_value <= 0:
                logger.info(f"{signal.ticker}: 포지션 사이즈 0, 스킵")
                continue

            # 수량 계산
            price = signal.entry_price
            if price <= 0:
                logger.warning(f"{signal.ticker}: 유효하지 않은 가격 ({price})")
                continue

            qty = int(position_value / price)
            if qty <= 0:
                logger.info(f"{signal.ticker}: 수량 0, 스킵")
                continue

            # 주문 실행
            order_price = 0  # 시장가
            if self.config.live.order_type == "limit":
                offset = 1 + self.config.live.limit_price_offset_pct
                order_price = int(price * offset)

            if self.config.live.dry_run:
                logger.info(
                    f"[DRY RUN] 매수 주문: {signal.ticker} "
                    f"{qty}주 @ {price:,}원 "
                    f"(금액: {qty * price:,}원, "
                    f"전략: {signal.strategy}, 점수: {signal.score:.1f})"
                )
                results.append(OrderResult(
                    ticker=signal.ticker,
                    side="buy",
                    qty=qty,
                    price=price,
                    success=True,
                    message="DRY RUN",
                ))
            else:
                result = self._execute_order(
                    signal.ticker, "buy", qty, order_price,
                )
                results.append(result)
                if result.success:
                    current_count += 1

        return results

    def get_positions(self) -> List[Position]:
        """KIS 잔고 조회 → Position 리스트"""
        try:
            raw_positions, _ = self.kis.get_balance()
        except Exception as e:
            logger.error(f"잔고 조회 실패: {e}")
            return []

        positions = []
        for item in raw_positions:
            qty = int(item.get("hldg_qty", "0") or "0")
            if qty <= 0:
                continue

            ticker = item.get("pdno", "")
            avg_price = float(item.get("pchs_avg_pric", "0") or "0")
            current_price = float(item.get("prpr", "0") or "0")
            pnl = float(item.get("evlu_pfls_amt", "0") or "0")
            pnl_pct = float(item.get("evlu_pfls_rt", "0") or "0")

            positions.append(Position(
                ticker=ticker,
                ticker_name=item.get("prdt_name", ticker),
                qty=qty,
                avg_price=avg_price,
                current_price=current_price,
                pnl=pnl,
                pnl_pct=pnl_pct,
            ))

        return positions

    def execute_exits(
        self,
        positions: List[Position],
        data: Optional[Dict[str, pd.DataFrame]] = None,
    ) -> List[OrderResult]:
        """
        손절/익절/시간손절 확인 후 매도 실행

        Args:
            positions: 현재 보유 포지션 리스트
            data: 종목별 가격 데이터 (ATR 기반 동적 손절용)
        """
        results = []

        for pos in positions:
            should_exit = False
            exit_reason = ""

            # pnl_pct는 백분율 (예: -4.29 = -4.29%), config는 비율 (0.03 = 3%)
            pnl_pct = pos.pnl_pct / 100

            # 손절
            if pnl_pct <= -self.config.risk.stop_loss_pct:
                should_exit = True
                exit_reason = f"손절 ({pnl_pct:.2%})"

            # 익절
            elif pnl_pct >= self.config.risk.take_profit_pct:
                should_exit = True
                exit_reason = f"익절 ({pnl_pct:.2%})"

            # 시간손절
            elif pos.holding_days >= self.config.risk.time_stop_days:
                should_exit = True
                exit_reason = f"시간손절 ({pos.holding_days}일)"

            if not should_exit:
                continue

            logger.info(
                f"EXIT: {pos.ticker} ({pos.ticker_name}) - {exit_reason}"
            )

            if self.config.live.dry_run:
                logger.info(
                    f"[DRY RUN] 매도 주문: {pos.ticker} "
                    f"{pos.qty}주 @ {pos.current_price:,.0f}원"
                )
                results.append(OrderResult(
                    ticker=pos.ticker,
                    side="sell",
                    qty=pos.qty,
                    price=int(pos.current_price),
                    success=True,
                    message=f"DRY RUN - {exit_reason}",
                ))
            else:
                result = self._execute_order(
                    pos.ticker, "sell", pos.qty, 0,  # 시장가 매도
                )
                result.message = exit_reason
                results.append(result)

        return results

    def get_account_summary(self) -> Dict:
        """계좌 잔액, 평가금액, 손익 요약"""
        try:
            _, summary = self.kis.get_balance()
        except Exception as e:
            logger.error(f"계좌 요약 조회 실패: {e}")
            return {
                "total_eval": 0,
                "total_deposit": 0,
                "total_pnl": 0,
                "total_pnl_pct": 0,
            }

        # summary가 list로 올 수도 있음 (KISClient에서 변환하지만 안전장치)
        if isinstance(summary, list):
            summary = summary[0] if summary else {}

        return {
            "total_eval": int(summary.get("tot_evlu_amt", "0") or "0"),
            "total_deposit": int(summary.get("dnca_tot_amt", "0") or "0"),
            "total_pnl": int(summary.get("evlu_pfls_smtl_amt", "0") or "0"),
            "total_pnl_pct": float(summary.get("evlu_pfls_rt", "0") or "0"),
        }

    def run_daily_cycle(self, signals: Optional[List[Signal]] = None) -> Dict:
        """
        전체 일간 매매 사이클

        1. 잔고 조회 → 기존 포지션 exit 체크
        2. 신규 시그널 매수 실행
        3. 결과 리포트 반환
        """
        logger.info("=" * 60)
        logger.info("  일간 매매 사이클 시작")
        logger.info(f"  모드: {'DRY RUN' if self.config.live.dry_run else 'LIVE'}")
        logger.info(f"  환경: {'실전' if self.config.kis.is_production else '모의'}")
        logger.info("=" * 60)

        report: Dict = {
            "timestamp": datetime.now().isoformat(),
            "mode": "dry_run" if self.config.live.dry_run else "live",
            "env": "production" if self.config.kis.is_production else "paper",
            "exits": [],
            "entries": [],
            "account": {},
        }

        # 1. 잔고 조회 & exit 체크
        positions = self.get_positions()
        logger.info(f"현재 보유: {len(positions)}개 종목")

        if positions:
            exit_results = self.execute_exits(positions)
            report["exits"] = [
                {"ticker": r.ticker, "side": r.side, "qty": r.qty, "message": r.message}
                for r in exit_results
            ]

        # 2. 신규 매수
        if signals:
            entry_results = self.execute_signals(signals)
            report["entries"] = [
                {"ticker": r.ticker, "qty": r.qty, "price": r.price, "success": r.success}
                for r in entry_results
            ]

        # 3. 계좌 요약
        report["account"] = self.get_account_summary()

        logger.info("일간 매매 사이클 완료")
        return report

    def _execute_order(
        self, ticker: str, side: str, qty: int, price: int,
    ) -> OrderResult:
        """실제 KIS 주문 실행"""
        try:
            result = self.kis.order_cash(ticker, side, qty, price)
            order_no = result.get("ODNO", result.get("odno", ""))
            return OrderResult(
                ticker=ticker,
                side=side,
                qty=qty,
                price=price,
                success=True,
                order_no=order_no,
                message="주문 성공",
            )
        except Exception as e:
            logger.error(f"주문 실패: {ticker} {side} {qty}주 - {e}")
            return OrderResult(
                ticker=ticker,
                side=side,
                qty=qty,
                price=price,
                success=False,
                message=str(e),
            )
