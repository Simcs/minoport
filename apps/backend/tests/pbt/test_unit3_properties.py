"""Unit 3 Property-Based Tests (P3-01 ~ P3-06, Hypothesis)."""
from __future__ import annotations

import json
from decimal import ROUND_HALF_UP, Decimal

from hypothesis import given, settings
from hypothesis import strategies as st

from app.domain.allocation_planner import (
    MIN_UPBIT_KRW,
    apply_manual_fill_moving_avg,
    compute_monthly_allocations,
    normalize_limit_price,
    plan_monthly_investment,
    plan_rebalancing,
)
from tests.pbt.strategies import (
    st_backup_payload,
    st_deposit_krw,
    st_krx_price,
    st_planner_portfolio,
    st_upbit_price,
    st_us_price,
)

ZERO = Decimal("0")
HUNDRED = Decimal("100")


@given(holdings=st_planner_portfolio(), deposit=st_deposit_krw(), mode=st.sampled_from(["DEVIATION_ADJUSTED", "FIXED_WEIGHT"]))
@settings(max_examples=150)
def test_p3_01_monthly_investment_invariants(holdings, deposit, mode):
    """P3-01: 주문 수량 비음수·시장별 단위 준수·예산 초과 금지·잔여 현금 정합."""
    res = plan_monthly_investment(holdings, deposit, mode=mode)
    all_exec = res.auto_items + res.manual_items
    for ln in all_exec:
        assert ln.order_qty > ZERO
        if ln.market_type in ("KRX_EQUITY", "US_EQUITY", "KRX_GOLD", "FIXED_CASH"):
            assert ln.order_qty == ln.order_qty.to_integral_value()
        if ln.market_type == "UPBIT_CRYPTO":
            assert ln.estimated_amount_krw >= MIN_UPBIT_KRW
    assert res.total_buy_krw <= res.deposit_amount_krw
    assert res.estimated_residual_cash_krw == res.deposit_amount_krw - res.total_buy_krw
    assert res.estimated_residual_cash_krw >= ZERO


@given(holdings=st_planner_portfolio(), deposit=st_deposit_krw())
@settings(max_examples=150)
def test_p3_02_deviation_adjusted_reduces_l1_drift(holdings, deposit):
    """P3-02: 연속 괴리 보정 배분 적용 시 비중 L1 총 괴리가 감소하거나 유지되며 매도는 0건."""
    allocs = compute_monthly_allocations(holdings, deposit, mode="DEVIATION_ADJUSTED")
    assert all(v >= ZERO for v in allocs.values())
    assert abs(sum(allocs.values(), ZERO) - deposit) <= Decimal("0.01")

    current_total = sum((h.current_eval_krw for h in holdings), ZERO)
    if current_total > ZERO:
        l1_before = sum(
            abs((h.current_eval_krw / current_total * HUNDRED) - h.target_portfolio_weight_pct)
            for h in holdings
        )
        new_total = current_total + deposit
        l1_after = sum(
            abs(((h.current_eval_krw + allocs[h.holding_id]) / new_total * HUNDRED) - h.target_portfolio_weight_pct)
            for h in holdings
        )
        assert l1_after <= l1_before + Decimal("0.05")

    res = plan_monthly_investment(holdings, deposit, mode="DEVIATION_ADJUSTED")
    assert all(ln.side == "BUY" for ln in (res.auto_items + res.manual_items))


