"use client";
import { useState } from "react";
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import { formatPercent } from "@/lib/format";
import type { EvaluatedAssetClass } from "@/lib/types";

interface Props {
  portfolioId: number;
  assetClasses: EvaluatedAssetClass[];
}

type ChartViewMode = "compare" | "actual" | "target";

const ASSET_CLASS_COLORS: Record<string, string> = {
  해외지수: "#4f46e5",
  국내지수: "#2563eb",
  배당주: "#10b981",
  개별주: "#8b5cf6",
  금: "#f59e0b",
  암호화폐: "#f97316",
  채권: "#06b6d4",
  현금: "#64748b",
};

const FALLBACK_COLORS = [
  "#4f46e5",
  "#2563eb",
  "#10b981",
  "#f59e0b",
  "#8b5cf6",
  "#f97316",
  "#06b6d4",
  "#ec4899",
  "#64748b",
];

function getAssetColor(name: string, index: number): string {
  return ASSET_CLASS_COLORS[name] ?? FALLBACK_COLORS[index % FALLBACK_COLORS.length];
}

export function isZeroAssetClass(ac: EvaluatedAssetClass): boolean {
  return (
    Number(ac.target_weight_pct) === 0 &&
    Number(ac.current_weight_pct) === 0 &&
    Number(ac.eval_amount_krw) === 0 &&
    Number(ac.invested_amount_krw) === 0
  );
}

interface DonutDatum {
  id: number;
  name: string;
  target: number;
  actual: number;
  diff: number;
  color: string;
  targetStr: string;
  actualStr: string;
}

