"""포트폴리오 · 자산군 세팅비중 · 하위 종목 세부 비중 라우터."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_admin, get_db, get_vault
from app.core.security import SecurityVault
from app.models import AdminUser
from app.schemas.portfolio import (
    AssetClassesReplaceRequest,
    AssetClassOut,
    HoldingOut,
    HoldingsReplaceRequest,
    PortfolioCreateRequest,
    PortfolioOut,
    PortfolioUpdateRequest,
)
from app.services.portfolio_config_service import PortfolioConfigService

router = APIRouter(prefix="/api", tags=["portfolios"])


@router.get("/portfolios", response_model=list[PortfolioOut])
def list_portfolios(
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    return PortfolioConfigService(db, vault).list_portfolios()


@router.get("/portfolios/{portfolio_id}", response_model=PortfolioOut)
def get_portfolio(
    portfolio_id: int,
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    return PortfolioConfigService(db, vault).get_portfolio(portfolio_id)


@router.post("/portfolios", response_model=PortfolioOut, status_code=status.HTTP_201_CREATED)
def create_portfolio(
    body: PortfolioCreateRequest,
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    return PortfolioConfigService(db, vault).create_portfolio(body.model_dump())


@router.put("/portfolios/{portfolio_id}", response_model=PortfolioOut)
def update_portfolio(
    portfolio_id: int,
    body: PortfolioUpdateRequest,
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    return PortfolioConfigService(db, vault).update_portfolio(
        portfolio_id, body.model_dump(exclude_unset=True)
    )


@router.delete("/portfolios/{portfolio_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_portfolio(
    portfolio_id: int,
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    PortfolioConfigService(db, vault).delete_portfolio(portfolio_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/portfolios/{portfolio_id}/asset-classes", response_model=PortfolioOut)
def replace_asset_classes(
    portfolio_id: int,
    body: AssetClassesReplaceRequest,
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    items = [item.model_dump() for item in body.asset_classes]
    return PortfolioConfigService(db, vault).replace_asset_classes(portfolio_id, items)


@router.get("/asset-classes/{asset_class_id}/holdings", response_model=list[HoldingOut])
def list_holdings_in_asset_class(
    asset_class_id: int,
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    svc = PortfolioConfigService(db, vault)
    svc.get_asset_class(asset_class_id)
    return svc.holdings.list_by_asset_class(asset_class_id)


@router.put("/asset-classes/{asset_class_id}/holdings", response_model=AssetClassOut)
def replace_holdings(
    asset_class_id: int,
    body: HoldingsReplaceRequest,
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    items = [item.model_dump() for item in body.holdings]
    return PortfolioConfigService(db, vault).replace_holdings(asset_class_id, items)
