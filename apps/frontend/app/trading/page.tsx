"use client";
import { useCallback, useEffect, useState } from "react";
import { Calculator, CheckCircle2, Play, Wallet } from "lucide-react";
import MaskedValue from "@/components/common/MaskedValue";
import ProtectedShell from "@/components/layout/ProtectedShell";
import ManualFillConfirmModal from "@/components/trading/ManualFillConfirmModal";
import TradeHistorySection from "@/components/trading/TradeHistorySection";
import { useAuth } from "@/contexts/AuthContext";
import { usePrivacy } from "@/contexts/PrivacyContext";
import { ApiError, api } from "@/lib/api";
import { formatKrw, formatPercent, formatQuantity, parseNumericInput } from "@/lib/format";
import type {
  ExecutionMode,
  FullDashboardResponse,
  FundingSourceItem,
  FundingSourceResponse,
  PriceType,
  TradeBatchDetailResponse,
  TradeOrderItem,
  TradePlanPreviewResponse,
} from "@/lib/types";

type TradingTab = "buy" | "rebalance" | "history";

export default function TradingPage() {
  const { isAuthenticated } = useAuth();
  const { isObfuscated, scaleNumber, setRealTotalEvalKrw } = usePrivacy();
  const [tab, setTab] = useState<TradingTab>("buy");
  const [dashboard, setDashboard] = useState<FullDashboardResponse | null>(null);
  const [fundingSources, setFundingSources] = useState<FundingSourceItem[]>([]);
  const [selectedPortfolioId, setSelectedPortfolioId] = useState<number | null>(null);
  const [depositInput, setDepositInput] = useState<string>("");
  const [allocationMode, setAllocationMode] = useState<"DEVIATION_ADJUSTED" | "FIXED_WEIGHT">("DEVIATION_ADJUSTED");
  const [priceOverrides, setPriceOverrides] = useState<Record<number, PriceType>>({});
  const [execMode, setExecMode] = useState<ExecutionMode>("APPROVAL_EXECUTE");
  const [preview, setPreview] = useState<TradePlanPreviewResponse | null>(null);
  const [batchItems, setBatchItems] = useState<TradeOrderItem[]>([]);
  const [batchStatus, setBatchStatus] = useState<string | null>(null);
  const [showConfirmModal, setShowConfirmModal] = useState(false);
  const [manualModalItem, setManualModalItem] = useState<TradeOrderItem | null>(null);
  const [calculating, setCalculating] = useState(false);
  const [executing, setExecuting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    if (typeof window !== "undefined") {
      const p = new URLSearchParams(window.location.search).get("tab");
      if (p === "rebalance" || p === "history" || p === "buy") setTab(p);
    }
  }, []);

  const loadBase = useCallback(async () => {
    if (!isAuthenticated) return;
    try {
      const [dash, fs] = await Promise.all([
        api.get<FullDashboardResponse>("/api/dashboard"),
        api.get<FundingSourceResponse>("/api/trading/funding-sources"),
      ]);
      setDashboard(dash);
      setRealTotalEvalKrw(Number(dash.total_eval_krw));
      setFundingSources(fs.sources);
      if (dash.portfolios.length > 0) {
        setSelectedPortfolioId((prev) => prev ?? dash.portfolios[0].portfolio_id);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "초기 데이터 로드 실패");
    }
  }, [isAuthenticated, setRealTotalEvalKrw]);

  useEffect(() => {
    void loadBase();
  }, [loadBase]);

  const handleCalculate = async (overridesArg?: Record<number, PriceType>) => {
    if (!selectedPortfolioId) return;
    setError(null);
    setNotice(null);
    const batchType = tab === "rebalance" ? "REBALANCE" : "MONTHLY_BUY";
    let depositNum: number | null = null;
    if (batchType === "MONTHLY_BUY") {
      depositNum = parseNumericInput(depositInput);
      if (depositNum === null || depositNum <= 0) {
        setError("투입할 여유금은 0원보다 큰 숫자여야 합니다.");
        return;
      }
    }
    setCalculating(true);
    try {
      const res = await api.post<TradePlanPreviewResponse>("/api/trading/plan", {
        portfolio_id: selectedPortfolioId,
        batch_type: batchType,
        allocation_mode: allocationMode,
        deposit_amount_krw: depositNum,
        price_type_overrides: overridesArg ?? priceOverrides,
        persist: true,
      });
      setPreview(res);
      setBatchItems(res.persisted_items);
      setBatchStatus(res.batch_id ? "PENDING_APPROVAL" : null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "매매 계획 산출 실패");
    } finally {
      setCalculating(false);
    }
  };

  const handleExecuteBatch = async () => {
    if (!preview?.batch_id || executing) return;
    setExecuting(true);
    setError(null);
    setNotice(null);
    setShowConfirmModal(false);
    try {
      const res = await api.post<TradeBatchDetailResponse>(
        `/api/trading/batches/${preview.batch_id}/execute`,
        { execution_mode: execMode }
      );
      setBatchItems(res.items);
      setBatchStatus(res.batch.status);
      setNotice(
        execMode === "DRY_RUN"
          ? "모의 실행(Dry-run)이 완료되었습니다. 실제 브로커 주문은 전송되지 않았습니다."
          : `실행 완료 (배치 상태: ${res.batch.status})`
      );
      window.dispatchEvent(new CustomEvent("minoport:sync-complete"));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "배치 실행 실패");
    } finally {
      setExecuting(false);
    }
  };

  const handleItemAction = async (itemId: number, action: "retry" | "cancel" | "refresh-status") => {
    setError(null);
    try {
      const updated = await api.post<TradeOrderItem>(`/api/trading/items/${itemId}/${action}`, {});
      setBatchItems((prev) => prev.map((it) => (it.id === itemId ? updated : it)));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "주문 처리 실패");
    }
  };

  const portfolios = dashboard?.portfolios ?? [];
  const autoPersisted = batchItems.filter((i) => i.channel === "AUTO_API");
  const manualPersisted = batchItems.filter((i) => i.channel === "MANUAL_GUIDE");

  return (
    <ProtectedShell>
      <div className="page-header">
        <h1>매매 실행 · 리밸런싱</h1>
      </div>

      <div className="tabs" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={tab === "buy"}
          data-testid="trading-tab-buy"
          onClick={() => { setTab("buy"); setPreview(null); setBatchItems([]); }}
        >
          여유금 배분 매수
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "rebalance"}
          data-testid="trading-tab-rebalance"
          onClick={() => { setTab("rebalance"); setPreview(null); setBatchItems([]); }}
        >
          정기 리밸런싱
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "history"}
          data-testid="trading-tab-history"
          onClick={() => setTab("history")}
        >
          매매 이력
        </button>
      </div>

      {tab === "history" ? (
        <TradeHistorySection portfolios={portfolios} />
      ) : (
        <>
          <section className="card field-inline">
            <div className="row trading-controls" style={{ gap: 12, alignItems: "flex-end" }}>
              <label>
                포트폴리오
                <select
                  data-testid="trading-portfolio-select"
                  value={selectedPortfolioId ?? ""}
                  onChange={(e) => {
                    setSelectedPortfolioId(Number(e.target.value));
                    setPreview(null);
                    setBatchItems([]);
                  }}
                >
                  {portfolios.map((p) => (
                    <option key={p.portfolio_id} value={p.portfolio_id}>
                      {p.name} {p.rebalance_due ? "(리밸런싱 도래)" : ""}
                    </option>
                  ))}
                </select>
              </label>

              {tab === "buy" && (
                <>
                  <label>
                    투입 여유금 (원)
                    <input
                      type="text"
                      data-testid="trading-deposit-input"
                      placeholder="예: 2000000"
                      value={depositInput}
                      onChange={(e) => setDepositInput(e.target.value)}
                    />
                  </label>
                  <label>
                    배분 방식
                    <select
                      data-testid="trading-mode-select"
                      value={allocationMode}
                      onChange={(e) => setAllocationMode(e.target.value as "DEVIATION_ADJUSTED" | "FIXED_WEIGHT")}
                    >
                      <option value="DEVIATION_ADJUSTED">괴리 보정 매수 (추천)</option>
                      <option value="FIXED_WEIGHT">세팅비중 정액 배분</option>
                    </select>
                  </label>
                </>
              )}

              <button
                type="button"
                className="primary"
                data-testid="trading-calculate-btn"
                disabled={calculating || !selectedPortfolioId}
                onClick={() => void handleCalculate()}
              >
                <Calculator size={15} />
                <span>{calculating ? "산출 중..." : tab === "buy" ? "배분 계획 산출" : "리밸런싱 계획 산출"}</span>
              </button>
            </div>

            {tab === "buy" && fundingSources.length > 0 && (
              <div style={{ marginTop: 14, paddingTop: 12, borderTop: "1px solid var(--bd)" }}>
                <div className="muted" style={{ fontSize: 12, display: "flex", alignItems: "center", gap: 5 }}>
                  <Wallet size={13} />
                  <span>CMA / 계좌 예수금 불러오기 (클릭 시 투입 여유금에 즉시 입력)</span>
                </div>
                <div className="funding-chips">
                  {fundingSources.map((src) => (
                    <button
                      key={src.account_id}
                      type="button"
                      className="funding-chip"
                      data-testid={`trading-funding-chip-${src.account_id}`}
                      onClick={() => setDepositInput(String(Math.round(Number(src.total_available_krw))))}
                    >
                      <span>{src.source_label}:</span>
                      <strong>
                        <MaskedValue value={`${formatKrw(scaleNumber(src.total_available_krw))}원`} itemId={`funding-${src.account_id}`} />
                      </strong>
                    </button>
                  ))}
                </div>
              </div>
            )}
          </section>

          {error && <p className="error">{error}</p>}
          {notice && <p className="ok">{notice}</p>}

          {preview && preview.no_action_needed && (
            <section className="card" style={{ textAlign: "center", padding: 28 }}>
              <p className="muted" style={{ margin: 0 }}>
                현재 목표 비중 범위 내에 있어 실행할 주문이 없습니다.
              </p>
            </section>
          )}

          {preview && !preview.no_action_needed && (
            <>
              <div className="summary-grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))" }}>
                <div className="summary-card">
                  <div className="label-sm">총 매도 예정액</div>
                  <div className="val-lg">
                    <MaskedValue value={`${formatKrw(preview.total_sell_krw)}원`} itemId="plan-summary" />
                  </div>
                </div>
                <div className="summary-card">
                  <div className="label-sm">총 매수 예정액</div>
                  <div className="val-lg">
                    <MaskedValue value={`${formatKrw(preview.total_buy_krw)}원`} itemId="plan-summary" />
                  </div>
                </div>
                <div className="summary-card">
                  <div className="label-sm">예상 잔여 현금</div>
                  <div className="val-lg">
                    <MaskedValue value={`${formatKrw(preview.estimated_residual_cash_krw)}원`} itemId="plan-summary" />
                  </div>
                </div>
                <div className="summary-card">
                  <div className="label-sm">배치 상태</div>
                  <div style={{ marginTop: 4 }}>
                    <span className="badge badge-manual">{batchStatus ?? "PREVIEW"}</span>
                  </div>
                </div>
              </div>

              {autoPersisted.length > 0 && (
                <section className="card table-card">
                  <div className="table-toolbar">
                    <strong style={{ fontSize: 15 }}>자동 API 주문 ({autoPersisted.length}건)</strong>
                    <div className="row" style={{ gap: 8 }}>
                      <select
                        data-testid="trading-exec-mode-select"
                        value={execMode}
                        onChange={(e) => setExecMode(e.target.value as ExecutionMode)}
                        disabled={batchStatus !== "PENDING_APPROVAL"}
                      >
                        <option value="APPROVAL_EXECUTE">승인 후 실주문</option>
                        <option value="DRY_RUN">모의 실행 (Dry-run)</option>
                      </select>
                      <button
                        type="button"
                        className="primary"
                        data-testid="trading-execute-btn"
                        disabled={executing || isObfuscated || batchStatus !== "PENDING_APPROVAL"}
                        title={isObfuscated ? "공유 모드에서는 주문을 실행할 수 없습니다" : undefined}
                        onClick={() => {
                          if (execMode === "APPROVAL_EXECUTE") setShowConfirmModal(true);
                          else void handleExecuteBatch();
                        }}
                      >
                        <Play size={14} />
                        <span>{executing ? "실행 중..." : execMode === "DRY_RUN" ? "Dry-run 실행" : "승인 및 주문 실행"}</span>
                      </button>
                    </div>
                  </div>

                  <div className="table-wrap">
                    <table data-testid="trading-auto-table">
                      <thead>
                        <tr>
                          <th>구분</th>
                          <th>종목</th>
                          <th>계좌</th>
                          <th>호가 방식</th>
                          <th className="num">주문 수량</th>
                          <th className="num">기준 단가</th>
                          <th className="num">예상 금액</th>
                          <th>상태</th>
                          <th>작업</th>
                        </tr>
                      </thead>
                      <tbody>
                        {autoPersisted.map((it) => {
                          const planLine = preview.auto_items.find((x) => x.holding_id === it.holding_id);
                          return (
                            <tr key={it.id}>
                              <td>
                                <span className={`badge ${it.side === "BUY" ? "badge-err" : "badge-manual"}`}>
                                  {it.side === "BUY" ? "매수" : "매도"}
                                </span>
                              </td>
                              <td>
                                <strong>{it.holding_name_snapshot}</strong>
                                <div className="cell-sub">{it.ticker_snapshot}</div>
                              </td>
                              <td className="muted">{it.account_name_snapshot}</td>
                              <td>
                                <select
                                  style={{ height: 28, fontSize: 12 }}
                                  data-testid={`trading-price-type-${it.holding_id ?? it.id}`}
                                  value={it.price_type}
                                  disabled={batchStatus !== "PENDING_APPROVAL"}
                                  onChange={(e) => {
                                    if (!it.holding_id) return;
                                    const next = { ...priceOverrides, [it.holding_id]: e.target.value as PriceType };
                                    setPriceOverrides(next);
                                    void handleCalculate(next);
                                  }}
                                >
                                  <option value="LIMIT">지정가 (LIMIT)</option>
                                  <option value="MARKET">시장가 (MARKET)</option>
                                </select>
                              </td>
                              <td className="num"><MaskedValue value={formatQuantity(it.requested_qty)} itemId={`auto-${it.id}`} /></td>
                              <td className="num"><MaskedValue value={`${formatKrw(it.requested_price_krw)}원`} itemId={`auto-${it.id}`} /></td>
                              <td className="num">
                                <strong><MaskedValue value={`${formatKrw(it.requested_amount_krw)}원`} itemId={`auto-${it.id}`} /></strong>
                                {planLine && <div className="cell-sub">예상 비중 {formatPercent(planLine.expected_post_weight_pct)}</div>}
                              </td>
                              <td>
                                <span className="badge">{it.status}</span>
                                {it.error_message && <div className="error" style={{ fontSize: 11 }}>{it.error_message}</div>}
                              </td>
                              <td>
                                <div className="row-nowrap">
                                  {it.status === "REJECTED" && (
                                    <button type="button" className="btn-xs" data-testid={`trading-item-retry-btn-${it.id}`} onClick={() => void handleItemAction(it.id, "retry")}>
                                      재시도
                                    </button>
                                  )}
                                  {it.status === "SUBMITTED" && (
                                    <>
                                      <button type="button" className="btn-xs" onClick={() => void handleItemAction(it.id, "refresh-status")}>상태조회</button>
                                      <button type="button" className="btn-xs danger" data-testid={`trading-item-cancel-btn-${it.id}`} onClick={() => void handleItemAction(it.id, "cancel")}>취소</button>
                                    </>
                                  )}
                                </div>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </section>
              )}

              {manualPersisted.length > 0 && (
                <section className="card">
                  <h2 style={{ marginTop: 0 }}>수동 매매 가이드 ({manualPersisted.length}건)</h2>
                  <p className="muted" style={{ fontSize: 13, marginTop: 0, marginBottom: 14 }}>
                    연금/ISA/CMA/금현물 등 API 주문을 지원하지 않는 계좌는 아래 가이드를 보고 직접 매매 후 원클릭으로 체결을 반영하세요.
                  </p>
                  <div style={{ display: "grid", gap: 10 }}>
                    {manualPersisted.map((it) => (
                      <div
                        key={it.id}
                        className="manual-guide-card"
                        data-testid={`trading-manual-card-${it.id}`}
                      >
                        <div>
                          <div className="row" style={{ gap: 6 }}>
                            <span className={`badge ${it.side === "BUY" ? "badge-err" : "badge-manual"}`}>
                              {it.side === "BUY" ? "매수" : "매도"}
                            </span>
                            <strong>{it.holding_name_snapshot}</strong>
                            <span className="muted" style={{ fontSize: 12.5 }}>· {it.account_name_snapshot}</span>
                          </div>
                          <div className="muted tabular" style={{ fontSize: 13, marginTop: 6 }}>
                            권장 수량: <strong style={{ color: "var(--fg)" }}><MaskedValue value={formatQuantity(it.requested_qty)} itemId={`manual-${it.id}`} /></strong>
                            {" · "}예상 금액:{" "}
                            <strong style={{ color: "var(--fg)" }}><MaskedValue value={`${formatKrw(it.requested_amount_krw)}원`} itemId={`manual-${it.id}`} /></strong>
                          </div>
                        </div>
                        <div>
                          {it.status === "MANUAL_CONFIRMED" ? (
                            <span className="badge badge-ok">
                              <CheckCircle2 size={12} />
                              <span>수동 반영 완료</span>
                            </span>
                          ) : (
                            <button
                              type="button"
                              className="primary btn-sm"
                              data-testid={`trading-manual-confirm-btn-${it.id}`}
                              onClick={() => setManualModalItem(it)}
                            >
                              체결 완료 반영
                            </button>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                </section>
              )}

              {preview.skipped_items.length > 0 && (
                <details className="card">
                  <summary style={{ cursor: "pointer", fontWeight: 600, fontSize: 13.5 }}>
                    최소 주문 단위 미달로 제외된 종목 ({preview.skipped_items.length}건)
                  </summary>
                  <ul style={{ marginTop: 10, paddingLeft: 18 }}>
                    {preview.skipped_items.map((sk) => (
                      <li key={sk.holding_id} className="muted" style={{ fontSize: 13, marginBottom: 4 }}>
                        <strong>{sk.holding_name}</strong> ({sk.ticker}): {sk.skipped_reason ?? "최소 주문 단위 미달"}
                      </li>
                    ))}
                  </ul>
                </details>
              )}
            </>
          )}
        </>
      )}

      {showConfirmModal && preview && (
        <div className="modal-backdrop">
          <div className="modal-card">
            <h3 style={{ marginTop: 0 }}>실주문 승인 확인</h3>
            <p className="muted" style={{ fontSize: 13.5 }}>
              자동 API 주문 <strong>{autoPersisted.length}건</strong>을 브로커로 전송합니다.
              {tab === "rebalance" && " (리밸런싱 매도 주문이 매수 주문보다 먼저 실행됩니다.)"}
            </p>
            <div className="row" style={{ justifyContent: "flex-end", marginTop: 16 }}>
              <button type="button" onClick={() => setShowConfirmModal(false)}>취소</button>
              <button
                type="button"
                className="primary"
                data-testid="trading-confirm-execute-btn"
                onClick={() => void handleExecuteBatch()}
              >
                실주문 전송
              </button>
            </div>
          </div>
        </div>
      )}

      {manualModalItem && (
        <ManualFillConfirmModal
          item={manualModalItem}
          onClose={() => setManualModalItem(null)}
          onConfirmed={(updated) => {
            setBatchItems((prev) => prev.map((it) => (it.id === updated.id ? updated : it)));
            setManualModalItem(null);
            setNotice(`${updated.holding_name_snapshot} 수동 체결이 반영되었습니다.`);
          }}
        />
      )}
    </ProtectedShell>
  );
}
