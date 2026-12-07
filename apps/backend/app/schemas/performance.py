"""From~To 기간 투자성과 리포트 & 일별 스냅샷 Pydantic v2 스키마."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import DecimalStr, OrmBase


class DailySnapshotResponse(OrmBase):
    id: int
    snapshot_date: str
    portfolio_id: int | None
    scope_type: str
    portfolio_key_snapshot: str
    total_eval_krw: DecimalStr
    cumulative_principal_krw: DecimalStr
    usd_krw_rate: DecimalStr
    source: str
    captured_at: datetime


class ScopePerformanceRow(BaseModel):
    scope_type: Literal["TOTAL", "PORTFOLIO"]
    portfolio_id: int | None = None
    name: str
    resolved_start_date: str | None = None
    resolved_end_date: str | None = None
    is_live_end: bool = False
    start_source: Literal["DAILY", "MONTHLY", "LIVE", "NONE"] = "NONE"
    start_eval_krw: DecimalStr = Decimal("0.0000")
    end_eval_krw: DecimalStr = Decimal("0.0000")
    net_cash_flow_krw: DecimalStr = Decimal("0.0000")
    weighted_principal_krw: DecimalStr = Decimal("0.0000")
    investment_profit_krw: DecimalStr = Decimal("0.0000")
    return_pct: DecimalStr | None = None
    twr_return_pct: DecimalStr | None = None
    has_data: bool = False


class DailySeriesPoint(BaseModel):
    date: str
    eval_krw: DecimalStr
    principal_krw: DecimalStr
    period_profit_krw: DecimalStr
    period_return_pct: DecimalStr | None = None
    is_live: bool = False


class PerformanceReportResponse(BaseModel):
    from_date: str
    to_date: str
    today_kst: str
    selected_scope_type: Literal["TOTAL", "PORTFOLIO"]
    selected_portfolio_key: str | None = None
    available_from: str | None = None
    available_to: str | None = None
    recorded_days: int = 0
    total: ScopePerformanceRow
    summary: ScopePerformanceRow
    portfolios: list[ScopePerformanceRow] = Field(default_factory=list)
    daily_series: list[DailySeriesPoint] = Field(default_factory=list)
