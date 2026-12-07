import { describe, expect, it, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { PrivacyProvider } from "@/contexts/PrivacyContext";
import TotalSummaryCards from "@/components/dashboard/TotalSummaryCards";
import HistoryPage from "@/app/history/page";
import type { FullDashboardResponse } from "@/lib/types";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  usePathname: () => "/history",
  useSearchParams: () => new URLSearchParams(),
}));

vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => ({
    loading: false,
    needsSetup: false,
    isAuthenticated: true,
    sessionExpired: false,
    signIn: vi.fn(),
    logout: vi.fn(),
    refreshSetupStatus: vi.fn(),
  }),
  AuthGuard: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

vi.mock("@/lib/auth", () => ({
  TokenStore: { getToken: () => "tok", setToken: vi.fn(), clear: vi.fn(), hasToken: () => true },
}));

describe("Net contribution cards & history period performance", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("TotalSummaryCards switches to net principal metrics when has_cash_flows is true", () => {
    const dash: FullDashboardResponse = {
      total_invested_krw: "150000000.0000",
      total_eval_krw: "140000000.0000",
      total_profit_krw: "-10000000.0000",
      total_return_pct: "-6.67",
      has_cash_flows: true,
      net_contributed_krw: "120000000.0000",
      net_profit_krw: "20000000.0000",
      net_return_pct: "16.67",
      usd_krw_rate: "1380.0000",
      fx_fetched_at: "2026-12-05T00:00:00Z",
      fx_status: "SUCCESS",
      last_account_synced_at: null,
      last_quote_synced_at: "2026-12-05T00:00:00Z",
      sync_in_progress: false,
      cooldown_remaining_seconds: 0,
      portfolios: [],
      accounts: [],
    };
    render(
      <PrivacyProvider>
        <TotalSummaryCards data={dash} />
      </PrivacyProvider>
    );
    expect(screen.getByText("누적 순입금")).toBeInTheDocument();
    expect(screen.getByTestId("summary-card-total-invested")).toHaveTextContent("120,000,000원");
    expect(screen.getByTestId("summary-card-total-profit")).toHaveTextContent("+20,000,000원");
    expect(screen.getByTestId("summary-card-total-return")).toHaveTextContent("16.67%");
  });

  it("HistoryPage shows period returns, manual snapshot modal, delete, and cashflow ledger tab", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      if (url.includes("/api/sync/status")) {
        return new Response(
          JSON.stringify({
            sync_in_progress: false,
            cooldown_remaining_seconds: 0,
            last_account_synced_at: null,
            last_quote_synced_at: null,
            fx_status: "SUCCESS",
            fx_fetched_at: null,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.includes("/api/snapshots/manual") && method === "POST") {
        return new Response(
          JSON.stringify({
            id: 2,
            year_month: "2026-11",
            portfolio_id: null,
            scope_type: "TOTAL",
            portfolio_key_snapshot: "__TOTAL__",
            monthly_contribution_krw: "1000000.0000",
            cumulative_principal_krw: "135000000.0000",
            total_eval_krw: "137000000.0000",
            profit_krw: "2000000.0000",
            return_pct: "1.4815",
            source: "MANUAL_CAPTURE",
            captured_at: "2026-12-05T00:00:00Z",
          }),
          { status: 201, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.includes("/api/snapshots/1") && method === "DELETE") {
        return new Response(null, { status: 204 });
      }
      if (url.includes("/api/snapshots")) {
        return new Response(
          JSON.stringify({
            scope_type: "TOTAL",
            portfolio_key: "__TOTAL__",
            available_portfolio_keys: ["메인 포트폴리오"],
            items: [
              {
                id: 1,
                year_month: "2026-06",
                portfolio_id: null,
                scope_type: "TOTAL",
                portfolio_key_snapshot: "__TOTAL__",
                monthly_contribution_krw: "2000000.0000",
                cumulative_principal_krw: "130000000.0000",
                total_eval_krw: "133000000.0000",
                profit_krw: "3000000.0000",
                return_pct: "2.3077",
                source: "MANUAL_CAPTURE",
                captured_at: "2026-12-05T00:00:00Z",
              },
            ],
            period_returns: [
              {
                period: "ALL",
                label: "전체",
                start_label: "2026-06",
                end_label: "현재",
                start_eval_krw: "0.0000",
                end_eval_krw: "137000000.0000",
                net_contribution_krw: "135000000.0000",
                period_profit_krw: "2000000.0000",
                dietz_return_pct: "1.48",
                twr_return_pct: "2.15",
                has_sufficient_data: true,
                has_estimated_history: false,
              },
              {
                period: "1M",
                label: "1개월",
                start_label: "2026-06",
                end_label: "현재",
                start_eval_krw: "133000000.0000",
                end_eval_krw: "137000000.0000",
                net_contribution_krw: "5000000.0000",
                period_profit_krw: "-1000000.0000",
                dietz_return_pct: "-0.74",
                twr_return_pct: "-0.74",
                has_sufficient_data: true,
                has_estimated_history: false,
              },
            ],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.includes("/api/performance/capture-daily") && method === "POST") {
        return new Response(JSON.stringify([]), { status: 200, headers: { "Content-Type": "application/json" } });
      }
      if (url.includes("/api/performance")) {
        return new Response(
          JSON.stringify({
            from_date: "2026-12-01",
            to_date: "2026-12-07",
            today_kst: "2026-12-07",
            selected_scope_type: "TOTAL",
            selected_portfolio_key: null,
            available_from: "2026-12-01",
            available_to: "2026-12-07",
            recorded_days: 5,
            total: {
              scope_type: "TOTAL",
              portfolio_id: null,
              name: "전체 통합",
              resolved_start_date: "2026-12-01",
              resolved_end_date: "2026-12-07",
              is_live_end: true,
              start_source: "DAILY",
              start_eval_krw: "135000000.0000",
              end_eval_krw: "137000000.0000",
              net_cash_flow_krw: "0.0000",
              weighted_principal_krw: "135000000.0000",
              investment_profit_krw: "2000000.0000",
              return_pct: "1.48",
              twr_return_pct: "1.48",
              has_data: true,
            },
            summary: {
              scope_type: "TOTAL",
              portfolio_id: null,
              name: "전체 통합",
              resolved_start_date: "2026-12-01",
              resolved_end_date: "2026-12-07",
              is_live_end: true,
              start_source: "DAILY",
              start_eval_krw: "135000000.0000",
              end_eval_krw: "137000000.0000",
              net_cash_flow_krw: "0.0000",
              weighted_principal_krw: "135000000.0000",
              investment_profit_krw: "2000000.0000",
              return_pct: "1.48",
              twr_return_pct: "1.48",
              has_data: true,
            },
            portfolios: [
              {
                scope_type: "PORTFOLIO",
                portfolio_id: 1,
                name: "메인 포트폴리오",
                resolved_start_date: "2026-12-01",
                resolved_end_date: "2026-12-07",
                is_live_end: true,
                start_source: "DAILY",
                start_eval_krw: "122000000.0000",
                end_eval_krw: "123500000.0000",
                net_cash_flow_krw: "0.0000",
                weighted_principal_krw: "122000000.0000",
                investment_profit_krw: "1500000.0000",
                return_pct: "1.23",
                twr_return_pct: "1.23",
                has_data: true,
              },
            ],
            daily_series: [
              { date: "2026-12-01", eval_krw: "135000000.0000", principal_krw: "135000000.0000", period_profit_krw: "0.0000", period_return_pct: "0.00", is_live: false },
              { date: "2026-12-07", eval_krw: "137000000.0000", principal_krw: "135000000.0000", period_profit_krw: "2000000.0000", period_return_pct: "1.48", is_live: true },
            ],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.includes("/api/cash-flows") && method === "GET") {
        return new Response(
          JSON.stringify({
            total_net_contributed_krw: "135372987.0000",
            portfolios: [
              {
                portfolio_id: 1,
                portfolio_name: "메인 포트폴리오",
                has_cash_flows: true,
                net_contributed_krw: "135372987.0000",
                initial_principal_krw: "135372987.0000",
                total_deposited_krw: "0.0000",
                total_withdrawn_krw: "0.0000",
                entry_count: 1,
              },
            ],
            items: [],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.includes("/api/cash-flows") && method === "POST") {
        return new Response(
          JSON.stringify({
            id: 10,
            portfolio_id: 1,
            portfolio_name: "메인 포트폴리오",
            flow_date: "2026-12-05",
            flow_type: "DEPOSIT",
            amount_krw: "1000000.0000",
            signed_amount_krw: "1000000.0000",
            memo: "월급",
            created_at: "2026-12-05T00:00:00Z",
          }),
          { status: 201, headers: { "Content-Type": "application/json" } }
        );
      }
      return new Response(JSON.stringify({}), { status: 200, headers: { "Content-Type": "application/json" } });
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <PrivacyProvider>
        <HistoryPage />
      </PrivacyProvider>
    );

    await waitFor(() => expect(screen.getByTestId("period-performance-card")).toBeInTheDocument());
    expect(screen.getByTestId("period-dietz-return")).toHaveTextContent("1.48%");
    expect(screen.getByTestId("period-twr-return")).toHaveTextContent("2.15%");

    fireEvent.click(screen.getByTestId("period-btn-1M"));
    expect(screen.getByTestId("period-dietz-return")).toHaveTextContent("-0.74%");

    // 특정 월 수동 추가 모달
    fireEvent.click(screen.getByTestId("history-manual-add-btn"));
    fireEvent.change(screen.getByTestId("manual-snap-ym-input"), { target: { value: "2026-11" } });
    fireEvent.change(screen.getByTestId("manual-snap-principal-input"), { target: { value: "135000000" } });
    fireEvent.change(screen.getByTestId("manual-snap-eval-input"), { target: { value: "137000000" } });
    fireEvent.click(screen.getByTestId("manual-snap-submit-btn"));
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/api/snapshots/manual"),
        expect.objectContaining({ method: "POST" })
      )
    );

    // 기간 투자성과 (From~To) 탭 전환 검증
    fireEvent.click(screen.getByTestId("history-tab-performance"));
    await waitFor(() => expect(screen.getByTestId("period-performance-section")).toBeInTheDocument());
    await waitFor(() => expect(screen.getByTestId("perf-card-profit")).toHaveTextContent("+2,000,000원"));
    expect(screen.getByTestId("perf-card-return")).toHaveTextContent("1.48%");
    expect(screen.getByTestId("perf-portfolio-table")).toHaveTextContent("메인 포트폴리오");

    // 순입금 원장 탭 전환 및 입금 추가
    fireEvent.click(screen.getByTestId("history-tab-cashflows"));
    await waitFor(() => expect(screen.getByTestId("cash-flow-section")).toBeInTheDocument());
    fireEvent.change(screen.getByTestId("cashflow-amount-input"), { target: { value: "1000000" } });
    fireEvent.click(screen.getByTestId("cashflow-submit-btn"));
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/api/cash-flows"),
        expect.objectContaining({ method: "POST" })
      )
    );
  });
});
