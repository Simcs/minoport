"""읽기 전용 외부 공유 링크(서버 단 1,000만 원 환산 · 손익/계좌 비노출) 스키마."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.schemas.common import DecimalStr, OrmBase


class ShareLinkCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    expires_in_days: int | None = Field(default=None, ge=1, le=365)


class ShareLinkOut(OrmBase):
    id: int
    name: str
    token_prefix: str
    target_total_krw: DecimalStr
    expires_at: datetime | None
    last_accessed_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime


class ShareLinkCreatedOut(ShareLinkOut):
    token: str


class PublicSharedHolding(BaseModel):
    holding_id: int
    name: str
    ticker: str
    market_type: str
    currency: str
    applied_native_price: DecimalStr
    applied_price_krw: DecimalStr
    effective_target_weight_pct: DecimalStr
    current_weight_pct: DecimalStr
    scaled_quantity: DecimalStr
    scaled_eval_krw: DecimalStr
    scaled_ideal_krw: DecimalStr
    scaled_red_buy_krw: DecimalStr


class PublicSharedAssetClass(BaseModel):
    asset_class_id: int
    name: str
    target_weight_pct: DecimalStr
    current_weight_pct: DecimalStr
    weight_diff_pct: DecimalStr
    scaled_eval_krw: DecimalStr
    scaled_ideal_krw: DecimalStr
    scaled_red_buy_krw: DecimalStr
    holdings: list[PublicSharedHolding]


class PublicSharedPortfolio(BaseModel):
    portfolio_id: int
    name: str
    scaled_eval_krw: DecimalStr
    total_target_weight_pct: DecimalStr
    total_current_weight_pct: DecimalStr
    asset_classes: list[PublicSharedAssetClass]


class PublicSharedTrendPoint(BaseModel):
    year_month: str
    scaled_eval_krw: DecimalStr
    scaled_monthly_contribution_krw: DecimalStr


class PublicSharedDashboardResponse(BaseModel):
    share_name: str
    target_total_krw: DecimalStr
    total_eval_krw: DecimalStr
    usd_krw_rate: DecimalStr
    last_quote_synced_at: datetime | None
    portfolios: list[PublicSharedPortfolio]
    monthly_trend: list[PublicSharedTrendPoint]
