"""계좌 스키마 (계좌번호 평문/암호문 비노출, 마스킹만 반환)."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import DecimalStr, OrmBase

AccountTypeLiteral = Literal["BROKERAGE", "ISA", "PENSION", "CMA", "GOLD_SPOT", "CRYPTO"]
SyncModeLiteral = Literal["FULL_AUTO", "SYNC_ONLY", "MANUAL"]


class AccountCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    institution_name: str = Field(min_length=1, max_length=100)
    account_type: AccountTypeLiteral
    sync_mode: SyncModeLiteral
    credential_id: int | None = None
    account_number: str | None = Field(default=None, max_length=64)
    cash_balance_krw: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    cash_balance_usd: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    is_active: bool = True


class AccountUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    institution_name: str | None = Field(default=None, min_length=1, max_length=100)
    account_type: AccountTypeLiteral | None = None
    sync_mode: SyncModeLiteral | None = None
    credential_id: int | None = None
    account_number: str | None = Field(default=None, max_length=64)
    cash_balance_krw: Decimal | None = Field(default=None, ge=Decimal("0"))
    cash_balance_usd: Decimal | None = Field(default=None, ge=Decimal("0"))
    is_active: bool | None = None


class AccountOut(OrmBase):
    id: int
    name: str
    institution_name: str
    account_type: str
    sync_mode: str
    credential_id: int | None
    account_number_masked: str | None
    cash_balance_krw: DecimalStr
    cash_balance_usd: DecimalStr
    is_active: bool
    last_synced_at: datetime | None
    last_sync_status: str
    created_at: datetime
    updated_at: datetime
