"""월별 순투자금 · 누적 투자원금 · 총 평가금 스냅샷 및 구간 수익률 서비스."""
from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import INVALID_YEAR_MONTH, SNAPSHOT_NOT_FOUND, bad_request, not_found
from app.core.market_hours import SEOUL_TZ
from app.core.security import utcnow
from app.models import MonthlySnapshot
from app.repositories.cash_flow_repo import CashFlowRepo
from app.repositories.portfolio_repo import PortfolioRepo
from app.repositories.snapshot_repo import TOTAL_KEY, SnapshotRepo
from app.schemas.snapshots import PeriodKey, PeriodReturnSummary
from app.services.dashboard_service import DashboardService

YEAR_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
ZERO = Decimal("0")
Q2 = Decimal("0.01")
Q4 = Decimal("0.0001")
HUNDRED = Decimal("100")
HALF = Decimal("0.5")

PERIOD_DEFS: list[tuple[PeriodKey, str]] = [
    ("ALL", "전체"),
    ("YTD", "올해(YTD)"),
    ("1Y", "1년"),
    ("6M", "6개월"),
    ("3M", "3개월"),
    ("1M", "1개월"),
]


@dataclass(frozen=True)
class _SeriesPoint:
    year_month: str
    eval_krw: Decimal
    principal_krw: Decimal
    source: str
    is_live: bool = False


def _calc_return_pct(profit_krw: Decimal, cumulative_principal_krw: Decimal) -> Decimal | None:
    if cumulative_principal_krw <= ZERO:
        return None
    return (profit_krw / cumulative_principal_krw * HUNDRED).quantize(Q4, rounding=ROUND_HALF_UP)


def _subtract_months(ym: str, months: int) -> str:
    y, m = int(ym[:4]), int(ym[5:7])
    total = y * 12 + (m - 1) - months
    ny, nm = divmod(total, 12)
    return f"{ny:04d}-{nm + 1:02d}"


def _chain_twr(pts: list[_SeriesPoint]) -> Decimal | None:
    if len(pts) < 2:
        return None
    factor = Decimal("1")
    steps = 0
    for prev, curr in zip(pts[:-1], pts[1:]):
        c_step = curr.principal_krw - prev.principal_krw
        denom = prev.eval_krw + HALF * c_step
        if denom <= ZERO:
            continue
        r_step = (curr.eval_krw - prev.eval_krw - c_step) / denom
        if r_step <= Decimal("-1"):
            return Decimal("-100.00")
        factor *= Decimal("1") + r_step
        steps += 1
    if steps == 0:
        return None
    return ((factor - Decimal("1")) * HUNDRED).quantize(Q2, rounding=ROUND_HALF_UP)


