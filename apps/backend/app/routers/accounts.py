"""계좌(3모드) CRUD 라우터."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_admin, get_db, get_vault
from app.core.security import SecurityVault
from app.models import AdminUser
from app.schemas.account import AccountCreateRequest, AccountOut, AccountUpdateRequest
from app.services.portfolio_config_service import PortfolioConfigService

router = APIRouter(prefix="/api/accounts", tags=["accounts"])


@router.get("", response_model=list[AccountOut])
def list_accounts(
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    return PortfolioConfigService(db, vault).list_accounts()


@router.post("", response_model=AccountOut, status_code=status.HTTP_201_CREATED)
def create_account(
    body: AccountCreateRequest,
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    return PortfolioConfigService(db, vault).create_account(body.model_dump())


@router.put("/{account_id}", response_model=AccountOut)
def update_account(
    account_id: int,
    body: AccountUpdateRequest,
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    return PortfolioConfigService(db, vault).update_account(
        account_id, body.model_dump(exclude_unset=True)
    )


@router.delete("/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(
    account_id: int,
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    PortfolioConfigService(db, vault).delete_account(account_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
