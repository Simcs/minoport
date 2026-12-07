export type SyncMode = "FULL_AUTO" | "SYNC_ONLY" | "MANUAL";
export type Provider = "KIS_REAL" | "KIS_PAPER" | "UPBIT";
export type VerifyStatus = "UNVERIFIED" | "SUCCESS" | "FAILED";
export type AccountType = "BROKERAGE" | "ISA" | "PENSION" | "CMA" | "GOLD_SPOT" | "CRYPTO";

export interface SetupStatus { needs_setup: boolean }
export interface TokenResponse { access_token: string; token_type?: string; expires_in?: number }
export interface AdminMe { id: number; username: string }

export interface ApiTokenItem {
  id: number; name: string; token_prefix: string;
  created_at: string; last_used_at: string | null; revoked_at: string | null;
}
export interface ApiTokenCreated extends ApiTokenItem { token: string }

export interface Credential {
  id: number; provider: Provider; label: string; masked_app_key: string;
  last_verified_at: string | null; last_verify_status: VerifyStatus; last_verify_message: string | null;
}
export interface VerifyResult { success: boolean; message?: string | null }

export interface Account {
  id: number; name: string; institution_name: string; account_type: AccountType;
  sync_mode: SyncMode; credential_id: number | null; account_number_masked: string | null;
  is_active: boolean;
}

export interface AssetClass { id?: number; name: string; target_weight_pct: string }
export interface Portfolio {
  id: number; name: string;
  rebalance_month?: number | null; rebalance_day?: number | null;
  is_active?: boolean;
  asset_classes?: AssetClass[];
}

export interface SheetPreview {
  portfolios?: { name: string; monthly_budget_krw?: string; asset_classes?: { name: string; target_weight_pct: string }[] }[];
  snapshot_count?: number;
  warnings?: string[];
  errors?: string[];
}
export interface SheetImportResult { summary?: Record<string, unknown> | string; [k: string]: unknown }
export type ImportMode = "REPLACE" | "UPSERT";

export type PriceSource = "MANUAL_OVERRIDE" | "FIXED_CASH" | "MARKET_QUOTE" | "UNAVAILABLE";

export interface EvaluatedHolding {
  holding_id: number;
  asset_class_id: number;
  account_id: number;
  account_name: string;
  account_sync_mode: SyncMode;
  name: string;
  ticker: string;
  market_type: string;
  currency: "KRW" | "USD";
  sub_target_weight_pct: string;
  price_source: PriceSource;
  applied_native_price: string;
  applied_price_krw: string;
  is_quote_stale: boolean;
  quote_status?: string;
  quote_error: string | null;
  quantity: string;
  invested_amount_krw: string;
  avg_buy_price_krw: string;
  eval_amount_krw: string;
  profit_krw: string;
  return_pct: string | null;
  effective_target_weight_pct: string;
  current_weight_pct: string;
  ideal_amount_krw: string;
  red_buy_krw: string;
}

export interface EvaluatedAssetClass {
  asset_class_id: number;
  name: string;
  target_weight_pct: string;
  invested_amount_krw: string;
  eval_amount_krw: string;
  profit_krw: string;
  return_pct: string | null;
  current_weight_pct: string;
  weight_diff_pct: string;
  ideal_amount_krw: string;
  red_buy_krw: string;
  holdings: EvaluatedHolding[];
}

export interface EvaluatedPortfolio {
  portfolio_id: number;
  name: string;
  total_invested_krw: string;
  total_eval_krw: string;
  total_profit_krw: string;
  total_return_pct: string | null;
  total_target_weight_pct: string;
  total_current_weight_pct: string;
  total_ideal_krw: string;
  total_red_buy_krw: string;
  rebalance_due?: boolean;
  rebalance_due_label?: string | null;
  has_cash_flows?: boolean;
  net_contributed_krw?: string | null;
  net_profit_krw?: string | null;
  net_return_pct?: string | null;
  asset_classes: EvaluatedAssetClass[];
}

export interface EvaluatedAccountSummary {
  account_id: number;
  name: string;
  institution_name: string;
  account_type: AccountType;
  sync_mode: SyncMode;
  invested_amount_krw: string;
  eval_amount_krw: string;
  profit_krw: string;
  return_pct: string | null;
  weight_of_total_pct: string;
  cash_balance_krw: string;
  cash_balance_usd: string;
  holding_count: number;
  last_synced_at: string | null;
  last_sync_status: string;
  last_sync_error: string | null;
}