def compute_period_returns(
    items: list[MonthlySnapshot],
    *,
    live_eval_krw: Decimal | None,
    live_principal_krw: Decimal | None,
    current_ym: str,
) -> list[PeriodReturnSummary]:
    """월별 스냅샷 + 현재 실시간 평가금으로 ALL/YTD/1Y/6M/3M/1M 구간 수익률을 산출한다."""
    points: list[_SeriesPoint] = [
        _SeriesPoint(
            year_month=s.year_month,
            eval_krw=Decimal(s.total_eval_krw),
            principal_krw=Decimal(s.cumulative_principal_krw),
            source=s.source,
            is_live=False,
        )
        for s in items
    ]

    if live_eval_krw is not None and live_principal_krw is not None:
        if points and points[-1].year_month == current_ym:
            points[-1] = _SeriesPoint(
                year_month=current_ym,
                eval_krw=live_eval_krw,
                principal_krw=live_principal_krw,
                source="LIVE",
                is_live=True,
            )
        elif not points or points[-1].year_month < current_ym:
            points.append(
                _SeriesPoint(
                    year_month=current_ym,
                    eval_krw=live_eval_krw,
                    principal_krw=live_principal_krw,
                    source="LIVE",
                    is_live=True,
                )
            )

    if not points:
        return [
            PeriodReturnSummary(period=p_key, label=label, has_sufficient_data=False)
            for p_key, label in PERIOD_DEFS
        ]

    end_pt = points[-1]
    end_label = "현재" if end_pt.is_live else end_pt.year_month
    results: list[PeriodReturnSummary] = []

    for period_key, label in PERIOD_DEFS:
        if period_key == "ALL":
            net_contrib = end_pt.principal_krw.quantize(Q4, rounding=ROUND_HALF_UP)
            profit = (end_pt.eval_krw - end_pt.principal_krw).quantize(Q4, rounding=ROUND_HALF_UP)
            dietz = (
                (profit / net_contrib * HUNDRED).quantize(Q2, rounding=ROUND_HALF_UP)
                if net_contrib > ZERO
                else None
            )
            twr = _chain_twr(points) if len(points) >= 2 else dietz
            has_est = any(
                pt.source == "SHEET_IMPORT" and pt.eval_krw == pt.principal_krw for pt in points
            )
            results.append(
                PeriodReturnSummary(
                    period="ALL",
                    label=label,
                    start_label="현재" if points[0].is_live else points[0].year_month,
                    end_label=end_label,
                    start_eval_krw=ZERO.quantize(Q4),
                    end_eval_krw=end_pt.eval_krw.quantize(Q4, rounding=ROUND_HALF_UP),
                    net_contribution_krw=net_contrib,
                    period_profit_krw=profit,
                    dietz_return_pct=dietz,
                    twr_return_pct=twr,
                    has_sufficient_data=(net_contrib > ZERO or end_pt.eval_krw > ZERO),
                    has_estimated_history=has_est,
                )
            )
            continue

        if period_key == "YTD":
            target_ym = f"{int(current_ym[:4]) - 1:04d}-12"
        elif period_key == "1Y":
            target_ym = _subtract_months(current_ym, 12)
        elif period_key == "6M":
            target_ym = _subtract_months(current_ym, 6)
        elif period_key == "3M":
            target_ym = _subtract_months(current_ym, 3)
        else:  # 1M
            target_ym = _subtract_months(current_ym, 1)

        # target_ym 이하 중 가장 최근 스냅샷을 시작점으로 선택
        start_idx: int | None = None
        for idx, pt in enumerate(points[:-1]):
            if pt.year_month <= target_ym:
                start_idx = idx
            else:
                break

        if start_idx is None:
            results.append(
                PeriodReturnSummary(
                    period=period_key,
                    label=label,
                    end_label=end_label,
                    has_sufficient_data=False,
                )
            )
            continue

        slice_pts = points[start_idx:]
        start_pt = slice_pts[0]
        net_contrib = (end_pt.principal_krw - start_pt.principal_krw).quantize(
            Q4, rounding=ROUND_HALF_UP
        )
        profit = (end_pt.eval_krw - start_pt.eval_krw - net_contrib).quantize(
            Q4, rounding=ROUND_HALF_UP
        )
        denom = start_pt.eval_krw + HALF * net_contrib
        dietz = (
            (profit / denom * HUNDRED).quantize(Q2, rounding=ROUND_HALF_UP)
            if denom > ZERO
            else None
        )
        twr = _chain_twr(slice_pts)
        has_est = any(
            pt.source == "SHEET_IMPORT" and pt.eval_krw == pt.principal_krw for pt in slice_pts
        )
        results.append(
            PeriodReturnSummary(
                period=period_key,
                label=label,
                start_label=start_pt.year_month,
                end_label=end_label,
                start_eval_krw=start_pt.eval_krw.quantize(Q4, rounding=ROUND_HALF_UP),
                end_eval_krw=end_pt.eval_krw.quantize(Q4, rounding=ROUND_HALF_UP),
                net_contribution_krw=net_contrib,
                period_profit_krw=profit,
                dietz_return_pct=dietz,
                twr_return_pct=twr,
                has_sufficient_data=True,
                has_estimated_history=has_est,
            )
        )

    return results


