"use client";
import { Fragment, useState } from "react";
import { Edit3, SlidersHorizontal } from "lucide-react";
import MaskedValue from "@/components/common/MaskedValue";
import { usePrivacy } from "@/contexts/PrivacyContext";
import { ApiError, api } from "@/lib/api";
import {
  formatKrw,
  formatPercent,
  formatQuantity,
  formatSignedKrw,
  formatUsd,
  parseNumericInput,
} from "@/lib/format";
import type { EvaluatedHolding, EvaluatedPortfolio } from "@/lib/types";

interface Props {
  portfolio: EvaluatedPortfolio;
  onUpdated: () => void;
  plainMode?: boolean;
}

function isZeroHolding(h: EvaluatedHolding): boolean {
  return (
    Number(h.effective_target_weight_pct) === 0 &&
    Number(h.current_weight_pct) === 0 &&
    Number(h.eval_amount_krw) === 0 &&
    Number(h.invested_amount_krw) === 0
  );
}

function profitTone(val: string | null): string {
  if (val === null) return "muted";
  const n = Number(val);
  if (n > 0) return "text-profit";
  if (n < 0) return "text-loss";
  return "muted";
}

export default function SheetPortfolioTable({ portfolio, onUpdated, plainMode = false }: Props) {
  const { toggleItemReveal, isObfuscated, scaleNumber } = usePrivacy();
  const [showZeroItems, setShowZeroItems] = useState(false);

  const renderVal = (text: string, itemId: string) =>
    plainMode ? <span>{text}</span> : <MaskedValue value={text} itemId={itemId} />;

  const [editingBalanceId, setEditingBalanceId] = useState<number | null>(null);
  const [qtyInput, setQtyInput] = useState("");
  const [investedInput, setInvestedInput] = useState("");
  const [balanceError, setBalanceError] = useState<string | null>(null);
  const [savingBalance, setSavingBalance] = useState(false);

  const [editingPriceId, setEditingPriceId] = useState<number | null>(null);
  const [priceInput, setPriceInput] = useState("");
  const [priceError, setPriceError] = useState<string | null>(null);
  const [savingPrice, setSavingPrice] = useState(false);

  const openBalanceEditor = (h: EvaluatedHolding) => {
    setEditingBalanceId(h.holding_id);
    setQtyInput(h.quantity);
    setInvestedInput(String(Math.round(Number(h.invested_amount_krw))));
    setBalanceError(null);
  };

  const saveBalance = async (holdingId: number) => {
    const qty = parseNumericInput(qtyInput);
    const inv = parseNumericInput(investedInput);
    if (qty === null || qty < 0) {
      setBalanceError("수량은 0 이상의 숫자여야 합니다.");
      return;
    }
    if (inv === null || inv < 0) {
      setBalanceError("투자금은 0 이상의 숫자여야 합니다.");
      return;
    }
    setSavingBalance(true);
    setBalanceError(null);
    try {
      await api.patch(`/api/holdings/${holdingId}/manual-balance`, {
        quantity: String(qty),
        invested_amount_krw: String(inv),
      });
      setEditingBalanceId(null);
      onUpdated();
    } catch (err) {
      setBalanceError(err instanceof ApiError ? err.message : "수동 보정 저장 실패");
    } finally {
      setSavingBalance(false);
    }
  };

  const openPriceEditor = (h: EvaluatedHolding) => {
    setEditingPriceId(h.holding_id);
    setPriceInput(h.applied_native_price);
    setPriceError(null);
  };

  const savePrice = async (holdingId: number, clearOverride = false) => {
    let payload: { manual_price_override: string | null };
    if (clearOverride) {
      payload = { manual_price_override: null };
    } else {
      const p = parseNumericInput(priceInput);
      if (p === null || p <= 0) {
        setPriceError("수동 현재가는 0보다 큰 숫자여야 합니다.");
        return;
      }
      payload = { manual_price_override: String(p) };
    }
    setSavingPrice(true);
    setPriceError(null);
    try {
      await api.patch(`/api/holdings/${holdingId}/manual-price`, payload);
      setEditingPriceId(null);
      onUpdated();
    } catch (err) {
      setPriceError(err instanceof ApiError ? err.message : "수동 현재가 저장 실패");
    } finally {
      setSavingPrice(false);
    }
  };

  const redBuyAttr = (val: string) => {
    const n = Number(val);
    if (n > 0) return "positive";
    if (n < 0) return "negative";
    return "zero";
  };

  const filteredAssetClasses = portfolio.asset_classes
    .map((ac) => ({
      ...ac,
      holdings: showZeroItems ? ac.holdings : ac.holdings.filter((h) => !isZeroHolding(h)),
    }))
    .filter((ac) => {
      if (showZeroItems) return true;
      const isZeroAc =
        Number(ac.target_weight_pct) === 0 &&
        Number(ac.current_weight_pct) === 0 &&
        Number(ac.eval_amount_krw) === 0 &&
        Number(ac.invested_amount_krw) === 0;
      return !isZeroAc && ac.holdings.length > 0;
    });

  const hiddenZeroCount =
    portfolio.asset_classes.reduce(
      (sum, ac) => sum + ac.holdings.filter((h) => isZeroHolding(h)).length,
      0
    ) +
    portfolio.asset_classes.filter(
      (ac) =>
        ac.holdings.length === 0 &&
        Number(ac.target_weight_pct) === 0 &&
        Number(ac.current_weight_pct) === 0 &&
        Number(ac.eval_amount_krw) === 0
    ).length;

  return (
    <div className="card table-card">
      <div className="table-toolbar">
        <strong style={{ fontSize: 14.5 }}>보유 종목 상세 시트</strong>
        <div className="row" style={{ gap: 8 }}>
          {hiddenZeroCount > 0 && (
            <>
              <span className="muted" style={{ fontSize: 12 }}>
                0% 미보유 {hiddenZeroCount}건 {showZeroItems ? "표시 중" : "숨김"}
              </span>
              <button
                type="button"
                className="btn-xs"
                data-testid="toggle-zero-assets-btn"
                onClick={() => setShowZeroItems((v) => !v)}
              >
                {showZeroItems ? "0% 항목 숨기기" : "0% 항목 표시"}
              </button>
            </>
          )}
        </div>
      </div>

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>자산군</th>
              <th>계좌</th>
              <th className="num">목표비중</th>
              <th>종목명</th>
              <th className="num">매수단가</th>
              <th className="num">수량</th>
              <th className="num">투자금</th>
              <th className="num">현재가</th>
              <th className="num">평가금</th>
              <th className="num">수익금</th>
              <th className="num">수익률</th>
              <th className="num">현재비중</th>
              <th className="num">빨강매수</th>
              <th className="num">이상금액</th>
              <th>작업</th>
            </tr>
          </thead>
          <tbody>
            {filteredAssetClasses.map((ac) => (
              <Fragment key={ac.asset_class_id}>
                {ac.holdings.map((h) => {
                  const rowItemId = `holding-${h.holding_id}`;
                  const isEditingBal = editingBalanceId === h.holding_id;
                  const isEditingPrice = editingPriceId === h.holding_id;
                  const pTone = profitTone(h.profit_krw);

                  return (
                    <tr
                      key={h.holding_id}
                      data-testid={`holding-row-${h.holding_id}`}
                      onClick={plainMode ? undefined : () => toggleItemReveal(rowItemId)}
                      style={{ cursor: plainMode ? "default" : "pointer" }}
                    >
                      <td><span className="badge">{ac.name}</span></td>
                      <td className="muted">{h.account_name}</td>
                      <td className="num">{formatPercent(h.effective_target_weight_pct)}</td>
                      <td>
                        <div style={{ fontWeight: 600 }}>{h.name}</div>
                        <div className="cell-sub">{h.ticker}</div>
                      </td>
                      <td className={`num ${isObfuscated ? "muted" : ""}`}>
                        {isObfuscated ? "-" : renderVal(`${formatKrw(h.avg_buy_price_krw)}원`, rowItemId)}
                      </td>
                      <td className="num" onClick={isEditingBal ? (e) => e.stopPropagation() : undefined}>
                        {isEditingBal ? (
                          <input
                            type="text"
                            style={{ width: 82, height: 28, fontSize: 12 }}
                            data-testid={`manual-balance-qty-input-${h.holding_id}`}
                            value={qtyInput}
                            onChange={(e) => setQtyInput(e.target.value)}
                          />
                        ) : (
                          renderVal(formatQuantity(scaleNumber(h.quantity)), rowItemId)
                        )}
                      </td>
                      <td className={`num ${isObfuscated ? "muted" : ""}`} onClick={isEditingBal ? (e) => e.stopPropagation() : undefined}>
                        {isEditingBal ? (
                          <input
                            type="text"
                            style={{ width: 100, height: 28, fontSize: 12 }}
                            data-testid={`manual-balance-invested-input-${h.holding_id}`}
                            value={investedInput}
                            onChange={(e) => setInvestedInput(e.target.value)}
                          />
                        ) : isObfuscated ? (
                          "-"
                        ) : (
                          renderVal(`${formatKrw(h.invested_amount_krw)}원`, rowItemId)
                        )}
                      </td>
                      <td className="num">
                        <div>
                          {renderVal(`${formatKrw(h.applied_price_krw)}원`, rowItemId)}
                          {h.price_source === "MANUAL_OVERRIDE" && (
                            <span className="badge badge-manual" style={{ marginLeft: 5 }}>수동가</span>
                          )}
                          {(h.is_quote_stale || h.price_source === "UNAVAILABLE") && (
                            h.quote_status === "MISSING" ? (
                              <span className="badge" style={{ marginLeft: 5 }} title="상단 수동 동기화를 실행하세요.">
                                시세 대기
                              </span>
                            ) : (
                              <span className="badge badge-warn" style={{ marginLeft: 5 }} title={h.quote_error ?? "시세 조회 실패"}>
                                시세 실패
                              </span>
                            )
                          )}
                        </div>
                        {h.currency === "USD" && (
                          <div className="cell-sub">
                            {renderVal(`$${formatUsd(h.applied_native_price)}`, rowItemId)}
                          </div>
                        )}
                      </td>
                      <td className="num">
                        <strong>{renderVal(`${formatKrw(scaleNumber(h.eval_amount_krw))}원`, rowItemId)}</strong>
                      </td>
                      <td className={`num ${isObfuscated ? "muted" : pTone}`}>
                        {isObfuscated ? "-" : renderVal(`${formatSignedKrw(h.profit_krw)}원`, rowItemId)}
                      </td>
                      <td className={`num ${isObfuscated ? "muted" : pTone}`}>
                        {isObfuscated ? "-" : renderVal(h.return_pct === null ? "-" : formatPercent(h.return_pct), rowItemId)}
                      </td>
                      <td className="num">{formatPercent(h.current_weight_pct)}</td>
                      <td
                        className="num"
                        data-testid={`red-buy-cell-${h.holding_id}`}
                        data-red-buy={redBuyAttr(h.red_buy_krw)}
                      >
                        {renderVal(`${formatSignedKrw(scaleNumber(h.red_buy_krw))}원`, rowItemId)}
                      </td>
                      <td className="num muted">
                        {renderVal(`${formatKrw(scaleNumber(h.ideal_amount_krw))}원`, rowItemId)}
                      </td>
                      <td onClick={(e) => e.stopPropagation()}>
                        <div className="row-nowrap">
                          {h.account_sync_mode === "MANUAL" && !isEditingBal && (
                            <button
                              type="button"
                              className="btn-xs"
                              disabled={isObfuscated}
                              title={isObfuscated ? "공유 모드에서는 편집할 수 없습니다" : undefined}
                              data-testid={`manual-balance-edit-btn-${h.holding_id}`}
                              onClick={() => openBalanceEditor(h)}
                            >
                              <Edit3 size={12} />
                              <span>보정</span>
                            </button>
                          )}
                          {isEditingBal && (
                            <>
                              <button
                                type="button"
                                className="btn-xs primary"
                                disabled={savingBalance}
                                data-testid={`manual-balance-save-btn-${h.holding_id}`}
                                onClick={() => saveBalance(h.holding_id)}
                              >
                                저장
                              </button>
                              <button type="button" className="btn-xs" onClick={() => setEditingBalanceId(null)}>
                                취소
                              </button>
                            </>
                          )}
                          <button
                            type="button"
                            className="btn-xs ghost"
                            disabled={isObfuscated}
                            title={isObfuscated ? "공유 모드에서는 편집할 수 없습니다" : undefined}
                            data-testid={`manual-price-edit-btn-${h.holding_id}`}
                            onClick={() => (isEditingPrice ? setEditingPriceId(null) : openPriceEditor(h))}
                          >
                            <SlidersHorizontal size={12} />
                            <span>수동가</span>
                          </button>
                        </div>
                        {isEditingBal && balanceError && (
                          <div className="error" style={{ fontSize: 11, marginTop: 4 }}>{balanceError}</div>
                        )}
                        {isEditingPrice && (
                          <div className="row-nowrap" style={{ marginTop: 6 }}>
                            <input
                              type="text"
                              style={{ width: 88, height: 26, fontSize: 12 }}
                              data-testid={`manual-price-input-${h.holding_id}`}
                              value={priceInput}
                              onChange={(e) => setPriceInput(e.target.value)}
                            />
                            <button
                              type="button"
                              className="btn-xs primary"
                              disabled={savingPrice}
                              data-testid={`manual-price-save-btn-${h.holding_id}`}
                              onClick={() => savePrice(h.holding_id, false)}
                            >
                              적용
                            </button>
                            <button
                              type="button"
                              className="btn-xs"
                              disabled={savingPrice}
                              data-testid={`manual-price-clear-btn-${h.holding_id}`}
                              onClick={() => savePrice(h.holding_id, true)}
                            >
                              복귀
                            </button>
                            {priceError && (
                              <span className="error" style={{ fontSize: 11 }}>{priceError}</span>
                            )}
                          </div>
                        )}
                      </td>
                    </tr>
                  );
                })}
                {ac.holdings.length > 1 && (
                  <tr
                    key={`ac-sub-${ac.asset_class_id}`}
                    className="subtotal-row"
                    data-testid={`asset-class-subtotal-${ac.asset_class_id}`}
                    onClick={plainMode ? undefined : () => toggleItemReveal(`asset-class-${ac.asset_class_id}`)}
                    style={{ cursor: plainMode ? "default" : "pointer" }}
                  >
                    <td colSpan={2}>{ac.name} 소계</td>
                    <td className="num">{formatPercent(ac.target_weight_pct)}</td>
                    <td colSpan={3}></td>
                    <td className={`num ${isObfuscated ? "muted" : ""}`}>
                      {isObfuscated ? "-" : renderVal(`${formatKrw(ac.invested_amount_krw)}원`, `asset-class-${ac.asset_class_id}`)}
                    </td>
                    <td></td>
                    <td className="num">
                      {renderVal(`${formatKrw(scaleNumber(ac.eval_amount_krw))}원`, `asset-class-${ac.asset_class_id}`)}
                    </td>
                    <td className={`num ${isObfuscated ? "muted" : profitTone(ac.profit_krw)}`}>
                      {isObfuscated ? "-" : renderVal(`${formatSignedKrw(ac.profit_krw)}원`, `asset-class-${ac.asset_class_id}`)}
                    </td>
                    <td className={`num ${isObfuscated ? "muted" : profitTone(ac.return_pct)}`}>
                      {isObfuscated ? "-" : renderVal(
                        ac.return_pct === null ? "-" : formatPercent(ac.return_pct),
                        `asset-class-${ac.asset_class_id}`
                      )}
                    </td>
                    <td className="num">{formatPercent(ac.current_weight_pct)}</td>
                    <td className="num" data-red-buy={redBuyAttr(ac.red_buy_krw)}>
                      {renderVal(`${formatSignedKrw(scaleNumber(ac.red_buy_krw))}원`, `asset-class-${ac.asset_class_id}`)}
                    </td>
                    <td className="num">
                      {renderVal(`${formatKrw(scaleNumber(ac.ideal_amount_krw))}원`, `asset-class-${ac.asset_class_id}`)}
                    </td>
                    <td></td>
                  </tr>
                )}
              </Fragment>
            ))}
            <tr
              className="total-row"
              data-testid={`portfolio-total-row-${portfolio.portfolio_id}`}
              onClick={plainMode ? undefined : () => toggleItemReveal(`portfolio-total-${portfolio.portfolio_id}`)}
              style={{ cursor: plainMode ? "default" : "pointer" }}
            >
              <td colSpan={2}>{portfolio.name} 합계</td>
              <td className="num">{formatPercent(portfolio.total_target_weight_pct)}</td>
              <td colSpan={3}></td>
              <td className={`num ${isObfuscated ? "muted" : ""}`}>
                {isObfuscated ? "-" : renderVal(`${formatKrw(portfolio.total_invested_krw)}원`, `portfolio-total-${portfolio.portfolio_id}`)}
              </td>
              <td></td>
              <td className="num">
                {renderVal(`${formatKrw(scaleNumber(portfolio.total_eval_krw))}원`, `portfolio-total-${portfolio.portfolio_id}`)}
              </td>
              <td className={`num ${isObfuscated ? "muted" : profitTone(portfolio.total_profit_krw)}`}>
                {isObfuscated ? "-" : renderVal(`${formatSignedKrw(portfolio.total_profit_krw)}원`, `portfolio-total-${portfolio.portfolio_id}`)}
              </td>
              <td className={`num ${isObfuscated ? "muted" : profitTone(portfolio.total_return_pct)}`}>
                {isObfuscated ? "-" : renderVal(
                  portfolio.total_return_pct === null ? "-" : formatPercent(portfolio.total_return_pct),
                  `portfolio-total-${portfolio.portfolio_id}`
                )}
              </td>
              <td className="num">{formatPercent(portfolio.total_current_weight_pct)}</td>
              <td className="num" data-red-buy={redBuyAttr(portfolio.total_red_buy_krw)}>
                {renderVal(`${formatSignedKrw(scaleNumber(portfolio.total_red_buy_krw))}원`, `portfolio-total-${portfolio.portfolio_id}`)}
              </td>
              <td className="num">
                {renderVal(`${formatKrw(scaleNumber(portfolio.total_ideal_krw))}원`, `portfolio-total-${portfolio.portfolio_id}`)}
              </td>
              <td></td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  );
}
