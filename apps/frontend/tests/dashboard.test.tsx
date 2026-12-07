import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { PrivacyProvider } from "@/contexts/PrivacyContext";
import HomePage from "@/app/page";
import PortfolioDetailPage from "@/app/portfolios/[id]/page";
import type { FullDashboardResponse } from "@/lib/types";

const mockPush = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: mockPush }),
  usePathname: () => "/",
  useParams: () => ({ id: "1" }),
}));
vi.mock("@/contexts/AuthContext", () => ({
  AuthGuard: ({ children }: { children: React.ReactNode }) => <>{children}</>,
  useAuth: () => ({ loading: false, needsSetup: false, isAuthenticated: true, logout: vi.fn(), sessionExpired: false }),
}));

const sampleDashboard: FullDashboardResponse = {
  total_invested_krw: "1600000.0000",
  total_eval_krw: "1920000.0000",
  total_profit_krw: "320000.0000",
  total_return_pct: "20.00",
  usd_krw_rate: "1400.0000",
  fx_fetched_at: "2026-12-04T01:00:00Z",
  fx_status: "SUCCESS",
  last_account_synced_at: "2026-12-04T01:00:00Z",
  last_quote_synced_at: "2026-12-04T01:00:00Z",
  sync_in_progress: false,
  cooldown_remaining_seconds: 0,
  portfolios: [
    {
      portfolio_id: 1,
      name: "메인 포트폴리오",
      total_invested_krw: "1600000.0000",
      total_eval_krw: "1920000.0000",
      total_profit_krw: "320000.0000",
      total_return_pct: "20.00",
      total_target_weight_pct: "100.00",
      total_current_weight_pct: "100.00",
      total_ideal_krw: "1920000.0000",
      total_red_buy_krw: "0.0000",
      asset_classes: [
        {
          asset_class_id: 10,
          name: "미국주식",
          target_weight_pct: "60.00",
          invested_amount_krw: "1000000.0000",
          eval_amount_krw: "1120000.0000",
          profit_krw: "120000.0000",
          return_pct: "12.00",
          current_weight_pct: "58.33",
          weight_diff_pct: "-1.67",
          ideal_amount_krw: "1152000.0000",
          red_buy_krw: "32000.0000",
          holdings: [
            {
              holding_id: 101,
              asset_class_id: 10,
              account_id: 1,
              account_name: "삼성수동",
              account_sync_mode: "MANUAL",
              name: "마이크로소프트",
              ticker: "MSFT",
              market_type: "US_EQUITY",
              currency: "USD",
              sub_target_weight_pct: "100.00",
              price_source: "MARKET_QUOTE",
              applied_native_price: "400.0000",
              applied_price_krw: "560000.0000",
              is_quote_stale: false,
              quote_status: "SUCCESS",
              quote_error: null,
              quantity: "2.00000000",
              invested_amount_krw: "1000000.0000",
              avg_buy_price_krw: "500000.0000",
              eval_amount_krw: "1120000.0000",
              profit_krw: "120000.0000",
              return_pct: "12.00",
              effective_target_weight_pct: "60.00",
              current_weight_pct: "58.33",
              ideal_amount_krw: "1152000.0000",
              red_buy_krw: "32000.0000",
            },
          ],
        },
        {
          asset_class_id: 20,
          name: "국내주식",
          target_weight_pct: "40.00",
          invested_amount_krw: "600000.0000",
          eval_amount_krw: "800000.0000",
          profit_krw: "200000.0000",
          return_pct: "33.33",
          current_weight_pct: "41.67",
          weight_diff_pct: "1.67",
          ideal_amount_krw: "768000.0000",
          red_buy_krw: "-32000.0000",
          holdings: [
            {
              holding_id: 102,
              asset_class_id: 20,
              account_id: 2,
              account_name: "한투자동",
              account_sync_mode: "FULL_AUTO",
              name: "삼성전자",
              ticker: "005930",
              market_type: "KRX_EQUITY",
              currency: "KRW",
              sub_target_weight_pct: "100.00",
              price_source: "MARKET_QUOTE",
              applied_native_price: "80000.0000",
              applied_price_krw: "80000.0000",
              is_quote_stale: false,
              quote_status: "SUCCESS",
              quote_error: null,
              quantity: "10.00000000",
              invested_amount_krw: "600000.0000",
              avg_buy_price_krw: "60000.0000",
              eval_amount_krw: "800000.0000",
              profit_krw: "200000.0000",
              return_pct: "33.33",
              effective_target_weight_pct: "40.00",
              current_weight_pct: "41.67",
              ideal_amount_krw: "768000.0000",
              red_buy_krw: "-32000.0000",
            },
          ],
        },
        {
          asset_class_id: 30,
          name: "달러(미사용)",
          target_weight_pct: "0.00",
          invested_amount_krw: "0.0000",
          eval_amount_krw: "0.0000",
          profit_krw: "0.0000",
          return_pct: null,
          current_weight_pct: "0.00",
          weight_diff_pct: "0.00",
          ideal_amount_krw: "0.0000",
          red_buy_krw: "0.0000",
          holdings: [],
        },
      ],
    },
  ],
  accounts: [
    {
      account_id: 1,
      name: "삼성수동",
      institution_name: "삼성증권",
      account_type: "CMA",
      sync_mode: "MANUAL",
      invested_amount_krw: "1000000.0000",
      eval_amount_krw: "1120000.0000",
      profit_krw: "120000.0000",
      return_pct: "12.00",
      weight_of_total_pct: "58.33",
      cash_balance_krw: "500000.0000",
      cash_balance_usd: "0.0000",
      holding_count: 1,
      last_synced_at: null,
      last_sync_status: "NEVER",
      last_sync_error: null,
    },
  ],
};

