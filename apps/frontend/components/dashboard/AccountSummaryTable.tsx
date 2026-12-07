"use client";
import MaskedValue from "@/components/common/MaskedValue";
import { usePrivacy } from "@/contexts/PrivacyContext";
import { formatKrw, formatKstTime, formatPercent, formatSignedKrw, formatUsd } from "@/lib/format";
import type { EvaluatedAccountSummary } from "@/lib/types";

const SYNC_MODE_LABELS: Record<string, string> = {
  FULL_AUTO: "자동 연동",
  SYNC_ONLY: "조회 전용",
  MANUAL: "수동 관리",
};

export default function AccountSummaryTable({ accounts }: { accounts: EvaluatedAccountSummary[] }) {
  const { toggleItemReveal, isObfuscated, scaleNumber } = usePrivacy();

  return (
    <div className="card table-card">
      <div className="table-toolbar">
        <strong style={{ fontSize: 14.5 }}>계좌별 자산 집계</strong>
        <span className="muted" style={{ fontSize: 12 }}>
          예수금(KRW/USD)은 참고용이며 총 평가금에 이중 합산되지 않습니다.
        </span>
      </div>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>계좌명</th>
              <th>금융기관</th>
              <th>연동 모드</th>
              <th className="num">종목</th>
              <th className="num">투자금</th>
              <th className="num">평가금</th>
              <th className="num">수익금</th>
              <th className="num">수익률</th>
              <th className="num">비중</th>
              <th className="num">참고 예수금</th>
              <th>동기화</th>
            </tr>
          </thead>
          <tbody>
            {accounts.map((acc) => {
              const itemId = `account-${acc.account_id}`;
              const profitNum = Number(acc.profit_krw);
              const profitClass = profitNum > 0 ? "text-profit" : profitNum < 0 ? "text-loss" : "muted";
              const syncBadgeClass =
                acc.last_sync_status === "FAILED"
                  ? "badge-err"
                  : acc.last_sync_status === "SUCCESS"
                    ? "badge-ok"
                    : "";

              return (
                <tr
                  key={acc.account_id}
                  data-testid={`account-summary-row-${acc.account_id}`}
                  onClick={() => toggleItemReveal(itemId)}
                  style={{ cursor: "pointer" }}
                >
                  <td><strong>{acc.name}</strong></td>
                  <td className="muted">{acc.institution_name}</td>
                  <td>
                    <span className={`badge ${acc.sync_mode === "FULL_AUTO" ? "badge-manual" : ""}`}>
                      {SYNC_MODE_LABELS[acc.sync_mode] ?? acc.sync_mode}
                    </span>
                  </td>
                  <td className="num">{acc.holding_count}건</td>
                  <td className="num">
                    {isObfuscated ? <span className="muted">-</span> : <MaskedValue value={`${formatKrw(acc.invested_amount_krw)}원`} itemId={itemId} />}
                  </td>
                  <td className="num">
                    <strong><MaskedValue value={`${formatKrw(scaleNumber(acc.eval_amount_krw))}원`} itemId={itemId} /></strong>
                  </td>
                  <td className={`num ${isObfuscated ? "muted" : profitClass}`}>
                    {isObfuscated ? "-" : <MaskedValue value={`${formatSignedKrw(acc.profit_krw)}원`} itemId={itemId} />}
                  </td>
                  <td className={`num ${isObfuscated ? "muted" : profitClass}`}>
                    {isObfuscated ? (
                      "-"
                    ) : (
                      <MaskedValue
                        value={acc.return_pct === null ? "-" : formatPercent(acc.return_pct)}
                        itemId={itemId}
                      />
                    )}
                  </td>
                  <td className="num">{formatPercent(acc.weight_of_total_pct)}</td>
                  <td className="num">
                    <MaskedValue value={`${formatKrw(scaleNumber(acc.cash_balance_krw))}원`} itemId={itemId} />
                    {Number(acc.cash_balance_usd) > 0 && (
                      <span className="muted" style={{ fontSize: 11.5, marginLeft: 6 }}>
                        (<MaskedValue value={`$${formatUsd(scaleNumber(acc.cash_balance_usd))}`} itemId={itemId} />)
                      </span>
                    )}
                  </td>
                  <td>
                    <span className={`badge ${syncBadgeClass}`}>{acc.last_sync_status}</span>
                    <span className="muted" style={{ fontSize: 11.5, marginLeft: 6 }}>
                      {formatKstTime(acc.last_synced_at)}
                    </span>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
