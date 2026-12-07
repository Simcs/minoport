"use client";
import { DollarSign, Percent, TrendingUp, Wallet, Coins } from "lucide-react";
import MaskedValue from "@/components/common/MaskedValue";
import { usePrivacy } from "@/contexts/PrivacyContext";
import { formatKrw, formatPercent, formatSignedKrw } from "@/lib/format";
import type { FullDashboardResponse } from "@/lib/types";

export default function TotalSummaryCards({ data }: { data: FullDashboardResponse }) {
  const { toggleItemReveal, isObfuscated, scaleNumber } = usePrivacy();
  const useNet = Boolean(data.has_cash_flows && data.net_contributed_krw !== null && data.net_contributed_krw !== undefined);
  const principalVal = useNet ? (data.net_contributed_krw as string) : data.total_invested_krw;
  const profitVal = useNet ? (data.net_profit_krw ?? data.total_profit_krw) : data.total_profit_krw;
  const returnVal = useNet ? (data.net_return_pct ?? null) : data.total_return_pct;

  const baseEval = Number(data.total_eval_krw);
  const dispEval = scaleNumber(data.total_eval_krw, baseEval);
  const profitNum = Number(profitVal);
  const returnNum = returnVal !== null ? Number(returnVal) : 0;
  const fxNum = Number(data.usd_krw_rate);
  const fxFormatted = Number.isFinite(fxNum)
    ? fxNum.toLocaleString("ko-KR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    : "0.00";

  const profitClass = isObfuscated
    ? "muted"
    : profitNum > 0
      ? "text-profit"
      : profitNum < 0
        ? "text-loss"
        : "muted";
  const returnClass =
    isObfuscated || returnVal === null
      ? "muted"
      : returnNum > 0
        ? "text-profit"
        : returnNum < 0
          ? "text-loss"
          : "muted";

  return (
    <div className="summary-grid">
      <div
        className="summary-card clickable"
        data-testid="summary-card-total-invested"
        onClick={() => toggleItemReveal("summary-total-invested")}
      >
        <div className="label-sm">
          <span>{useNet ? "누적 순입금" : "총 투자금"}</span>
          <Wallet size={14} className="muted" />
        </div>
        <div className={`val-lg ${isObfuscated ? "muted" : ""}`}>
          {isObfuscated ? (
            <span data-testid="masked-value-summary-total-invested" data-masked="false">-</span>
          ) : (
            <MaskedValue value={`${formatKrw(principalVal)}원`} itemId="summary-total-invested" />
          )}
        </div>
      </div>

      <div
        className="summary-card clickable"
        data-testid="summary-card-total-eval"
        onClick={() => toggleItemReveal("summary-total-eval")}
      >
        <div className="label-sm">
          <span>총 평가금</span>
          <Coins size={14} style={{ color: "var(--pri)" }} />
        </div>
        <div className="val-lg">
          <MaskedValue value={`${formatKrw(dispEval)}원`} itemId="summary-total-eval" />
        </div>
      </div>

      <div
        className="summary-card clickable"
        data-testid="summary-card-total-profit"
        onClick={() => toggleItemReveal("summary-total-profit")}
      >
        <div className="label-sm">
          <span>{useNet ? "총 투자손익" : "총 수익금"}</span>
          <TrendingUp size={14} className={profitClass} />
        </div>
        <div className={`val-lg ${profitClass}`}>
          {isObfuscated ? (
            <span data-testid="masked-value-summary-total-profit" data-masked="false">-</span>
          ) : (
            <MaskedValue value={`${formatSignedKrw(profitVal)}원`} itemId="summary-total-profit" />
          )}
        </div>
      </div>

      <div
        className="summary-card clickable"
        data-testid="summary-card-total-return"
        onClick={() => toggleItemReveal("summary-total-return")}
      >
        <div className="label-sm">
          <span>{useNet ? "총 수익률 (순입금)" : "총 수익률"}</span>
          <Percent size={14} className={returnClass} />
        </div>
        <div className={`val-lg ${returnClass}`}>
          {isObfuscated ? (
            <span data-testid="masked-value-summary-total-return" data-masked="false">-</span>
          ) : (
            <MaskedValue
              value={returnVal === null ? "-" : formatPercent(returnVal)}
              itemId="summary-total-return"
            />
          )}
        </div>
      </div>

      <div className="summary-card summary-card-fx" data-testid="summary-card-fx-rate">
        <div className="label-sm">
          <span>적용 환율 (USD/KRW)</span>
          {data.fx_status === "FAILED" ? (
            <span className="badge badge-warn" data-testid="summary-fx-warning">캐시/기본</span>
          ) : (
            <DollarSign size={14} className="muted" />
          )}
        </div>
        <div className="val-lg">{fxFormatted}원</div>
      </div>
    </div>
  );
}
