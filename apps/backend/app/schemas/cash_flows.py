"""포트폴리오별 외부 순입금(입출금 원장) 스키마."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import DecimalStr, OrmBase

CashFlowType = Literal["INITIAL_PRINCIPAL", "DEPOSIT", "WITHDRAWAL"]


class CashFlowCreateRequest(BaseModel):
    portfolio_id: int
    flow_date: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$")
    flow_type: CashFlowType
    amount_krw: Decimal = Field(gt=Decimal("0"))
    memo: str | None = Field(default=None, max_length=255)


class CashFlowItemResponse(OrmBase):
    id: int
    portfolio_id: int
    portfolio_name: str
    flow_date: str
    flow_type: CashFlowType
    amount_krw: DecimalStr
    signed_amount_krw: DecimalStr
    memo: str | None
    created_at: datetime


class PortfolioCashFlowSummary(BaseModel):
    portfolio_id: int
    portfolio_name: str
    has_cash_flows: bool
    net_contributed_krw: DecimalStr
    initial_principal_krw: DecimalStr
    total_deposited_krw: DecimalStr
    total_withdrawn_krw: DecimalStr
    entry_count: int


class CashFlowListResponse(BaseModel):
    total_net_contributed_krw: DecimalStr
    portfolios: list[PortfolioCashFlowSummary]
    items: list[CashFlowItemResponse]
