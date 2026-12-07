"use client";
import { useCallback, useEffect, useState } from "react";
import { ArrowDownLeft, ArrowUpRight, Flag, Plus, Trash2 } from "lucide-react";
import MaskedValue from "@/components/common/MaskedValue";
import { usePrivacy } from "@/contexts/PrivacyContext";
import { ApiError, api } from "@/lib/api";
import { formatKrw, formatSignedKrw, parseNumericInput } from "@/lib/format";
import type { CashFlowListResponse, CashFlowType } from "@/lib/types";

function todayKstDate(): string {
  const now = new Date(Date.now() + 9 * 3600 * 1000);
  return now.toISOString().slice(0, 10);
}

const FLOW_TYPE_LABELS: Record<CashFlowType, string> = {
  INITIAL_PRINCIPAL: "초기 기준 순입금",
  DEPOSIT: "입금",
  WITHDRAWAL: "출금",
};

interface Props {
  onChanged?: () => void;
}

export default function CashFlowSection({ onChanged }: Props) {
  const { isObfuscated, toggleItemReveal } = usePrivacy();
  const [data, setData] = useState<CashFlowListResponse | null>(null);
  const [filterPid, setFilterPid] = useState<string>("ALL");
  const [portfolioId, setPortfolioId] = useState<string>("");
  const [flowDate, setFlowDate] = useState<string>(todayKstDate());
  const [flowType, setFlowType] = useState<CashFlowType>("INITIAL_PRINCIPAL");
  const [amountInput, setAmountInput] = useState<string>("");
  const [memo, setMemo] = useState<string>("");
  const [saving, setSaving] = useState(false);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const qs = filterPid !== "ALL" ? `?portfolio_id=${encodeURIComponent(filterPid)}` : "";
      const res = await api.get<CashFlowListResponse>(`/api/cash-flows${qs}`);
      setData(res);
      if (!portfolioId && res.portfolios.length > 0) {
        setPortfolioId(String(res.portfolios[0].portfolio_id));
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "순입금 원장 조회 실패");
    }
  }, [filterPid, portfolioId]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleCreate = async () => {
    setError(null);
    setNotice(null);
    if (!portfolioId) {
      setError("포트폴리오를 선택하세요.");
      return;
    }
    const amt = parseNumericInput(amountInput);
    if (amt === null || amt <= 0) {
      setError("금액은 0보다 큰 숫자를 입력하세요.");
      return;
    }
    setSaving(true);
    try {
      await api.post("/api/cash-flows", {
        portfolio_id: Number(portfolioId),
        flow_date: flowDate,
        flow_type: flowType,
        amount_krw: amt,
        memo: memo.trim() || null,
      });
      setAmountInput("");
      setMemo("");
      setNotice("순입금 내역이 저장되었습니다. 대시보드와 월별 스냅샷에 즉시 반영됩니다.");
      await load();
      onChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "순입금 내역 저장 실패");
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id: number) => {
    setError(null);
    setNotice(null);
    setDeletingId(id);
    try {
      await api.del(`/api/cash-flows/${id}`);
      setNotice("입출금 내역이 삭제되었습니다.");
      await load();
      onChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "삭제 실패");
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <section data-testid="cash-flow-section">
      <div className="card card-banner" style={{ marginBottom: 16 }}>
        <Flag size={16} style={{ flexShrink: 0 }} />
        <span>
          <strong>순입금 원장 안내:</strong> 처음 1회 포트폴리오별 현재까지의 <strong>초기 기준 순입금</strong>(예: 증권사 순입출금 + 업비트 순입금)을 입력한 뒤, 이후에는 계좌 간 리밸런싱·매매가 아니라 <strong>외부에서 새로 입금하거나 출금할 때만</strong> 기록하면 실현·미실현 손익이 모두 포함된 실제 누적 수익률이 계산됩니다.
        </span>
      </div>

      {data && (
        <div className="summary-grid" style={{ marginBottom: 18 }}>
          <div
            className="summary-card clickable"
            data-testid="cashflow-total-net-card"
            onClick={() => toggleItemReveal("cf-total-net")}
          >
            <div className="label-sm">
              <span>전체 누적 순입금</span>
            </div>
            <div className={`val-lg ${isObfuscated ? "muted" : ""}`}>
              {isObfuscated ? "-" : <MaskedValue value={`${formatKrw(data.total_net_contributed_krw)}원`} itemId="cf-total-net" />}
            </div>
          </div>
          {data.portfolios.map((p) => (
            <div
              key={p.portfolio_id}
              className="summary-card clickable"
              data-testid={`cashflow-portfolio-summary-${p.portfolio_id}`}
              onClick={() => toggleItemReveal(`cf-pf-${p.portfolio_id}`)}
            >
              <div className="label-sm">
                <span>{p.portfolio_name}</span>
                <span className={`badge ${p.has_cash_flows ? "badge-ok" : ""}`}>
                  {p.has_cash_flows ? `${p.entry_count}건` : "미설정"}
                </span>
              </div>
              <div className={`val-lg ${isObfuscated ? "muted" : ""}`}>
                {isObfuscated ? (
                  "-"
                ) : p.has_cash_flows ? (
                  <MaskedValue value={`${formatKrw(p.net_contributed_krw)}원`} itemId={`cf-pf-${p.portfolio_id}`} />
                ) : (
                  <span className="muted" style={{ fontSize: 15 }}>보유원가 기준 사용 중</span>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      <div className="card">
        <h2 style={{ marginTop: 0, fontSize: 15 }}>입출금 · 기준 순입금 추가</h2>
        <div className="row">
          <select
            data-testid="cashflow-portfolio-select"
            value={portfolioId}
            onChange={(e) => setPortfolioId(e.target.value)}
            disabled={isObfuscated}
          >
            <option value="">포트폴리오 선택</option>
            {(data?.portfolios ?? []).map((p) => (
              <option key={p.portfolio_id} value={p.portfolio_id}>
                {p.portfolio_name}
              </option>
            ))}
          </select>
          <input
            type="date"
            data-testid="cashflow-date-input"
            value={flowDate}
            onChange={(e) => setFlowDate(e.target.value)}
            disabled={isObfuscated}
          />
          <select
            data-testid="cashflow-type-select"
            value={flowType}
            onChange={(e) => setFlowType(e.target.value as CashFlowType)}
            disabled={isObfuscated}
          >
            <option value="INITIAL_PRINCIPAL">초기 기준 순입금</option>
            <option value="DEPOSIT">추가 입금 (+)</option>
            <option value="WITHDRAWAL">외부 출금 (-)</option>
          </select>
          <input
            type="text"
            data-testid="cashflow-amount-input"
            placeholder="금액 (원, 예: 135372987)"
            value={amountInput}
            onChange={(e) => setAmountInput(e.target.value)}
            disabled={isObfuscated}
          />
          <input
            type="text"
            data-testid="cashflow-memo-input"
            placeholder="메모 (선택, 예: 삼성증권+업비트 기준)"
            value={memo}
            onChange={(e) => setMemo(e.target.value)}
            disabled={isObfuscated}
            style={{ minWidth: 200 }}
          />
          <button
            type="button"
            className="primary"
            data-testid="cashflow-submit-btn"
            disabled={saving || isObfuscated}
            onClick={() => void handleCreate()}
          >
            <Plus size={14} />
            <span>{saving ? "저장 중..." : "기록 추가"}</span>
          </button>
        </div>
        {notice && <p className="ok" style={{ marginBottom: 0 }}>{notice}</p>}
        {error && <p className="error" style={{ marginBottom: 0 }}>{error}</p>}
      </div>

      <div className="card table-card">
        <div className="table-toolbar">
          <strong style={{ fontSize: 14.5 }}>입출금 원장 이력</strong>
          <select
            data-testid="cashflow-filter-select"
            value={filterPid}
            onChange={(e) => setFilterPid(e.target.value)}
            style={{ height: 32, fontSize: 12.5 }}
          >
            <option value="ALL">전체 포트폴리오</option>
            {(data?.portfolios ?? []).map((p) => (
              <option key={p.portfolio_id} value={String(p.portfolio_id)}>
                {p.portfolio_name}
              </option>
            ))}
          </select>
        </div>
        <div className="table-wrap">
          <table data-testid="cashflow-table">
            <thead>
              <tr>
                <th>일자</th>
                <th>포트폴리오</th>
                <th>유형</th>
                <th className="num">금액</th>
                <th>메모</th>
                <th>작업</th>
              </tr>
            </thead>
            <tbody>
              {!data || data.items.length === 0 ? (
                <tr>
                  <td colSpan={6} className="muted" style={{ textAlign: "center", padding: 24 }}>
                    아직 등록된 순입금 내역이 없습니다. 위에서 초기 기준 순입금을 먼저 등록해 보세요.
                  </td>
                </tr>
              ) : (
                data.items.map((item) => {
                  const isWd = item.flow_type === "WITHDRAWAL";
                  return (
                    <tr
                      key={item.id}
                      data-testid={`cashflow-row-${item.id}`}
                      style={{ cursor: "pointer" }}
                      onClick={() => toggleItemReveal(`cf-row-${item.id}`)}
                    >
                      <td><strong>{item.flow_date}</strong></td>
                      <td>{item.portfolio_name}</td>
                      <td>
                        <span className={`badge ${isWd ? "badge-warn" : item.flow_type === "INITIAL_PRINCIPAL" ? "badge-manual" : "badge-ok"}`}>
                          {isWd ? (
                            <ArrowUpRight size={11} style={{ marginRight: 3, verticalAlign: "-1px" }} />
                          ) : (
                            <ArrowDownLeft size={11} style={{ marginRight: 3, verticalAlign: "-1px" }} />
                          )}
                          {FLOW_TYPE_LABELS[item.flow_type]}
                        </span>
                      </td>
                      <td className={`num ${isObfuscated ? "muted" : isWd ? "text-loss" : "text-profit"}`}>
                        {isObfuscated ? (
                          "-"
                        ) : (
                          <strong>
                            <MaskedValue value={`${formatSignedKrw(item.signed_amount_krw)}원`} itemId={`cf-row-${item.id}`} />
                          </strong>
                        )}
                      </td>
                      <td className="muted">{item.memo ?? "-"}</td>
                      <td onClick={(e) => e.stopPropagation()}>
                        <button
                          type="button"
                          className="btn-xs danger"
                          disabled={deletingId === item.id || isObfuscated}
                          data-testid={`cashflow-delete-btn-${item.id}`}
                          onClick={() => void handleDelete(item.id)}
                        >
                          <Trash2 size={12} />
                          <span>삭제</span>
                        </button>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
