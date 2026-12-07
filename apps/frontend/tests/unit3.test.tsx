import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { AuthProvider } from "@/contexts/AuthContext";
import { PrivacyProvider } from "@/contexts/PrivacyContext";
import { TokenStore } from "@/lib/auth";
import TradingPage from "@/app/trading/page";
import HistoryPage from "@/app/history/page";
import BackupExportSection from "@/components/settings/BackupExportSection";
import GrowthTrendCharts from "@/components/history/GrowthTrendCharts";
import type { MonthlySnapshot } from "@/lib/types";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => "/trading",
}));

function wrap(ui: React.ReactNode) {
  return (
    <AuthProvider>
      <PrivacyProvider>{ui}</PrivacyProvider>
    </AuthProvider>
  );
}

describe("Unit 3 프론트엔드 컴포넌트", () => {
  beforeEach(() => {
    TokenStore.setToken("test-token");
    vi.restoreAllMocks();
  });

  it("/trading 여유금 불러오기 칩 · 계획 산출 · Dry-run 실행 · 수동 체결 반영", async () => {
    const fetchMock = vi.fn(async (url: string) => {
      if (url.endsWith("/api/auth/me")) return new Response(JSON.stringify({ id: 1, username: "admin" }), { status: 200 });
      if (url.endsWith("/api/sync/status")) return new Response(JSON.stringify({ sync_in_progress: false, cooldown_remaining_seconds: 0, last_account_synced_at: null, last_quote_synced_at: null, fx_status: "SUCCESS", fx_fetched_at: null }), { status: 200 });
      if (url.endsWith("/api/dashboard")) {
        return new Response(JSON.stringify({
          total_invested_krw: "1000000", total_eval_krw: "1100000", total_profit_krw: "100000",
          total_return_pct: "10.00", usd_krw_rate: "1400", fx_fetched_at: null, fx_status: "SUCCESS",
          last_account_synced_at: null, last_quote_synced_at: null, sync_in_progress: false,
          cooldown_remaining_seconds: 0, accounts: [],
          portfolios: [{
            portfolio_id: 1, name: "메인", total_invested_krw: "1000000", total_eval_krw: "1100000",
            total_profit_krw: "100000", total_return_pct: "10.00", total_target_weight_pct: "100.00",
            total_current_weight_pct: "100.00", total_ideal_krw: "1100000", total_red_buy_krw: "0",
            rebalance_due: true, rebalance_due_label: "12월 5일 리밸런싱", asset_classes: [],
          }],
        }), { status: 200 });
      }
      if (url.endsWith("/api/trading/funding-sources")) {
        return new Response(JSON.stringify({
          usd_krw_rate: "1400",
          sources: [{
            account_id: 10, account_name: "CMA", account_type: "CMA", sync_mode: "MANUAL",
            available_krw: "2000000", available_usd: "0", available_usd_in_krw: "0",
            total_available_krw: "2000000", source_label: "CMA (CMA/현금성 자산)",
          }],
        }), { status: 200 });
      }
      if (url.endsWith("/api/trading/plan")) {
        return new Response(JSON.stringify({
          batch_id: 77, portfolio_id: 1, portfolio_name: "메인", usd_krw_rate: "1400",
          batch_type: "MONTHLY_BUY", allocation_mode: "DEVIATION_ADJUSTED", deposit_amount_krw: "2000000",
          current_total_eval_krw: "1100000", projected_total_eval_krw: "3100000",
          total_buy_krw: "1900000", total_sell_krw: "0", estimated_residual_cash_krw: "100000",
          no_action_needed: false,
          auto_items: [{
            holding_id: 1, account_id: 1, account_name: "업비트", asset_class_name: "암호화폐",
            holding_name: "비트코인", ticker: "KRW-BTC", market_type: "UPBIT_CRYPTO", currency: "KRW",
            channel: "AUTO_API", side: "BUY", default_price_type: "MARKET",
            target_delta_krw: "1000000", normalized_price_native: "100000000", normalized_price_krw: "100000000",
            order_qty: "0.01", estimated_amount_krw: "1000000", skipped_reason: null, expected_post_weight_pct: "50.00",
          }],
          manual_items: [],
          skipped_items: [],
          persisted_items: [
            {
              id: 101, batch_id: 77, holding_id: 1, account_id: 1, account_name_snapshot: "업비트",
              asset_class_name_snapshot: "암호화폐", holding_name_snapshot: "비트코인", ticker_snapshot: "KRW-BTC",
              channel: "AUTO_API", side: "BUY", price_type: "MARKET", requested_qty: "0.01",
              requested_price_krw: "100000000", requested_amount_krw: "1000000", executed_qty: "0",
              executed_price_krw: null, broker_order_id: null, status: "PENDING", error_message: null, updated_at: "2026-12-04T00:00:00Z",
            },
            {
              id: 102, batch_id: 77, holding_id: 2, account_id: 2, account_name_snapshot: "연금저축",
              asset_class_name_snapshot: "해외지수", holding_name_snapshot: "S&P500", ticker_snapshot: "360750",
              channel: "MANUAL_GUIDE", side: "BUY", price_type: "LIMIT", requested_qty: "50",
              requested_price_krw: "18000", requested_amount_krw: "900000", executed_qty: "0",
              executed_price_krw: null, broker_order_id: null, status: "MANUAL_PENDING", error_message: null, updated_at: "2026-12-04T00:00:00Z",
            },
          ],
        }), { status: 200 });
      }
      if (url.endsWith("/api/trading/batches/77/execute")) {
        return new Response(JSON.stringify({
          batch: {
            id: 77, portfolio_id: 1, portfolio_name_snapshot: "메인", batch_type: "MONTHLY_BUY",
            allocation_mode: "DEVIATION_ADJUSTED", execution_mode: "DRY_RUN", status: "DRY_RUN",
            deposit_amount_krw: "2000000", usd_krw_rate_snapshot: "1400", created_at: "2026-12-04T00:00:00Z", executed_at: "2026-12-04T00:01:00Z",
          },
          items: [
            {
              id: 101, batch_id: 77, holding_id: 1, account_id: 1, account_name_snapshot: "업비트",
              asset_class_name_snapshot: "암호화폐", holding_name_snapshot: "비트코인", ticker_snapshot: "KRW-BTC",
              channel: "AUTO_API", side: "BUY", price_type: "MARKET", requested_qty: "0.01",
              requested_price_krw: "100000000", requested_amount_krw: "1000000", executed_qty: "0.01",
              executed_price_krw: "100000000", broker_order_id: null, status: "DRY_RUN", error_message: null, updated_at: "2026-12-04T00:01:00Z",
            },
            {
              id: 102, batch_id: 77, holding_id: 2, account_id: 2, account_name_snapshot: "연금저축",
              asset_class_name_snapshot: "해외지수", holding_name_snapshot: "S&P500", ticker_snapshot: "360750",
              channel: "MANUAL_GUIDE", side: "BUY", price_type: "LIMIT", requested_qty: "50",
              requested_price_krw: "18000", requested_amount_krw: "900000", executed_qty: "0",
              executed_price_krw: null, broker_order_id: null, status: "MANUAL_PENDING", error_message: null, updated_at: "2026-12-04T00:00:00Z",
            },
          ],
        }), { status: 200 });
      }
      if (url.endsWith("/api/trading/items/102/confirm-manual")) {
        return new Response(JSON.stringify({
          id: 102, batch_id: 77, holding_id: 2, account_id: 2, account_name_snapshot: "연금저축",
          asset_class_name_snapshot: "해외지수", holding_name_snapshot: "S&P500", ticker_snapshot: "360750",
          channel: "MANUAL_GUIDE", side: "BUY", price_type: "LIMIT", requested_qty: "50",
          requested_price_krw: "18000", requested_amount_krw: "900000", executed_qty: "50",
          executed_price_krw: "18000", broker_order_id: null, status: "MANUAL_CONFIRMED", error_message: null, updated_at: "2026-12-04T00:02:00Z",
        }), { status: 200 });
      }
      return new Response("{}", { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);

    render(wrap(<TradingPage />));

    const chip = await screen.findByTestId("trading-funding-chip-10");
    fireEvent.click(chip);
    expect((screen.getByTestId("trading-deposit-input") as HTMLInputElement).value).toBe("2000000");

    fireEvent.click(screen.getByTestId("trading-calculate-btn"));
    await screen.findByTestId("trading-auto-table");

    fireEvent.change(screen.getByTestId("trading-exec-mode-select"), { target: { value: "DRY_RUN" } });
    fireEvent.click(screen.getByTestId("trading-execute-btn"));
    await screen.findByText(/모의 실행\(Dry-run\)이 완료/);

    fireEvent.click(screen.getByTestId("trading-manual-confirm-btn-102"));
    fireEvent.click(screen.getByTestId("trading-manual-submit-btn"));
    await screen.findByText("수동 반영 완료");
  });

  it("/history 스냅샷 조회 · SVG 차트 프라이빗 마스킹", async () => {
    const items: MonthlySnapshot[] = [
      {
        id: 1, year_month: "2026-11", portfolio_id: null, scope_type: "TOTAL",
        portfolio_key_snapshot: "__TOTAL__", monthly_contribution_krw: "2000000",
        cumulative_principal_krw: "10000000", total_eval_krw: "11000000", profit_krw: "1000000",
        return_pct: "10.0000", source: "MANUAL_CAPTURE", captured_at: "2026-11-30T14:30:00Z",
      },
    ];

    render(
      <PrivacyProvider>
        <GrowthTrendCharts items={items} />
      </PrivacyProvider>
    );
    const lineChart = screen.getByTestId("history-line-chart");
    expect(lineChart.textContent).toContain("••••");

    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.endsWith("/api/auth/me")) return new Response(JSON.stringify({ id: 1, username: "admin" }), { status: 200 });
      if (url.endsWith("/api/sync/status")) return new Response(JSON.stringify({ sync_in_progress: false, cooldown_remaining_seconds: 0, last_account_synced_at: null, last_quote_synced_at: null, fx_status: "SUCCESS", fx_fetched_at: null }), { status: 200 });
      if (url.startsWith("/api/snapshots")) {
        return new Response(JSON.stringify({
          scope_type: "TOTAL", portfolio_key: "__TOTAL__", available_portfolio_keys: ["메인"], items,
        }), { status: 200 });
      }
      return new Response("{}", { status: 200 });
    }));

    render(wrap(<HistoryPage />));
    await waitFor(() => expect(screen.getByTestId("history-snapshot-table").textContent).toContain("2026-11"));
    expect(screen.getByTestId("history-snapshot-table").textContent).toContain("10.00%");
  });

  it("/settings 백업 내보내기 버튼 렌더링", () => {
    render(<BackupExportSection />);
    expect(screen.getByTestId("settings-export-json-btn")).toBeDefined();
    expect(screen.getByTestId("settings-export-csv-btn")).toBeDefined();
  });
});
