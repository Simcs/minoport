"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ChevronRight, Info, RefreshCw, Settings } from "lucide-react";
import ProtectedShell from "@/components/layout/ProtectedShell";
import MaskedValue from "@/components/common/MaskedValue";
import TotalSummaryCards from "@/components/dashboard/TotalSummaryCards";
import WeightComparisonChart from "@/components/dashboard/WeightComparisonChart";
import AccountSummaryTable from "@/components/dashboard/AccountSummaryTable";
import { useAuth } from "@/contexts/AuthContext";
import { usePrivacy } from "@/contexts/PrivacyContext";
import { api } from "@/lib/api";
import { formatKrw, formatPercent } from "@/lib/format";
import type { FullDashboardResponse } from "@/lib/types";

export default function HomePage() {
  const { isAuthenticated } = useAuth();
  const { isObfuscated, scaleNumber, setRealTotalEvalKrw } = usePrivacy();
  const [data, setData] = useState<FullDashboardResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<"portfolios" | "accounts">("portfolios");
  const autoTriggeredRef = useRef(false);

  const loadDashboard = useCallback(async () => {
    if (!isAuthenticated) return;
    try {
      const res = await api.get<FullDashboardResponse>("/api/dashboard");
      setData(res);
      setRealTotalEvalKrw(Number(res.total_eval_krw));
      setError(null);
    } catch {
      setError("대시보드 데이터를 불러오지 못했습니다.");
    }
  }, [isAuthenticated, setRealTotalEvalKrw]);

  useEffect(() => {
    loadDashboard();
    const onSync = () => {
      loadDashboard();
    };
    window.addEventListener("minoport:sync-complete", onSync);
    return () => window.removeEventListener("minoport:sync-complete", onSync);
  }, [loadDashboard]);

  useEffect(() => {
    if (!data || autoTriggeredRef.current) return;
    if (data.last_quote_synced_at || data.portfolios.length === 0) return;
    autoTriggeredRef.current = true;

    if (data.sync_in_progress) {
      const timer = window.setTimeout(() => {
        loadDashboard();
      }, 1500);
      return () => window.clearTimeout(timer);
    }

    if (data.cooldown_remaining_seconds === 0) {
      api
        .post("/api/sync/refresh", {})
        .then(() => {
          window.dispatchEvent(new CustomEvent("minoport:sync-complete"));
        })
        .catch(() => {
          window.setTimeout(() => {
            loadDashboard();
          }, 1500);
        });
    }
  }, [data, loadDashboard]);

  return (
    <ProtectedShell>
      <div className="page-header">
        <div>
          <h1>통합 포트폴리오 대시보드</h1>
        </div>
      </div>

      {error && <p className="error">{error}</p>}
      {!data && !error && (
        <div className="card" style={{ textAlign: "center", padding: 40 }}>
          <RefreshCw size={20} className="spin muted" style={{ marginBottom: 8 }} />
          <div className="muted">포트폴리오 데이터를 불러오는 중...</div>
        </div>
      )}

      {data && (
        <>
          {!data.last_quote_synced_at && data.portfolios.length > 0 && (
            <div className="card card-banner" data-testid="sync-pending-banner">
              <Info size={16} style={{ flexShrink: 0 }} />
              <span>
                초기 시세·환율 동기화를 진행 중이거나 대기 중입니다. 잠시 후 자동 반영되며, 우측 상단{" "}
                <strong>수동 동기화</strong>로 즉시 실행할 수 있습니다.
              </span>
            </div>
          )}

          <TotalSummaryCards data={data} />

          {data.portfolios.length === 0 ? (
            <div className="card" style={{ textAlign: "center", padding: "36px 20px" }} data-testid="empty-portfolio-state">
              <p style={{ marginTop: 0, fontWeight: 600 }}>아직 등록된 포트폴리오가 없습니다.</p>
              <p className="muted" style={{ fontSize: 13, marginBottom: 18 }}>
                설정에서 포트폴리오·계좌를 구성하거나 구글 시트를 한 번에 이관해 보세요.
              </p>
              <Link href="/settings" className="btn primary">
                <Settings size={15} />
                <span>설정으로 이동</span>
              </Link>
            </div>
          ) : (
            <>
              <div className="tabs" role="tablist">
                <button
                  type="button"
                  role="tab"
                  data-testid="dashboard-tab-portfolios"
                  aria-selected={activeTab === "portfolios"}
                  onClick={() => setActiveTab("portfolios")}
                >
                  포트폴리오 현황 ({data.portfolios.length})
                </button>
                <button
                  type="button"
                  role="tab"
                  data-testid="dashboard-tab-accounts"
                  aria-selected={activeTab === "accounts"}
                  onClick={() => setActiveTab("accounts")}
                >
                  계좌별 집계 ({data.accounts.length})
                </button>
              </div>

              {activeTab === "portfolios" ? (
                <div className={data.portfolios.length > 1 ? "portfolio-grid" : ""}>
                  {data.portfolios.map((p) => {
                    const effRet = p.has_cash_flows ? (p.net_return_pct ?? null) : p.total_return_pct;
                    const retNum = effRet !== null ? Number(effRet) : 0;
                    const retClass =
                      effRet === null
                        ? "muted"
                        : retNum > 0
                          ? "text-profit"
                          : retNum < 0
                            ? "text-loss"
                            : "muted";

                    return (
                      <section
                        key={p.portfolio_id}
                        className="card"
                        style={{ marginBottom: 0 }}
                        data-testid={`portfolio-section-${p.portfolio_id}`}
                      >
                        <div className="portfolio-card-header">
                          <div style={{ minWidth: 0 }}>
                            <h2 style={{ margin: 0, fontSize: 17 }}>
                              <Link
                                href={`/portfolios/${p.portfolio_id}`}
                                className="link-title"
                                data-testid={`portfolio-detail-link-${p.portfolio_id}`}
                              >
                                <span>{p.name}</span>
                              </Link>
                            </h2>
                            <div className="portfolio-metrics">
                              <span className="portfolio-metric-chip">
                                <span className="muted">평가</span>
                                <strong style={{ color: "var(--fg)" }}>
                                  <MaskedValue
                                    value={`${formatKrw(scaleNumber(p.total_eval_krw, Number(data.total_eval_krw)))}원`}
                                    itemId={`portfolio-header-${p.portfolio_id}`}
                                  />
                                </strong>
                              </span>
                              <span className="portfolio-metric-chip">
                                <span className="muted">{p.has_cash_flows ? "수익률 (순입금)" : "수익률"}</span>
                                <strong className={isObfuscated ? "muted" : retClass}>
                                  {isObfuscated ? (
                                    "-"
                                  ) : (
                                    <MaskedValue
                                      value={effRet === null ? "-" : formatPercent(effRet)}
                                      itemId={`portfolio-header-${p.portfolio_id}`}
                                    />
                                  )}
                                </strong>
                              </span>
                              {p.rebalance_due && (
                                <span className="badge badge-warn">리밸런싱 도래</span>
                              )}
                            </div>
                          </div>
                          <Link
                            href={`/portfolios/${p.portfolio_id}`}
                            className="btn btn-sm"
                            data-testid={`portfolio-detail-btn-${p.portfolio_id}`}
                          >
                            <span>세부 종목</span>
                            <ChevronRight size={14} />
                          </Link>
                        </div>

                        <WeightComparisonChart portfolioId={p.portfolio_id} assetClasses={p.asset_classes} />
                      </section>
                    );
                  })}
                </div>
              ) : (
                <AccountSummaryTable accounts={data.accounts} />
              )}
            </>
          )}
        </>
      )}
    </ProtectedShell>
  );
}
