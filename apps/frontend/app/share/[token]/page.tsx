"use client";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import {
  ChevronDown,
  ChevronRight,
  Coins,
  DollarSign,
  Lock,
  PieChart as PieChartIcon,
  ShieldCheck,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import WeightComparisonChart from "@/components/dashboard/WeightComparisonChart";
import { apiRequest } from "@/lib/api";
import { formatKrw, formatKstTime, formatPercent, formatQuantity, formatSignedKrw, formatUsd } from "@/lib/format";
import type { EvaluatedAssetClass, PublicSharedDashboardResponse } from "@/lib/types";

export default function PublicSharePage() {
  const params = useParams<{ token: string }>();
  const token = params?.token ?? "";
  const [data, setData] = useState<PublicSharedDashboardResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [openPortfolioIds, setOpenPortfolioIds] = useState<Record<number, boolean>>({});

  useEffect(() => {
    if (!token) return;
    setLoading(true);
    apiRequest<PublicSharedDashboardResponse>(`/api/public/share/${encodeURIComponent(token)}`, { auth: false })
      .then((res) => {
        setData(res);
        setError(null);
      })
      .catch(() => {
        setError("유효하지 않거나 만료/폐기된 공유 링크입니다.");
      })
      .finally(() => setLoading(false));
  }, [token]);

  const togglePortfolio = (id: number) =>
    setOpenPortfolioIds((prev) => ({ ...prev, [id]: !prev[id] }));

  return (
    <div style={{ minHeight: "100vh", background: "var(--bg)" }}>
      <header className="app-header">
        <div className="app-header-inner">
          <div className="brand-link">
            <span className="brand-logo" aria-hidden="true">
              <PieChartIcon size={16} strokeWidth={2.4} />
            </span>
            <span>Minoport</span>
            <span className="badge badge-manual" style={{ marginLeft: 4 }}>읽기 전용 공유</span>
          </div>
          {data && (
            <span className="muted" style={{ fontSize: 12 }}>
              시세 기준 {formatKstTime(data.last_quote_synced_at)}
            </span>
          )}
        </div>
        <div className="obfuscate-banner" data-testid="public-share-banner">
          <ShieldCheck size={14} />
          <span>
            <strong>총 평가금 1,000만 원 기준 비율 환산 뷰</strong> — 투자원금 · 수익금 · 수익률 · 계좌 정보는 서버에서 제외되었습니다.
          </span>
        </div>
      </header>

      <main style={{ paddingBottom: 48 }}>
        {loading && (
          <div className="card" style={{ textAlign: "center", padding: 40 }}>
            <p className="muted" style={{ margin: 0 }}>공유 포트폴리오를 불러오는 중...</p>
          </div>
        )}

        {error && !loading && (
          <div className="card" style={{ maxWidth: 460, margin: "40px auto", textAlign: "center", padding: 32 }} data-testid="public-share-error">
            <Lock size={28} className="muted" style={{ marginBottom: 10 }} />
            <h2 style={{ margin: "0 0 8px" }}>접근할 수 없는 공유 링크</h2>
            <p className="muted" style={{ margin: 0, fontSize: 13.5 }}>{error}</p>
          </div>
        )}

        {data && (
          <>
            <div className="page-header">
              <h1>{data.share_name}</h1>
            </div>

            <div className="summary-grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))" }}>
              <div className="summary-card" data-testid="public-share-total-eval">
                <div className="label-sm">
                  <span>기준 총 평가금 (환산)</span>
                  <Coins size={14} style={{ color: "var(--pri)" }} />
                </div>
                <div className="val-lg">{formatKrw(data.total_eval_krw)}원</div>
              </div>
              <div className="summary-card">
                <div className="label-sm">
                  <span>적용 환율 (USD/KRW)</span>
                  <DollarSign size={14} className="muted" />
                </div>
                <div className="val-lg">
                  {Number(data.usd_krw_rate).toLocaleString("ko-KR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}원
                </div>
              </div>
            </div>

            <div className={data.portfolios.length > 1 ? "portfolio-grid" : ""}>
              {data.portfolios.map((p) => {
                const isOpen = !!openPortfolioIds[p.portfolio_id];
                // WeightComparisonChart 재사용을 위한 어댑터 변환
                const chartAssetClasses: EvaluatedAssetClass[] = p.asset_classes.map((ac) => ({
                  asset_class_id: ac.asset_class_id,
                  name: ac.name,
                  target_weight_pct: ac.target_weight_pct,
                  invested_amount_krw: "0",
                  eval_amount_krw: ac.scaled_eval_krw,
                  profit_krw: "0",
                  return_pct: null,
                  current_weight_pct: ac.current_weight_pct,
                  weight_diff_pct: ac.weight_diff_pct,
                  ideal_amount_krw: ac.scaled_ideal_krw,
                  red_buy_krw: ac.scaled_red_buy_krw,
                  holdings: [],
                }));

                return (
                  <section key={p.portfolio_id} className="card" style={{ marginBottom: 0 }}>
                    <div className="portfolio-card-header">
                      <div>
                        <h2 style={{ margin: 0, fontSize: 17 }}>{p.name}</h2>
                        <div className="portfolio-metrics">
                          <span className="portfolio-metric-chip">
                            <span className="muted">환산 평가금</span>
                            <strong>{formatKrw(p.scaled_eval_krw)}원</strong>
                          </span>
                        </div>
                      </div>
                      <button
                        type="button"
                        className="btn-sm"
                        data-testid={`public-share-toggle-holdings-${p.portfolio_id}`}
                        onClick={() => togglePortfolio(p.portfolio_id)}
                      >
                        {isOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                        <span>{isOpen ? "종목 접기" : "종목 구성 보기"}</span>
                      </button>
                    </div>

                    <WeightComparisonChart portfolioId={p.portfolio_id} assetClasses={chartAssetClasses} />

                    {isOpen && (
                      <div className="table-wrap" style={{ marginTop: 16, borderTop: "1px solid var(--bd)", paddingTop: 12 }}>
                        <table>
                          <thead>
                            <tr>
                              <th>자산군</th>
                              <th>종목명</th>
                              <th className="num">목표비중</th>
                              <th className="num">현재비중</th>
                              <th className="num">현재가</th>
                              <th className="num">환산 수량</th>
                              <th className="num">환산 평가금</th>
                              <th className="num">빨강매수</th>
                            </tr>
                          </thead>
                          <tbody>
                            {p.asset_classes.flatMap((ac) =>
                              ac.holdings.map((h) => {
                                const rb = Number(h.scaled_red_buy_krw);
                                const rbAttr = rb > 0 ? "positive" : rb < 0 ? "negative" : "zero";
                                return (
                                  <tr key={h.holding_id}>
                                    <td><span className="badge">{ac.name}</span></td>
                                    <td>
                                      <div style={{ fontWeight: 600 }}>{h.name}</div>
                                      <div className="cell-sub">{h.ticker}</div>
                                    </td>
                                    <td className="num">{formatPercent(h.effective_target_weight_pct)}</td>
                                    <td className="num">{formatPercent(h.current_weight_pct)}</td>
                                    <td className="num">
                                      <div>{formatKrw(h.applied_price_krw)}원</div>
                                      {h.currency === "USD" && (
                                        <div className="cell-sub">${formatUsd(h.applied_native_price)}</div>
                                      )}
                                    </td>
                                    <td className="num">{formatQuantity(h.scaled_quantity)}</td>
                                    <td className="num"><strong>{formatKrw(h.scaled_eval_krw)}원</strong></td>
                                    <td className="num" data-red-buy={rbAttr}>{formatSignedKrw(h.scaled_red_buy_krw)}원</td>
                                  </tr>
                                );
                              })
                            )}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </section>
                );
              })}
            </div>

            {data.monthly_trend.length > 0 && (
              <section className="card" style={{ marginTop: 16 }}>
                <h2 style={{ marginTop: 0, fontSize: 15 }}>월별 총 평가금 추이 (1,000만 원 기준 환산)</h2>
                <div style={{ width: "100%", height: 240 }}>
                  <ResponsiveContainer width="100%" height={240}>
                    <AreaChart
                      data={data.monthly_trend.map((pt) => ({
                        label: pt.year_month.slice(2),
                        yearMonth: pt.year_month,
                        evalAmount: Math.round(Number(pt.scaled_eval_krw)),
                      }))}
                      margin={{ top: 10, right: 12, left: 0, bottom: 0 }}
                    >
                      <defs>
                        <linearGradient id="publicEvalGrad" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#2563eb" stopOpacity={0.22} />
                          <stop offset="95%" stopColor="#2563eb" stopOpacity={0} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                      <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#64748b" }} axisLine={false} tickLine={false} />
                      <YAxis
                        tickFormatter={(v: number) => `${Math.round(v / 10000).toLocaleString()}만`}
                        tick={{ fontSize: 11, fill: "#64748b" }}
                        axisLine={false}
                        tickLine={false}
                        width={54}
                      />
                      <Tooltip
                        content={({ active, payload }) => {
                          if (!active || !payload || !payload.length) return null;
                          const pt = payload[0].payload as { yearMonth: string; evalAmount: number };
                          return (
                            <div className="recharts-custom-tooltip">
                              <div style={{ fontWeight: 700, marginBottom: 4 }}>{pt.yearMonth}</div>
                              <div>환산 평가금: {formatKrw(pt.evalAmount)}원</div>
                            </div>
                          );
                        }}
                      />
                      <Area
                        type="monotone"
                        dataKey="evalAmount"
                        stroke="#2563eb"
                        strokeWidth={2.5}
                        fill="url(#publicEvalGrad)"
                        isAnimationActive={false}
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </section>
            )}
          </>
        )}
      </main>
    </div>
  );
}
