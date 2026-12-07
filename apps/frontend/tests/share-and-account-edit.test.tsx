import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import AccountCredentialSection from "@/components/settings/AccountCredentialSection";
import ShareLinkSection from "@/components/settings/ShareLinkSection";
import PublicSharePage from "@/app/share/[token]/page";
import { TokenStore } from "@/lib/auth";

vi.mock("next/navigation", () => ({
  useParams: () => ({ token: "pub-token-123" }),
}));

describe("계좌 수정 & 외부 읽기 전용 공유 링크", () => {
  beforeEach(() => {
    TokenStore.setToken("admin-token");
    vi.restoreAllMocks();
  });

  it("기존 업비트 계좌를 SYNC_ONLY로 수정하고 자격증명을 연결한다", async () => {
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith("/api/credentials")) {
        return new Response(
          JSON.stringify([{ id: 9, provider: "UPBIT", label: "내 업비트", masked_app_key: "abcd****", last_verified_at: null, last_verify_status: "SUCCESS", last_verify_message: null }]),
          { status: 200 }
        );
      }
      if (url.endsWith("/api/accounts") && (!init?.method || init.method === "GET")) {
        return new Response(
          JSON.stringify([{ id: 5, name: "업비트", institution_name: "업비트", account_type: "CRYPTO", sync_mode: "MANUAL", credential_id: null, account_number_masked: null, is_active: true }]),
          { status: 200 }
        );
      }
      if (url.endsWith("/api/accounts/5") && init?.method === "PUT") {
        return new Response(
          JSON.stringify({ id: 5, name: "업비트", institution_name: "업비트", account_type: "CRYPTO", sync_mode: "SYNC_ONLY", credential_id: 9, account_number_masked: null, is_active: true }),
          { status: 200 }
        );
      }
      return new Response("{}", { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<AccountCredentialSection />);
    const editBtn = await screen.findByTestId("account-edit-button-5");
    fireEvent.click(editBtn);

    fireEvent.change(screen.getByTestId("account-edit-sync-mode-select"), { target: { value: "SYNC_ONLY" } });
    fireEvent.change(screen.getByTestId("account-edit-credential-select"), { target: { value: "9" } });
    fireEvent.click(screen.getByTestId("account-edit-save-button"));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/api/accounts/5"),
        expect.objectContaining({ method: "PUT" })
      );
    });
  });

  it("/settings 공유 링크 발급 · 폐기 및 /share/[token] 비로그인 렌더링", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        if (url.endsWith("/api/share-links") && (!init?.method || init.method === "GET")) {
          return new Response(JSON.stringify([]), { status: 200 });
        }
        if (url.endsWith("/api/share-links") && init?.method === "POST") {
          return new Response(
            JSON.stringify({
              id: 1, name: "친구 공유", token_prefix: "pub-toke", target_total_krw: "10000000.0000",
              expires_at: null, last_accessed_at: null, revoked_at: null, created_at: "2026-12-05T01:00:00Z",
              token: "pub-token-123",
            }),
            { status: 201 }
          );
        }
        if (url.includes("/api/public/share/pub-token-123")) {
          return new Response(
            JSON.stringify({
              share_name: "친구 공유",
              target_total_krw: "10000000.0000",
              total_eval_krw: "10000000.0000",
              usd_krw_rate: "1400.0000",
              last_quote_synced_at: "2026-12-05T01:00:00Z",
              portfolios: [
                {
                  portfolio_id: 1, name: "메인포트", scaled_eval_krw: "10000000.0000",
                  total_target_weight_pct: "100.00", total_current_weight_pct: "100.00",
                  asset_classes: [
                    {
                      asset_class_id: 1, name: "국내지수", target_weight_pct: "100.00",
                      current_weight_pct: "100.00", weight_diff_pct: "0.00",
                      scaled_eval_krw: "10000000.0000", scaled_ideal_krw: "10000000.0000", scaled_red_buy_krw: "0.0000",
                      holdings: [
                        {
                          holding_id: 1, name: "삼성전자", ticker: "005930", market_type: "KRX_EQUITY",
                          currency: "KRW", applied_native_price: "100000.0000", applied_price_krw: "100000.0000",
                          effective_target_weight_pct: "100.00", current_weight_pct: "100.00",
                          scaled_quantity: "100.00000000", scaled_eval_krw: "10000000.0000",
                          scaled_ideal_krw: "10000000.0000", scaled_red_buy_krw: "0.0000",
                        },
                      ],
                    },
                  ],
                },
              ],
              monthly_trend: [
                { year_month: "2026-12", scaled_eval_krw: "10000000.0000", scaled_monthly_contribution_krw: "1000000.0000" },
              ],
            }),
            { status: 200 }
          );
        }
        return new Response("{}", { status: 200 });
      })
    );

    render(<ShareLinkSection />);
    fireEvent.change(screen.getByTestId("share-link-name-input"), { target: { value: "친구 공유" } });
    fireEvent.click(screen.getByTestId("share-link-create-button"));
    const urlEl = await screen.findByTestId("share-link-created-url");
    expect(urlEl.textContent).toContain("/share/pub-token-123");

    // 비로그인 공개 공유 페이지 렌더링 검증
    TokenStore.clear();
    render(<PublicSharePage />);
    const evalCard = await screen.findByTestId("public-share-total-eval");
    expect(evalCard.textContent).toContain("10,000,000원");
    fireEvent.click(screen.getByTestId("public-share-toggle-holdings-1"));
    expect(screen.getByText("삼성전자")).toBeInTheDocument();
  });
});