export default function WeightComparisonChart({ portfolioId, assetClasses }: Props) {
  const [viewMode, setViewMode] = useState<ChartViewMode>("compare");
  const [hoveredId, setHoveredId] = useState<number | null>(null);

  const visible = assetClasses.filter((ac) => !isZeroAssetClass(ac));
  const data: DonutDatum[] = visible.map((ac, idx) => ({
    id: ac.asset_class_id,
    name: ac.name,
    target: Math.max(0, Number(ac.target_weight_pct) || 0),
    actual: Math.max(0, Number(ac.current_weight_pct) || 0),
    diff: Number(ac.weight_diff_pct) || 0,
    color: getAssetColor(ac.name, idx),
    targetStr: ac.target_weight_pct,
    actualStr: ac.current_weight_pct,
  }));

  const hoveredItem = hoveredId !== null ? data.find((d) => d.id === hoveredId) ?? null : null;
  const maxDriftItem =
    data.length > 0
      ? data.reduce((best, cur) => (Math.abs(cur.diff) > Math.abs(best.diff) ? cur : best), data[0])
      : null;

  return (
    <div data-testid={`weight-chart-${portfolioId}`}>
      <div className="row" style={{ justifyContent: "space-between", marginBottom: 14 }}>
        <div>
          <h3 style={{ margin: 0, fontSize: 14.5 }}>자산배분 현황</h3>
          <div className="muted" style={{ fontSize: 11.5, marginTop: 2 }}>
            {viewMode === "compare"
              ? "바깥 링: 실제 비중 · 안쪽 링: 목표 비중"
              : viewMode === "actual"
                ? "현재 평가금 기준 실제 자산배분"
                : "설정된 목표(세팅) 자산배분"}
          </div>
        </div>
        <div className="seg-toggle" role="group" aria-label="비중 차트 보기 전환">
          <button
            type="button"
            aria-pressed={viewMode === "compare"}
            data-testid={`weight-chart-mode-compare-${portfolioId}`}
            onClick={() => setViewMode("compare")}
          >
            비교
          </button>
          <button
            type="button"
            aria-pressed={viewMode === "actual"}
            data-testid={`weight-chart-mode-actual-${portfolioId}`}
            onClick={() => setViewMode("actual")}
          >
            실제
          </button>
          <button
            type="button"
            aria-pressed={viewMode === "target"}
            data-testid={`weight-chart-mode-target-${portfolioId}`}
            onClick={() => setViewMode("target")}
          >
            목표
          </button>
        </div>
      </div>

      {data.length === 0 ? (
        <p className="muted" style={{ margin: "12px 0", fontSize: 13 }}>
          표시할 자산군이 없습니다.
        </p>
      ) : (
        <div className="donut-layout">
          <div className="donut-chart-box">
            <ResponsiveContainer width="100%" height={225}>
              <PieChart>
                {(viewMode === "compare" || viewMode === "target") && (
                  <Pie
                    data={data}
                    dataKey="target"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    innerRadius={viewMode === "compare" ? 46 : 58}
                    outerRadius={viewMode === "compare" ? 68 : 96}
                    paddingAngle={2}
                    stroke="#ffffff"
                    strokeWidth={2}
                    isAnimationActive={false}
                    onMouseEnter={(_, idx) => setHoveredId(data[idx]?.id ?? null)}
                    onMouseLeave={() => setHoveredId(null)}
                  >
                    {data.map((entry) => (
                      <Cell
                        key={`target-${entry.id}`}
                        fill={entry.color}
                        fillOpacity={
                          viewMode === "compare"
                            ? hoveredId === null || hoveredId === entry.id
                              ? 0.48
                              : 0.18
                            : hoveredId === null || hoveredId === entry.id
                              ? 0.95
                              : 0.35
                        }
                      />
                    ))}
                  </Pie>
                )}

                {(viewMode === "compare" || viewMode === "actual") && (
                  <Pie
                    data={data}
                    dataKey="actual"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    innerRadius={viewMode === "compare" ? 73 : 58}
                    outerRadius={98}
                    paddingAngle={2}
                    stroke="#ffffff"
                    strokeWidth={2}
                    isAnimationActive={false}
                    onMouseEnter={(_, idx) => setHoveredId(data[idx]?.id ?? null)}
                    onMouseLeave={() => setHoveredId(null)}
                  >
                    {data.map((entry) => (
                      <Cell
                        key={`actual-${entry.id}`}
                        fill={entry.color}
                        fillOpacity={hoveredId === null || hoveredId === entry.id ? 0.96 : 0.32}
                      />
                    ))}
                  </Pie>
                )}

                <Tooltip
                  content={({ active, payload }) => {
                    if (!active || !payload || !payload.length) return null;
                    const item = payload[0].payload as DonutDatum;
                    const sign = item.diff > 0 ? "+" : "";
                    return (
                      <div className="recharts-custom-tooltip">
                        <div style={{ fontWeight: 700, marginBottom: 4 }}>{item.name}</div>
                        <div>목표: {formatPercent(item.targetStr)}</div>
                        <div>실제: {formatPercent(item.actualStr)}</div>
                        <div style={{ marginTop: 2, opacity: 0.9 }}>
                          괴리: {sign}
                          {item.diff.toFixed(2)}%p
                        </div>
                      </div>
                    );
                  }}
                />
              </PieChart>
            </ResponsiveContainer>

            <div className="donut-center-label">
              {hoveredItem ? (
                <>
                  <span style={{ fontSize: 11.5, color: "var(--muted)", fontWeight: 600 }}>
                    {hoveredItem.name}
                  </span>
                  <strong style={{ fontSize: 15, fontVariantNumeric: "tabular-nums" }}>
                    {viewMode === "target"
                      ? formatPercent(hoveredItem.targetStr)
                      : formatPercent(hoveredItem.actualStr)}
                  </strong>
                  <span
                    style={{
                      fontSize: 11,
                      fontWeight: 600,
                      color:
                        hoveredItem.diff > 0
                          ? "var(--err)"
                          : hoveredItem.diff < 0
                            ? "var(--pri)"
                            : "var(--ok)",
                    }}
                  >
                    {hoveredItem.diff > 0 ? "+" : ""}
                    {hoveredItem.diff.toFixed(2)}%p
                  </span>
                </>
              ) : (
                <>
                  <span style={{ fontSize: 11, color: "var(--muted)" }}>
                    {maxDriftItem && Math.abs(maxDriftItem.diff) >= 0.01 ? "최대 괴리" : "자산군"}
                  </span>
                  <strong style={{ fontSize: 13.5 }}>
                    {maxDriftItem && Math.abs(maxDriftItem.diff) >= 0.01
                      ? maxDriftItem.name
                      : `${data.length}개`}
                  </strong>
                  {maxDriftItem && Math.abs(maxDriftItem.diff) >= 0.01 && (
                    <span
                      style={{
                        fontSize: 11,
                        fontWeight: 700,
                        color: maxDriftItem.diff > 0 ? "var(--err)" : "var(--pri)",
                      }}
                    >
                      {maxDriftItem.diff > 0 ? "+" : ""}
                      {maxDriftItem.diff.toFixed(1)}%p
                    </span>
                  )}
                </>
              )}
            </div>
          </div>

          <div className="donut-legend">
            {data.map((d) => {
              const diffType = d.diff < -0.005 ? "under" : d.diff > 0.005 ? "over" : "even";
              const diffText = `${d.diff > 0 ? "+" : ""}${d.diff.toFixed(2)}%p`;
              return (
                <div
                  key={d.id}
                  className="donut-legend-row"
                  data-active={hoveredId === d.id ? "true" : "false"}
                  onMouseEnter={() => setHoveredId(d.id)}
                  onMouseLeave={() => setHoveredId(null)}
                >
                  <span className="legend-dot" style={{ background: d.color }} />
                  <span style={{ fontWeight: 600, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {d.name}
                  </span>
                  <span className="tabular" style={{ fontSize: 12.5, color: "var(--fg-secondary)", whiteSpace: "nowrap" }}>
                    <span className="muted">{formatPercent(d.targetStr)}</span>
                    {" → "}
                    <strong style={{ color: "var(--fg)" }}>{formatPercent(d.actualStr)}</strong>
                  </span>
                  <span className={`diff-pill ${diffType}`} title={d.diff < 0 ? "목표 대비 부족(매수 필요)" : d.diff > 0 ? "목표 대비 초과" : "목표 일치"}>
                    {diffText}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
