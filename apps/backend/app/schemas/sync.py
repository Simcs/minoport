"""동기화 및 수동 보정 요청/응답 스키마."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.schemas.common import OrmBase


class SyncRunSummary(OrmBase):
    synced_at: datetime
    scopes: list[str]
    fx_updated: bool
    fx_error: str | None = None
    quotes_succeeded: int
    quotes_failed: int
    accounts_succeeded: int
    accounts_failed: int
    unmatched_tickers: dict[str, list[str]]
    skipped_due_to_lock: bool = False


class SyncStatusResponse(OrmBase):
    sync_in_progress: bool
    cooldown_remaining_seconds: int
    last_account_synced_at: datetime | None = None
    last_quote_synced_at: datetime | None = None
    fx_status: str
    fx_fetched_at: datetime | None = None


class ManualBalanceUpdateRequest(BaseModel):
    quantity: Decimal = Field(ge=Decimal("0"))
    invested_amount_krw: Decimal = Field(ge=Decimal("0"))


class ManualPriceOverrideRequest(BaseModel):
    manual_price_override: Decimal | None = None
