"use client";
import { useCallback, useEffect, useState } from "react";
import { Calendar, Camera, Info, RefreshCw } from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import MaskedValue from "@/components/common/MaskedValue";
import { usePrivacy } from "@/contexts/PrivacyContext";
import { ApiError, api } from "@/lib/api";
import { formatKrw, formatPercent, formatSignedKrw } from "@/lib/format";
import type { PerformanceReportResponse, ScopePerformanceRow } from "@/lib/types";

function kstDateOffset(daysOffset: number): string {
  const now = new Date(Date.now() + 9 * 3600 * 1000 + daysOffset * 86400 * 1000);
  return now.toISOString().slice(0, 10);
}

function kstYearStart(): string {
  const now = new Date(Date.now() + 9 * 3600 * 1000);
  return `${now.toISOString().slice(0, 4)}-01-01`;
}

const SOURCE_BADGE: Record<string, string> = {
  DAILY: "일별 기록",
  MONTHLY: "월말 기록",
  LIVE: "오늘 실시간",
  NONE: "기록 없음",
};

export default function PeriodPerformanceSection() {
  const { isMasked, isObfuscated, scaleNumber, toggleItemReveal } = usePrivacy();
  const [fromDate, setFromDate] = useState<string>(() => kstDateOffset(-30));
  const [toDate, setToDate] = useState<string>(() => kstDateOffset(0));
  const [scopeType, setScopeType] = useState<"TOTAL" | "PORTFOLIO">("TOTAL");
  const [portfolioKey, setPortfolioKey] = useState<string | null>(null);
  const [report, setReport] = useState<PerformanceReportResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [capturing, setCapturing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadReport = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams({
        from_date: fromDate,
        to_date: toDate,
        scope_type: scopeType,
      });
      if (scopeType === "PORTFOLIO" && portfolioKey) {
        params.set("portfolio_key", portfolioKey);
      }
      const res = await api.get<PerformanceReportResponse>(`/api/performance?${params.toString()}`);
      setReport(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "기간 투자성과 조회 실패");
    } finally {
      setLoading(false);
    }
  }, [fromDate, toDate, scopeType, portfolioKey]);

  useEffect(() => {
    void loadReport();
  }, [loadReport]);

  const handleCaptureToday = async () => {
    setCapturing(true);
    setError(null);
    setNotice(null);
    try {
      await api.post("/api/performance/capture-daily", {});
      setNotice("오늘 날짜 일별 스냅샷이 저장/갱신되었습니다.");
      await loadReport();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "일별 스냅샷 저장 실패");
    } finally {
      setCapturing(false);
    }
  };

  const applyPreset = (preset: "7D" | "1M" | "3M" | "6M" | "YTD" | "1Y" | "ALL") => {
    const today = kstDateOffset(0);
    setToDate(today);
    if (preset === "7D") setFromDate(kstDateOffset(-7));
    else if (preset === "1M") setFromDate(kstDateOffset(-30));
    else if (preset === "3M") setFromDate(kstDateOffset(-90));
    else if (preset === "6M") setFromDate(kstDateOffset(-180));
    else if (preset === "YTD") setFromDate(kstYearStart());
    else if (preset === "1Y") setFromDate(kstDateOffset(-365));
    else setFromDate(report?.available_from ?? "2024-01-01");
  };

  const toneFor = (val: string | null) => {
    if (isObfuscated || val === null) return "muted";
    const n = Number(val);
    if (n > 0) return "text-profit";
    if (n < 0) return "text-loss";
    return "muted";
  };

  const summary = report?.summary ?? null;
  const totalLatestEval = summary ? Number(summary.end_eval_krw) : null;
  const series = (report?.daily_series ?? []).map((pt) => ({
    date: pt.date,
    label: pt.is_live ? "현재" : pt.date.slice(5),
    evalAmount: Math.round(scaleNumber(pt.eval_krw, totalLatestEval)),
    principal: Math.round(scaleNumber(pt.principal_krw, totalLatestEval)),
    raw: pt,
  }));

  const formatYAxis = (val: number) => {
    if (isMasked) return "••••";
    if (Math.abs(val) >= 100000000) return `${(val / 100000000).toFixed(1)}억`;
    if (Math.abs(val) >= 10000) return `${Math.round(val / 10000).toLocaleString()}만`;
    return String(val);
  };

  const allTableRows: ScopePerformanceRow[] = report
    ? [report.total, ...report.portfolios]
    : [];

  return (
    <section data-testid="period-performance-section">
      <div className="card">
        <div className="row" style={{ justifyContent: "space-between", marginBottom: 12 }}>
          <div className="row" style={{ gap: 8 }}>
            <Calendar size={16} className="muted" />
            <input
              type="date"
              data-testid="perf-from-date-input"
              value={fromDate}
              onChange={(e) => setFromDate(e.target.value)}
            />
            <span className="muted">~</span>
            <input
              type="date"
              data-testid="perf-to-date-input"
              value={toDate}
              onChange={(e) => setToDate(e.target.value)}
            />
            <button
              type="button"
              className="btn-sm"
              data-testid="perf-refresh-btn"
              disabled={loading}
              onClick={() => void loadReport()}
            >
              <RefreshCw size={13} className={loading ? "spin" : ""} />
              <span>조회</span>
            </button>
          </div>

          <button
            type="button"
            className="primary btn-sm"
            data-testid="perf-capture-daily-btn"
            disabled={capturing || isObfuscated}
            onClick={() => void handleCaptureToday()}
          >
            <Camera size={14} />
            <span>{capturing ? "저장 중..." : "오늘 스냅샷 갱신"}</span>
          </button>
        </div>

        <div className="row" style={{ justifyContent: "space-between", gap: 8 }}>
          <div className="seg-toggle" role="group" aria-label="기간 프리셋">
            {(
              [
                ["7D", "1주"],
                ["1M", "1개월"],
                ["3M", "3개월"],
                ["6M", "6개월"],
                ["YTD", "올해(YTD)"],
                ["1Y", "1년"],
                ["ALL", "전체"],
              ] as const
            ).map(([code, label]) => (
              <button
                key={code}
                type="button"
                data-testid={`perf-preset-${code}`}
                onClick={() => applyPreset(code)}
              >
                {label}
              </button>
            ))}
          </div>

          {report && (
            <span className="muted" style={{ fontSize: 12 }}>
              일별 자동 기록: <strong>{report.recorded_days}일</strong>
              {report.available_from && report.available_to
                ? ` (${report.available_from} ~ ${report.available_to})`
                : " (매일 23:45 KST 및 동기화 시 자동 저장)"}
            </span>
          )}
        </div>

        {notice && <p className="ok" style={{ marginBottom: 0 }}>{notice}</p>}
        {error && <p className="error" style={{ marginBottom: 0 }}>{error}</p>}
      </div>

      {summary && (
        <>
          <div className="card">
            <div className="row" style={{ justifyContent: "space-between", marginBottom: 14 }}>
              <div>
                <h2 style={{ margin: 0, fontSize: 16 }}>
                  {summary.name} 투자성과
                </h2>
                <div className="muted" style={{ fontSize: 12, marginTop: 3 }}>
                  적용 구간:{" "}
                  <strong>
                    {summary.resolved_start_date ?? "-"} →{" "}
                    {summary.is_live_end ? `${summary.resolved_end_date} (현재 실시간)` : (summary.resolved_end_date ?? "-")}
                  </strong>
                  {" · "}
                  기초 기준: <span className="badge">{SOURCE_BADGE[summary.start_source] ?? summary.start_source}</span>
                </div>
              </div>
              {scopeType === "PORTFOLIO" && (
                <button
                  type="button"
                  className="btn-xs"
                  onClick={() => {
                    setScopeType("TOTAL");
                    setPortfolioKey(null);
                  }}
                >
                  전체 통합 보기
                </button>
              )}
            </div>

            {!summary.has_data ? (
              <p className="muted" style={{ margin: 0, fontSize: 13 }}>
                선택한 기간에 비교할 스냅샷이 아직 없습니다. 상단 <strong>오늘 스냅샷 갱신</strong>을 누르거나 매일 자동 기록이 쌓이면 바로 비교됩니다.
              </p>
            ) : (
              <div
                className="summary-grid"
                style={{ gridTemplateColumns: "repeat(auto-fit, minmax(190px, 1fr))", marginBottom: 0 }}
              >
                <div
                  className="summary-card clickable"
                  data-testid="perf-card-profit"
                  onClick={() => toggleItemReveal("perf-profit")}
                >
                  <div className="label-sm"><span>투자손익</span></div>
                  <div className={`val-lg ${toneFor(summary.investment_profit_krw)}`}>
                    {isObfuscated ? "-" : (
                      <MaskedValue value={`${formatSignedKrw(summary.investment_profit_krw)}원`} itemId="perf-profit" />
                    )}
                  </div>
                </div>

                <div
                  className="summary-card clickable"
                  data-testid="perf-card-return"
                  onClick={() => toggleItemReveal("perf-return")}
                >
                  <div className="label-sm">
                    <span>투자수익률</span>
                    {!isObfuscated && summary.twr_return_pct !== null && (
                      <span className="muted" style={{ fontSize: 11 }}>
                        TWR {formatPercent(summary.twr_return_pct)}
                      </span>
                    )}
                  </div>
                  <div className={`val-lg ${toneFor(summary.return_pct)}`}>
                    {isObfuscated || summary.return_pct === null ? "-" : (
                      <MaskedValue value={formatPercent(summary.return_pct)} itemId="perf-return" />
                    )}
                  </div>
                </div>

                <div
                  className="summary-card clickable"
                  data-testid="perf-card-start-eval"
                  onClick={() => toggleItemReveal("perf-start-eval")}
                >
                  <div className="label-sm"><span>기초 평가금액</span></div>
                  <div className="val-lg">
                    <MaskedValue
                      value={`${formatKrw(scaleNumber(summary.start_eval_krw, totalLatestEval))}원`}
                      itemId="perf-start-eval"
                    />
                  </div>
                </div>

                <div
                  className="summary-card clickable"
                  data-testid="perf-card-end-eval"
                  onClick={() => toggleItemReveal("perf-end-eval")}
                >
                  <div className="label-sm">
                    <span>기말 평가금액</span>
                    {summary.is_live_end && <span className="badge badge-ok">실시간</span>}
                  </div>
                  <div className="val-lg">
                    <MaskedValue
                      value={`${formatKrw(scaleNumber(summary.end_eval_krw, totalLatestEval))}원`}
                      itemId="perf-end-eval"
                    />
                  </div>
                </div>

                <div
                  className="summary-card clickable"
                  data-testid="perf-card-net-cf"
                  onClick={() => toggleItemReveal("perf-net-cf")}
                >
                  <div className="label-sm"><span>순 입출금</span></div>
                  <div className={`val-lg ${isObfuscated ? "muted" : ""}`}>
                    {isObfuscated ? "-" : (
                      <MaskedValue value={`${formatSignedKrw(summary.net_cash_flow_krw)}원`} itemId="perf-net-cf" />
                    )}
                  </div>
                </div>

                <div
                  className="summary-card clickable"
                  data-testid="perf-card-weighted-principal"
                  onClick={() => toggleItemReveal("perf-weighted-principal")}
                >
                  <div className="label-sm"><span>투자원금 (기간 가중)</span></div>
                  <div className={`val-lg ${isObfuscated ? "muted" : ""}`}>
                    {isObfuscated ? "-" : (
                      <MaskedValue value={`${formatKrw(summary.weighted_principal_krw)}원`} itemId="perf-weighted-principal" />
                    )}
                  </div>
                </div>
              </div>
            )}

            <div className="muted" style={{ fontSize: 12, marginTop: 12, display: "flex", alignItems: "center", gap: 6 }}>
              <Info size={13} />
              <span>투자손익 = 기말 평가금액 − 기초 평가금액 − 구간 순입출금 · 투자수익률 = 투자손익 ÷ 기간 가중 투자원금</span>
            </div>
          </div>

          {report && report.portfolios.length > 0 && (
            <section className="card table-card">
              <div className="table-toolbar">
                <strong style={{ fontSize: 14.5 }}>포트폴리오별 기간 투자성과</strong>
                <span className="muted" style={{ fontSize: 12 }}>행 클릭 시 해당 포트폴리오 상세 추이 표시</span>
              </div>
              <div className="table-wrap">
                <table data-testid="perf-portfolio-table">
                  <thead>
                    <tr>
                      <th>포트폴리오</th>
                      <th>적용 구간</th>
                      <th className="num">기초 평가금액</th>
                      <th className="num">기말 평가금액</th>
                      <th className="num">순 입출금</th>
                      <th className="num">투자원금</th>
                      <th className="num">투자손익</th>
                      <th className="num">투자수익률</th>
                      <th className="num">TWR</th>
                    </tr>
                  </thead>
                  <tbody>
                    {allTableRows.map((row) => {
                      const isTotal = row.scope_type === "TOTAL";
                      const selected =
                        (isTotal && scopeType === "TOTAL") ||
                        (!isTotal && scopeType === "PORTFOLIO" && portfolioKey === row.name);
                      return (
                        <tr
                          key={`${row.scope_type}-${row.name}`}
                          className={isTotal ? "total-row" : undefined}
                          data-testid={`perf-row-${row.scope_type}-${row.portfolio_id ?? "total"}`}
                          style={{
                            cursor: "pointer",
                            outline: selected ? "2px solid var(--pri)" : undefined,
                            outlineOffset: "-2px",
                          }}
                          onClick={() => {
                            if (isTotal) {
                              setScopeType("TOTAL");
                              setPortfolioKey(null);
                            } else {
                              setScopeType("PORTFOLIO");
                              setPortfolioKey(row.name);
                            }
                          }}
                        >
                          <td><strong>{row.name}</strong></td>
                          <td className="muted" style={{ fontSize: 12 }}>
                            {row.has_data
                              ? `${row.resolved_start_date} → ${row.is_live_end ? "현재" : row.resolved_end_date}`
                              : "기록 대기"}
                          </td>
                          <td className="num">
                            {row.has_data ? (
                              <MaskedValue
                                value={`${formatKrw(scaleNumber(row.start_eval_krw, totalLatestEval))}원`}
                                itemId={`perf-tbl-${row.name}`}
                              />
                            ) : "-"}
                          </td>
                          <td className="num">
                            <strong>
                              {row.has_data ? (
                                <MaskedValue
                                  value={`${formatKrw(scaleNumber(row.end_eval_krw, totalLatestEval))}원`}
                                  itemId={`perf-tbl-${row.name}`}
                                />
                              ) : "-"}
                            </strong>
                          </td>
                          <td className={`num ${isObfuscated ? "muted" : ""}`}>
                            {isObfuscated || !row.has_data ? "-" : (
                              <MaskedValue value={`${formatSignedKrw(row.net_cash_flow_krw)}원`} itemId={`perf-tbl-${row.name}`} />
                            )}
                          </td>
                          <td className={`num ${isObfuscated ? "muted" : ""}`}>
                            {isObfuscated || !row.has_data ? "-" : (
                              <MaskedValue value={`${formatKrw(row.weighted_principal_krw)}원`} itemId={`perf-tbl-${row.name}`} />
                            )}
                          </td>
                          <td className={`num ${toneFor(row.investment_profit_krw)}`}>
                            {isObfuscated || !row.has_data ? "-" : (
                              <strong>
                                <MaskedValue value={`${formatSignedKrw(row.investment_profit_krw)}원`} itemId={`perf-tbl-${row.name}`} />
                              </strong>
                            )}
                          </td>
                          <td className={`num ${toneFor(row.return_pct)}`} style={{ fontWeight: 700 }}>
                            {isObfuscated || !row.has_data || row.return_pct === null ? "-" : formatPercent(row.return_pct)}
                          </td>
                          <td className={`num ${toneFor(row.twr_return_pct)}`}>
                            {isObfuscated || !row.has_data || row.twr_return_pct === null ? "-" : formatPercent(row.twr_return_pct)}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          {series.length >= 2 && (
            <section className="card" data-testid="perf-daily-chart">
              <div className="row" style={{ justifyContent: "space-between", marginBottom: 12 }}>
                <div>
                  <h2 style={{ margin: 0, fontSize: 15 }}>
                    {summary.name} 일별 평가금 추이 ({summary.resolved_start_date} ~ {summary.is_live_end ? "현재" : summary.resolved_end_date})
                  </h2>
                  <div className="muted" style={{ fontSize: 11.5, marginTop: 2 }}>
                    <span style={{ color: "#2563eb", fontWeight: 600 }}>● 평가금</span>
                    {!isObfuscated && (
                      <>
                        {" · "}
                        <span style={{ color: "#64748b", fontWeight: 600 }}>● 누적 원금</span>
                      </>
                    )}
                  </div>
                </div>
              </div>
              <div style={{ width: "100%", height: 240 }}>
                <ResponsiveContainer width="100%" height={240}>
                  <AreaChart data={series} margin={{ top: 10, right: 12, left: 0, bottom: 0 }}>
                    <defs>
                      <linearGradient id="dailyPerfFill" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#2563eb" stopOpacity={0.22} />
                        <stop offset="95%" stopColor="#2563eb" stopOpacity={0.0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                    <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#64748b" }} axisLine={false} tickLine={false} />
                    <YAxis tickFormatter={formatYAxis} tick={{ fontSize: 11, fill: "#64748b" }} axisLine={false} tickLine={false} width={54} />
                    <Tooltip
                      content={({ active, payload }) => {
                        if (!active || !payload || !payload.length) return null;
                        const pt = payload[0].payload as (typeof series)[number];
                        return (
                          <div className="recharts-custom-tooltip">
                            <div style={{ fontWeight: 700, marginBottom: 4 }}>
                              {pt.raw.date} {pt.raw.is_live ? "(실시간)" : ""}
                            </div>
                            <div>평가금: {isMasked ? "••••••" : `${formatKrw(pt.evalAmount)}원`}</div>
                            {!isObfuscated && (
                              <>
                                <div>구간 손익: {isMasked ? "••••••" : `${formatSignedKrw(pt.raw.period_profit_krw)}원`}</div>
                                <div>구간 수익률: <strong>{pt.raw.period_return_pct === null ? "-" : formatPercent(pt.raw.period_return_pct)}</strong></div>
                              </>
                            )}
                          </div>
                        );
                      }}
                    />
                    {!isObfuscated && (
                      <Area
                        type="monotone"
                        dataKey="principal"
                        stroke="#64748b"
                        strokeWidth={1.75}
                        strokeDasharray="4 4"
                        fill="none"
                        isAnimationActive={false}
                      />
                    )}
                    <Area
                      type="monotone"
                      dataKey="evalAmount"
                      stroke="#2563eb"
                      strokeWidth={2.5}
                      fill="url(#dailyPerfFill)"
                      isAnimationActive={false}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </section>
          )}
        </>
      )}
    </section>
  );
}
