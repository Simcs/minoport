"""PortfolioCalculator Unit 2 다단계 평가 엔진 단위 테스트."""
from datetime import datetime, timezone
from decimal import Decimal

from app.domain.portfolio_calculator import (
    AccountSummaryInput,
    AssetClassEvalInput,
    HoldingEvalInput,
    PortfolioEvalInput,
    aggregate_total_summary,
    evaluate_holding,
    evaluate_portfolio,
)


def _holding(**overrides) -> HoldingEvalInput:
    base = dict(
        holding_id=1,
        asset_class_id=10,
        account_id=100,
        account_name="위탁계좌",
        account_sync_mode="FULL_AUTO",
        name="삼성전자",
        ticker="005930",
        market_type="KRX_EQUITY",
        currency="KRW",
        sub_target_weight_pct=Decimal("100.00"),
        quantity=Decimal("10"),
        invested_amount_krw=Decimal("600000"),
        manual_price_override=None,
        cached_quote_price=Decimal("70000"),
        quote_status="SUCCESS",
        quote_error=None,
        quote_fetched_at=datetime(2026, 12, 4, 1, 0, tzinfo=timezone.utc),
    )
    base.update(overrides)
    return HoldingEvalInput(**base)


def test_fixed_cash_and_zero_division_safety():
    # FIXED_CASH 기본 단가 1.0000
    h_cash = _holding(
        market_type="FIXED_CASH",
        quantity=Decimal("1000000"),
        invested_amount_krw=Decimal("1000000"),
        cached_quote_price=None,
        quote_status="MISSING",
    )
    ev = evaluate_holding(
        h_cash,
        asset_class_target_weight_pct=Decimal("20.00"),
        portfolio_total_eval_krw=Decimal("1000000"),
        usd_krw_rate=Decimal("1350.0000"),
    )
    assert ev.price_source == "FIXED_CASH"
    assert ev.is_quote_stale is False
    assert ev.eval_amount_krw == Decimal("1000000.0000")
    assert ev.return_pct == Decimal("0.00")

    # 수량 0 & 투자금 0 -> 0 나누기 안전
    h_zero = _holding(quantity=Decimal("0"), invested_amount_krw=Decimal("0"))
    ev_zero = evaluate_holding(
        h_zero,
        asset_class_target_weight_pct=Decimal("50.00"),
        portfolio_total_eval_krw=Decimal("0"),
        usd_krw_rate=Decimal("1350.0000"),
    )
    assert ev_zero.avg_buy_price_krw == Decimal("0.0000")
    assert ev_zero.eval_amount_krw == Decimal("0.0000")
    assert ev_zero.return_pct is None
    assert ev_zero.current_weight_pct == Decimal("0.00")


def test_usd_conversion_and_manual_price_override_priority():
    h_usd = _holding(
        ticker="MSFT",
        market_type="US_EQUITY",
        currency="USD",
        quantity=Decimal("2"),
        invested_amount_krw=Decimal("1000000"),
        cached_quote_price=Decimal("400.0000"),
        manual_price_override=Decimal("450.0000"),
        quote_status="FAILED",
    )
    ev = evaluate_holding(
        h_usd,
        asset_class_target_weight_pct=Decimal("100.00"),
        portfolio_total_eval_krw=Decimal("1260000"),
        usd_krw_rate=Decimal("1400.0000"),
    )
    assert ev.price_source == "MANUAL_OVERRIDE"
    assert ev.is_quote_stale is False  # 수동가 적용 시 stale 아님
    assert ev.applied_native_price == Decimal("450.0000")
    assert ev.applied_price_krw == Decimal("630000.0000")
    assert ev.eval_amount_krw == Decimal("1260000.0000")
    assert ev.profit_krw == Decimal("260000.0000")
    assert ev.return_pct == Decimal("26.00")


def test_account_cash_not_double_counted():
    h1 = _holding(holding_id=1, account_id=1, quantity=Decimal("10"), cached_quote_price=Decimal("10000"), invested_amount_krw=Decimal("90000"))
    h2 = _holding(holding_id=2, account_id=2, ticker="KRW-BTC", market_type="UPBIT_CRYPTO", quantity=Decimal("1"), cached_quote_price=Decimal("300000"), invested_amount_krw=Decimal("250000"))
    p = PortfolioEvalInput(
        portfolio_id=1,
        name="메인",
        display_order=0,
        asset_classes=(
            AssetClassEvalInput(10, "주식", Decimal("50.00"), 0, (h1,)),
            AssetClassEvalInput(20, "코인", Decimal("50.00"), 1, (h2,)),
        ),
    )
    accs = (
        AccountSummaryInput(1, "계좌1", "한투", "BROKERAGE", "FULL_AUTO", Decimal("500000"), Decimal("100"), None, "SUCCESS", None),
        AccountSummaryInput(2, "계좌2", "업비트", "CRYPTO", "FULL_AUTO", Decimal("200000"), Decimal("0"), None, "SUCCESS", None),
    )
    summary = aggregate_total_summary(
        [p],
        accs,
        usd_krw_rate=Decimal("1400.0000"),
        fx_fetched_at=None,
        fx_status="SUCCESS",
        last_account_synced_at=None,
        last_quote_synced_at=None,
    )
    # 예수금(50만+20만)은 총 평가금에 이중 합산되지 않아야 함
    assert summary.total_eval_krw == Decimal("400000.0000")
    assert summary.accounts[0].eval_amount_krw == Decimal("100000.0000")
    assert summary.accounts[0].cash_balance_krw == Decimal("500000.0000")
    assert summary.accounts[0].cash_balance_usd == Decimal("100.0000")
    assert summary.accounts[1].eval_amount_krw == Decimal("300000.0000")
    # 빨강매수: 주식 이상금액 200,000 - 평가금 100,000 = +100,000
    ev_p = evaluate_portfolio(p, Decimal("1400.0000"))
    assert ev_p.asset_classes[0].red_buy_krw == Decimal("100000.0000")
    assert ev_p.asset_classes[1].red_buy_krw == Decimal("-100000.0000")
