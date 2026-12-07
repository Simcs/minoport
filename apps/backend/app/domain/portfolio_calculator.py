"""순수 도메인 계산 (I/O 의존성 없음): 비중 검증, 초기 세부 비중, 시트 수치 파싱/포맷."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Literal, NamedTuple, Sequence

HUNDRED = Decimal("100.00")
CENT = Decimal("0.01")
FOUR_DP = Decimal("0.0001")
ZERO = Decimal("0")
ZERO4 = Decimal("0.0000")


class WeightCheck(NamedTuple):
    is_valid: bool
    total: Decimal
    diff: Decimal  # 100.00 - total


def validate_weights_sum_100(weights: Sequence[Decimal]) -> WeightCheck:
    """합계가 정확히 100.00 이면 (True, total, 0.00). diff = 100.00 - sum (부동소수점 오차 없음)."""
    total = sum((Decimal(w) for w in weights), Decimal("0"))
    diff = HUNDRED - total
    return WeightCheck(total == HUNDRED, total, diff if diff != 0 else Decimal("0.00"))


def _q(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _largest_remainder(amounts: Sequence[Decimal], total: Decimal) -> list[Decimal]:
    """끝전 보정이 [0,100] 을 벗어나는 극단 케이스용 Hamilton 배분 (센트 단위)."""
    cents_total = 10000
    n = len(amounts)
    if total > 0:
        exact = [a / total * cents_total for a in amounts]
    else:
        exact = [Decimal(cents_total) / n] * n
    floors = [int(x) for x in exact]
    rest = cents_total - sum(floors)
    order = sorted(range(n), key=lambda i: (exact[i] - floors[i], -i), reverse=True)
    for i in order[:rest]:
        floors[i] += 1
    return [Decimal(c) / 100 for c in floors]


def compute_initial_sub_weights(invested_amounts: Sequence[Decimal]) -> list[Decimal]:
    """종목 투자금 비례(또는 균등) 세부 비중. 합계가 항상 정확히 100.00."""
    n = len(invested_amounts)
    if n == 0:
        return []
    amounts = [Decimal(a) for a in invested_amounts]
    if any(a < 0 for a in amounts):
        raise ValueError("invested amounts must be non-negative")
    total = sum(amounts, Decimal("0"))
    if total > 0:
        head = [_q(a / total * 100) for a in amounts[:-1]]
    else:
        head = [_q(Decimal(100) / n)] * (n - 1)
    last = HUNDRED - sum(head, Decimal("0"))
    result = [*head, last]
    if last < 0 or last > 100:
        result = _largest_remainder(amounts, total)
    return [r.quantize(CENT) for r in result]


def parse_sheet_decimal(value: Any) -> Decimal:
    """시트 서식 문자열 -> Decimal. `1,000`, `(1,234)`, `-`, `12.5%`, `₩`, `원` 지원."""
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool):
        raise ValueError("invalid numeric value")
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(repr(value))
    if value is None:
        return Decimal("0")
    text = str(value).strip().replace("\u00a0", " ")
    text = text.replace("₩", "").replace("원", "").replace("%", "").replace(",", "").strip()
    if text in ("", "-", "–", "—"):
        return Decimal("0")
    negative = False
    if text.startswith("(") and text.endswith(")"):
        negative = True
        text = text[1:-1].strip()
    if text.startswith("-"):
        negative = not negative if negative else True
        text = text[1:].strip()
    if not text or not all(c.isdigit() or c == "." for c in text) or text.count(".") > 1:
        raise ValueError(f"invalid numeric value: {value!r}")
    try:
        d = Decimal(text)
    except InvalidOperation as exc:  # pragma: no cover
        raise ValueError(f"invalid numeric value: {value!r}") from exc
    return -d if negative else d


def format_sheet_decimal(d: Decimal, style: str = "plain") -> str:
    """시트 표기 생성기 (왕복 검증용). style: plain | paren | hyphen_zero."""
    if d == 0 and style == "hyphen_zero":
        return "  -  "
    body = format(abs(d), ",f")
    if d < 0:
        return f"({body})" if style == "paren" else f"-{body}"
    return body


# ---------------------------------------------------------------------------
# Unit 2: 다단계 고정소수점 포트폴리오 평가 엔진 (순수 함수, I/O 없음)
# ---------------------------------------------------------------------------


def _q2(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _q4(value: Decimal) -> Decimal:
    return value.quantize(FOUR_DP, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class HoldingEvalInput:
    holding_id: int
    asset_class_id: int
    account_id: int
    account_name: str
    account_sync_mode: str
    name: str
    ticker: str
    market_type: str
    currency: str
    sub_target_weight_pct: Decimal
    quantity: Decimal
    invested_amount_krw: Decimal
    manual_price_override: Decimal | None
    cached_quote_price: Decimal | None
    quote_status: str  # 'SUCCESS' | 'FAILED' | 'MISSING'
    quote_error: str | None
    quote_fetched_at: datetime | None


@dataclass(frozen=True)
class AssetClassEvalInput:
    asset_class_id: int
    name: str
    target_weight_pct: Decimal
    display_order: int
    holdings: tuple[HoldingEvalInput, ...]


@dataclass(frozen=True)
class PortfolioEvalInput:
    portfolio_id: int
    name: str
    display_order: int
    asset_classes: tuple[AssetClassEvalInput, ...]
    rebalance_due: bool = False
    rebalance_due_label: str | None = None
    net_contributed_krw: Decimal | None = None


@dataclass(frozen=True)
class AccountSummaryInput:
    account_id: int
    name: str
    institution_name: str
    account_type: str
    sync_mode: str
    cash_balance_krw: Decimal
    cash_balance_usd: Decimal
    last_synced_at: datetime | None
    last_sync_status: str
    last_sync_error: str | None


@dataclass(frozen=True)
class EvaluatedHolding:
    holding_id: int
    asset_class_id: int
    account_id: int
    account_name: str
    account_sync_mode: str
    name: str
    ticker: str
    market_type: str
    currency: str
    sub_target_weight_pct: Decimal
    price_source: Literal["MANUAL_OVERRIDE", "FIXED_CASH", "MARKET_QUOTE", "UNAVAILABLE"]
    applied_native_price: Decimal
    applied_price_krw: Decimal
    is_quote_stale: bool
    quote_status: str
    quote_error: str | None
    quantity: Decimal
    invested_amount_krw: Decimal
    avg_buy_price_krw: Decimal
    eval_amount_krw: Decimal
    profit_krw: Decimal
    return_pct: Decimal | None
    effective_target_weight_pct: Decimal
    current_weight_pct: Decimal
    ideal_amount_krw: Decimal
    red_buy_krw: Decimal


@dataclass(frozen=True)
class EvaluatedAssetClass:
    asset_class_id: int
    name: str
    target_weight_pct: Decimal
    invested_amount_krw: Decimal
    eval_amount_krw: Decimal
    profit_krw: Decimal
    return_pct: Decimal | None
    current_weight_pct: Decimal
    weight_diff_pct: Decimal
    ideal_amount_krw: Decimal
    red_buy_krw: Decimal
    holdings: tuple[EvaluatedHolding, ...]


@dataclass(frozen=True)
class EvaluatedPortfolio:
    portfolio_id: int
    name: str
    total_invested_krw: Decimal
    total_eval_krw: Decimal
    total_profit_krw: Decimal
    total_return_pct: Decimal | None
    total_target_weight_pct: Decimal
    total_current_weight_pct: Decimal
    total_ideal_krw: Decimal
    total_red_buy_krw: Decimal
    asset_classes: tuple[EvaluatedAssetClass, ...]
    rebalance_due: bool = False
    rebalance_due_label: str | None = None
    has_cash_flows: bool = False
    net_contributed_krw: Decimal | None = None
    net_profit_krw: Decimal | None = None
    net_return_pct: Decimal | None = None


@dataclass(frozen=True)
class EvaluatedAccountSummary:
    account_id: int
    name: str
    institution_name: str
    account_type: str
    sync_mode: str
    invested_amount_krw: Decimal
    eval_amount_krw: Decimal
    profit_krw: Decimal
    return_pct: Decimal | None
    weight_of_total_pct: Decimal
    cash_balance_krw: Decimal
    cash_balance_usd: Decimal
    holding_count: int
    last_synced_at: datetime | None
    last_sync_status: str
    last_sync_error: str | None


@dataclass(frozen=True)
class TotalDashboardSummary:
    total_invested_krw: Decimal
    total_eval_krw: Decimal
    total_profit_krw: Decimal
    total_return_pct: Decimal | None
    usd_krw_rate: Decimal
    fx_fetched_at: datetime | None
    fx_status: str
    last_account_synced_at: datetime | None
    last_quote_synced_at: datetime | None
    sync_in_progress: bool
    cooldown_remaining_seconds: int
    portfolios: tuple[EvaluatedPortfolio, ...]
    accounts: tuple[EvaluatedAccountSummary, ...]
    has_cash_flows: bool = False
    net_contributed_krw: Decimal | None = None
    net_profit_krw: Decimal | None = None
    net_return_pct: Decimal | None = None


def _resolve_price(
    item: HoldingEvalInput, usd_krw_rate: Decimal
) -> tuple[
    Literal["MANUAL_OVERRIDE", "FIXED_CASH", "MARKET_QUOTE", "UNAVAILABLE"],
    Decimal,
    Decimal,
    bool,
]:
    if item.manual_price_override is not None:
        price_source: Literal["MANUAL_OVERRIDE", "FIXED_CASH", "MARKET_QUOTE", "UNAVAILABLE"] = (
            "MANUAL_OVERRIDE"
        )
        native_price = _q4(item.manual_price_override)
    elif item.market_type == "FIXED_CASH":
        price_source = "FIXED_CASH"
        native_price = Decimal("1.0000")
    elif item.cached_quote_price is not None and item.cached_quote_price > ZERO:
        price_source = "MARKET_QUOTE"
        native_price = _q4(item.cached_quote_price)
    else:
        price_source = "UNAVAILABLE"
        native_price = ZERO4

    is_stale = (
        item.quote_status != "SUCCESS"
        and price_source != "MANUAL_OVERRIDE"
        and item.market_type != "FIXED_CASH"
    )
    price_krw = (
        _q4(native_price * usd_krw_rate) if item.currency == "USD" else native_price
    )
    return price_source, native_price, price_krw, is_stale


def _compute_eval_amount_krw(
    item: HoldingEvalInput,
    price_source: Literal["MANUAL_OVERRIDE", "FIXED_CASH", "MARKET_QUOTE", "UNAVAILABLE"],
    price_krw: Decimal,
) -> Decimal:
    if (
        price_source == "FIXED_CASH"
        and item.quantity == ZERO
        and item.invested_amount_krw > ZERO
    ):
        return _q4(item.invested_amount_krw)
    return _q4(price_krw * item.quantity)


def evaluate_holding(
    item: HoldingEvalInput,
    asset_class_target_weight_pct: Decimal,
    portfolio_total_eval_krw: Decimal,
    usd_krw_rate: Decimal,
) -> EvaluatedHolding:
    """개별 보유 종목의 단가·평가금·수익·비중·빨강매수를 계산한다."""
    price_source, native_price, price_krw, is_stale = _resolve_price(item, usd_krw_rate)
    eval_amount_krw = _compute_eval_amount_krw(item, price_source, price_krw)
    invested = _q4(item.invested_amount_krw)
    avg_buy = ZERO4 if item.quantity == ZERO else _q4(invested / item.quantity)
    profit = _q4(eval_amount_krw - invested)
    return_pct = None if invested == ZERO else _q2((profit / invested) * Decimal("100"))

    effective_weight = _q2(
        asset_class_target_weight_pct * item.sub_target_weight_pct / Decimal("100")
    )

    if portfolio_total_eval_krw <= ZERO:
        current_weight = Decimal("0.00")
        ideal_amount = ZERO4
    else:
        current_weight = _q2((eval_amount_krw / portfolio_total_eval_krw) * Decimal("100"))
        ideal_amount = _q4(portfolio_total_eval_krw * effective_weight / Decimal("100"))
    red_buy = _q4(ideal_amount - eval_amount_krw)

    return EvaluatedHolding(
        holding_id=item.holding_id,
        asset_class_id=item.asset_class_id,
        account_id=item.account_id,
        account_name=item.account_name,
        account_sync_mode=item.account_sync_mode,
        name=item.name,
        ticker=item.ticker,
        market_type=item.market_type,
        currency=item.currency,
        sub_target_weight_pct=_q2(item.sub_target_weight_pct),
        price_source=price_source,
        applied_native_price=native_price,
        applied_price_krw=price_krw,
        is_quote_stale=is_stale,
        quote_status=item.quote_status,
        quote_error=item.quote_error,
        quantity=item.quantity,
        invested_amount_krw=invested,
        avg_buy_price_krw=avg_buy,
        eval_amount_krw=eval_amount_krw,
        profit_krw=profit,
        return_pct=return_pct,
        effective_target_weight_pct=effective_weight,
        current_weight_pct=current_weight,
        ideal_amount_krw=ideal_amount,
        red_buy_krw=red_buy,
    )


def evaluate_portfolio(
    portfolio: PortfolioEvalInput, usd_krw_rate: Decimal
) -> EvaluatedPortfolio:
    """포트폴리오 내 종목 -> 자산군 소계 -> 포트폴리오 합계를 다단계로 산출한다."""
    # 1차 패스: 포트폴리오 총 평가금 산출
    total_eval_krw = ZERO4
    for ac in portfolio.asset_classes:
        for h in ac.holdings:
            ps, _, p_krw, _ = _resolve_price(h, usd_krw_rate)
            total_eval_krw += _compute_eval_amount_krw(h, ps, p_krw)
    total_eval_krw = _q4(total_eval_krw)

    evaluated_acs: list[EvaluatedAssetClass] = []
    for ac in portfolio.asset_classes:
        eval_holdings = tuple(
            evaluate_holding(
                item=h,
                asset_class_target_weight_pct=ac.target_weight_pct,
                portfolio_total_eval_krw=total_eval_krw,
                usd_krw_rate=usd_krw_rate,
            )
            for h in ac.holdings
        )
        ac_invested = _q4(sum((eh.invested_amount_krw for eh in eval_holdings), ZERO4))
        ac_eval = _q4(sum((eh.eval_amount_krw for eh in eval_holdings), ZERO4))
        ac_profit = _q4(ac_eval - ac_invested)
        ac_return = None if ac_invested == ZERO else _q2((ac_profit / ac_invested) * Decimal("100"))

        if total_eval_krw <= ZERO:
            ac_current_weight = Decimal("0.00")
            ac_ideal = ZERO4
        else:
            ac_current_weight = _q2((ac_eval / total_eval_krw) * Decimal("100"))
            ac_ideal = _q4(total_eval_krw * ac.target_weight_pct / Decimal("100"))
        ac_weight_diff = _q2(ac_current_weight - ac.target_weight_pct)
        ac_red_buy = _q4(ac_ideal - ac_eval)

        evaluated_acs.append(
            EvaluatedAssetClass(
                asset_class_id=ac.asset_class_id,
                name=ac.name,
                target_weight_pct=_q2(ac.target_weight_pct),
                invested_amount_krw=ac_invested,
                eval_amount_krw=ac_eval,
                profit_krw=ac_profit,
                return_pct=ac_return,
                current_weight_pct=ac_current_weight,
                weight_diff_pct=ac_weight_diff,
                ideal_amount_krw=ac_ideal,
                red_buy_krw=ac_red_buy,
                holdings=eval_holdings,
            )
        )

    total_invested = _q4(sum((ac.invested_amount_krw for ac in evaluated_acs), ZERO4))
    total_profit = _q4(total_eval_krw - total_invested)
    total_return = (
        None if total_invested == ZERO else _q2((total_profit / total_invested) * Decimal("100"))
    )
    total_target_weight = _q2(sum((ac.target_weight_pct for ac in evaluated_acs), Decimal("0.00")))
    total_current_weight = _q2(
        sum((ac.current_weight_pct for ac in evaluated_acs), Decimal("0.00"))
    )
    total_ideal = _q4(sum((ac.ideal_amount_krw for ac in evaluated_acs), ZERO4))
    total_red_buy = _q4(sum((ac.red_buy_krw for ac in evaluated_acs), ZERO4))

    has_cf = portfolio.net_contributed_krw is not None
    net_contrib = _q4(portfolio.net_contributed_krw) if portfolio.net_contributed_krw is not None else None
    net_profit = _q4(total_eval_krw - net_contrib) if net_contrib is not None else None
    net_return = (
        _q2((net_profit / net_contrib) * Decimal("100"))
        if net_contrib is not None and net_profit is not None and net_contrib > ZERO
        else None
    )

    return EvaluatedPortfolio(
        portfolio_id=portfolio.portfolio_id,
        name=portfolio.name,
        total_invested_krw=total_invested,
        total_eval_krw=total_eval_krw,
        total_profit_krw=total_profit,
        total_return_pct=total_return,
        total_target_weight_pct=total_target_weight,
        total_current_weight_pct=total_current_weight,
        total_ideal_krw=total_ideal,
        total_red_buy_krw=total_red_buy,
        asset_classes=tuple(evaluated_acs),
        rebalance_due=portfolio.rebalance_due,
        rebalance_due_label=portfolio.rebalance_due_label,
        has_cash_flows=has_cf,
        net_contributed_krw=net_contrib,
        net_profit_krw=net_profit,
        net_return_pct=net_return,
    )


def aggregate_total_summary(
    portfolios: Sequence[PortfolioEvalInput],
    accounts: Sequence[AccountSummaryInput],
    usd_krw_rate: Decimal,
    fx_fetched_at: datetime | None,
    fx_status: str,
    last_account_synced_at: datetime | None,
    last_quote_synced_at: datetime | None,
    sync_in_progress: bool = False,
    cooldown_remaining_seconds: int = 0,
) -> TotalDashboardSummary:
    """전체 포트폴리오 통합 요약 및 계좌별 집계(예수금 이중 합산 없음)를 생성한다."""
    eval_portfolios = tuple(evaluate_portfolio(p, usd_krw_rate) for p in portfolios)

    total_invested = _q4(sum((p.total_invested_krw for p in eval_portfolios), ZERO4))
    total_eval = _q4(sum((p.total_eval_krw for p in eval_portfolios), ZERO4))
    total_profit = _q4(total_eval - total_invested)
    total_return = (
        None if total_invested == ZERO else _q2((total_profit / total_invested) * Decimal("100"))
    )

    by_account: dict[int, list[EvaluatedHolding]] = {}
    for p in eval_portfolios:
        for ac in p.asset_classes:
            for h in ac.holdings:
                by_account.setdefault(h.account_id, []).append(h)

    eval_accounts: list[EvaluatedAccountSummary] = []
    for acc in accounts:
        items = by_account.get(acc.account_id, [])
        acc_invested = _q4(sum((i.invested_amount_krw for i in items), ZERO4))
        acc_eval = _q4(sum((i.eval_amount_krw for i in items), ZERO4))
        acc_profit = _q4(acc_eval - acc_invested)
        acc_return = (
            None if acc_invested == ZERO else _q2((acc_profit / acc_invested) * Decimal("100"))
        )
        weight_of_total = (
            Decimal("0.00")
            if total_eval <= ZERO
            else _q2((acc_eval / total_eval) * Decimal("100"))
        )
        eval_accounts.append(
            EvaluatedAccountSummary(
                account_id=acc.account_id,
                name=acc.name,
                institution_name=acc.institution_name,
                account_type=acc.account_type,
                sync_mode=acc.sync_mode,
                invested_amount_krw=acc_invested,
                eval_amount_krw=acc_eval,
                profit_krw=acc_profit,
                return_pct=acc_return,
                weight_of_total_pct=weight_of_total,
                cash_balance_krw=_q4(acc.cash_balance_krw),
                cash_balance_usd=_q4(acc.cash_balance_usd),
                holding_count=len(items),
                last_synced_at=acc.last_synced_at,
                last_sync_status=acc.last_sync_status,
                last_sync_error=acc.last_sync_error,
            )
        )

    any_cf = any(p.has_cash_flows for p in eval_portfolios)
    total_net_contrib: Decimal | None = None
    total_net_profit: Decimal | None = None
    total_net_return: Decimal | None = None
    if any_cf:
        total_net_contrib = _q4(
            sum(
                (
                    p.net_contributed_krw
                    if p.has_cash_flows and p.net_contributed_krw is not None
                    else p.total_invested_krw
                    for p in eval_portfolios
                ),
                ZERO4,
            )
        )
        total_net_profit = _q4(total_eval - total_net_contrib)
        total_net_return = (
            _q2((total_net_profit / total_net_contrib) * Decimal("100"))
            if total_net_contrib > ZERO
            else None
        )

    return TotalDashboardSummary(
        total_invested_krw=total_invested,
        total_eval_krw=total_eval,
        total_profit_krw=total_profit,
        total_return_pct=total_return,
        usd_krw_rate=_q4(usd_krw_rate),
        fx_fetched_at=fx_fetched_at,
        fx_status=fx_status,
        last_account_synced_at=last_account_synced_at,
        last_quote_synced_at=last_quote_synced_at,
        sync_in_progress=sync_in_progress,
        cooldown_remaining_seconds=cooldown_remaining_seconds,
        portfolios=eval_portfolios,
        accounts=tuple(eval_accounts),
        has_cash_flows=any_cf,
        net_contributed_krw=total_net_contrib,
        net_profit_krw=total_net_profit,
        net_return_pct=total_net_return,
    )
