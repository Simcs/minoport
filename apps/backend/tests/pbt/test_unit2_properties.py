"""Unit 2 Property-Based Tests (P2-01 ~ P2-05, Hypothesis)."""
from decimal import Decimal
from zoneinfo import ZoneInfo

from hypothesis import given, settings, strategies as st

from app.core.market_hours import is_krx_regular_open, is_us_regular_open
from app.domain.portfolio_calculator import (
    aggregate_total_summary,
    evaluate_holding,
    evaluate_portfolio,
)
from tests.pbt.strategies import (
    holding_eval_input_strategy,
    multi_portfolio_summary_strategy,
    utc_datetime_strategy,
    valid_portfolio_eval_input_strategy,
)


@given(
    item=holding_eval_input_strategy(),
    fx_rate=st.decimals(min_value=Decimal("900"), max_value=Decimal("2000"), places=4, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=200)
def test_p2_01_evaluate_holding_invariants(item, fx_rate):
    """P2-01: 평가금 비음수, 손익 항등식, 수량0/투자금0 0나누기 안전성."""
    ev = evaluate_holding(
        item,
        asset_class_target_weight_pct=Decimal("50.00"),
        portfolio_total_eval_krw=Decimal("1000000"),
        usd_krw_rate=fx_rate,
    )
    assert ev.eval_amount_krw >= 0
    assert ev.profit_krw == (ev.eval_amount_krw - ev.invested_amount_krw).quantize(Decimal("0.0001"))
    if item.quantity == 0:
        assert ev.avg_buy_price_krw == Decimal("0.0000")
        if item.market_type != "FIXED_CASH" or item.invested_amount_krw == 0:
            assert ev.eval_amount_krw == Decimal("0.0000")
    if item.invested_amount_krw == 0:
        assert ev.return_pct is None


@given(
    portfolio=valid_portfolio_eval_input_strategy(),
    fx_rate=st.decimals(min_value=Decimal("900"), max_value=Decimal("2000"), places=4, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=200)
def test_p2_02_portfolio_weight_sum_invariant(portfolio, fx_rate):
    """P2-02: 총 평가금 > 0 이면 자산군 current_weight_pct 합계는 100.00% ± 0.05%."""
    ev = evaluate_portfolio(portfolio, fx_rate)
    for ac in ev.asset_classes:
        assert Decimal("0.00") <= ac.current_weight_pct <= Decimal("100.00")
    if ev.total_eval_krw > 0:
        weight_sum = sum((ac.current_weight_pct for ac in ev.asset_classes), Decimal("0.00"))
        assert abs(weight_sum - Decimal("100.00")) <= Decimal("0.05")


@given(
    portfolio=valid_portfolio_eval_input_strategy(),
    fx_rate=st.decimals(min_value=Decimal("900"), max_value=Decimal("2000"), places=4, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=200)
def test_p2_03_red_buy_conservation_invariant(portfolio, fx_rate):
    """P2-03: 세팅비중 합 100%이면 자산군 ideal_amount_krw 합 ≈ total_eval_krw, 빨강매수 합 ≈ 0."""
    ev = evaluate_portfolio(portfolio, fx_rate)
    assert abs(ev.total_ideal_krw - ev.total_eval_krw) <= Decimal("1.00")
    assert abs(ev.total_red_buy_krw) <= Decimal("1.00")


@given(data=multi_portfolio_summary_strategy())
@settings(max_examples=150)
def test_p2_04_multi_portfolio_and_account_aggregation_invariant(data):
    """P2-04: 다중 포트폴리오·계좌 합산 보존 및 계좌 예수금 이중합산 없음."""
    portfolios, accounts, fx_rate = data
    summary = aggregate_total_summary(
        portfolios,
        accounts,
        usd_krw_rate=fx_rate,
        fx_fetched_at=None,
        fx_status="SUCCESS",
        last_account_synced_at=None,
        last_quote_synced_at=None,
    )
    assert summary.total_eval_krw == sum((p.total_eval_krw for p in summary.portfolios), Decimal("0.0000"))
    assert summary.total_invested_krw == sum((p.total_invested_krw for p in summary.portfolios), Decimal("0.0000"))
    assert sum((a.eval_amount_krw for a in summary.accounts), Decimal("0.0000")) == summary.total_eval_krw
    if summary.total_eval_krw > 0:
        acc_w = sum((a.weight_of_total_pct for a in summary.accounts), Decimal("0.00"))
        assert abs(acc_w - Decimal("100.00")) <= Decimal("0.05")


@given(dt=utc_datetime_strategy())
@settings(max_examples=300)
def test_p2_05_market_hours_weekend_and_determinism(dt):
    """P2-05: 현지 시간 주말에는 항상 False, 결정론적 동작."""
    seoul_wd = dt.astimezone(ZoneInfo("Asia/Seoul")).weekday()
    ny_wd = dt.astimezone(ZoneInfo("America/New_York")).weekday()
    krx_open = is_krx_regular_open(dt)
    us_open = is_us_regular_open(dt)
    assert krx_open == is_krx_regular_open(dt)
    assert us_open == is_us_regular_open(dt)
    if seoul_wd >= 5:
        assert krx_open is False
    if ny_wd >= 5:
        assert us_open is False
