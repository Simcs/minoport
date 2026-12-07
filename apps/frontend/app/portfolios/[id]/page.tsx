"use client";
import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { ArrowLeft, Eye, ShieldAlert } from "lucide-react";
import ProtectedShell from "@/components/layout/ProtectedShell";
import WeightComparisonChart from "@/components/dashboard/WeightComparisonChart";
import SheetPortfolioTable from "@/components/dashboard/SheetPortfolioTable";
import { useAuth } from "@/contexts/AuthContext";
import { usePrivacy } from "@/contexts/PrivacyContext";
import { api } from "@/lib/api";
import { formatKrw, formatPercent, formatSignedKrw } from "@/lib/format";
import type { EvaluatedPortfolio, FullDashboardResponse } from "@/lib/types";

export default function PortfolioDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const { isAuthenticated } = useAuth();
  const { hydrated, isMasked, isObfuscated, setGlobalMask, scaleNumber, setRealTotalEvalKrw } = usePrivacy();

  const portfolioId = Number(params?.id);
  const [portfolio, setPortfolio] = useState<EvaluatedPortfolio | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadPortfolio = useCallback(async () => {
    if (!isAuthenticated) return;
    try {
      const res = await api.get<FullDashboardResponse>("/api/dashboard");
      setRealTotalEvalKrw(Number(res.total_eval_krw));
      const found = res.portfolios.find((p) => p.portfolio_id === portfolioId) ?? null;
      setPortfolio(found);
      setError(found ? null : "해당 포트폴리오를 찾을 수 없습니다.");
    } catch {
      setError("포트폴리오 상세 데이터를 불러오지 못했습니다.");
    } finally {
      setLoading(false);
    }
  }, [isAuthenticated, portfolioId, setRealTotalEvalKrw]);

  useEffect(() => {
    loadPortfolio();
    const onSync = () => {
      loadPortfolio();
    };
    window.addEventListener("minoport:sync-complete", onSync);
    return () => window.removeEventListener("minoport:sync-complete", onSync);
  }, [loadPortfolio]);

  return (
    <ProtectedShell>
      <div style={{ marginBottom: 14 }}>
        <Link href="/" className="link-subtle" data-testid="portfolio-detail-back-link">
          <ArrowLeft size={15} />
          <span>대시보드로 돌아가기</span>
        </Link>
      </div>

      {!hydrated ? (
        <p className="muted">불러오는 중...</p>
      ) : isMasked ? (
        <div
          className="modal-card"
          role="dialog"
          aria-modal="true"
          data-testid="privacy-reveal-confirm-modal"
          style={{ margin: "36px auto", textAlign: "center" }}
        >
          <div
            style={{
              width: 44,
              height: 44,
              borderRadius: 12,
              background: "var(--pri-soft)",
              color: "var(--pri)",
              display: "inline-flex",
              alignItems: "center",
              justifyContent: "center",
              marginBottom: 12,
            }}
          >
            <ShieldAlert size={22} />
          </div>
          <h2 style={{ margin: "0 0 8px" }}>프라이빗 디스플레이 해제 확인</h2>
          <p className="muted" style={{ fontSize: 13.5, margin: "0 0 20px" }}>
            현재 금액·수량·수익률이 가려진 상태입니다. 포트폴리오 상세 시트를 가림 없이 확인하려면
            프라이빗 디스플레이를 해제하시겠습니까?
          </p>
          <div className="row" style={{ justifyContent: "center" }}>
            <button
              type="button"
              className="primary"
              data-testid="privacy-reveal-confirm-btn"
              onClick={() => setGlobalMask(false)}
            >
              <Eye size={15} />
              <span>가림 해제하고 상세 보기</span>
            </button>
            <button
              type="button"
              data-testid="privacy-reveal-cancel-btn"
              onClick={() => router.push("/")}
            >
              대시보드로 돌아가기
            </button>
          </div>
        </div>
      ) : (
        <>
          {loading && <p className="muted">불러오는 중...</p>}
          {error && <p className="error">{error}</p>}
          {portfolio && (
            <>
              <div className="card">
                <div className="page-header" style={{ marginBottom: 14 }}>
                  <h1 style={{ margin: 0 }}>{portfolio.name}</h1>
                  {(() => {
                    const useNet = Boolean(portfolio.has_cash_flows && portfolio.net_contributed_krw != null);
                    const prin = useNet ? (portfolio.net_contributed_krw as string) : portfolio.total_invested_krw;
                    const prof = useNet ? (portfolio.net_profit_krw ?? portfolio.total_profit_krw) : portfolio.total_profit_krw;
                    const ret = useNet ? (portfolio.net_return_pct ?? null) : portfolio.total_return_pct;
                    return (
                      <div className="portfolio-metrics" style={{ marginTop: 0 }}>
                        <span className="portfolio-metric-chip">
                          <span className="muted">{useNet ? "누적 순입금" : "총 투자금"}</span>
                          <strong className={isObfuscated ? "muted" : ""}>
                            {isObfuscated ? "-" : `${formatKrw(prin)}원`}
                          </strong>
                        </span>
                        <span className="portfolio-metric-chip">
                          <span className="muted">총 평가금</span>
                          <strong>{formatKrw(scaleNumber(portfolio.total_eval_krw))}원</strong>
                        </span>
                        <span className="portfolio-metric-chip">
                          <span className="muted">{useNet ? "총 투자손익" : "총 수익금"}</span>
                          <strong className={isObfuscated ? "muted" : Number(prof) > 0 ? "text-profit" : Number(prof) < 0 ? "text-loss" : ""}>
                            {isObfuscated ? "-" : `${formatSignedKrw(prof)}원`}
                          </strong>
                        </span>
                        <span className="portfolio-metric-chip">
                          <span className="muted">{useNet ? "수익률 (순입금)" : "수익률"}</span>
                          <strong className={isObfuscated ? "muted" : ret && Number(ret) > 0 ? "text-profit" : ret && Number(ret) < 0 ? "text-loss" : ""}>
                            {isObfuscated || ret === null ? "-" : formatPercent(ret)}
                          </strong>
                        </span>
                      </div>
                    );
                  })()}
                </div>
                <WeightComparisonChart portfolioId={portfolio.portfolio_id} assetClasses={portfolio.asset_classes} />
              </div>

              <SheetPortfolioTable portfolio={portfolio} onUpdated={loadPortfolio} plainMode />
            </>
          )}
        </>
      )}
    </ProtectedShell>
  );
}
