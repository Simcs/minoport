"use client";
import { Fragment, useCallback, useEffect, useState } from "react";
import { ChevronDown, ChevronRight } from "lucide-react";
import MaskedValue from "@/components/common/MaskedValue";
import ManualFillConfirmModal from "@/components/trading/ManualFillConfirmModal";
import { usePrivacy } from "@/contexts/PrivacyContext";
import { ApiError, api } from "@/lib/api";
import { formatKrw, formatKstTime, formatQuantity } from "@/lib/format";
import type {
  EvaluatedPortfolio,
  TradeBatchDetailResponse,
  TradeBatchSummary,
  TradeOrderItem,
} from "@/lib/types";

interface Props {
  portfolios: EvaluatedPortfolio[];
}

export default function TradeHistorySection({ portfolios }: Props) {
  const { toggleItemReveal, scaleNumber } = usePrivacy();
  const [batches, setBatches] = useState<TradeBatchSummary[]>([]);
  const [portfolioFilter, setPortfolioFilter] = useState<string>("");
  const [execModeFilter, setExecModeFilter] = useState<string>("");
  const [expandedBatchId, setExpandedBatchId] = useState<number | null>(null);
  const [details, setDetails] = useState<Record<number, TradeOrderItem[]>>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [manualItem, setManualItem] = useState<TradeOrderItem | null>(null);

  const loadBatches = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const qs = new URLSearchParams();
      if (portfolioFilter) qs.set("portfolio_id", portfolioFilter);
      if (execModeFilter) qs.set("execution_mode", execModeFilter);
      const q = qs.toString();
      const rows = await api.get<TradeBatchSummary[]>(`/api/trading/batches${q ? `?${q}` : ""}`);
      setBatches(rows);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "매매 이력 조회 실패");
    } finally {
      setLoading(false);
    }
  }, [portfolioFilter, execModeFilter]);

  useEffect(() => {
    void loadBatches();
  }, [loadBatches]);

  const toggleExpand = async (batchId: number) => {
    if (expandedBatchId === batchId) {
      setExpandedBatchId(null);
      return;
    }
    setExpandedBatchId(batchId);
    try {
      const detail = await api.get<TradeBatchDetailResponse>(`/api/trading/batches/${batchId}`);
      setDetails((prev) => ({ ...prev, [batchId]: detail.items }));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "배치 상세 조회 실패");
    }
  };

  const handleItemAction = async (
    batchId: number,
    itemId: number,
    action: "retry" | "cancel" | "refresh-status"
  ) => {
    setError(null);
    try {
      const updated = await api.post<TradeOrderItem>(`/api/trading/items/${itemId}/${action}`, {});
      setDetails((prev) => ({
        ...prev,
        [batchId]: (prev[batchId] ?? []).map((it) => (it.id === itemId ? updated : it)),
      }));
      await loadBatches();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "주문 작업 처리 실패");
    }
  };

  return (
    <section className="card table-card">
      <div className="table-toolbar">
        <strong style={{ fontSize: 15 }}>매매 · 리밸런싱 실행 이력</strong>
        <div className="row" style={{ gap: 8 }}>
          <select value={portfolioFilter} onChange={(e) => setPortfolioFilter(e.target.value)}>
            <option value="">전체 포트폴리오</option>
            {portfolios.map((p) => (
              <option key={p.portfolio_id} value={String(p.portfolio_id)}>{p.name}</option>
            ))}
          </select>
          <select value={execModeFilter} onChange={(e) => setExecModeFilter(e.target.value)}>
            <option value="">전체 실행 모드</option>
            <option value="APPROVAL_EXECUTE">승인 실주문</option>
            <option value="DRY_RUN">모의 실행 (Dry-run)</option>
          </select>
        </div>
      </div>

      {error && <p className="error" style={{ padding: "0 18px" }}>{error}</p>}
      {loading && <p className="muted" style={{ padding: "0 18px" }}>이력을 불러오는 중...</p>}

      <div className="table-wrap">
        <table data-testid="trading-history-table">
          <thead>
            <tr>
              <th>배치</th>
              <th>포트폴리오</th>
              <th>유형</th>
              <th>실행 모드</th>
              <th className="num">투입 여유금</th>
              <th>상태</th>
              <th>생성 시각</th>
            </tr>
          </thead>
          <tbody>
            {batches.length === 0 ? (
              <tr>
                <td colSpan={7} className="muted" style={{ textAlign: "center", padding: 28 }}>
                  저장된 매매 이력이 없습니다.
                </td>
              </tr>
            ) : (
              batches.map((b) => {
                const isOpen = expandedBatchId === b.id;
                const items = details[b.id] ?? [];
                const statusClass =
                  b.status === "COMPLETED"
                    ? "badge-ok"
                    : b.status === "PARTIAL_FAILED"
                      ? "badge-err"
                      : b.status === "DRY_RUN"
                        ? "badge-manual"
                        : "";
                return (
                  <Fragment key={b.id}>
                    <tr
                      data-testid={`trading-batch-row-${b.id}`}
                      style={{ cursor: "pointer" }}
                      onClick={() => {
                        toggleItemReveal(`batch-${b.id}`);
                        void toggleExpand(b.id);
                      }}
                    >
                      <td>
                        <span className="row-nowrap">
                          {isOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                          <strong>#{b.id}</strong>
                        </span>
                      </td>
                      <td><strong>{b.portfolio_name_snapshot}</strong></td>
                      <td>{b.batch_type === "MONTHLY_BUY" ? "여유금 배분 매수" : "정기 리밸런싱"}</td>
                      <td>{b.execution_mode === "DRY_RUN" ? "Dry-run" : "승인 실주문"}</td>
                      <td className="num">
                        <MaskedValue value={`${formatKrw(scaleNumber(b.deposit_amount_krw))}원`} itemId={`batch-${b.id}`} />
                      </td>
                      <td><span className={`badge ${statusClass}`}>{b.status}</span></td>
                      <td className="muted">{formatKstTime(b.created_at)}</td>
                    </tr>
                    {isOpen && (
                      <tr>
                        <td colSpan={7} style={{ background: "var(--surface-subtle)", padding: 12 }}>
                          <div className="table-wrap">
                            <table>
                              <thead>
                                <tr>
                                  <th>종목</th>
                                  <th>계좌</th>
                                  <th>채널</th>
                                  <th>구분</th>
                                  <th className="num">요청 수량</th>
                                  <th className="num">예상 금액</th>
                                  <th>상태</th>
                                  <th>작업</th>
                                </tr>
                              </thead>
                              <tbody>
                                {items.map((it) => (
                                  <tr key={it.id}>
                                    <td>
                                      <strong>{it.holding_name_snapshot}</strong>{" "}
                                      <span className="muted" style={{ fontSize: 11.5 }}>({it.ticker_snapshot})</span>
                                    </td>
                                    <td className="muted">{it.account_name_snapshot}</td>
                                    <td>
                                      <span className={`badge ${it.channel === "AUTO_API" ? "badge-manual" : ""}`}>
                                        {it.channel === "AUTO_API" ? "자동 API" : "수동 가이드"}
                                      </span>
                                    </td>
                                    <td>
                                      <span className={`badge ${it.side === "BUY" ? "badge-err" : "badge-manual"}`}>
                                        {it.side === "BUY" ? "매수" : "매도"}
                                      </span>
                                    </td>
                                    <td className="num">
                                      <MaskedValue value={formatQuantity(scaleNumber(it.requested_qty))} itemId={`batch-${b.id}`} />
                                    </td>
                                    <td className="num">
                                      <MaskedValue value={`${formatKrw(scaleNumber(it.requested_amount_krw))}원`} itemId={`batch-${b.id}`} />
                                    </td>
                                    <td>
                                      <span className="badge">{it.status}</span>
                                      {it.error_message && <div className="error" style={{ fontSize: 11 }}>{it.error_message}</div>}
                                    </td>
                                    <td>
                                      <div className="row-nowrap">
                                        {it.channel === "AUTO_API" && it.status === "REJECTED" && (
                                          <button
                                            type="button"
                                            className="btn-xs"
                                            data-testid={`trading-item-retry-btn-${it.id}`}
                                            onClick={() => void handleItemAction(b.id, it.id, "retry")}
                                          >
                                            재시도
                                          </button>
                                        )}
                                        {it.channel === "AUTO_API" && it.status === "SUBMITTED" && (
                                          <>
                                            <button type="button" className="btn-xs" onClick={() => void handleItemAction(b.id, it.id, "refresh-status")}>
                                              상태조회
                                            </button>
                                            <button
                                              type="button"
                                              className="btn-xs danger"
                                              data-testid={`trading-item-cancel-btn-${it.id}`}
                                              onClick={() => void handleItemAction(b.id, it.id, "cancel")}
                                            >
                                              취소
                                            </button>
                                          </>
                                        )}
                                        {it.channel === "MANUAL_GUIDE" && it.status === "MANUAL_PENDING" && (
                                          <button type="button" className="btn-xs primary" onClick={() => setManualItem(it)}>
                                            체결 반영
                                          </button>
                                        )}
                                      </div>
                                    </td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      {manualItem && (
        <ManualFillConfirmModal
          item={manualItem}
          onClose={() => setManualItem(null)}
          onConfirmed={(updated) => {
            setDetails((prev) => ({
              ...prev,
              [updated.batch_id]: (prev[updated.batch_id] ?? []).map((x) =>
                x.id === updated.id ? updated : x
              ),
            }));
            setManualItem(null);
          }}
        />
      )}
    </section>
  );
}