export interface FullDashboardResponse {
  total_invested_krw: string;
  total_eval_krw: string;
  total_profit_krw: string;
  total_return_pct: string | null;
  usd_krw_rate: string;
  fx_fetched_at: string | null;
  fx_status: string;
  last_account_synced_at: string | null;
  last_quote_synced_at: string | null;
  sync_in_progress: boolean;
  cooldown_remaining_seconds: number;
  portfolios: EvaluatedPortfolio[];
  accounts: EvaluatedAccountSummary[];
  has_cash_flows?: boolean;
  net_contributed_krw?: string | null;
  net_profit_krw?: string | null;
  net_return_pct?: string | null;
}

export interface SyncStatusResponse {
  sync_in_progress: boolean;
  cooldown_remaining_seconds: number;
  last_account_synced_at: string | null;
  last_quote_synced_at: string | null;
  fx_status: string;
  fx_fetched_at: string | null;
}

export interface SyncRunSummary {
  synced_at: string;
  scopes: string[];
  fx_updated: boolean;
  fx_error: string | null;
  quotes_succeeded: number;
  quotes_failed: number;
  accounts_succeeded: number;
  accounts_failed: number;
  unmatched_tickers: Record<string, string[]>;
  skipped_due_to_lock: boolean;
}

// Unit 3 Types
export interface FundingSourceItem {
  account_id: number;
  account_name: string;
  account_type: AccountType;
  sync_mode: SyncMode;
  available_krw: string;
  available_usd: string;
  available_usd_in_krw: string;
  total_available_krw: string;
  source_label: string;
}

export interface FundingSourceResponse {
  usd_krw_rate: string;
  sources: FundingSourceItem[];
}

export type BatchType = "MONTHLY_BUY" | "REBALANCE";
export type AllocationMode = "DEVIATION_ADJUSTED" | "FIXED_WEIGHT" | "REBALANCE_TARGET";
export type ExecutionMode = "APPROVAL_EXECUTE" | "DRY_RUN";
export type PriceType = "MARKET" | "LIMIT";

export interface PlannedOrderLine {
  holding_id: number;
  account_id: number;
  account_name: string;
  asset_class_name: string;
  holding_name: string;
  ticker: string;
  market_type: string;
  currency: "KRW" | "USD";
  channel: "AUTO_API" | "MANUAL_GUIDE";
  side: "BUY" | "SELL";
  default_price_type: PriceType;
  target_delta_krw: string;
  normalized_price_native: string;
  normalized_price_krw: string;
  order_qty: string;
  estimated_amount_krw: string;
  skipped_reason: string | null;
  expected_post_weight_pct: string;
}

export interface TradeOrderItem {
  id: number;
  batch_id: number;
  holding_id: number | null;
  account_id: number | null;
  account_name_snapshot: string;
  asset_class_name_snapshot: string;
  holding_name_snapshot: string;
  ticker_snapshot: string;
  channel: "AUTO_API" | "MANUAL_GUIDE";
  side: "BUY" | "SELL";
  price_type: PriceType;
  requested_qty: string;
  requested_price_krw: string;
  requested_amount_krw: string;
  executed_qty: string;
  executed_price_krw: string | null;
  broker_order_id: string | null;
  status: string;
  error_message: string | null;
  updated_at: string;
}

export interface TradePlanPreviewResponse {
  batch_id: number | null;
  portfolio_id: number;
  portfolio_name: string;
  usd_krw_rate: string;
  batch_type: BatchType;
  allocation_mode: AllocationMode;
  deposit_amount_krw: string;
  current_total_eval_krw: string;
  projected_total_eval_krw: string;
  total_buy_krw: string;
  total_sell_krw: string;
  estimated_residual_cash_krw: string;
  no_action_needed: boolean;
  auto_items: PlannedOrderLine[];
  manual_items: PlannedOrderLine[];
  skipped_items: PlannedOrderLine[];
  persisted_items: TradeOrderItem[];
}

export interface TradeBatchSummary {
  id: number;
  portfolio_id: number | null;
  portfolio_name_snapshot: string;
  batch_type: BatchType;
  allocation_mode: AllocationMode;
  execution_mode: ExecutionMode;
  status: string;
  deposit_amount_krw: string;
  usd_krw_rate_snapshot: string;
  created_at: string;
  executed_at: string | null;
}

export interface TradeBatchDetailResponse {
  batch: TradeBatchSummary;
  items: TradeOrderItem[];
}

export interface MonthlySnapshot {
  id: number;
  year_month: string;
  portfolio_id: number | null;
  scope_type: "TOTAL" | "PORTFOLIO";
  portfolio_key_snapshot: string;
  monthly_contribution_krw: string;
  cumulative_principal_krw: string;
  total_eval_krw: string;
  profit_krw: string;
  return_pct: string | null;
  source: string;
  captured_at: string;
}

