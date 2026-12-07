"use client";
import { useCallback, useEffect, useState } from "react";
import { Camera, Edit3, Info, Plus, Trash2 } from "lucide-react";
import MaskedValue from "@/components/common/MaskedValue";
import CashFlowSection from "@/components/history/CashFlowSection";
import GrowthTrendCharts from "@/components/history/GrowthTrendCharts";
import PeriodPerformanceSection from "@/components/history/PeriodPerformanceSection";
import ProtectedShell from "@/components/layout/ProtectedShell";
import { useAuth } from "@/contexts/AuthContext";
import { usePrivacy } from "@/contexts/PrivacyContext";
import { ApiError, api } from "@/lib/api";
import { formatKrw, formatPercent, formatSignedKrw, parseNumericInput } from "@/lib/format";
import type { MonthlySnapshot, PeriodKey, SnapshotHistoryResponse } from "@/lib/types";

function currentKstYearMonth(): string {
  const now = new Date(Date.now() + 9 * 3600 * 1000);
  return now.toISOString().slice(0, 7);
}

const SOURCE_LABELS: Record<string, string> = {
  SHEET_IMPORT: "시트 이관",
  AUTO_SCHEDULER: "월말 자동",
  MANUAL_CAPTURE: "수동 저장",
};

export default function HistoryPage() {
  const { isAuthenticated } = useAuth();
  const { toggleItemReveal, isObfuscated, scaleNumber } = usePrivacy();
  const [activeTab, setActiveTab] = useState<"snapshots" | "performance" | "cashflows">("snapshots");

  useEffect(() => {
    if (typeof window !== "undefined") {
      const t = new URLSearchParams(window.location.search).get("tab");
      if (t === "performance" || t === "cashflows" || t === "snapshots") {
        setActiveTab(t);
      }
    }
  }, []);
  const [scope, setScope] = useState<string>("TOTAL");
  const [selectedPeriod, setSelectedPeriod] = useState<PeriodKey>("ALL");
  const [history, setHistory] = useState<SnapshotHistoryResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // 이번 달 스냅샷 자동 캡처 모달
  const [captureOpen, setCaptureOpen] = useState(false);
  const [captureYm, setCaptureYm] = useState(currentKstYearMonth());
  const [captureContrib, setCaptureContrib] = useState("");
  const [capturing, setCapturing] = useState(false);

  // 특정 월 직접 수동 추가 모달
  const [manualOpen, setManualOpen] = useState(false);
  const [manualYm, setManualYm] = useState(currentKstYearMonth());
  const [manualContrib, setManualContrib] = useState("0");
  const [manualPrincipal, setManualPrincipal] = useState("");
  const [manualEval, setManualEval] = useState("");
  const [savingManual, setSavingManual] = useState(false);

  // 기존 스냅샷 보정 모달
  const [editingSnap, setEditingSnap] = useState<MonthlySnapshot | null>(null);
  const [editContrib, setEditContrib] = useState("");
  const [editPrincipal, setEditPrincipal] = useState("");
  const [editEval, setEditEval] = useState("");
  const [savingEdit, setSavingEdit] = useState(false);
  const [deletingSnapId, setDeletingSnapId] = useState<number | null>(null);

  const loadHistory = useCallback(async () => {
    if (!isAuthenticated) return;
    setLoading(true);
    setError(null);
    try {
      const qs =
        scope === "TOTAL"
          ? "scope_type=TOTAL"
          : `scope_type=PORTFOLIO&portfolio_key=${encodeURIComponent(scope)}`;
      const res = await api.get<SnapshotHistoryResponse>(`/api/snapshots?${qs}`);
      setHistory(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "월별 스냅샷 조회 실패");
    } finally {
      setLoading(false);
    }
  }, [isAuthenticated, scope]);

  useEffect(() => {
    void loadHistory();
  }, [loadHistory]);

  const handleCapture = async () => {
    setError(null);
    setNotice(null);
    setCapturing(true);
    try {
      const overrides: Record<string, number> = {};
      if (captureContrib.trim() !== "") {
        const val = parseNumericInput(captureContrib);
        if (val === null) {
          setError("월별 순투자금은 숫자여야 합니다.");
          setCapturing(false);
          return;
        }
        overrides[scope === "TOTAL" ? "__TOTAL__" : scope] = val;
      }
      await api.post<MonthlySnapshot[]>("/api/snapshots/capture", {
        year_month: captureYm,
        monthly_contribution_overrides: overrides,
      });
      setCaptureOpen(false);
      setCaptureContrib("");
      setNotice(`${captureYm} 스냅샷이 저장되었습니다.`);
      await loadHistory();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "스냅샷 저장 실패");
    } finally {
      setCapturing(false);
    }
  };

  const handleCreateManual = async () => {
    setError(null);
    setNotice(null);
    const c = parseNumericInput(manualContrib);
    const p = parseNumericInput(manualPrincipal);
    const e = parseNumericInput(manualEval);
    if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(manualYm.trim())) {
      setError("대상 연/월은 YYYY-MM 형식이어야 합니다.");
      return;
    }
    if (c === null || p === null || p < 0 || e === null || e < 0) {
      setError("올바른 금액을 입력하세요 (누적 원금·총 평가금은 0 이상).");
      return;
    }
    setSavingManual(true);
    try {
      await api.post<MonthlySnapshot>("/api/snapshots/manual", {
        year_month: manualYm.trim(),
        scope_type: scope === "TOTAL" ? "TOTAL" : "PORTFOLIO",
        portfolio_key: scope === "TOTAL" ? null : scope,
        monthly_contribution_krw: c,
        cumulative_principal_krw: p,
        total_eval_krw: e,
      });
      setManualOpen(false);
      setManualContrib("0");
      setManualPrincipal("");
      setManualEval("");
      setNotice(`${manualYm.trim()} 수동 스냅샷이 추가되었습니다.`);
      await loadHistory();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "수동 스냅샷 추가 실패");
    } finally {
      setSavingManual(false);
    }
  };

  const openEdit = (row: MonthlySnapshot) => {
    setEditingSnap(row);
    setEditContrib(String(Math.round(Number(row.monthly_contribution_krw))));
    setEditPrincipal(String(Math.round(Number(row.cumulative_principal_krw))));
    setEditEval(String(Math.round(Number(row.total_eval_krw))));
  };

  const handleSaveEdit = async () => {
    if (!editingSnap) return;
    const c = parseNumericInput(editContrib);
    const p = parseNumericInput(editPrincipal);
    const e = parseNumericInput(editEval);
    if (c === null || p === null || p < 0 || e === null || e < 0) {
      setError("올바른 금액을 입력하세요 (누적 원금·총 평가금은 0 이상).");
      return;
    }
    setSavingEdit(true);
    setError(null);
    try {
      await api.patch(`/api/snapshots/${editingSnap.id}`, {
        monthly_contribution_krw: c,
        cumulative_principal_krw: p,
        total_eval_krw: e,
      });
      setEditingSnap(null);
      setNotice(`${editingSnap.year_month} 스냅샷이 보정되었습니다.`);
      await loadHistory();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "스냅샷 보정 실패");
    } finally {
      setSavingEdit(false);
    }
  };

  const handleDeleteSnapshot = async (row: MonthlySnapshot) => {
    setError(null);
    setNotice(null);
    setDeletingSnapId(row.id);
    try {
      await api.del(`/api/snapshots/${row.id}`);
      setNotice(`${row.year_month} 스냅샷이 삭제되었습니다.`);
      await loadHistory();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "스냅샷 삭제 실패");
    } finally {
      setDeletingSnapId(null);
    }
  };

  const items = history?.items ?? [];
  const latestEval = items.length > 0 ? Number(items[items.length - 1].total_eval_krw) : null;
  const portfolioKeys = history?.available_portfolio_keys ?? [];
  const periodReturns = history?.period_returns ?? [];
  const activePeriod =
    periodReturns.find((p) => p.period === selectedPeriod) ?? periodReturns[0] ?? null;

  const toneFor = (val: string | null) => {
    if (isObfuscated || val === null) return "muted";
    const n = Number(val);
    if (n > 0) return "text-profit";
    if (n < 0) return "text-loss";
    return "muted";
  };

  return (
    <ProtectedShell>
      <div className="page-header">
        <h1>월별 자산 추이 · 순입금 성과</h1>
        {activeTab === "snapshots" && (
          <div className="row">
            <select
              data-testid="history-scope-select"
              value={scope}
              onChange={(e) => setScope(e.target.value)}
            >
              <option value="TOTAL">전체 통합</option>
              {portfolioKeys.map((k) => (
                <option key={k} value={k}>{k}</option>
              ))}
            </select>
            <button
              type="button"
              data-testid="history-manual-add-btn"
              disabled={isObfuscated}
              onClick={() => setManualOpen(true)}
            >
              <Plus size={15} />
              <span>특정 월 수동 추가</span>
            </button>
            <button
              type="button"
              className="primary"
              data-testid="history-capture-btn"
              onClick={() => setCaptureOpen(true)}
            >
              <Camera size={15} />
              <span>이번 달 스냅샷 저장/갱신</span>
            </button>
          </div>
        )}
      </div>

      <div className="tabs" role="tablist">
        <button
          type="button"
          role="tab"
          data-testid="history-tab-snapshots"
          aria-selected={activeTab === "snapshots"}
          onClick={() => setActiveTab("snapshots")}
        >
          월별 자산 추이
        </button>
        <button
          type="button"
          role="tab"
          data-testid="history-tab-performance"
          aria-selected={activeTab === "performance"}
          onClick={() => setActiveTab("performance")}
        >
          기간 투자성과 (From~To)
        </button>
        <button
          type="button"
          role="tab"
          data-testid="history-tab-cashflows"
          aria-selected={activeTab === "cashflows"}
          onClick={() => setActiveTab("cashflows")}
        >
          순입금 · 입출금 관리
        </button>
      </div>

      {activeTab === "cashflows" ? (
        <CashFlowSection onChanged={() => void loadHistory()} />
      ) : activeTab === "performance" ? (
        <PeriodPerformanceSection />
      ) : (
        <>
          {error && <p className="error">{error}</p>}
          {notice && <p className="ok">{notice}</p>}
          {loading && <p className="muted">불러오는 중...</p>}

          {periodReturns.length > 0 && (
            <section className="card" data-testid="period-performance-card">
              <div className="row" style={{ justifyContent: "space-between", marginBottom: 14 }}>
                <div>
                  <h2 style={{ margin: 0, fontSize: 15 }}>구간 수익률 분석</h2>
                  {activePeriod && activePeriod.has_sufficient_data && (
                    <span className="muted" style={{ fontSize: 12 }}>
                      조회 구간: {activePeriod.start_label ?? "-"} → {activePeriod.end_label ?? "현재"}
                    </span>
                  )}
                </div>
                <div className="segmented" role="group" aria-label="구간 선택">
                  {periodReturns.map((pr) => (
                    <button
                      key={pr.period}
                      type="button"
                      data-testid={`period-btn-${pr.period}`}
                      aria-pressed={selectedPeriod === pr.period}
                      onClick={() => setSelectedPeriod(pr.period)}
                    >
                      {pr.label}
                    </button>
                  ))}
                </div>
              </div>

              {!activePeriod || !activePeriod.has_sufficient_data ? (
                <p className="muted" style={{ margin: 0, fontSize: 13 }}>
                  선택한 기간의 기준 월말 스냅샷이 부족합니다. 매월 스냅샷이 쌓이거나 <strong>특정 월 수동 추가</strong>로 과거 평가금을 입력하면 구간 수익률이 자동 계산됩니다.
                </p>
              ) : (
                <>
                  <div className="summary-grid" style={{ marginBottom: 0 }}>
                    <div
                      className="summary-card clickable"
                      onClick={() => toggleItemReveal("period-net-contrib")}
                    >
                      <div className="label-sm">
                        <span>{activePeriod.period === "ALL" ? "누적 순입금" : "구간 순입금"}</span>
                      </div>
                      <div className={`val-lg ${isObfuscated ? "muted" : ""}`}>
                        {isObfuscated ? (
                          "-"
                        ) : (
                          <MaskedValue
                            value={`${formatSignedKrw(activePeriod.net_contribution_krw)}원`}
                            itemId="period-net-contrib"
                          />
                        )}
                      </div>
                    </div>

                    <div
                      className="summary-card clickable"
                      onClick={() => toggleItemReveal("period-profit")}
                    >
                      <div className="label-sm">
                        <span>구간 투자손익</span>
                      </div>
                      <div className={`val-lg ${toneFor(activePeriod.period_profit_krw)}`}>
                        {isObfuscated ? (
                          "-"
                        ) : (
                          <MaskedValue
                            value={`${formatSignedKrw(activePeriod.period_profit_krw)}원`}
                            itemId="period-profit"
                          />
                        )}
                      </div>
                    </div>

                    <div
                      className="summary-card clickable"
                      data-testid="period-dietz-return"
                      onClick={() => toggleItemReveal("period-dietz")}
                    >
                      <div className="label-sm">
                        <span>구간 수익률 (수정 디츠)</span>
                      </div>
                      <div className={`val-lg ${toneFor(activePeriod.dietz_return_pct)}`}>
                        {isObfuscated || activePeriod.dietz_return_pct === null ? (
                          "-"
                        ) : (
                          <MaskedValue
                            value={formatPercent(activePeriod.dietz_return_pct)}
                            itemId="period-dietz"
                          />
                        )}
                      </div>
                    </div>

                    <div
                      className="summary-card clickable"
                      data-testid="period-twr-return"
                      onClick={() => toggleItemReveal("period-twr")}
                    >
                      <div className="label-sm">
                        <span>시간가중수익률 (TWR)</span>
                      </div>
                      <div className={`val-lg ${toneFor(activePeriod.twr_return_pct)}`}>
                        {isObfuscated || activePeriod.twr_return_pct === null ? (
                          "-"
                        ) : (
                          <MaskedValue
                            value={formatPercent(activePeriod.twr_return_pct)}
                            itemId="period-twr"
                          />
                        )}
                      </div>
                    </div>
                  </div>
                  {activePeriod.has_estimated_history && (
                    <div className="muted" style={{ fontSize: 12, marginTop: 10, display: "flex", alignItems: "center", gap: 6 }}>
                      <Info size={13} />
                      <span>시트 이관 과거 월(평가금=원금 가정)이 포함되어 있습니다. 과거 월말 평가금을 보정하거나 새 월말 스냅샷이 쌓일수록 구간 수익률이 정교해집니다.</span>
                    </div>
                  )}
                </>
              )}
            </section>
          )}

          <GrowthTrendCharts items={items} />

          <section className="card table-card">
            <div className="table-toolbar">
              <strong style={{ fontSize: 14.5 }}>월별 스냅샷 이력</strong>
              <span className="muted" style={{ fontSize: 12 }}>총 {items.length}개월</span>
            </div>
            <div className="table-wrap">
              <table data-testid="history-snapshot-table">
                <thead>
                  <tr>
                    <th>연/월</th>
                    <th className="num">월별 순투자금</th>
                    <th className="num">누적 투자원금</th>
                    <th className="num">총 평가금</th>
                    <th className="num">평가손익</th>
                    <th className="num">수익률</th>
                    <th>출처</th>
                    <th>작업</th>
                  </tr>
                </thead>
                <tbody>
                  {items.length === 0 ? (
                    <tr>
                      <td colSpan={8} className="muted" style={{ textAlign: "center", padding: 24 }}>
                        기록된 스냅샷이 없습니다.
                      </td>
                    </tr>
                  ) : (
                    items.map((row) => {
                      const pNum = Number(row.profit_krw);
                      const pClass = pNum > 0 ? "text-profit" : pNum < 0 ? "text-loss" : "muted";
                      return (
                        <tr
                          key={row.id}
                          style={{ cursor: "pointer" }}
                          onClick={() => toggleItemReveal(`snap-${row.id}`)}
                        >
                          <td><strong>{row.year_month}</strong></td>
                          <td className="num">
                            <MaskedValue value={`${formatSignedKrw(scaleNumber(row.monthly_contribution_krw, latestEval))}원`} itemId={`snap-${row.id}`} />
                          </td>
                          <td className={`num ${isObfuscated ? "muted" : ""}`}>
                            {isObfuscated ? "-" : <MaskedValue value={`${formatKrw(row.cumulative_principal_krw)}원`} itemId={`snap-${row.id}`} />}
                          </td>
                          <td className="num">
                            <strong><MaskedValue value={`${formatKrw(scaleNumber(row.total_eval_krw, latestEval))}원`} itemId={`snap-${row.id}`} /></strong>
                          </td>
                          <td className={`num ${isObfuscated ? "muted" : pClass}`}>
                            {isObfuscated ? "-" : <MaskedValue value={`${formatSignedKrw(row.profit_krw)}원`} itemId={`snap-${row.id}`} />}
                          </td>
                          <td className={`num ${isObfuscated ? "muted" : pClass}`} style={{ fontWeight: 600 }}>
                            {isObfuscated || row.return_pct === null ? "-" : formatPercent(row.return_pct)}
                          </td>
                          <td>
                            <span className="badge">{SOURCE_LABELS[row.source] ?? row.source}</span>
                          </td>
                          <td onClick={(e) => e.stopPropagation()}>
                            <div className="row-nowrap">
                              <button
                                type="button"
                                className="btn-xs"
                                disabled={isObfuscated}
                                title={isObfuscated ? "공유 모드에서는 보정할 수 없습니다" : undefined}
                                data-testid={`history-edit-btn-${row.id}`}
                                onClick={() => openEdit(row)}
                              >
                                <Edit3 size={12} />
                                <span>보정</span>
                              </button>
                              <button
                                type="button"
                                className="btn-xs danger"
                                disabled={isObfuscated || deletingSnapId === row.id}
                                data-testid={`history-delete-btn-${row.id}`}
                                onClick={() => void handleDeleteSnapshot(row)}
                              >
                                <Trash2 size={12} />
                                <span>삭제</span>
                              </button>
                            </div>
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}

      {captureOpen && (
        <div className="modal-backdrop">
          <div className="modal-card">
            <h3 style={{ marginTop: 0 }}>월별 스냅샷 저장/갱신</h3>
            <label>
              대상 연/월 (YYYY-MM)
              <input type="text" value={captureYm} onChange={(e) => setCaptureYm(e.target.value)} />
            </label>
            <label>
              실제 월별 순투자금 (원, 비워두면 입출금 원장 또는 직전 월 대비 자동 계산)
              <input
                type="text"
                placeholder="예: 2500000"
                value={captureContrib}
                onChange={(e) => setCaptureContrib(e.target.value)}
              />
            </label>
            <div className="row" style={{ justifyContent: "flex-end", marginTop: 14 }}>
              <button type="button" onClick={() => setCaptureOpen(false)}>취소</button>
              <button
                type="button"
                className="primary"
                data-testid="history-capture-submit-btn"
                disabled={capturing}
                onClick={() => void handleCapture()}
              >
                {capturing ? "저장 중..." : "저장"}
              </button>
            </div>
          </div>
        </div>
      )}

      {manualOpen && (
        <div className="modal-backdrop">
          <div className="modal-card" data-testid="history-manual-modal">
            <h3 style={{ marginTop: 0 }}>
              특정 월 수동 추가 ({scope === "TOTAL" ? "전체 통합" : scope})
            </h3>
            <label>
              대상 연/월 (YYYY-MM)
              <input
                type="text"
                data-testid="manual-snap-ym-input"
                placeholder="예: 2026-11"
                value={manualYm}
                onChange={(e) => setManualYm(e.target.value)}
              />
            </label>
            <label>
              해당 월 순투자금 (원, 출금 시 음수 가능)
              <input
                type="text"
                data-testid="manual-snap-contrib-input"
                value={manualContrib}
                onChange={(e) => setManualContrib(e.target.value)}
              />
            </label>
            <label>
              해당 월 말 누적 투자원금 (순입금 합계, 원)
              <input
                type="text"
                data-testid="manual-snap-principal-input"
                placeholder="예: 135372987"
                value={manualPrincipal}
                onChange={(e) => setManualPrincipal(e.target.value)}
              />
            </label>
            <label>
              해당 월 말 총 평가금 (원)
              <input
                type="text"
                data-testid="manual-snap-eval-input"
                placeholder="예: 137303130"
                value={manualEval}
                onChange={(e) => setManualEval(e.target.value)}
              />
            </label>
            <div className="row" style={{ justifyContent: "flex-end", marginTop: 14 }}>
              <button type="button" onClick={() => setManualOpen(false)} disabled={savingManual}>취소</button>
              <button
                type="button"
                className="primary"
                data-testid="manual-snap-submit-btn"
                disabled={savingManual}
                onClick={() => void handleCreateManual()}
              >
                {savingManual ? "저장 중..." : "수동 추가"}
              </button>
            </div>
          </div>
        </div>
      )}

      {editingSnap && (
        <div className="modal-backdrop">
          <div className="modal-card">
            <h3 style={{ marginTop: 0 }}>{editingSnap.year_month} 스냅샷 보정</h3>
            <label>
              월별 실제 순투자금 (원)
              <input type="text" value={editContrib} onChange={(e) => setEditContrib(e.target.value)} />
            </label>
            <label>
              누적 투자원금 (원)
              <input type="text" value={editPrincipal} onChange={(e) => setEditPrincipal(e.target.value)} />
            </label>
            <label>
              총 평가금 (원)
              <input type="text" value={editEval} onChange={(e) => setEditEval(e.target.value)} />
            </label>
            <div className="row" style={{ justifyContent: "flex-end", marginTop: 14 }}>
              <button type="button" onClick={() => setEditingSnap(null)}>취소</button>
              <button
                type="button"
                className="primary"
                disabled={savingEdit}
                onClick={() => void handleSaveEdit()}
              >
                {savingEdit ? "저장 중..." : "보정 저장"}
              </button>
            </div>
          </div>
        </div>
      )}
    </ProtectedShell>
  );
}
