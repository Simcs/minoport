"""포트폴리오별 외부 순입금 원장 서비스."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.orm import Session

from app.core.errors import bad_request, not_found
from app.repositories.cash_flow_repo import CashFlowRepo, signed_flow_amount
from app.repositories.portfolio_repo import PortfolioRepo
from app.schemas.cash_flows import (
    CashFlowCreateRequest,
    CashFlowItemResponse,
    CashFlowListResponse,
    PortfolioCashFlowSummary,
)

ZERO = Decimal("0.0000")
Q4 = Decimal("0.0001")


class CashFlowService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = CashFlowRepo(db)
        self.portfolio_repo = PortfolioRepo(db)

    def list_cash_flows(self, portfolio_id: int | None = None) -> CashFlowListResponse:
        portfolios = self.portfolio_repo.list_active_with_tree()
        name_map = {p.id: p.name for p in portfolios}

        all_flows = self.repo.list(portfolio_id=None)
        filtered_flows = (
            [f for f in all_flows if f.portfolio_id == portfolio_id]
            if portfolio_id is not None
            else all_flows
        )

        summaries: list[PortfolioCashFlowSummary] = []
        total_net = ZERO
        for p in portfolios:
            p_flows = [f for f in all_flows if f.portfolio_id == p.id]
            init_sum = ZERO
            dep_sum = ZERO
            wd_sum = ZERO
            net_sum = ZERO
            for f in p_flows:
                amt = Decimal(f.amount_krw).quantize(Q4, rounding=ROUND_HALF_UP)
                if f.flow_type == "INITIAL_PRINCIPAL":
                    init_sum += amt
                    net_sum += amt
                elif f.flow_type == "DEPOSIT":
                    dep_sum += amt
                    net_sum += amt
                else:
                    wd_sum += amt
                    net_sum -= amt
            total_net += net_sum
            summaries.append(
                PortfolioCashFlowSummary(
                    portfolio_id=p.id,
                    portfolio_name=p.name,
                    has_cash_flows=len(p_flows) > 0,
                    net_contributed_krw=net_sum.quantize(Q4, rounding=ROUND_HALF_UP),
                    initial_principal_krw=init_sum.quantize(Q4, rounding=ROUND_HALF_UP),
                    total_deposited_krw=dep_sum.quantize(Q4, rounding=ROUND_HALF_UP),
                    total_withdrawn_krw=wd_sum.quantize(Q4, rounding=ROUND_HALF_UP),
                    entry_count=len(p_flows),
                )
            )

        items = [
            CashFlowItemResponse(
                id=f.id,
                portfolio_id=f.portfolio_id,
                portfolio_name=name_map.get(f.portfolio_id, f"포트폴리오 #{f.portfolio_id}"),
                flow_date=f.flow_date,
                flow_type=f.flow_type,  # type: ignore[arg-type]
                amount_krw=Decimal(f.amount_krw).quantize(Q4, rounding=ROUND_HALF_UP),
                signed_amount_krw=signed_flow_amount(f.flow_type, Decimal(f.amount_krw)).quantize(
                    Q4, rounding=ROUND_HALF_UP
                ),
                memo=f.memo,
                created_at=f.created_at,
            )
            for f in filtered_flows
        ]

        return CashFlowListResponse(
            total_net_contributed_krw=total_net.quantize(Q4, rounding=ROUND_HALF_UP),
            portfolios=summaries,
            items=items,
        )

    def create_cash_flow(self, req: CashFlowCreateRequest) -> CashFlowItemResponse:
        portfolio = self.portfolio_repo.get(req.portfolio_id)
        if portfolio is None:
            raise not_found("포트폴리오를 찾을 수 없습니다.", "PORTFOLIO_NOT_FOUND")
        amt = req.amount_krw.quantize(Q4, rounding=ROUND_HALF_UP)
        if amt <= ZERO:
            raise bad_request("금액은 0보다 커야 합니다.", "INVALID_AMOUNT")

        row = self.repo.create(
            portfolio_id=req.portfolio_id,
            flow_date=req.flow_date,
            flow_type=req.flow_type,
            amount_krw=amt,
            memo=req.memo.strip() if req.memo and req.memo.strip() else None,
        )
        self.db.commit()
        self.db.refresh(row)
        return CashFlowItemResponse(
            id=row.id,
            portfolio_id=row.portfolio_id,
            portfolio_name=portfolio.name,
            flow_date=row.flow_date,
            flow_type=row.flow_type,  # type: ignore[arg-type]
            amount_krw=Decimal(row.amount_krw).quantize(Q4, rounding=ROUND_HALF_UP),
            signed_amount_krw=signed_flow_amount(row.flow_type, Decimal(row.amount_krw)).quantize(
                Q4, rounding=ROUND_HALF_UP
            ),
            memo=row.memo,
            created_at=row.created_at,
        )

    def delete_cash_flow(self, flow_id: int) -> None:
        row = self.repo.get(flow_id)
        if row is None:
            raise not_found("입출금 내역을 찾을 수 없습니다.", "CASH_FLOW_NOT_FOUND")
        self.repo.delete(row)
        self.db.commit()
