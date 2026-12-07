"""매매 계획 · 실행 · 수동 체결 반영 · 이력 조회 Pydantic v2 스키마."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import DecimalStr, OrmBase


class FundingSourceItem(BaseModel):
    account_id: int
    account_name: str
    account_type: str
    sync_mode: str
    available_krw: DecimalStr
    available_usd: DecimalStr
    available_usd_in_krw: DecimalStr
    total_available_krw: DecimalStr
    source_label: str


class FundingSourceResponse(BaseModel):
    usd_krw_rate: DecimalStr
    sources: list[FundingSourceItem]


class TradePlanRequest(BaseModel):
    portfolio_id: int
    batch_type: Literal["MONTHLY_BUY", "REBALANCE"]
    allocation_mode: Literal["DEVIATION_ADJUSTED", "FIXED_WEIGHT"] = "DEVIATION_ADJUSTED"
    deposit_amount_krw: Decimal | None = None
    price_type_overrides: dict[int, Literal["MARKET", "LIMIT"]] = Field(default_factory=dict)
    persist: bool = True


class PlannedOrderLineResponse(BaseModel):
    holding_id: int
    account_id: int
    account_name: str
    asset_class_name: str
    holding_name: str
    ticker: str
    market_type: str
    currency: str
    channel: Literal["AUTO_API", "MANUAL_GUIDE"]
    side: Literal["BUY", "SELL"]
    default_price_type: Literal["MARKET", "LIMIT"]
    target_delta_krw: DecimalStr
    normalized_price_native: DecimalStr
    normalized_price_krw: DecimalStr
    order_qty: DecimalStr
    estimated_amount_krw: DecimalStr
    skipped_reason: str | None = None
    expected_post_weight_pct: DecimalStr


class TradeOrderItemResponse(OrmBase):
    id: int
    batch_id: int
    holding_id: int | None
    account_id: int | None
    account_name_snapshot: str
    asset_class_name_snapshot: str
    holding_name_snapshot: str
    ticker_snapshot: str
    channel: str
    side: str
    price_type: str
    requested_qty: DecimalStr
    requested_price_krw: DecimalStr
    requested_amount_krw: DecimalStr
    executed_qty: DecimalStr
    executed_price_krw: DecimalStr | None
    broker_order_id: str | None
    status: str
    error_message: str | None
    updated_at: datetime


class TradePlanPreviewResponse(BaseModel):
    batch_id: int | None = None
    portfolio_id: int
    portfolio_name: str
    usd_krw_rate: DecimalStr
    batch_type: Literal["MONTHLY_BUY", "REBALANCE"]
    allocation_mode: Literal["FIXED_WEIGHT", "DEVIATION_ADJUSTED", "REBALANCE_TARGET"]
    deposit_amount_krw: DecimalStr
    current_total_eval_krw: DecimalStr
    projected_total_eval_krw: DecimalStr
    total_buy_krw: DecimalStr
    total_sell_krw: DecimalStr
    estimated_residual_cash_krw: DecimalStr
    no_action_needed: bool
    auto_items: list[PlannedOrderLineResponse]
    manual_items: list[PlannedOrderLineResponse]
    skipped_items: list[PlannedOrderLineResponse]
    persisted_items: list[TradeOrderItemResponse] = Field(default_factory=list)


class TradeBatchExecuteRequest(BaseModel):
    execution_mode: Literal["APPROVAL_EXECUTE", "DRY_RUN"] = "APPROVAL_EXECUTE"


class ManualConfirmRequest(BaseModel):
    executed_qty: Decimal | None = None
    executed_price_krw: Decimal | None = None


class TradeBatchSummaryResponse(OrmBase):
    id: int
    portfolio_id: int | None
    portfolio_name_snapshot: str
    batch_type: str
    allocation_mode: str
    execution_mode: str
    status: str
    deposit_amount_krw: DecimalStr
    usd_krw_rate_snapshot: DecimalStr
    created_at: datetime
    executed_at: datetime | None


class TradeBatchDetailResponse(BaseModel):
    batch: TradeBatchSummaryResponse
    items: list[TradeOrderItemResponse]
