"""순수 도메인 매매 계획 및 수동 체결 이동평균 계산기 (I/O 의존성 없음)."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal
from typing import Literal, Sequence

ZERO = Decimal("0")
ONE = Decimal("1")
HUNDRED = Decimal("100")
Q2 = Decimal("0.01")
Q4 = Decimal("0.0001")
Q8 = Decimal("0.00000001")
MIN_UPBIT_KRW = Decimal("5000")

AUTO_ELIGIBLE_MARKETS = frozenset({"KRX_EQUITY", "US_EQUITY", "UPBIT_CRYPTO"})


@dataclass(frozen=True)
class PlannerHoldingInput:
    holding_id: int
    account_id: int
    account_name: str
    sync_mode: Literal["FULL_AUTO", "SYNC_ONLY", "MANUAL"]
    asset_class_id: int
    asset_class_name: str
    holding_name: str
    ticker: str
    market_type: Literal["KRX_EQUITY", "US_EQUITY", "UPBIT_CRYPTO", "KRX_GOLD", "FIXED_CASH"]
    currency: Literal["KRW", "USD"]
    target_portfolio_weight_pct: Decimal
    current_quantity: Decimal
    current_eval_krw: Decimal
    current_price_krw: Decimal
    current_price_native: Decimal


@dataclass(frozen=True)
class PlannedOrderLine:
    holding_id: int
    account_id: int
    account_name: str
    asset_class_name: str
    holding_name: str
    ticker: str
    market_type: str
    currency: str
    channel: Literal["AUTO_API", "MANUAL_GUIDE"]
    side: Literal["BUY", "SELL"]
    default_price_type: Literal["MARKET", "LIMIT"]
    target_delta_krw: Decimal
    normalized_price_native: Decimal
    normalized_price_krw: Decimal
    order_qty: Decimal
    estimated_amount_krw: Decimal
    skipped_reason: str | None
    expected_post_weight_pct: Decimal


@dataclass(frozen=True)
class PlannedTradeResult:
    batch_type: Literal["MONTHLY_BUY", "REBALANCE"]
    allocation_mode: Literal["FIXED_WEIGHT", "DEVIATION_ADJUSTED", "REBALANCE_TARGET"]
    deposit_amount_krw: Decimal
    current_total_eval_krw: Decimal
    projected_total_eval_krw: Decimal
    total_buy_krw: Decimal
    total_sell_krw: Decimal
    estimated_residual_cash_krw: Decimal
    auto_items: tuple[PlannedOrderLine, ...]
    manual_items: tuple[PlannedOrderLine, ...]
    skipped_items: tuple[PlannedOrderLine, ...]
    no_action_needed: bool = False


@dataclass(frozen=True)
class ManualFillResult:
    new_quantity: Decimal
    new_invested_amount_krw: Decimal
    new_avg_buy_price_krw: Decimal


def _krx_tick(price: Decimal) -> Decimal:
    if price < Decimal("2000"):
        return Decimal("1")
    if price < Decimal("5000"):
        return Decimal("5")
    if price < Decimal("20000"):
        return Decimal("10")
    if price < Decimal("50000"):
        return Decimal("50")
    if price < Decimal("200000"):
        return Decimal("100")
    if price < Decimal("500000"):
        return Decimal("500")
    return Decimal("1000")


def _upbit_tick(price: Decimal) -> Decimal:
    if price >= Decimal("2000000"):
        return Decimal("1000")
    if price >= Decimal("1000000"):
        return Decimal("500")
    if price >= Decimal("500000"):
        return Decimal("100")
    if price >= Decimal("100000"):
        return Decimal("50")
    if price >= Decimal("10000"):
        return Decimal("10")
    if price >= Decimal("1000"):
        return Decimal("1")
    return Decimal("0.1")


def _round_to_tick(price: Decimal, tick: Decimal) -> Decimal:
    rounded = (price / tick).quantize(ONE, rounding=ROUND_HALF_UP) * tick
    return tick if rounded <= ZERO else rounded


def normalize_limit_price(price: Decimal, market_type: str) -> Decimal:
    """시장별 호가 단위에 맞춰 지정가 단가를 정규화한다."""
    if market_type == "FIXED_CASH":
        return ONE
    if price <= ZERO:
        return ZERO
    if market_type == "KRX_EQUITY":
        return _round_to_tick(price, _krx_tick(price))
    if market_type == "US_EQUITY":
        rounded = price.quantize(Q2, rounding=ROUND_HALF_UP)
        return Q2 if rounded <= ZERO else rounded
    if market_type == "UPBIT_CRYPTO":
        return _round_to_tick(price, _upbit_tick(price))
    if market_type == "KRX_GOLD":
        return _round_to_tick(price, Decimal("10"))
    return price.quantize(Q4, rounding=ROUND_HALF_UP)


def resolve_channel_and_price_type(
    sync_mode: str, market_type: str
) -> tuple[Literal["AUTO_API", "MANUAL_GUIDE"], Literal["MARKET", "LIMIT"]]:
    """계좌 연동 모드 및 시장 유형에 따라 자동/수동 채널과 기본 호가 방식을 결정한다."""
    channel: Literal["AUTO_API", "MANUAL_GUIDE"] = (
        "AUTO_API"
        if sync_mode == "FULL_AUTO" and market_type in AUTO_ELIGIBLE_MARKETS
        else "MANUAL_GUIDE"
    )
    price_type: Literal["MARKET", "LIMIT"] = (
        "MARKET" if market_type == "UPBIT_CRYPTO" else "LIMIT"
    )
    return channel, price_type


def quantize_order_quantity(
    target_krw: Decimal,
    unit_price_krw: Decimal,
    market_type: str,
    side: Literal["BUY", "SELL"],
    current_quantity: Decimal = ZERO,
    current_eval_krw: Decimal = ZERO,
) -> tuple[Decimal, Decimal, str | None]:
    """목표 금액과 원화 단가로 최소 주문 단위를 반영한 수량·예상금액·스킵사유를 산출한다."""
    if target_krw <= ZERO:
        return ZERO, ZERO, "목표 금액 없음"

    if market_type == "FIXED_CASH":
        qty = target_krw.quantize(ONE, rounding=ROUND_DOWN)
        if side == "SELL":
            max_cash = current_eval_krw.quantize(ONE, rounding=ROUND_DOWN)
            qty = min(qty, max_cash)
        if qty <= ZERO:
            return ZERO, ZERO, "현금 주문 금액 미달"
        return qty, qty, None

    if unit_price_krw <= ZERO:
        return ZERO, ZERO, "현재가 정보 없음"

    if market_type in ("KRX_EQUITY", "US_EQUITY", "KRX_GOLD"):
        qty = (target_krw / unit_price_krw).quantize(ONE, rounding=ROUND_DOWN)
        if side == "SELL":
            qty = min(qty, current_quantity.quantize(ONE, rounding=ROUND_DOWN))
        if qty <= ZERO:
            reason = "1g 단가 미달" if market_type == "KRX_GOLD" else "1주 단가 미달"
            return ZERO, ZERO, reason
        est = (qty * unit_price_krw).quantize(Q4, rounding=ROUND_HALF_UP)
        return qty, est, None

    if market_type == "UPBIT_CRYPTO":
        if target_krw < MIN_UPBIT_KRW:
            return ZERO, ZERO, "최소 주문금액(5,000원) 미달"
        qty = (target_krw / unit_price_krw).quantize(Q8, rounding=ROUND_DOWN)
        if side == "SELL":
            qty = min(qty, current_quantity.quantize(Q8, rounding=ROUND_DOWN))
        est = (qty * unit_price_krw).quantize(Q4, rounding=ROUND_HALF_UP)
        if qty <= ZERO or est < MIN_UPBIT_KRW:
            return ZERO, ZERO, "최소 주문금액(5,000원) 미달"
        return qty, est, None

    return ZERO, ZERO, "지원하지 않는 시장 유형"


def _effective_prices(
    h: PlannerHoldingInput, price_type: Literal["MARKET", "LIMIT"]
) -> tuple[Decimal, Decimal]:
    """호가 방식을 반영한 (원통화 정규화 단가, 원화 환산 단가)를 반환한다."""
    if h.market_type == "FIXED_CASH":
        return ONE, ONE
    if h.current_price_krw <= ZERO or h.current_price_native <= ZERO:
        return ZERO, ZERO
    if price_type == "MARKET":
        return h.current_price_native.quantize(Q4, rounding=ROUND_HALF_UP), h.current_price_krw.quantize(Q4, rounding=ROUND_HALF_UP)
    norm_native = normalize_limit_price(h.current_price_native, h.market_type)
    if h.currency == "KRW":
        return norm_native, norm_native
    # USD 종목: 호가 정규화된 달러 단가에 환율 비율 재적용
    fx_ratio = h.current_price_krw / h.current_price_native
    norm_krw = (norm_native * fx_ratio).quantize(Q4, rounding=ROUND_HALF_UP)
    return norm_native, norm_krw


def _build_line(
    h: PlannerHoldingInput,
    side: Literal["BUY", "SELL"],
    target_delta_krw: Decimal,
    projected_total_eval: Decimal,
    signed_eval_delta: Decimal = ZERO,
) -> PlannedOrderLine:
    channel, price_type = resolve_channel_and_price_type(h.sync_mode, h.market_type)
    norm_native, norm_krw = _effective_prices(h, price_type)
    qty, est_krw, reason = quantize_order_quantity(
        target_krw=target_delta_krw,
        unit_price_krw=norm_krw,
        market_type=h.market_type,
        side=side,
        current_quantity=h.current_quantity,
        current_eval_krw=h.current_eval_krw,
    )
    post_eval = h.current_eval_krw + (est_krw if side == "BUY" else -est_krw)
    if post_eval < ZERO:
        post_eval = ZERO
    post_weight = (
        (post_eval / projected_total_eval * HUNDRED).quantize(Q2, rounding=ROUND_HALF_UP)
        if projected_total_eval > ZERO
        else Decimal("0.00")
    )
    return PlannedOrderLine(
        holding_id=h.holding_id,
        account_id=h.account_id,
        account_name=h.account_name,
        asset_class_name=h.asset_class_name,
        holding_name=h.holding_name,
        ticker=h.ticker,
        market_type=h.market_type,
        currency=h.currency,
        channel=channel,
        side=side,
        default_price_type=price_type,
        target_delta_krw=target_delta_krw.quantize(Q4, rounding=ROUND_HALF_UP),
        normalized_price_native=norm_native,
        normalized_price_krw=norm_krw,
        order_qty=qty,
        estimated_amount_krw=est_krw,
        skipped_reason=reason,
        expected_post_weight_pct=post_weight,
    )


def compute_monthly_allocations(
    holdings: Sequence[PlannerHoldingInput],
    deposit_amount_krw: Decimal,
    mode: Literal["DEVIATION_ADJUSTED", "FIXED_WEIGHT"] = "DEVIATION_ADJUSTED",
) -> dict[int, Decimal]:
    """여유금 배분 매수의 종목별 이상적 배분 금액(KRW)을 산출한다."""
    if deposit_amount_krw <= ZERO:
        raise ValueError("deposit_amount_krw must be positive")
    if not holdings:
        return {}

    if mode == "FIXED_WEIGHT":
        return {
            h.holding_id: deposit_amount_krw * (h.target_portfolio_weight_pct / HUNDRED)
            for h in holdings
        }

    current_total = sum((h.current_eval_krw for h in holdings), ZERO)
    new_total = current_total + deposit_amount_krw
    gaps: dict[int, Decimal] = {}
    for h in holdings:
        ideal = new_total * (h.target_portfolio_weight_pct / HUNDRED)
        gaps[h.holding_id] = max(ZERO, ideal - h.current_eval_krw)
    total_gap = sum(gaps.values(), ZERO)
    if total_gap <= ZERO:
        return {
            h.holding_id: deposit_amount_krw * (h.target_portfolio_weight_pct / HUNDRED)
            for h in holdings
        }
    return {
        h.holding_id: deposit_amount_krw * (gaps[h.holding_id] / total_gap)
        for h in holdings
    }


def plan_monthly_investment(
    holdings: Sequence[PlannerHoldingInput],
    deposit_amount_krw: Decimal,
    mode: Literal["DEVIATION_ADJUSTED", "FIXED_WEIGHT"] = "DEVIATION_ADJUSTED",
) -> PlannedTradeResult:
    """여유금 배분 매수 계획을 산출한다."""
    if deposit_amount_krw <= ZERO:
        raise ValueError("투입 금액은 0원보다 커야 합니다.")

    current_total = sum((h.current_eval_krw for h in holdings), ZERO)
    allocs = compute_monthly_allocations(holdings, deposit_amount_krw, mode)

    # 1차 패스로 실제 체결 예상 총액 산출 후 예상 비중 계산
    raw_lines: list[PlannedOrderLine] = []
    for h in holdings:
        alloc = allocs.get(h.holding_id, ZERO)
        if alloc <= ZERO:
            continue
        raw_lines.append(_build_line(h, "BUY", alloc, current_total + deposit_amount_krw))

    total_buy = sum((ln.estimated_amount_krw for ln in raw_lines if ln.order_qty > ZERO), ZERO)
    projected_total = current_total + total_buy

    # projected_total 반영해 expected_post_weight_pct 재계산
    auto_items: list[PlannedOrderLine] = []
    manual_items: list[PlannedOrderLine] = []
    skipped_items: list[PlannedOrderLine] = []
    holding_map = {h.holding_id: h for h in holdings}
    for ln in raw_lines:
        h = holding_map[ln.holding_id]
        final_ln = _build_line(h, "BUY", ln.target_delta_krw, projected_total)
        if final_ln.order_qty <= ZERO:
            skipped_items.append(final_ln)
        elif final_ln.channel == "AUTO_API":
            auto_items.append(final_ln)
        else:
            manual_items.append(final_ln)

    residual = (deposit_amount_krw - total_buy).quantize(Q4, rounding=ROUND_HALF_UP)
    if residual < ZERO:
        residual = ZERO

    return PlannedTradeResult(
        batch_type="MONTHLY_BUY",
        allocation_mode=mode,
        deposit_amount_krw=deposit_amount_krw.quantize(Q4, rounding=ROUND_HALF_UP),
        current_total_eval_krw=current_total.quantize(Q4, rounding=ROUND_HALF_UP),
        projected_total_eval_krw=projected_total.quantize(Q4, rounding=ROUND_HALF_UP),
        total_buy_krw=total_buy.quantize(Q4, rounding=ROUND_HALF_UP),
        total_sell_krw=ZERO,
        estimated_residual_cash_krw=residual,
        auto_items=tuple(auto_items),
        manual_items=tuple(manual_items),
        skipped_items=tuple(skipped_items),
        no_action_needed=(len(auto_items) == 0 and len(manual_items) == 0),
    )


def plan_rebalancing(holdings: Sequence[PlannerHoldingInput]) -> PlannedTradeResult:
    """정기 리밸런싱(매도 우선) 계획을 산출한다."""
    current_total = sum((h.current_eval_krw for h in holdings), ZERO)
    if current_total <= ZERO:
        return PlannedTradeResult(
            batch_type="REBALANCE",
            allocation_mode="REBALANCE_TARGET",
            deposit_amount_krw=ZERO,
            current_total_eval_krw=ZERO,
            projected_total_eval_krw=ZERO,
            total_buy_krw=ZERO,
            total_sell_krw=ZERO,
            estimated_residual_cash_krw=ZERO,
            auto_items=(),
            manual_items=(),
            skipped_items=(),
            no_action_needed=True,
        )

    candidates: list[tuple[PlannerHoldingInput, Literal["BUY", "SELL"], Decimal]] = []
    for h in holdings:
        ideal = current_total * (h.target_portfolio_weight_pct / HUNDRED)
        diff = ideal - h.current_eval_krw
        if diff < ZERO:
            candidates.append((h, "SELL", abs(diff)))
        elif diff > ZERO:
            candidates.append((h, "BUY", diff))

    auto_items: list[PlannedOrderLine] = []
    manual_items: list[PlannedOrderLine] = []
    skipped_items: list[PlannedOrderLine] = []

    for h, side, delta in candidates:
        ln = _build_line(h, side, delta, current_total)
        if ln.order_qty <= ZERO:
            skipped_items.append(ln)
        elif ln.channel == "AUTO_API":
            auto_items.append(ln)
        else:
            manual_items.append(ln)

    # 매도 우선 정렬 (SELL -> BUY)
    auto_items.sort(key=lambda x: (0 if x.side == "SELL" else 1, x.holding_id))
    manual_items.sort(key=lambda x: (0 if x.side == "SELL" else 1, x.holding_id))

    total_sell = sum((x.estimated_amount_krw for x in auto_items + manual_items if x.side == "SELL"), ZERO)
    total_buy = sum((x.estimated_amount_krw for x in auto_items + manual_items if x.side == "BUY"), ZERO)
    residual = (total_sell - total_buy).quantize(Q4, rounding=ROUND_HALF_UP)

    return PlannedTradeResult(
        batch_type="REBALANCE",
        allocation_mode="REBALANCE_TARGET",
        deposit_amount_krw=ZERO,
        current_total_eval_krw=current_total.quantize(Q4, rounding=ROUND_HALF_UP),
        projected_total_eval_krw=current_total.quantize(Q4, rounding=ROUND_HALF_UP),
        total_buy_krw=total_buy.quantize(Q4, rounding=ROUND_HALF_UP),
        total_sell_krw=total_sell.quantize(Q4, rounding=ROUND_HALF_UP),
        estimated_residual_cash_krw=residual,
        auto_items=tuple(auto_items),
        manual_items=tuple(manual_items),
        skipped_items=tuple(skipped_items),
        no_action_needed=(len(auto_items) == 0 and len(manual_items) == 0),
    )


def apply_manual_fill_moving_avg(
    side: Literal["BUY", "SELL"],
    current_qty: Decimal,
    current_invested_krw: Decimal,
    executed_qty: Decimal,
    executed_price_krw: Decimal,
) -> ManualFillResult:
    """이동평균법 기반 수동 매매 체결 반영 순수 계산기."""
    if executed_qty <= ZERO or executed_price_krw <= ZERO:
        raise ValueError("체결 수량과 단가는 0보다 커야 합니다.")

    if side == "BUY":
        new_qty = (current_qty + executed_qty).quantize(Q8, rounding=ROUND_HALF_UP)
        new_invested = (
            current_invested_krw + (executed_qty * executed_price_krw)
        ).quantize(Q4, rounding=ROUND_HALF_UP)
        new_avg = (
            (new_invested / new_qty).quantize(Q4, rounding=ROUND_HALF_UP)
            if new_qty > ZERO
            else ZERO
        )
        return ManualFillResult(
            new_quantity=new_qty,
            new_invested_amount_krw=new_invested,
            new_avg_buy_price_krw=new_avg,
        )

    # SELL
    if executed_qty > current_qty:
        raise ValueError("보유 수량보다 많은 수량을 매도할 수 없습니다.")

    new_qty = (current_qty - executed_qty).quantize(Q8, rounding=ROUND_HALF_UP)
    if new_qty <= ZERO:
        return ManualFillResult(
            new_quantity=ZERO,
            new_invested_amount_krw=ZERO,
            new_avg_buy_price_krw=ZERO,
        )

    ratio = executed_qty / current_qty
    new_invested = (
        current_invested_krw * (ONE - ratio)
    ).quantize(Q4, rounding=ROUND_HALF_UP)
    if new_invested < ZERO:
        new_invested = ZERO
    new_avg = (new_invested / new_qty).quantize(Q4, rounding=ROUND_HALF_UP)
    return ManualFillResult(
        new_quantity=new_qty,
        new_invested_amount_krw=new_invested,
        new_avg_buy_price_krw=new_avg,
    )
