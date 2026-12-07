"""포트폴리오별 외부 순입금(입출금 원장) 리포지토리."""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import PortfolioCashFlow

ZERO = Decimal("0.0000")


def signed_flow_amount(flow_type: str, amount_krw: Decimal) -> Decimal:
    return -amount_krw if flow_type == "WITHDRAWAL" else amount_krw


class CashFlowRepo:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, flow_id: int) -> PortfolioCashFlow | None:
        return self.db.get(PortfolioCashFlow, flow_id)

    def list(self, portfolio_id: int | None = None) -> list[PortfolioCashFlow]:
        stmt = select(PortfolioCashFlow)
        if portfolio_id is not None:
            stmt = stmt.where(PortfolioCashFlow.portfolio_id == portfolio_id)
        stmt = stmt.order_by(PortfolioCashFlow.flow_date.desc(), PortfolioCashFlow.id.desc())
        return list(self.db.scalars(stmt))

    def list_all_asc(self) -> list[PortfolioCashFlow]:
        stmt = select(PortfolioCashFlow).order_by(
            PortfolioCashFlow.flow_date.asc(), PortfolioCashFlow.id.asc()
        )
        return list(self.db.scalars(stmt))

    def create(
        self,
        *,
        portfolio_id: int,
        flow_date: str,
        flow_type: str,
        amount_krw: Decimal,
        memo: str | None = None,
    ) -> PortfolioCashFlow:
        row = PortfolioCashFlow(
            portfolio_id=portfolio_id,
            flow_date=flow_date,
            flow_type=flow_type,
            amount_krw=amount_krw,
            memo=memo,
        )
        self.db.add(row)
        self.db.flush()
        return row

    def delete(self, row: PortfolioCashFlow) -> None:
        self.db.delete(row)
        self.db.flush()

    def net_by_portfolio(self) -> dict[int, Decimal]:
        """포트폴리오 ID별 누적 순입금 합계 (기록이 있는 포트폴리오만 키에 포함)."""
        totals: dict[int, Decimal] = {}
        for row in self.list_all_asc():
            prev = totals.get(row.portfolio_id, ZERO)
            totals[row.portfolio_id] = prev + signed_flow_amount(row.flow_type, Decimal(row.amount_krw))
        return totals

    def monthly_net_by_portfolio(self, year_month: str) -> dict[int, Decimal]:
        """특정 YYYY-MM 기간 중 DEPOSIT/WITHDRAWAL(초기 기준 제외) 순입금 합계."""
        prefix = f"{year_month}-"
        totals: dict[int, Decimal] = defaultdict(lambda: ZERO)
        for row in self.list_all_asc():
            if row.flow_date.startswith(prefix) and row.flow_type in ("DEPOSIT", "WITHDRAWAL"):
                totals[row.portfolio_id] += signed_flow_amount(row.flow_type, Decimal(row.amount_krw))
        return dict(totals)
