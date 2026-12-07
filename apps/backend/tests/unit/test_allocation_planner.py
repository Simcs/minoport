"""Unit 3 순수 도메인 계산기(AllocationPlanner) 단위 테스트."""
from __future__ import annotations

from decimal import Decimal

import pytest

from app.domain.allocation_planner import (
    PlannerHoldingInput,
    apply_manual_fill_moving_avg,
    normalize_limit_price,
    plan_monthly_investment,
    plan_rebalancing,
    quantize_order_quantity,
)


def _holding(
    hid: int,
    *,
    sync_mode: str = "FULL_AUTO",
    market_type: str = "KRX_EQUITY",
    currency: str = "KRW",
    weight: str = "50.00",
    qty: str = "10",
    price_native: str = "70000",
    price_krw: str = "70000",
    eval_krw: str | None = None,
) -> PlannerHoldingInput:
    q = Decimal(qty)
    pk = Decimal(price_krw)
    ev = Decimal(eval_krw) if eval_krw is not None else q * pk
    return PlannerHoldingInput(
        holding_id=hid,
        account_id=1,
        account_name="테스트계좌",
        sync_mode=sync_mode,  # type: ignore[arg-type]
        asset_class_id=hid,
        asset_class_name=f"자산군{hid}",
        holding_name=f"종목{hid}",
        ticker=f"T{hid}",
        market_type=market_type,  # type: ignore[arg-type]
        currency=currency,  # type: ignore[arg-type]
        target_portfolio_weight_pct=Decimal(weight),
        current_quantity=q,
        current_eval_krw=ev,
        current_price_krw=pk,
        current_price_native=Decimal(price_native),
    )


def test_krx_and_upbit_tick_normalization():
    assert normalize_limit_price(Decimal("1234.4"), "KRX_EQUITY") == Decimal("1234")
    assert normalize_limit_price(Decimal("71230"), "KRX_EQUITY") == Decimal("71200")
    assert normalize_limit_price(Decimal("512340"), "KRX_EQUITY") == Decimal("512000")
    assert normalize_limit_price(Decimal("123.456"), "US_EQUITY") == Decimal("123.46")
    assert normalize_limit_price(Decimal("95123400"), "UPBIT_CRYPTO") == Decimal("95123000")
    assert normalize_limit_price(Decimal("105100"), "KRX_GOLD") == Decimal("105100")


def test_upbit_min_order_and_skipped():
    qty, est, reason = quantize_order_quantity(
        Decimal("4900"), Decimal("100000000"), "UPBIT_CRYPTO", "BUY"
    )
    assert qty == Decimal("0")
    assert est == Decimal("0")
    assert "5,000원" in (reason or "")

    qty2, est2, reason2 = quantize_order_quantity(
        Decimal("50000"), Decimal("100000000"), "UPBIT_CRYPTO", "BUY"
    )
    assert qty2 == Decimal("0.00050000")
    assert est2 == Decimal("50000.0000")
    assert reason2 is None


def test_monthly_investment_deviation_adjusted_vs_fixed():
    h1 = _holding(1, weight="50.00", qty="20", price_native="50000", price_krw="50000")  # 1,000,000
    h2 = _holding(2, weight="50.00", qty="0", price_native="50000", price_krw="50000")   # 0
    res_dev = plan_monthly_investment([h1, h2], Decimal("1000000"), mode="DEVIATION_ADJUSTED")
    # h2만 부족하므로 전액 h2에 배분
    assert len(res_dev.auto_items) == 1
    assert res_dev.auto_items[0].holding_id == 2
    assert res_dev.auto_items[0].order_qty == Decimal("20")

    res_fix = plan_monthly_investment([h1, h2], Decimal("1000000"), mode="FIXED_WEIGHT")
    assert len(res_fix.auto_items) == 2
    assert all(x.order_qty == Decimal("10") for x in res_fix.auto_items)


def test_fixed_cash_and_sync_only_go_to_manual_guide():
    h_auto = _holding(1, sync_mode="FULL_AUTO", market_type="KRX_EQUITY", weight="50.00")
    h_cash = _holding(
        2, sync_mode="FULL_AUTO", market_type="FIXED_CASH", weight="50.00",
        qty="100000", price_native="1", price_krw="1",
    )
    res = plan_monthly_investment([h_auto, h_cash], Decimal("500000"), mode="FIXED_WEIGHT")
    assert len(res.auto_items) == 1
    assert len(res.manual_items) == 1
    assert res.manual_items[0].channel == "MANUAL_GUIDE"


def test_rebalancing_sell_first_and_no_action_needed():
    h1 = _holding(1, weight="50.00", qty="100", price_native="10000", price_krw="10000")
    h2 = _holding(2, weight="50.00", qty="100", price_native="10000", price_krw="10000")
    res_balanced = plan_rebalancing([h1, h2])
    assert res_balanced.no_action_needed is True

    h3 = _holding(1, weight="50.00", qty="150", price_native="10000", price_krw="10000")
    h4 = _holding(2, weight="50.00", qty="50", price_native="10000", price_krw="10000")
    res = plan_rebalancing([h3, h4])
    assert res.no_action_needed is False
    assert res.auto_items[0].side == "SELL"
    assert res.auto_items[1].side == "BUY"


def test_apply_manual_fill_moving_avg_and_oversell_block():
    buy_res = apply_manual_fill_moving_avg(
        "BUY", Decimal("10"), Decimal("100000"), Decimal("10"), Decimal("12000")
    )
    assert buy_res.new_quantity == Decimal("20")
    assert buy_res.new_invested_amount_krw == Decimal("220000.0000")
    assert buy_res.new_avg_buy_price_krw == Decimal("11000.0000")

    sell_res = apply_manual_fill_moving_avg(
        "SELL", Decimal("20"), Decimal("220000"), Decimal("5"), Decimal("15000")
    )
    assert sell_res.new_quantity == Decimal("15")
    assert sell_res.new_invested_amount_krw == Decimal("165000.0000")

    with pytest.raises(ValueError):
        apply_manual_fill_moving_avg("SELL", Decimal("10"), Decimal("100000"), Decimal("11"), Decimal("10000"))
