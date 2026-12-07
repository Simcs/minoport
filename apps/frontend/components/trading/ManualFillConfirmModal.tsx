"use client";
import { useState } from "react";
import { CheckCircle2 } from "lucide-react";
import { ApiError, api } from "@/lib/api";
import { formatKrw, parseNumericInput } from "@/lib/format";
import type { TradeOrderItem } from "@/lib/types";

interface Props {
  item: TradeOrderItem;
  onClose: () => void;
  onConfirmed: (updated: TradeOrderItem) => void;
}

export default function ManualFillConfirmModal({ item, onClose, onConfirmed }: Props) {
  const [qty, setQty] = useState(item.requested_qty);
  const [price, setPrice] = useState(item.requested_price_krw);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async () => {
    const q = parseNumericInput(qty);
    const p = parseNumericInput(price);
    if (q === null || q <= 0) {
      setError("체결 수량은 0보다 큰 숫자여야 합니다.");
      return;
    }
    if (p === null || p <= 0) {
      setError("체결 단가(원화)는 0보다 큰 숫자여야 합니다.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const updated = await api.post<TradeOrderItem>(`/api/trading/items/${item.id}/confirm-manual`, {
        executed_qty: String(q),
        executed_price_krw: String(p),
      });
      window.dispatchEvent(new CustomEvent("minoport:sync-complete"));
      onConfirmed(updated);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "체결 반영 중 오류가 발생했습니다.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="modal-backdrop">
      <div className="modal-card" data-testid="trading-manual-confirm-modal">
        <h3 style={{ marginTop: 0 }}>수동 매매 체결 반영</h3>
        <p className="muted" style={{ fontSize: 13, marginBottom: 16 }}>
          {item.account_name_snapshot} · <strong>{item.holding_name_snapshot}</strong>{" "}
          <span className={`badge ${item.side === "BUY" ? "badge-err" : "badge-manual"}`}>
            {item.side === "BUY" ? "매수" : "매도"}
          </span>
        </p>
        <label>
          실제 체결 수량
          <input
            type="text"
            data-testid="trading-manual-qty-input"
            value={qty}
            onChange={(e) => setQty(e.target.value)}
          />
        </label>
        <label>
          실제 체결 단가 (원화 기준, 예상 {formatKrw(item.requested_price_krw)}원)
          <input
            type="text"
            data-testid="trading-manual-price-input"
            value={price}
            onChange={(e) => setPrice(e.target.value)}
          />
        </label>
        {error && <p className="error">{error}</p>}
        <div className="row" style={{ justifyContent: "flex-end", marginTop: 14 }}>
          <button type="button" onClick={onClose} disabled={submitting}>취소</button>
          <button
            type="button"
            className="primary"
            data-testid="trading-manual-submit-btn"
            disabled={submitting}
            onClick={() => void handleSubmit()}
          >
            <CheckCircle2 size={15} />
            <span>{submitting ? "반영 중..." : "체결 완료 반영"}</span>
          </button>
        </div>
      </div>
    </div>
  );
}
