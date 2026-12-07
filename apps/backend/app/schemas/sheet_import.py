"""구글 시트 이관 미리보기 및 실행 응답 스키마."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.schemas.common import DecimalStr


class PreviewHoldingOut(BaseModel):
    row: int
    name: str
    account_name: str
    ticker: str
    market_type: str
    currency: str
    sub_exchange: str | None
    quantity: DecimalStr
    invested_amount_krw: DecimalStr
    current_price: DecimalStr | None
    sub_target_weight_pct: DecimalStr


class PreviewAssetClassOut(BaseModel):
    name: str
    target_weight_pct: DecimalStr | None
    holdings: list[PreviewHoldingOut] = Field(default_factory=list)


class PreviewPortfolioOut(BaseModel):
    name: str
    monthly_budget_krw: DecimalStr
    asset_classes: list[PreviewAssetClassOut] = Field(default_factory=list)


class PreviewAccountOut(BaseModel):
    name: str
    institution_name: str
    account_type: str


class PreviewSnapshotOut(BaseModel):
    row: int
    year_month: str
    monthly_contribution_krw: DecimalStr
    cumulative_principal_krw: DecimalStr
    total_eval_krw: DecimalStr


class SheetPreviewOut(BaseModel):
    portfolios: list[PreviewPortfolioOut]
    accounts: list[PreviewAccountOut]
    snapshots: list[PreviewSnapshotOut]
    snapshot_count: int
    summary: dict[str, Any]
    warnings: list[str]
    errors: list[str]
    error_details: list[dict[str, Any]] = Field(default_factory=list)


class SheetExecuteOut(BaseModel):
    mode: str
    portfolios_created: int
    portfolios_updated: int
    holdings_created: int
    holdings_updated: int
    accounts_created: int
    snapshots_upserted: int
    warnings: list[str]
