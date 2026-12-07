"use client";
import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { formatPercent, isWeightSum100, sumWeightsHundredths } from "@/lib/format";
import type { AssetClass, Portfolio } from "@/lib/types";

const STANDARD_ASSET_CLASSES = [
  "현금",
  "채권",
  "금",
  "국내지수",
  "해외지수",
  "배당주",
  "개별주",
  "암호화폐",
] as const;

export function WeightSummary({ values }: { values: string[] }) {
  const sum = sumWeightsHundredths(values) / 100;
  const remain = 100 - sum;
  const ok = isWeightSum100(values);
  return (
    <span data-testid="portfolio-weights-sum" className={ok ? "ok" : "error"}>
      현재 세팅비중 합계: {formatPercent(sum)} (남은 비중: {formatPercent(remain)})
    </span>
  );
}

export default function PortfolioConfigSection() {
  const [portfolios, setPortfolios] = useState<Portfolio[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [classes, setClasses] = useState<AssetClass[]>([]);
  const [newName, setNewName] = useState("");
  const [newRebalMonth, setNewRebalMonth] = useState("");
  const [newRebalDay, setNewRebalDay] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try { setPortfolios(await api.get<Portfolio[]>("/api/portfolios")); } catch (e) { setError(e instanceof ApiError ? e.message : "목록 조회 실패"); }
  }, []);
  useEffect(() => { void load(); }, [load]);

  async function select(p: Portfolio) {
    setSelectedId(p.id); setMsg(null); setError(null);
    try {
      const detail = await api.get<Portfolio>(`/api/portfolios/${p.id}`);
      setClasses((detail.asset_classes ?? p.asset_classes ?? []).map((c) => ({ ...c, target_weight_pct: String(c.target_weight_pct) })));
    } catch { setClasses(p.asset_classes ?? []); }
  }

  async function createPortfolio() {
    setError(null);
    if (!newName.trim()) { setError("포트폴리오 이름을 입력하세요."); return; }
    const rm = newRebalMonth.trim() ? Number(newRebalMonth) : null;
    const rd = newRebalDay.trim() ? Number(newRebalDay) : null;
    if (rm !== null && (rm < 1 || rm > 12)) { setError("리밸런싱 기준 월은 1~12 사이여야 합니다."); return; }
    if (rd !== null && (rd < 1 || rd > 31)) { setError("리밸런싱 기준 일은 1~31 사이여야 합니다."); return; }
    try {
      await api.post<Portfolio>("/api/portfolios", {
        name: newName.trim(),
        rebalance_month: rm,
        rebalance_day: rd,
      });
      setNewName(""); setNewRebalMonth(""); setNewRebalDay(""); await load();
    } catch (e) { setError(e instanceof ApiError ? e.message : "생성 실패"); }
  }

  async function deletePortfolio(id: number) {
    setError(null);
    try { await api.del(`/api/portfolios/${id}`); if (selectedId === id) { setSelectedId(null); setClasses([]); } await load(); }
    catch (e) { setError(e instanceof ApiError ? e.message : "삭제 실패"); }
  }

  const values = classes.map((c) => c.target_weight_pct);
  const canSave = selectedId !== null && classes.length > 0 && isWeightSum100(values);

  async function saveWeights() {
    if (!canSave || selectedId === null) return;
    setError(null); setMsg(null);
    try {
      await api.put(`/api/portfolios/${selectedId}/asset-classes`, { asset_classes: classes });
      setMsg("세팅비중이 저장되었습니다.");
    } catch (e) { setError(e instanceof ApiError ? e.message : "저장 실패"); }
  }

  return (
    <section data-testid="portfolio-config-section">
      <div className="card">
        <h2>포트폴리오</h2>
        <div className="row">
          <input data-testid="portfolio-name-input" placeholder="이름" value={newName} onChange={(e) => setNewName(e.target.value)} />
          <input data-testid="portfolio-rebalance-month-input" type="number" min="1" max="12" placeholder="리밸런싱 월(선택)" style={{ width: 130 }} value={newRebalMonth} onChange={(e) => setNewRebalMonth(e.target.value)} />
          <input data-testid="portfolio-rebalance-day-input" type="number" min="1" max="31" placeholder="일(선택)" style={{ width: 100 }} value={newRebalDay} onChange={(e) => setNewRebalDay(e.target.value)} />
          <button type="button" className="primary" data-testid="portfolio-create-button" onClick={createPortfolio}>추가</button>
        </div>
        <div className="table-wrap" style={{ marginTop: 14 }}>
          <table>
            <thead>
              <tr><th>포트폴리오</th><th>리밸런싱 기준일</th><th>작업</th></tr>
            </thead>
            <tbody>
              {portfolios.map((p) => (
                <tr key={p.id} data-testid={`portfolio-row-${p.id}`}>
                  <td><strong>{p.name}</strong></td>
                  <td className="muted" style={{ fontSize: 12.5 }}>
                    {p.rebalance_month ? `매년 ${p.rebalance_month}월 ${p.rebalance_day ?? 1}일` : "미설정"}
                  </td>
                  <td>
                    <div className="row-nowrap">
                      <button type="button" className="btn-xs" data-testid={`portfolio-select-button-${p.id}`} onClick={() => select(p)}>비중 편집</button>
                      <button type="button" className="btn-xs danger" data-testid={`portfolio-delete-button-${p.id}`} onClick={() => deletePortfolio(p.id)}>삭제</button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      {selectedId !== null && (
        <div className="card">
          <h3>자산군 세팅비중</h3>
          {classes.map((c, i) => {
            const options =
              c.name && !STANDARD_ASSET_CLASSES.includes(c.name as (typeof STANDARD_ASSET_CLASSES)[number])
                ? [c.name, ...STANDARD_ASSET_CLASSES]
                : [...STANDARD_ASSET_CLASSES];
            return (
              <div className="row" key={i}>
                <select
                  data-testid={`asset-class-name-input-${i}`}
                  value={c.name || STANDARD_ASSET_CLASSES[0]}
                  onChange={(e) => setClasses(classes.map((x, j) => j === i ? { ...x, name: e.target.value } : x))}
                >
                  {options.map((opt) => (
                    <option key={opt} value={opt}>{opt}</option>
                  ))}
                </select>
                <input data-testid={`asset-class-weight-input-${i}`} type="number" step="0.01" min="0" max="100" value={c.target_weight_pct}
                  onChange={(e) => setClasses(classes.map((x, j) => j === i ? { ...x, target_weight_pct: e.target.value } : x))} />%
                <button type="button" onClick={() => setClasses(classes.filter((_, j) => j !== i))} data-testid={`asset-class-remove-button-${i}`}>제거</button>
              </div>
            );
          })}
          <div className="row">
            <button
              type="button"
              data-testid="asset-class-add-button"
              onClick={() => {
                const used = new Set(classes.map((c) => c.name));
                const nextName = STANDARD_ASSET_CLASSES.find((s) => !used.has(s)) ?? STANDARD_ASSET_CLASSES[0];
                setClasses([...classes, { name: nextName, target_weight_pct: "0.00" }]);
              }}
            >
              자산군 추가
            </button>
            <WeightSummary values={values} />
            <button type="button" className="primary" disabled={!canSave} data-testid="portfolio-weights-save-button" onClick={saveWeights}>저장</button>
          </div>
        </div>
      )}
      {msg && <p className="ok" data-testid="portfolio-message">{msg}</p>}
      {error && <p className="error" role="alert" data-testid="portfolio-error">{error}</p>}
    </section>
  );
}
