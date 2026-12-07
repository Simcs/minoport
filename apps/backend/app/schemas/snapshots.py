"""월별 스냅샷 · 자산 추이 · 구간 수익률 Pydantic v2 스키마."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import DecimalStr, OrmBase

PeriodKey = Literal["ALL", "YTD", "1Y", "6M", "3M", "1M"]


class MonthlySnapshotResponse(OrmBase):
    id: int
    year_month: str
    portfolio_id: int | None
    scope_type: str
    portfolio_key_snapshot: str
    monthly_contribution_krw: DecimalStr
    cumulative_principal_krw: DecimalStr
    total_eval_krw: DecimalStr
    profit_krw: DecimalStr
    return_pct: DecimalStr | None
    source: str
    captured_at: datetime


class SnapshotCaptureRequest(BaseModel):
    year_month: str | None = Field(default=None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    monthly_contribution_overrides: dict[str, Decimal] = Field(default_factory=dict)


class SnapshotManualCreateRequest(BaseModel):
    year_month: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    scope_type: Literal["TOTAL", "PORTFOLIO"] = "TOTAL"
    portfolio_key: str | None = None
    monthly_contribution_krw: Decimal = Decimal("0")
    cumulative_principal_krw: Decimal = Field(ge=Decimal("0"))
    total_eval_krw: Decimal = Field(ge=Decimal("0"))


class SnapshotUpdateRequest(BaseModel):
    monthly_contribution_krw: Decimal | None = None
    cumulative_principal_krw: Decimal | None = Field(default=None, ge=Decimal("0"))
    total_eval_krw: Decimal | None = Field(default=None, ge=Decimal("0"))


class PeriodReturnSummary(BaseModel):
    period: PeriodKey
    label: str
    start_label: str | None = None
    end_label: str | None = None
    start_eval_krw: DecimalStr = Decimal("0.0000")
    end_eval_krw: DecimalStr = Decimal("0.0000")
    net_contribution_krw: DecimalStr = Decimal("0.0000")
    period_profit_krw: DecimalStr = Decimal("0.0000")
    dietz_return_pct: DecimalStr | None = None
    twr_return_pct: DecimalStr | None = None
    has_sufficient_data: bool = False
    has_estimated_history: bool = False


class SnapshotHistoryResponse(BaseModel):
    scope_type: Literal["TOTAL", "PORTFOLIO"]
    portfolio_key: str | None
    available_portfolio_keys: list[str]
    items: list[MonthlySnapshotResponse]
    period_returns: list[PeriodReturnSummary] = Field(default_factory=list)