function jsonRes(body: unknown, status = 200) {
  return { status, ok: status < 300, text: async () => JSON.stringify(body) };
}

afterEach(() => {
  vi.unstubAllGlobals();
  mockPush.mockClear();
});

describe("Unit 2 2-Step Dashboard & Privacy & Inline Edits", () => {
  it("renders 1st-step main dashboard with masked summary (including return%), weight chart hiding 0% assets, and account tab", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async (url: string) => {
        if (url.endsWith("/api/sync/status")) {
          return jsonRes({
            sync_in_progress: false,
            cooldown_remaining_seconds: 0,
            last_account_synced_at: "2026-12-04T01:00:00Z",
            last_quote_synced_at: "2026-12-04T01:00:00Z",
            fx_status: "SUCCESS",
            fx_fetched_at: "2026-12-04T01:00:00Z",
          });
        }
        return jsonRes(sampleDashboard);
      })
    );

    render(
      <PrivacyProvider>
        <HomePage />
      </PrivacyProvider>
    );

    await waitFor(() => expect(screen.getByTestId("summary-card-total-eval")).toBeInTheDocument());
    expect(screen.getByTestId("weight-chart-1")).toBeInTheDocument();
    // 0% 미사용 자산군 '달러(미사용)'은 차트에서 숨김
    expect(screen.queryByText("달러(미사용)")).not.toBeInTheDocument();
    // 1단계 메인에서는 세부 종목 테이블이 보이지 않음
    expect(screen.queryByTestId("holding-row-101")).not.toBeInTheDocument();
    expect(screen.getByTestId("portfolio-detail-btn-1")).toBeInTheDocument();

    // 총 수익률도 초기 블러(data-masked=true) + 카드 클릭 시 개별 해제
    const maskedReturn = screen.getByTestId("masked-value-summary-total-return");
    expect(maskedReturn).toHaveAttribute("data-masked", "true");
    fireEvent.click(screen.getByTestId("summary-card-total-return"));
    expect(screen.getByTestId("masked-value-summary-total-return")).toHaveAttribute("data-masked", "false");

    // 계좌별 집계 탭 전환
    fireEvent.click(screen.getByTestId("dashboard-tab-accounts"));
    expect(screen.getByTestId("account-summary-row-1")).toBeInTheDocument();

    // 공유(Obfuscate) 모드 토글 -> 총 평가금 10,000,000원 기준 비율 환산, 투자금·수익금·수익률 비노출(-)
    fireEvent.click(screen.getByTestId("app-header-obfuscate-toggle"));
    expect(screen.getByTestId("obfuscate-mode-banner")).toBeInTheDocument();
    expect(screen.getByTestId("summary-card-total-eval").textContent).toContain("10,000,000원");
    expect(screen.getByTestId("masked-value-summary-total-invested").textContent).toBe("-");
    expect(screen.getByTestId("masked-value-summary-total-profit").textContent).toBe("-");
    expect(screen.getByTestId("masked-value-summary-total-return").textContent).toBe("-");
    expect(screen.getByTestId("masked-value-summary-total-eval")).toHaveAttribute("data-masked", "false");

    // 공유 모드 해제 -> 마스킹 복귀
    fireEvent.click(screen.getByTestId("app-header-obfuscate-toggle"));
    expect(screen.queryByTestId("obfuscate-mode-banner")).not.toBeInTheDocument();
    expect(screen.getByTestId("masked-value-summary-total-eval")).toHaveAttribute("data-masked", "true");
  });

  it("shows privacy reveal confirmation modal on detail page, then shows plain sheet & supports inline edits + sync", async () => {
    const fetchMock = vi.fn().mockImplementation(async (url: string, opts?: RequestInit) => {
      if (url.endsWith("/api/sync/status")) {
        return jsonRes({
          sync_in_progress: false,
          cooldown_remaining_seconds: 0,
          last_account_synced_at: null,
          last_quote_synced_at: null,
          fx_status: "SUCCESS",
          fx_fetched_at: null,
        });
      }
      if (url.endsWith("/api/sync/refresh") && opts?.method === "POST") {
        return jsonRes({
          synced_at: "2026-12-04T01:05:00Z",
          scopes: ["FX"],
          fx_updated: true,
          fx_error: null,
          quotes_succeeded: 2,
          quotes_failed: 0,
          accounts_succeeded: 1,
          accounts_failed: 0,
          unmatched_tickers: {},
          skipped_due_to_lock: false,
        });
      }
      if (url.includes("/manual-balance") || url.includes("/manual-price")) {
        return jsonRes({ id: 101 });
      }
      return jsonRes(sampleDashboard);
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <PrivacyProvider>
        <PortfolioDetailPage />
      </PrivacyProvider>
    );

    // 초기 가림 상태에서 진입 시 승인 모달 표시
    await waitFor(() => expect(screen.getByTestId("privacy-reveal-confirm-modal")).toBeInTheDocument());
    expect(screen.queryByTestId("holding-row-101")).not.toBeInTheDocument();

    // 가림 해제 승인 클릭 -> 상세 시트 평문 노출
    fireEvent.click(screen.getByTestId("privacy-reveal-confirm-btn"));
    await waitFor(() => expect(screen.getByTestId("holding-row-101")).toBeInTheDocument());
    expect(screen.getByTestId("red-buy-cell-101")).toHaveAttribute("data-red-buy", "positive");
    expect(screen.getByTestId("red-buy-cell-102")).toHaveAttribute("data-red-buy", "negative");

    // 0% 항목 숨김 및 토글 확인
    expect(screen.getByTestId("toggle-zero-assets-btn")).toBeInTheDocument();

    // MANUAL 인라인 보정 음수 차단 및 정상 저장
    fireEvent.click(screen.getByTestId("manual-balance-edit-btn-101"));
    fireEvent.change(screen.getByTestId("manual-balance-qty-input-101"), { target: { value: "-5" } });
    fireEvent.click(screen.getByTestId("manual-balance-save-btn-101"));
    expect(screen.getByText(/0 이상의 숫자/)).toBeInTheDocument();

    fireEvent.change(screen.getByTestId("manual-balance-qty-input-101"), { target: { value: "3" } });
    fireEvent.change(screen.getByTestId("manual-balance-invested-input-101"), { target: { value: "1,500,000" } });
    fireEvent.click(screen.getByTestId("manual-balance-save-btn-101"));
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/api/holdings/101/manual-balance"),
        expect.objectContaining({ method: "PATCH" })
      )
    );

    // 수동 현재가 오버라이드 적용
    fireEvent.click(screen.getByTestId("manual-price-edit-btn-102"));
    fireEvent.change(screen.getByTestId("manual-price-input-102"), { target: { value: "85000" } });
    fireEvent.click(screen.getByTestId("manual-price-save-btn-102"));
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/api/holdings/102/manual-price"),
        expect.objectContaining({ method: "PATCH" })
      )
    );

    // 수동 동기화 버튼 클릭
    fireEvent.click(screen.getByTestId("app-header-sync-button"));
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/api/sync/refresh"),
        expect.objectContaining({ method: "POST" })
      )
    );
  });
});
