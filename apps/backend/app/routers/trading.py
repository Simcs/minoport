"""여유금 배분 매수 · 정기 리밸런싱 · 수동 매매 가이드 체결 · 이력 라우터."""
from __future__ import annotations

from dataclasses import asdict
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.core.deps import get_current_admin, get_db, get_vault
from app.core.security import SecurityVault
from app.models import AdminUser
from app.schemas.trading import (
    FundingSourceResponse,
    ManualConfirmRequest,
    TradeBatchDetailResponse,
    TradeBatchExecuteRequest,
    TradeBatchSummaryResponse,
    TradeOrderItemResponse,
    TradePlanPreviewResponse,
    TradePlanRequest,
)
from app.services.trading_service import TradingService

router = APIRouter(prefix="/api/trading", tags=["trading"])


def _service(request: Request, db: Session, vault: SecurityVault) -> TradingService:
    adapter_factory = getattr(request.app.state, "trading_adapter_factory", None)
    return TradingService(db, vault, adapter_factory=adapter_factory)


@router.get("/funding-sources", response_model=FundingSourceResponse)
def get_funding_sources(
    request: Request,
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    return _service(request, db, vault).get_funding_sources()


@router.post("/plan", response_model=TradePlanPreviewResponse)
def create_trade_plan(
    body: TradePlanRequest,
    request: Request,
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    res = _service(request, db, vault).create_plan_preview(
        portfolio_id=body.portfolio_id,
        batch_type=body.batch_type,
        allocation_mode=body.allocation_mode,
        deposit_amount_krw=body.deposit_amount_krw,
        price_type_overrides=body.price_type_overrides,
        persist=body.persist,
    )
    planned = res["planned"]
    return TradePlanPreviewResponse(
        batch_id=res["batch_id"],
        portfolio_id=res["portfolio_id"],
        portfolio_name=res["portfolio_name"],
        usd_krw_rate=res["usd_krw_rate"],
        batch_type=planned.batch_type,
        allocation_mode=planned.allocation_mode,
        deposit_amount_krw=planned.deposit_amount_krw,
        current_total_eval_krw=planned.current_total_eval_krw,
        projected_total_eval_krw=planned.projected_total_eval_krw,
        total_buy_krw=planned.total_buy_krw,
        total_sell_krw=planned.total_sell_krw,
        estimated_residual_cash_krw=planned.estimated_residual_cash_krw,
        no_action_needed=planned.no_action_needed,
        auto_items=[asdict(x) for x in planned.auto_items],  # type: ignore[misc]
        manual_items=[asdict(x) for x in planned.manual_items],  # type: ignore[misc]
        skipped_items=[asdict(x) for x in planned.skipped_items],  # type: ignore[misc]
        persisted_items=res["persisted_items"],
    )


@router.get("/batches", response_model=list[TradeBatchSummaryResponse])
def list_trade_batches(
    request: Request,
    portfolio_id: int | None = Query(default=None),
    execution_mode: Literal["APPROVAL_EXECUTE", "DRY_RUN"] | None = Query(default=None),
    batch_type: Literal["MONTHLY_BUY", "REBALANCE"] | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    return _service(request, db, vault).list_batches(
        portfolio_id=portfolio_id,
        execution_mode=execution_mode,
        batch_type=batch_type,
        limit=limit,
        offset=offset,
    )


@router.get("/batches/{batch_id}", response_model=TradeBatchDetailResponse)
def get_trade_batch_detail(
    batch_id: int,
    request: Request,
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    batch, items = _service(request, db, vault).get_batch_detail(batch_id)
    return TradeBatchDetailResponse(batch=batch, items=items)


@router.post("/batches/{batch_id}/execute", response_model=TradeBatchDetailResponse)
def execute_trade_batch(
    batch_id: int,
    body: TradeBatchExecuteRequest,
    request: Request,
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    batch, items = _service(request, db, vault).execute_batch(
        batch_id, execution_mode=body.execution_mode
    )
    return TradeBatchDetailResponse(batch=batch, items=items)


@router.post("/batches/{batch_id}/cancel", response_model=TradeBatchSummaryResponse)
def cancel_trade_batch(
    batch_id: int,
    request: Request,
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    return _service(request, db, vault).cancel_batch(batch_id)


@router.post("/items/{item_id}/confirm-manual", response_model=TradeOrderItemResponse)
def confirm_manual_guide_item(
    item_id: int,
    body: ManualConfirmRequest,
    request: Request,
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    item, _ = _service(request, db, vault).confirm_manual_guide_item(
        item_id,
        executed_qty=body.executed_qty,
        executed_price_krw=body.executed_price_krw,
    )
    return item


@router.post("/items/{item_id}/retry", response_model=TradeOrderItemResponse)
def retry_trade_order_item(
    item_id: int,
    request: Request,
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    return _service(request, db, vault).retry_order_item(item_id)


@router.post("/items/{item_id}/cancel", response_model=TradeOrderItemResponse)
def cancel_trade_order_item(
    item_id: int,
    request: Request,
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    return _service(request, db, vault).cancel_order_item(item_id)


@router.post("/items/{item_id}/refresh-status", response_model=TradeOrderItemResponse)
def refresh_trade_order_status(
    item_id: int,
    request: Request,
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    return _service(request, db, vault).refresh_order_status(item_id)
