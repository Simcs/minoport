"""포트폴리오 · 자산군 · 하위 종목 스키마."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import DecimalStr, OrmBase

MarketTypeLiteral = Literal["KRX_EQUITY", "US_EQUITY", "UPBIT_CRYPTO", "KRX_GOLD", "FIXED_CASH"]
CurrencyLiteral = Literal["KRW", "USD"]


class HoldingWriteItem(BaseModel):
    id: int | None = None
    account_id: int
    name: str = Field(min_length=1, max_length=150)
    ticker: str = Field(min_length=1, max_length=50)
    market_type: MarketTypeLiteral
    currency: CurrencyLiteral
    sub_exchange: str | None = Field(default=None, max_length=20)
    sub_target_weight_pct: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"), le=Decimal("100"))
    quantity: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    invested_amount_krw: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    manual_price_override: Decimal | None = Field(default=None, ge=Decimal("0"))
    is_active: bool = True
    display_order: int = Field(default=0, ge=0)


class HoldingsReplaceRequest(BaseModel):
    holdings: list[HoldingWriteItem]


class HoldingOut(OrmBase):
    id: int
    asset_class_id: int
    account_id: int
    name: str
    ticker: str
    market_type: str
    currency: str
    sub_exchange: str | None
    sub_target_weight_pct: DecimalStr
    quantity: DecimalStr
    invested_amount_krw: DecimalStr
    avg_buy_price_krw: DecimalStr
    manual_price_override: DecimalStr | None
    is_active: bool
    display_order: int
    updated_at: datetime


class AssetClassWriteItem(BaseModel):
    id: int | None = None
    name: str = Field(min_length=1, max_length=100)
    target_weight_pct: Decimal = Field(ge=Decimal("0"), le=Decimal("100"))
    display_order: int | None = Field(default=None, ge=0)


class AssetClassesReplaceRequest(BaseModel):
    asset_classes: list[AssetClassWriteItem]


class AssetClassOut(OrmBase):
    id: int
    portfolio_id: int
    name: str
    target_weight_pct: DecimalStr
    display_order: int
    holdings: list[HoldingOut] = Field(default_factory=list)


class PortfolioCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    rebalance_month: int | None = Field(default=None, ge=1, le=12)
    rebalance_day: int | None = Field(default=None, ge=1, le=31)
    display_order: int = Field(default=0, ge=0)
    is_active: bool = True


class PortfolioUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    rebalance_month: int | None = Field(default=None, ge=1, le=12)
    rebalance_day: int | None = Field(default=None, ge=1, le=31)
    display_order: int | None = Field(default=None, ge=0)
    is_active: bool | None = None


class PortfolioOut(OrmBase):
    id: int
    name: str
    rebalance_month: int | None
    rebalance_day: int | None
    display_order: int
    is_active: bool
    created_at: datetime
    updated_at: datetime
    asset_classes: list[AssetClassOut] = Field(default_factory=list)
