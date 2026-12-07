"""PBT-07 도메인 생성기."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from hypothesis import strategies as st

from app.domain.portfolio_calculator import (
    AccountSummaryInput,
    AssetClassEvalInput,
    HoldingEvalInput,
    PortfolioEvalInput,
)

CENT = Decimal("0.01")


def secret_text_strategy(min_size: int = 1, max_size: int = 512):
    """영숫자·특수문자·유니코드를 포함한 현실적 자격증명 문자열 (서로게이트/널 제외)."""
    alphabet = st.one_of(
        st.characters(whitelist_categories=("Lu", "Ll", "Nd")),
        st.sampled_from(list("!@#$%^&*()-_=+[]{};:'\",.<>/?\\|`~ ")),
        st.characters(min_codepoint=0x00A1, max_codepoint=0xD7FF, blacklist_categories=("Cs", "Cc")),
    )
    return st.text(alphabet=alphabet, min_size=min_size, max_size=max_size)


def _cents(n: int) -> Decimal:
    return Decimal(n) / 100


@st.composite
def weight_vector_strategy(draw):
    """합계 100.00 인 정규 벡터 + 임의 편차 벡터 혼합 (모두 소수점 2자리 비음수)."""
    n = draw(st.integers(min_value=1, max_value=12))
    if draw(st.booleans()):
        # 합계 10000 센트를 n 개로 분할
        cuts = sorted(draw(st.lists(st.integers(0, 10000), min_size=n - 1, max_size=n - 1)))
        points = [0, *cuts, 10000]
        return [_cents(points[i + 1] - points[i]) for i in range(n)]
    cents = draw(st.lists(st.integers(0, 10000), min_size=n, max_size=n))
    return [_cents(c) for c in cents]


@st.composite
def holding_invested_amounts_strategy(draw):
    """0원 전체, 극소액/거액 혼합 투자금 리스트."""
    n = draw(st.integers(min_value=1, max_value=15))
    kind = draw(st.sampled_from(["zeros", "mixed", "random"]))
    if kind == "zeros":
        return [Decimal("0")] * n
    one = st.one_of(
        st.just(Decimal("0")),
        st.integers(1, 100).map(lambda x: Decimal(x) / 10000),          # 극소액
        st.integers(1, 10**12).map(lambda x: Decimal(x)),                # 거액
        st.decimals(min_value=0, max_value=10**9, places=4, allow_nan=False, allow_infinity=False),
    )
    return draw(st.lists(one, min_size=n, max_size=n))


def sheet_decimal_strategy():
    """0, 음수, 큰 원화 정수, 소수점 8자리 수량 포함 (소수 4자리 이내)."""
    return st.one_of(
        st.just(Decimal("0")),
        st.integers(-(10**13), 10**13).map(Decimal),
        st.decimals(min_value=-10**9, max_value=10**9, places=4, allow_nan=False, allow_infinity=False),
        st.integers(-10**6, 10**6).map(lambda x: Decimal(x) / 10000),
    )


def non_negative_qty_strategy():
    return st.one_of(
        st.just(Decimal("0")),
        st.decimals(min_value=0, max_value=10**6, places=8, allow_nan=False, allow_infinity=False),
    )


def positive_price_strategy():
    return st.decimals(
        min_value=Decimal("0.01"),
        max_value=Decimal("100000000"),
        places=4,
        allow_nan=False,
        allow_infinity=False,
    )


@st.composite
def holding_eval_input_strategy(draw, holding_id: int = 1, asset_class_id: int = 1, account_id: int = 1):
    currency = draw(st.sampled_from(["KRW", "USD"]))
    market_type = draw(
        st.sampled_from(
            ["KRX_EQUITY", "UPBIT_CRYPTO", "KRX_GOLD", "FIXED_CASH"]
            if currency == "KRW"
            else ["US_EQUITY"]
        )
    )
    qty = draw(non_negative_qty_strategy())
    invested = draw(
        st.one_of(
            st.just(Decimal("0")),
            st.decimals(min_value=0, max_value=10**10, places=4, allow_nan=False, allow_infinity=False),
        )
    )
    price = draw(positive_price_strategy())
    manual_override = draw(st.one_of(st.none(), positive_price_strategy()))
    return HoldingEvalInput(
        holding_id=holding_id,
        asset_class_id=asset_class_id,
        account_id=account_id,
        account_name=f"계좌{account_id}",
        account_sync_mode="FULL_AUTO",
        name=f"종목{holding_id}",
        ticker=f"T{holding_id}",
        market_type=market_type,
        currency=currency,
        sub_target_weight_pct=Decimal("100.00"),
        quantity=qty,
        invested_amount_krw=invested,
        manual_price_override=manual_override,
        cached_quote_price=price,
        quote_status="SUCCESS",
        quote_error=None,
        quote_fetched_at=datetime(2026, 12, 4, 0, 0, tzinfo=timezone.utc),
    )


@st.composite
def valid_portfolio_eval_input_strategy(draw, portfolio_id: int = 1, account_ids: tuple[int, ...] = (1, 2)):
    n_ac = draw(st.integers(min_value=1, max_value=6))
    cuts = sorted(draw(st.lists(st.integers(0, 10000), min_size=n_ac - 1, max_size=n_ac - 1)))
    points = [0, *cuts, 10000]
    ac_weights = [_cents(points[i + 1] - points[i]) for i in range(n_ac)]

    ac_list: list[AssetClassEvalInput] = []
    hid = 1
    for idx, w in enumerate(ac_weights):
        n_h = draw(st.integers(min_value=1, max_value=3))
        h_cuts = sorted(draw(st.lists(st.integers(0, 10000), min_size=n_h - 1, max_size=n_h - 1)))
        h_pts = [0, *h_cuts, 10000]
        h_weights = [_cents(h_pts[j + 1] - h_pts[j]) for j in range(n_h)]
        holdings: list[HoldingEvalInput] = []
        for j, hw in enumerate(h_weights):
            acc_id = draw(st.sampled_from(account_ids))
            base_h = draw(holding_eval_input_strategy(holding_id=hid, asset_class_id=idx + 1, account_id=acc_id))
            holdings.append(
                HoldingEvalInput(
                    **{**base_h.__dict__, "sub_target_weight_pct": hw}
                )
            )
            hid += 1
        ac_list.append(
            AssetClassEvalInput(
                asset_class_id=idx + 1,
                name=f"자산군{idx + 1}",
                target_weight_pct=w,
                display_order=idx,
                holdings=tuple(holdings),
            )
        )

    return PortfolioEvalInput(
        portfolio_id=portfolio_id,
        name=f"포트폴리오{portfolio_id}",
        display_order=portfolio_id,
        asset_classes=tuple(ac_list),
    )


@st.composite
def multi_portfolio_summary_strategy(draw):
    account_ids = (1, 2, 3)
    n_p = draw(st.integers(min_value=1, max_value=3))
    portfolios = [
        draw(valid_portfolio_eval_input_strategy(portfolio_id=i + 1, account_ids=account_ids))
        for i in range(n_p)
    ]
    accounts = [
        AccountSummaryInput(
            account_id=aid,
            name=f"계좌{aid}",
            institution_name="증권사",
            account_type="BROKERAGE",
            sync_mode="FULL_AUTO",
            cash_balance_krw=draw(
                st.decimals(min_value=0, max_value=10**8, places=4, allow_nan=False, allow_infinity=False)
            ),
            cash_balance_usd=draw(
                st.decimals(min_value=0, max_value=10**5, places=4, allow_nan=False, allow_infinity=False)
            ),
            last_synced_at=None,
            last_sync_status="SUCCESS",
            last_sync_error=None,
        )
        for aid in account_ids
    ]
    fx_rate = draw(
        st.decimals(min_value=Decimal("900"), max_value=Decimal("2000"), places=4, allow_nan=False, allow_infinity=False)
    )
    return portfolios, accounts, fx_rate


def utc_datetime_strategy():
    """서머타임 전환 전후, 주말, 경계 시각을 포함한 UTC datetime 생성기."""
    base = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
    return st.integers(min_value=0, max_value=365 * 24 * 60).map(
        lambda mins: base + timedelta(minutes=mins)
    )


# ---------------------------------------------------------------------------
# Unit 3 도메인 전략 (PBT-07)
# ---------------------------------------------------------------------------


def st_krx_price():
    return st.decimals(
        min_value=Decimal("500"), max_value=Decimal("2000000"), places=0,
        allow_nan=False, allow_infinity=False,
    )


def st_us_price():
    return st.decimals(
        min_value=Decimal("1.00"), max_value=Decimal("2000.00"), places=2,
        allow_nan=False, allow_infinity=False,
    )


def st_upbit_price():
    return st.decimals(
        min_value=Decimal("100.0"), max_value=Decimal("150000000.0"), places=1,
        allow_nan=False, allow_infinity=False,
    )


def st_deposit_krw():
    return st.one_of(
        st.sampled_from([Decimal("1"), Decimal("1000"), Decimal("4999"), Decimal("5000"), Decimal("10000")]),
        st.decimals(
            min_value=Decimal("10000"), max_value=Decimal("100000000"), places=0,
            allow_nan=False, allow_infinity=False,
        ),
    )


@st.composite
def st_planner_portfolio(draw):
    """합계 100.00% 비중, 양수 단가, 비음수 평가금/수량, 혼합 market_type & sync_mode를 가진 PlannerHoldingInput 리스트."""
    from app.domain.allocation_planner import PlannerHoldingInput

    n = draw(st.integers(min_value=1, max_value=8))
    cuts = sorted(draw(st.lists(st.integers(0, 10000), min_size=n - 1, max_size=n - 1)))
    points = [0, *cuts, 10000]
    weights = [_cents(points[i + 1] - points[i]) for i in range(n)]
    fx_rate = Decimal("1350")
    markets = ("KRX_EQUITY", "US_EQUITY", "UPBIT_CRYPTO", "KRX_GOLD", "FIXED_CASH")
    sync_modes = ("FULL_AUTO", "SYNC_ONLY", "MANUAL")

    holdings = []
    for i, w in enumerate(weights):
        mkt = draw(st.sampled_from(markets))
        sync = draw(st.sampled_from(sync_modes))
        if mkt == "FIXED_CASH":
            currency = "KRW"
            price_native = Decimal("1")
            price_krw = Decimal("1")
            qty = draw(st.decimals(min_value=0, max_value=5000000, places=0, allow_nan=False, allow_infinity=False))
            eval_krw = qty
        elif mkt == "US_EQUITY":
            currency = "USD"
            price_native = draw(st_us_price())
            price_krw = (price_native * fx_rate).quantize(Decimal("0.0001"))
            qty = draw(st.decimals(min_value=0, max_value=500, places=0, allow_nan=False, allow_infinity=False))
            eval_krw = (qty * price_krw).quantize(Decimal("0.0001"))
        elif mkt == "UPBIT_CRYPTO":
            currency = "KRW"
            price_native = draw(st_upbit_price())
            price_krw = price_native
            qty = draw(st.decimals(min_value=0, max_value=10, places=8, allow_nan=False, allow_infinity=False))
            eval_krw = (qty * price_krw).quantize(Decimal("0.0001"))
        else:
            currency = "KRW"
            price_native = draw(st_krx_price())
            price_krw = price_native
            qty = draw(st.decimals(min_value=0, max_value=1000, places=0, allow_nan=False, allow_infinity=False))
            eval_krw = (qty * price_krw).quantize(Decimal("0.0001"))

        holdings.append(
            PlannerHoldingInput(
                holding_id=i + 1,
                account_id=(i % 3) + 1,
                account_name=f"계좌{(i % 3) + 1}",
                sync_mode=sync,
                asset_class_id=i + 1,
                asset_class_name=f"자산군{i + 1}",
                holding_name=f"종목{i + 1}",
                ticker=f"T{i + 1:04d}",
                market_type=mkt,
                currency=currency,
                target_portfolio_weight_pct=w,
                current_quantity=qty,
                current_eval_krw=eval_krw,
                current_price_krw=price_krw,
                current_price_native=price_native,
            )
        )
    return holdings


@st.composite
def st_backup_payload(draw):
    """구조화된 JSON 백업 페이로드 + 절대 노출되면 안 되는 더미 시크릿 생성기."""
    secret_app_key = draw(st.text(min_size=12, max_size=24, alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"))
    secret_app_secret = draw(st.text(min_size=12, max_size=24, alphabet="abcdefghijklmnopqrstuvwxyz0123456789"))
    secret_acc_no = draw(st.from_regex(r"[1-9][0-9]{9}", fullmatch=True))
    amount = draw(
        st.decimals(min_value=Decimal("0"), max_value=Decimal("100000000"), places=4, allow_nan=False, allow_infinity=False)
    )
    payload = {
        "schema_version": "1.0",
        "exported_at": "2026-12-04T00:00:00+00:00",
        "portfolios": [
            {
                "id": 1,
                "name": "메인포트",
                "rebalance_month": 12,
                "rebalance_day": 15,
                "display_order": 0,
                "is_active": True,
                "asset_classes": [
                    {
                        "id": 1,
                        "name": "해외지수",
                        "target_weight_pct": "100.00",
                        "display_order": 0,
                        "holdings": [
                            {
                                "id": 1,
                                "account_id": 1,
                                "name": "S&P500",
                                "ticker": "SPY",
                                "market_type": "US_EQUITY",
                                "sub_exchange": "NYSE",
                                "currency": "USD",
                                "sub_target_weight_pct": "100.00",
                                "quantity": "10.00000000",
                                "invested_amount_krw": str(amount),
                                "avg_buy_price_krw": "500000.0000",
                                "manual_price_override": None,
                                "is_active": True,
                            }
                        ],
                    }
                ],
            }
        ],
        "accounts": [
            {
                "id": 1,
                "name": "KIS위탁",
                "institution_name": "한국투자증권",
                "account_type": "BROKERAGE",
                "sync_mode": "FULL_AUTO",
                "credential_id": 1,
                "account_number_masked": "****" + secret_acc_no[-4:],
                "cash_balance_krw": str(amount),
                "cash_balance_usd": "0.0000",
                "is_active": True,
            }
        ],
        "credentials_metadata": [
            {
                "id": 1,
                "provider": "KIS_REAL",
                "label": "KIS실전",
                "masked_app_key": secret_app_key[:4] + "****",
                "last_verify_status": "SUCCESS",
            }
        ],
        "trade_batches": [],
        "monthly_snapshots": [],
    }
    forbidden_secrets = (secret_app_key, secret_app_secret, secret_acc_no)
    return payload, forbidden_secrets