@given(holdings=st_planner_portfolio())
@settings(max_examples=150)
def test_p3_03_rebalancing_invariants(holdings):
    """P3-03: 보유 수량 초과 매도 금지, 이상 괴리 합계 0, auto_items SELL 우선 정렬."""
    current_total = sum((h.current_eval_krw for h in holdings), ZERO)
    if current_total > ZERO:
        ideal_sum_diff = sum(
            (current_total * (h.target_portfolio_weight_pct / HUNDRED) - h.current_eval_krw)
            for h in holdings
        )
        assert abs(ideal_sum_diff) <= Decimal("1")

    res = plan_rebalancing(holdings)
    holding_map = {h.holding_id: h for h in holdings}
    for ln in res.auto_items + res.manual_items:
        assert ln.order_qty > ZERO
        if ln.side == "SELL":
            h = holding_map[ln.holding_id]
            if h.market_type == "FIXED_CASH":
                assert ln.estimated_amount_krw <= h.current_eval_krw + Decimal("1")
            else:
                assert ln.order_qty <= h.current_quantity

    # auto_items는 SELL이 BUY보다 앞에 위치
    seen_buy = False
    for ln in res.auto_items:
        if ln.side == "BUY":
            seen_buy = True
        else:
            assert not seen_buy


@given(
    market_and_price=st.one_of(
        st.tuples(st.just("KRX_EQUITY"), st_krx_price()),
        st.tuples(st.just("US_EQUITY"), st_us_price()),
        st.tuples(st.just("UPBIT_CRYPTO"), st_upbit_price()),
        st.tuples(st.just("KRX_GOLD"), st_krx_price()),
    )
)
@settings(max_examples=150)
def test_p3_04_normalize_limit_price_idempotence(market_and_price):
    """P3-04: 호가 단위 정규화는 멱등하며 양수 반환."""
    market, price = market_and_price
    once = normalize_limit_price(price, market)
    twice = normalize_limit_price(once, market)
    assert once > ZERO
    assert once == twice


@given(
    qty=st.decimals(min_value=Decimal("10"), max_value=Decimal("1000"), places=4, allow_nan=False, allow_infinity=False),
    avg_price=st.decimals(min_value=Decimal("1000"), max_value=Decimal("500000"), places=2, allow_nan=False, allow_infinity=False),
    exec_price=st.decimals(min_value=Decimal("1000"), max_value=Decimal("500000"), places=2, allow_nan=False, allow_infinity=False),
    buy_qty=st.decimals(min_value=Decimal("1"), max_value=Decimal("500"), places=4, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=150)
def test_p3_05_manual_fill_moving_avg_invariants(qty, avg_price, exec_price, buy_qty):
    """P3-05: 이동평균법 매수/부분매도 평단가 보존/전량매도 0 초기화."""
    invested = (qty * avg_price).quantize(Decimal("0.0001"))

    # 매수
    buy_res = apply_manual_fill_moving_avg("BUY", qty, invested, buy_qty, exec_price)
    assert buy_res.new_quantity == (qty + buy_qty).quantize(Decimal("0.00000001"))
    assert buy_res.new_invested_amount_krw == (invested + buy_qty * exec_price).quantize(
        Decimal("0.0001"), rounding=ROUND_HALF_UP
    )

    # 부분 매도 (절반 매도 -> 평단가 보존)
    half = (qty / Decimal("2")).quantize(Decimal("0.0001"))
    if Decimal("0") < half < qty:
        sell_res = apply_manual_fill_moving_avg("SELL", qty, invested, half, exec_price)
        orig_avg = invested / qty
        assert abs(sell_res.new_avg_buy_price_krw - orig_avg) <= Decimal("0.02")

    # 전량 매도
    full_res = apply_manual_fill_moving_avg("SELL", qty, invested, qty, exec_price)
    assert full_res.new_quantity == ZERO
    assert full_res.new_invested_amount_krw == ZERO
    assert full_res.new_avg_buy_price_krw == ZERO


@given(data=st_backup_payload())
@settings(max_examples=100)
def test_p3_06_backup_json_roundtrip_and_no_secrets(data):
    """P3-06: JSON 백업 왕복 무손실 및 비밀키 필드/원문 비포함 불변식."""
    payload, forbidden_secrets = data
    serialized = json.dumps(payload, ensure_ascii=False)
    for forbidden_key in (
        "encrypted_app_key",
        "encrypted_app_secret",
        "encrypted_access_token",
        "encrypted_account_number",
    ):
        assert forbidden_key not in serialized
    for sec in forbidden_secrets:
        assert sec not in serialized
    parsed = json.loads(serialized)
    assert parsed == payload
