"use client";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { usePrivacy } from "@/contexts/PrivacyContext";
import { formatKrw, formatPercent, formatSignedKrw } from "@/lib/format";
import type { MonthlySnapshot } from "@/lib/types";

interface Props {
  items: MonthlySnapshot[];
}

interface ChartPoint {
  yearMonth: string;
  label: string;
  principal: number;
  evalAmount: number;
  contribution: number;
  raw: MonthlySnapshot;
}

export default function GrowthTrendCharts({ items }: Props) {
  const { isMasked, isObfuscated, scaleNumber } = usePrivacy();

  if (items.length === 0) {
    return (
      <section className="card" style={{ textAlign: "center", padding: "32px 16px" }}>
        <p className="muted" style={{ margin: 0 }}>
          표시할 월별 스냅샷 데이터가 없습니다. 우측 상단 <strong>이번 달 스냅샷 저장/갱신</strong>을 눌러 첫 기록을 생성하세요.
        </p>
      </section>
    );
  }

  const latestEval = Number(items[items.length - 1]?.total_eval_krw ?? 0);
  const data: ChartPoint[] = items.map((s) => ({
    yearMonth: s.year_month,
    label: s.year_month.slice(2),
    principal: Math.round(scaleNumber(s.cumulative_principal_krw, latestEval)),
    evalAmount: Math.round(scaleNumber(s.total_eval_krw, latestEval)),
    contribution: Math.round(scaleNumber(s.monthly_contribution_krw, latestEval)),
    raw: s,
  }));

  const formatYAxis = (val: number) => {
    if (isMasked) return "••••";
    if (Math.abs(val) >= 100000000) return `${(val / 100000000).toFixed(1)}억`;
    if (Math.abs(val) >= 10000) return `${Math.round(val / 10000).toLocaleString()}만`;
    return String(val);
  };

  return (
    <section className="charts-grid">
      <div className="card" style={{ marginBottom: 0 }} data-testid="history-line-chart">
        <div className="row" style={{ justifyContent: "space-between", marginBottom: 12 }}>
          <div>
            <h2 style={{ margin: 0, fontSize: 15 }}>
              {isObfuscated ? "총 평가금 추이 (1,000만 기준)" : "누적 투자원금 vs 총 평가금"}
            </h2>
            <div className="muted" style={{ fontSize: 11.5, marginTop: 2 }}>
              <span style={{ color: "#2563eb", fontWeight: 600 }}>● 총 평가금</span>
              {!isObfuscated && (
                <>
                  {" · "}
                  <span style={{ color: "#64748b", fontWeight: 600 }}>● 누적 원금</span>
                </>
              )}
              {isMasked && <span style={{ marginLeft: 8 }}>· 금액 가림 (••••)</span>}
            </div>
          </div>
        </div>
        <div style={{ width: "100%", height: 240 }}>
          <ResponsiveContainer width="100%" height={240}>
            <AreaChart data={data} margin={{ top: 10, right: 12, left: 0, bottom: 0 }}>
              <defs>
                <linearGradient id="evalFillGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#2563eb" stopOpacity={0.22} />
                  <stop offset="95%" stopColor="#2563eb" stopOpacity={0.0} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
              <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#64748b" }} axisLine={false} tickLine={false} />
              <YAxis
                tickFormatter={formatYAxis}
                tick={{ fontSize: 11, fill: "#64748b" }}
                axisLine={false}
                tickLine={false}
                width={54}
              />
              <Tooltip
                content={({ active, payload }) => {
                  if (!active || !payload || !payload.length) return null;
                  const pt = payload[0].payload as ChartPoint;
                  const s = pt.raw;
                  return (
                    <div className="recharts-custom-tooltip" data-testid="history-chart-tooltip">
                      <div style={{ fontWeight: 700, marginBottom: 4 }}>
                        {s.year_month} {isObfuscated && <span style={{ opacity: 0.7 }}>(환산)</span>}
                      </div>
                      <div>총 평가금: {isMasked ? "••••••" : `${formatKrw(pt.evalAmount)}원`}</div>
                      {!isObfuscated && (
                        <>
                          <div>수익률: <strong>{s.return_pct === null ? "-" : formatPercent(s.return_pct)}</strong></div>
                          <div>누적 원금: {isMasked ? "••••••" : `${formatKrw(pt.principal)}원`}</div>
                          <div>평가손익: {isMasked ? "••••••" : `${formatSignedKrw(pt.evalAmount - pt.principal)}원`}</div>
                        </>
                      )}
                    </div>
                  );
                }}
              />
              <Area
                type="monotone"
                dataKey="evalAmount"
                stroke="#2563eb"
                strokeWidth={2.5}
                fill="url(#evalFillGrad)"
                isAnimationActive={false}
              />
              {!isObfuscated && (
                <Area
                  type="monotone"
                  dataKey="principal"
                  stroke="#64748b"
                  strokeWidth={2}
                  strokeDasharray="4 4"
                  fill="none"
                  isAnimationActive={false}
                />
              )}
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="card" style={{ marginBottom: 0 }} data-testid="history-bar-chart">
        <div className="row" style={{ justifyContent: "space-between", marginBottom: 12 }}>
          <div>
            <h2 style={{ margin: 0, fontSize: 15 }}>월별 실제 순투자금</h2>
            <div className="muted" style={{ fontSize: 11.5, marginTop: 2 }}>
              <span style={{ color: "#10b981", fontWeight: 600 }}>■ 순입금</span>
              {" · "}
              <span style={{ color: "#e11d48", fontWeight: 600 }}>■ 순인출</span>
              {isMasked && <span style={{ marginLeft: 8 }}>· 금액 가림 (••••)</span>}
            </div>
          </div>
        </div>
        <div style={{ width: "100%", height: 240 }}>
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={data} margin={{ top: 10, right: 12, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
              <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#64748b" }} axisLine={false} tickLine={false} />
              <YAxis
                tickFormatter={formatYAxis}
                tick={{ fontSize: 11, fill: "#64748b" }}
                axisLine={false}
                tickLine={false}
                width={54}
              />
              <ReferenceLine y={0} stroke="#94a3b8" />
              <Tooltip
                content={({ active, payload }) => {
                  if (!active || !payload || !payload.length) return null;
                  const pt = payload[0].payload as ChartPoint;
                  const s = pt.raw;
                  return (
                    <div className="recharts-custom-tooltip">
                      <div style={{ fontWeight: 700, marginBottom: 4 }}>
                        {s.year_month} {isObfuscated && <span style={{ opacity: 0.7 }}>(환산)</span>}
                      </div>
                      <div>월 순투자금: {isMasked ? "••••••" : `${formatSignedKrw(pt.contribution)}원`}</div>
                      {!isObfuscated && (
                        <div>수익률: <strong>{s.return_pct === null ? "-" : formatPercent(s.return_pct)}</strong></div>
                      )}
                    </div>
                  );
                }}
              />
              <Bar dataKey="contribution" radius={[5, 5, 0, 0]} maxBarSize={36} isAnimationActive={false}>
                {data.map((entry) => (
                  <Cell
                    key={entry.yearMonth}
                    fill={entry.contribution >= 0 ? "#10b981" : "#e11d48"}
                  />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    </section>
  );
}
