"""대시보드 통합 평가 응답 스키마 (Decimal -> 문자열 직렬화)."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from app.schemas.common import DecimalStr, OrmBase


class EvaluatedHoldingResponse(OrmBase):
    holding_id: int
    asset_class_id: int
    account_id: int
    account_name: str
    account_sync_mode: str
    name: str
    ticker: str
    market_type: str
    currency: str
    sub_target_weight_pct: DecimalStr
    price_source: Literal["MANUAL_OVERRIDE", "FIXED_CASH", "MARKET_QUOTE", "UNAVAILABLE"]
    applied_native_price: DecimalStr
    applied_price_krw: DecimalStr
    is_quote_stale: bool
    quote_status: str = "SUCCESS"
    quote_error: str | None = None
    quantity: DecimalStr
    invested_amount_krw: DecimalStr
    avg_buy_price_krw: DecimalStr
    eval_amount_krw: DecimalStr
    profit_krw: DecimalStr
    return_pct: DecimalStr | None = None
    effective_target_weight_pct: DecimalStr
    current_weight_pct: DecimalStr
    ideal_amount_krw: DecimalStr
    red_buy_krw: DecimalStr


class EvaluatedAssetClassResponse(OrmBase):
    asset_class_id: int
    name: str
    target_weight_pct: DecimalStr
    invested_amount_krw: DecimalStr
    eval_amount_krw: DecimalStr
    profit_krw: DecimalStr
    return_pct: DecimalStr | None = None
    current_weight_pct: DecimalStr
    weight_diff_pct: DecimalStr
    ideal_amount_krw: DecimalStr
    red_buy_krw: DecimalStr
    holdings: list[EvaluatedHoldingResponse]


class EvaluatedPortfolioResponse(OrmBase):
    portfolio_id: int
    name: str
    total_invested_krw: DecimalStr
    total_eval_krw: DecimalStr
    total_profit_krw: DecimalStr
    total_return_pct: DecimalStr | None = None
    total_target_weight_pct: DecimalStr
    total_current_weight_pct: DecimalStr
    total_ideal_krw: DecimalStr
    total_red_buy_krw: DecimalStr
    rebalance_due: bool = False
    rebalance_due_label: str | None = None
    has_cash_flows: bool = False
    net_contributed_krw: DecimalStr | None = None
    net_profit_krw: DecimalStr | None = None
    net_return_pct: DecimalStr | None = None
    asset_classes: list[EvaluatedAssetClassResponse]


class EvaluatedAccountSummaryResponse(OrmBase):
    account_id: int
    name: str
    institution_name: str
    account_type: str
    sync_mode: str
    invested_amount_krw: DecimalStr
    eval_amount_krw: DecimalStr
    profit_krw: DecimalStr
    return_pct: DecimalStr | None = None
    weight_of_total_pct: DecimalStr
    cash_balance_krw: DecimalStr
    cash_balance_usd: DecimalStr
    holding_count: int
    last_synced_at: datetime | None = None
    last_sync_status: str
    last_sync_error: str | None = None


class FullDashboardResponse(OrmBase):
    total_invested_krw: DecimalStr
    total_eval_krw: DecimalStr
    total_profit_krw: DecimalStr
    total_return_pct: DecimalStr | None = None
    usd_krw_rate: DecimalStr
    fx_fetched_at: datetime | None = None
    fx_status: str
    last_account_synced_at: datetime | None = None
    last_quote_synced_at: datetime | None = None
    sync_in_progress: bool
    cooldown_remaining_seconds: int
    portfolios: list[EvaluatedPortfolioResponse]
    accounts: list[EvaluatedAccountSummaryResponse]
    has_cash_flows: bool = False
    net_contributed_krw: DecimalStr | None = None
    net_profit_krw: DecimalStr | None = None
    net_return_pct: DecimalStr | None = None
