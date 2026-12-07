"""MANUAL 계좌 보유 보정 및 수동 현재가 오버라이드 라우터."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import get_current_admin, get_db, get_vault
from app.core.security import SecurityVault
from app.models import AdminUser
from app.schemas.portfolio import HoldingOut
from app.schemas.sync import ManualBalanceUpdateRequest, ManualPriceOverrideRequest
from app.services.sync_service import SyncService

router = APIRouter(prefix="/api/holdings", tags=["holdings"])


@router.patch("/{holding_id}/manual-balance", response_model=HoldingOut)
def update_manual_balance(
    holding_id: int,
    body: ManualBalanceUpdateRequest,
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    return SyncService(db, vault).update_manual_holding(
        holding_id, body.quantity, body.invested_amount_krw
    )


@router.patch("/{holding_id}/manual-price", response_model=HoldingOut)
def override_manual_price(
    holding_id: int,
    body: ManualPriceOverrideRequest,
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    return SyncService(db, vault).override_manual_price(
        holding_id, body.manual_price_override
    )