class SnapshotService:
    def __init__(self, db: Session, *, settings: Settings | None = None) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.snapshot_repo = SnapshotRepo(db)
        self.cash_flow_repo = CashFlowRepo(db)
        self.portfolio_repo = PortfolioRepo(db)

    def capture_monthly_snapshot(
        self,
        *,
        year_month: str | None = None,
        source: str = "MANUAL_CAPTURE",
        monthly_contribution_overrides: dict[str, Decimal] | None = None,
    ) -> list[MonthlySnapshot]:
        ym = year_month or utcnow().astimezone(SEOUL_TZ).strftime("%Y-%m")
        if not YEAR_MONTH_RE.match(ym):
            raise bad_request("year_month 는 YYYY-MM 형식이어야 합니다.", INVALID_YEAR_MONTH)

        overrides = monthly_contribution_overrides or {}
        dashboard = DashboardService(self.db, settings=self.settings).build_dashboard()
        monthly_flows = self.cash_flow_repo.monthly_net_by_portfolio(ym)
        now = utcnow()
        saved: list[MonthlySnapshot] = []

        # 1) 포트폴리오별 스코프 Upsert
        for pf in dashboard.portfolios:
            principal = (
                pf.net_contributed_krw
                if pf.has_cash_flows and pf.net_contributed_krw is not None
                else pf.total_invested_krw
            )
            prev = self.snapshot_repo.get_previous_snapshot(ym, "PORTFOLIO", pf.name)
            if pf.name in overrides:
                contrib = overrides[pf.name].quantize(Q4, rounding=ROUND_HALF_UP)
            elif pf.has_cash_flows and pf.portfolio_id in monthly_flows:
                contrib = monthly_flows[pf.portfolio_id].quantize(Q4, rounding=ROUND_HALF_UP)
            elif prev is not None:
                contrib = (principal - prev.cumulative_principal_krw).quantize(
                    Q4, rounding=ROUND_HALF_UP
                )
            else:
                contrib = ZERO.quantize(Q4)

            profit = (pf.total_eval_krw - principal).quantize(Q4, rounding=ROUND_HALF_UP)
            ret = _calc_return_pct(profit, principal)
            saved.append(
                self.snapshot_repo.upsert(
                    year_month=ym,
                    scope_type="PORTFOLIO",
                    portfolio_id=pf.portfolio_id,
                    portfolio_key=pf.name,
                    monthly_contribution_krw=contrib,
                    cumulative_principal_krw=principal,
                    total_eval_krw=pf.total_eval_krw,
                    profit_krw=profit,
                    return_pct=ret,
                    source=source,
                    captured_at=now,
                )
            )

        # 2) 전체 통합 TOTAL 스코프 Upsert
        total_principal = (
            dashboard.net_contributed_krw
            if dashboard.has_cash_flows and dashboard.net_contributed_krw is not None
            else dashboard.total_invested_krw
        )
        prev_total = self.snapshot_repo.get_previous_snapshot(ym, "TOTAL", TOTAL_KEY)
        if TOTAL_KEY in overrides:
            total_contrib = overrides[TOTAL_KEY].quantize(Q4, rounding=ROUND_HALF_UP)
        elif dashboard.has_cash_flows and monthly_flows:
            total_contrib = sum(monthly_flows.values(), ZERO).quantize(Q4, rounding=ROUND_HALF_UP)
        elif prev_total is not None:
            total_contrib = (total_principal - prev_total.cumulative_principal_krw).quantize(
                Q4, rounding=ROUND_HALF_UP
            )
        else:
            total_contrib = ZERO.quantize(Q4)

        total_profit = (dashboard.total_eval_krw - total_principal).quantize(
            Q4, rounding=ROUND_HALF_UP
        )
        total_ret = _calc_return_pct(total_profit, total_principal)
        saved.append(
            self.snapshot_repo.upsert(
                year_month=ym,
                scope_type="TOTAL",
                portfolio_id=None,
                portfolio_key=TOTAL_KEY,
                monthly_contribution_krw=total_contrib,
                cumulative_principal_krw=total_principal,
                total_eval_krw=dashboard.total_eval_krw,
                profit_krw=total_profit,
                return_pct=total_ret,
                source=source,
                captured_at=now,
            )
        )

        self.db.commit()
        return saved

    def create_manual_snapshot(
        self,
        *,
        year_month: str,
        scope_type: str,
        portfolio_key: str | None,
        monthly_contribution_krw: Decimal,
        cumulative_principal_krw: Decimal,
        total_eval_krw: Decimal,
    ) -> MonthlySnapshot:
        if not YEAR_MONTH_RE.match(year_month):
            raise bad_request("year_month 는 YYYY-MM 형식이어야 합니다.", INVALID_YEAR_MONTH)

        resolved_key = TOTAL_KEY
        resolved_portfolio_id: int | None = None
        if scope_type == "PORTFOLIO":
            if not portfolio_key or not portfolio_key.strip():
                raise bad_request("포트폴리오 범위에서는 portfolio_key 가 필요합니다.", "INVALID_SCOPE")
            resolved_key = portfolio_key.strip()
            for p in self.portfolio_repo.list_active_with_tree():
                if p.name == resolved_key:
                    resolved_portfolio_id = p.id
                    break

        contrib = monthly_contribution_krw.quantize(Q4, rounding=ROUND_HALF_UP)
        principal = cumulative_principal_krw.quantize(Q4, rounding=ROUND_HALF_UP)
        eval_krw = total_eval_krw.quantize(Q4, rounding=ROUND_HALF_UP)
        profit = (eval_krw - principal).quantize(Q4, rounding=ROUND_HALF_UP)
        ret = _calc_return_pct(profit, principal)

        row = self.snapshot_repo.upsert(
            year_month=year_month,
            scope_type=scope_type,
            portfolio_id=resolved_portfolio_id,
            portfolio_key=resolved_key,
            monthly_contribution_krw=contrib,
            cumulative_principal_krw=principal,
            total_eval_krw=eval_krw,
            profit_krw=profit,
            return_pct=ret,
            source="MANUAL_CAPTURE",
            captured_at=utcnow(),
        )
        self.db.commit()
        return row

    def update_snapshot(
        self,
        snapshot_id: int,
        *,
        monthly_contribution_krw: Decimal | None = None,
        cumulative_principal_krw: Decimal | None = None,
        total_eval_krw: Decimal | None = None,
    ) -> MonthlySnapshot:
        row = self.snapshot_repo.get(snapshot_id)
        if row is None:
            raise not_found("스냅샷을 찾을 수 없습니다.", SNAPSHOT_NOT_FOUND)

        new_contrib = (
            monthly_contribution_krw.quantize(Q4, rounding=ROUND_HALF_UP)
            if monthly_contribution_krw is not None
            else row.monthly_contribution_krw
        )
        new_principal = (
            cumulative_principal_krw.quantize(Q4, rounding=ROUND_HALF_UP)
            if cumulative_principal_krw is not None
            else row.cumulative_principal_krw
        )
        new_eval = (
            total_eval_krw.quantize(Q4, rounding=ROUND_HALF_UP)
            if total_eval_krw is not None
            else row.total_eval_krw
        )
        new_profit = (new_eval - new_principal).quantize(Q4, rounding=ROUND_HALF_UP)
        new_ret = _calc_return_pct(new_profit, new_principal)

        self.snapshot_repo.update_snapshot(
            row,
            monthly_contribution_krw=new_contrib,
            cumulative_principal_krw=new_principal,
            total_eval_krw=new_eval,
            profit_krw=new_profit,
            return_pct=new_ret,
        )
        self.db.commit()
        return row

    def delete_snapshot(self, snapshot_id: int) -> None:
        row = self.snapshot_repo.get(snapshot_id)
        if row is None:
            raise not_found("스냅샷을 찾을 수 없습니다.", SNAPSHOT_NOT_FOUND)
        self.snapshot_repo.delete(row)
        self.db.commit()

    def get_snapshot_history(
        self,
        *,
        scope_type: str = "TOTAL",
        portfolio_key: str | None = None,
    ) -> dict[str, Any]:
        items = self.snapshot_repo.list_by_scope(scope_type=scope_type, portfolio_key=portfolio_key)
        snapshot_keys = set(self.snapshot_repo.list_portfolio_keys())
        active_names = [p.name for p in self.portfolio_repo.list_active_with_tree()]
        portfolio_keys = sorted(snapshot_keys | set(active_names))

        dashboard = DashboardService(self.db, settings=self.settings).build_dashboard()
        live_eval: Decimal | None = None
        live_principal: Decimal | None = None
        if scope_type == "TOTAL":
            if dashboard.portfolios:
                live_eval = dashboard.total_eval_krw
                live_principal = (
                    dashboard.net_contributed_krw
                    if dashboard.has_cash_flows and dashboard.net_contributed_krw is not None
                    else dashboard.total_invested_krw
                )
        elif portfolio_key:
            matched = next((p for p in dashboard.portfolios if p.name == portfolio_key), None)
            if matched is not None:
                live_eval = matched.total_eval_krw
                live_principal = (
                    matched.net_contributed_krw
                    if matched.has_cash_flows and matched.net_contributed_krw is not None
                    else matched.total_invested_krw
                )

        current_ym = utcnow().astimezone(SEOUL_TZ).strftime("%Y-%m")
        period_returns = compute_period_returns(
            items,
            live_eval_krw=live_eval,
            live_principal_krw=live_principal,
            current_ym=current_ym,
        )

        return {
            "scope_type": scope_type,
            "portfolio_key": TOTAL_KEY if scope_type == "TOTAL" else portfolio_key,
            "available_portfolio_keys": portfolio_keys,
            "items": items,
            "period_returns": period_returns,
        }