export type PeriodKey = "ALL" | "YTD" | "1Y" | "6M" | "3M" | "1M";

export interface PeriodReturnSummary {
  period: PeriodKey;
  label: string;
  start_label: string | null;
  end_label: string | null;
  start_eval_krw: string;
  end_eval_krw: string;
  net_contribution_krw: string;
  period_profit_krw: string;
  dietz_return_pct: string | null;
  twr_return_pct: string | null;
  has_sufficient_data: boolean;
  has_estimated_history: boolean;
}

export interface SnapshotHistoryResponse {
  scope_type: "TOTAL" | "PORTFOLIO";
  portfolio_key: string | null;
  available_portfolio_keys: string[];
  items: MonthlySnapshot[];
  period_returns?: PeriodReturnSummary[];
}

export type CashFlowType = "INITIAL_PRINCIPAL" | "DEPOSIT" | "WITHDRAWAL";

export interface CashFlowItem {
  id: number;
  portfolio_id: number;
  portfolio_name: string;
  flow_date: string;
  flow_type: CashFlowType;
  amount_krw: string;
  signed_amount_krw: string;
  memo: string | null;
  created_at: string;
}

export interface PortfolioCashFlowSummary {
  portfolio_id: number;
  portfolio_name: string;
  has_cash_flows: boolean;
  net_contributed_krw: string;
  initial_principal_krw: string;
  total_deposited_krw: string;
  total_withdrawn_krw: string;
  entry_count: number;
}

export interface CashFlowListResponse {
  total_net_contributed_krw: string;
  portfolios: PortfolioCashFlowSummary[];
  items: CashFlowItem[];
}

export interface ScopePerformanceRow {
  scope_type: "TOTAL" | "PORTFOLIO";
  portfolio_id: number | null;
  name: string;
  resolved_start_date: string | null;
  resolved_end_date: string | null;
  is_live_end: boolean;
  start_source: "DAILY" | "MONTHLY" | "LIVE" | "NONE";
  start_eval_krw: string;
  end_eval_krw: string;
  net_cash_flow_krw: string;
  weighted_principal_krw: string;
  investment_profit_krw: string;
  return_pct: string | null;
  twr_return_pct: string | null;
  has_data: boolean;
}

export interface DailySeriesPoint {
  date: string;
  eval_krw: string;
  principal_krw: string;
  period_profit_krw: string;
  period_return_pct: string | null;
  is_live: boolean;
}

export interface PerformanceReportResponse {
  from_date: string;
  to_date: string;
  today_kst: string;
  selected_scope_type: "TOTAL" | "PORTFOLIO";
  selected_portfolio_key: string | null;
  available_from: string | null;
  available_to: string | null;
  recorded_days: number;
  total: ScopePerformanceRow;
  summary: ScopePerformanceRow;
  portfolios: ScopePerformanceRow[];
  daily_series: DailySeriesPoint[];
}

// Public Read-Only Share Links
export interface ShareLinkItem {
  id: number;
  name: string;
  token_prefix: string;
  target_total_krw: string;
  expires_at: string | null;
  last_accessed_at: string | null;
  revoked_at: string | null;
  created_at: string;
}

export interface ShareLinkCreated extends ShareLinkItem {
  token: string;
}

export interface PublicSharedHolding {
  holding_id: number;
  name: string;
  ticker: string;
  market_type: string;
  currency: "KRW" | "USD";
  applied_native_price: string;
  applied_price_krw: string;
  effective_target_weight_pct: string;
  current_weight_pct: string;
  scaled_quantity: string;
  scaled_eval_krw: string;
  scaled_ideal_krw: string;
  scaled_red_buy_krw: string;
}

export interface PublicSharedAssetClass {
  asset_class_id: number;
  name: string;
  target_weight_pct: string;
  current_weight_pct: string;
  weight_diff_pct: string;
  scaled_eval_krw: string;
  scaled_ideal_krw: string;
  scaled_red_buy_krw: string;
  holdings: PublicSharedHolding[];
}

export interface PublicSharedPortfolio {
  portfolio_id: number;
  name: string;
  scaled_eval_krw: string;
  total_target_weight_pct: string;
  total_current_weight_pct: string;
  asset_classes: PublicSharedAssetClass[];
}

export interface PublicSharedTrendPoint {
  year_month: string;
  scaled_eval_krw: string;
  scaled_monthly_contribution_krw: string;
}

export interface PublicSharedDashboardResponse {
  share_name: string;
  target_total_krw: string;
  total_eval_krw: string;
  usd_krw_rate: string;
  last_quote_synced_at: string | null;
  portfolios: PublicSharedPortfolio[];
  monthly_trend: PublicSharedTrendPoint[];
}
