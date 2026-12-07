"""포트폴리오별 외부 순입금(입출금 원장) 라우터."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_admin, get_db
from app.models import AdminUser
from app.schemas.cash_flows import (
    CashFlowCreateRequest,
    CashFlowItemResponse,
    CashFlowListResponse,
)
from app.services.cash_flow_service import CashFlowService

router = APIRouter(prefix="/api/cash-flows", tags=["cash-flows"])


@router.get("", response_model=CashFlowListResponse)
def list_cash_flows(
    portfolio_id: int | None = Query(default=None),
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return CashFlowService(db).list_cash_flows(portfolio_id=portfolio_id)


@router.post("", response_model=CashFlowItemResponse, status_code=status.HTTP_201_CREATED)
def create_cash_flow(
    body: CashFlowCreateRequest,
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return CashFlowService(db).create_cash_flow(body)


@router.delete("/{flow_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_cash_flow(
    flow_id: int,
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    CashFlowService(db).delete_cash_flow(flow_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
