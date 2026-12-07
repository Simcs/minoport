"""일별 자동 스냅샷 저장 및 삼성증권 스타일 From~To 기간 투자성과 분석 서비스."""
from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import bad_request
from app.core.market_hours import SEOUL_TZ
from app.core.security import utcnow
from app.models import DailySnapshot, PortfolioCashFlow
from app.repositories.cash_flow_repo import CashFlowRepo, signed_flow_amount
from app.repositories.daily_snapshot_repo import DailySnapshotRepo
from app.repositories.snapshot_repo import TOTAL_KEY, SnapshotRepo
from app.schemas.performance import (
    DailySeriesPoint,
    PerformanceReportResponse,
    ScopePerformanceRow,
)
from app.services.dashboard_service import DashboardService

DATE_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$")
ZERO = Decimal("0")
Q2 = Decimal("0.01")
Q4 = Decimal("0.0001")
HUNDRED = Decimal("100")
HALF = Decimal("0.5")


@dataclass(frozen=True)
class _Point:
    date_str: str
    eval_krw: Decimal
    principal_krw: Decimal
    source: Literal["DAILY", "MONTHLY", "LIVE"]


def _parse_date(date_str: str) -> date:
    if not DATE_RE.match(date_str):
        raise bad_request("날짜는 YYYY-MM-DD 형식이어야 합니다.", "INVALID_DATE")
    try:
        return date.fromisoformat(date_str)
    except ValueError:
        raise bad_request("유효하지 않은 날짜입니다.", "INVALID_DATE") from None


def _month_end_date(year_month: str) -> str:
    y, m = int(year_month[:4]), int(year_month[5:7])
    last_day = calendar.monthrange(y, m)[1]
    return f"{y:04d}-{m:02d}-{last_day:02d}"


def _today_kst_str() -> str:
    return utcnow().astimezone(SEOUL_TZ).strftime("%Y-%m-%d")


class DailyPerformanceService:
    def __init__(self, db: Session, *, settings: Settings | None = None) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.daily_repo = DailySnapshotRepo(db)
        self.monthly_repo = SnapshotRepo(db)
        self.cash_flow_repo = CashFlowRepo(db)

    def capture_daily_snapshot(
        self,
        *,
        snapshot_date: str | None = None,
        source: str = "AUTO_SCHEDULER",
    ) -> list[DailySnapshot]:
        target_date = snapshot_date or _today_kst_str()
        _parse_date(target_date)

        dashboard = DashboardService(self.db, settings=self.settings).build_dashboard()
        if not dashboard.portfolios:
            return []

        now = utcnow()
        saved: list[DailySnapshot] = []

        for pf in dashboard.portfolios:
            principal = (
                pf.net_contributed_krw
                if pf.has_cash_flows and pf.net_contributed_krw is not None
                else pf.total_invested_krw
            )
            saved.append(
                self.daily_repo.upsert(
                    snapshot_date=target_date,
                    scope_type="PORTFOLIO",
                    portfolio_id=pf.portfolio_id,
                    portfolio_key=pf.name,
                    total_eval_krw=pf.total_eval_krw,
                    cumulative_principal_krw=principal,
                    usd_krw_rate=dashboard.usd_krw_rate,
                    source=source,
                    captured_at=now,
                )
            )

        total_principal = (
            dashboard.net_contributed_krw
            if dashboard.has_cash_flows and dashboard.net_contributed_krw is not None
            else dashboard.total_invested_krw
        )
        saved.append(
            self.daily_repo.upsert(
                snapshot_date=target_date,
                scope_type="TOTAL",
                portfolio_id=None,
                portfolio_key=TOTAL_KEY,
                total_eval_krw=dashboard.total_eval_krw,
                cumulative_principal_krw=total_principal,
                usd_krw_rate=dashboard.usd_krw_rate,
                source=source,
                captured_at=now,
            )
        )

        self.db.commit()
        return saved

    def _find_monthly_on_or_before(
        self, target_date: str, scope_type: str, key: str
    ) -> _Point | None:
        snaps = self.monthly_repo.list_by_scope(
            scope_type=scope_type, portfolio_key=None if scope_type == "TOTAL" else key
        )
        best: _Point | None = None
        for s in snaps:
            end_d = _month_end_date(s.year_month)
            if end_d <= target_date:
                best = _Point(
                    date_str=end_d,
                    eval_krw=Decimal(s.total_eval_krw),
                    principal_krw=Decimal(s.cumulative_principal_krw),
                    source="MONTHLY",
                )
        return best

    def _resolve_start_point(
        self,
        *,
        from_date: str,
        to_date: str,
        scope_type: str,
        key: str,
        live_point: _Point | None,
        today_kst: str,
    ) -> _Point | None:
        daily = self.daily_repo.get_on_or_before(from_date, scope_type, key)
        monthly = self._find_monthly_on_or_before(from_date, scope_type, key)

        if daily is not None and monthly is not None:
            if daily.snapshot_date >= monthly.date_str:
                return _Point(
                    date_str=daily.snapshot_date,
                    eval_krw=Decimal(daily.total_eval_krw),
                    principal_krw=Decimal(daily.cumulative_principal_krw),
                    source="DAILY",
                )
            return monthly
        if daily is not None:
            return _Point(
                date_str=daily.snapshot_date,
                eval_krw=Decimal(daily.total_eval_krw),
                principal_krw=Decimal(daily.cumulative_principal_krw),
                source="DAILY",
            )
        if monthly is not None:
            return monthly

        first_in = self.daily_repo.get_first_in_range(from_date, to_date, scope_type, key)
        if first_in is not None:
            return _Point(
                date_str=first_in.snapshot_date,
                eval_krw=Decimal(first_in.total_eval_krw),
                principal_krw=Decimal(first_in.cumulative_principal_krw),
                source="DAILY",
            )
        if live_point is not None and from_date <= today_kst <= to_date:
            return live_point
        return None

    def _resolve_end_point(
        self,
        *,
        to_date: str,
        scope_type: str,
        key: str,
        live_point: _Point | None,
        today_kst: str,
    ) -> _Point | None:
        if to_date >= today_kst and live_point is not None:
            return live_point
        daily = self.daily_repo.get_on_or_before(to_date, scope_type, key)
        if daily is not None:
            return _Point(
                date_str=daily.snapshot_date,
                eval_krw=Decimal(daily.total_eval_krw),
                principal_krw=Decimal(daily.cumulative_principal_krw),
                source="DAILY",
            )
        return self._find_monthly_on_or_before(to_date, scope_type, key)

    def _compute_scope_performance(
        self,
        *,
        scope_type: Literal["TOTAL", "PORTFOLIO"],
        portfolio_id: int | None,
        name: str,
        key: str,
        from_date: str,
        to_date: str,
        today_kst: str,
        live_point: _Point | None,
        all_flows: list[PortfolioCashFlow],
        has_cash_flows: bool,
        build_series: bool = False,
    ) -> tuple[ScopePerformanceRow, list[DailySeriesPoint]]:
        start_pt = self._resolve_start_point(
            from_date=from_date,
            to_date=to_date,
            scope_type=scope_type,
            key=key,
            live_point=live_point,
            today_kst=today_kst,
        )
        end_pt = self._resolve_end_point(
            to_date=to_date,
            scope_type=scope_type,
            key=key,
            live_point=live_point,
            today_kst=today_kst,
        )

        if start_pt is None or end_pt is None or start_pt.date_str > end_pt.date_str:
            return (
                ScopePerformanceRow(
                    scope_type=scope_type,
                    portfolio_id=portfolio_id,
                    name=name,
                    has_data=False,
                ),
                [],
            )

        scope_flows = [
            f
            for f in all_flows
            if f.flow_type in ("DEPOSIT", "WITHDRAWAL")
            and (scope_type == "TOTAL" or f.portfolio_id == portfolio_id)
            and start_pt.date_str < f.flow_date <= end_pt.date_str
        ]

        start_d = _parse_date(start_pt.date_str)
        end_d = _parse_date(end_pt.date_str)
        total_days = max(1, (end_d - start_d).days)

        if has_cash_flows:
            net_cf = ZERO
            weighted_cf = ZERO
            for f in scope_flows:
                signed_amt = signed_flow_amount(f.flow_type, Decimal(f.amount_krw))
                elapsed = max(0, (_parse_date(f.flow_date) - start_d).days)
                weight = Decimal(total_days - elapsed) / Decimal(total_days)
                net_cf += signed_amt
                weighted_cf += signed_amt * weight
        else:
            net_cf = end_pt.principal_krw - start_pt.principal_krw
            weighted_cf = HALF * net_cf

        weighted_principal = start_pt.eval_krw + weighted_cf
        if weighted_principal <= ZERO and (start_pt.eval_krw + net_cf) > ZERO:
            weighted_principal = start_pt.eval_krw + net_cf

        profit = end_pt.eval_krw - start_pt.eval_krw - net_cf
        ret_pct = (
            (profit / weighted_principal * HUNDRED).quantize(Q2, rounding=ROUND_HALF_UP)
            if weighted_principal > ZERO
            else None
        )

        # 일별 시리즈 구성 (TWR 및 일별 추이 차트용)
        in_range = self.daily_repo.list_range(start_pt.date_str, end_pt.date_str, scope_type, key)
        pts_by_date: dict[str, _Point] = {start_pt.date_str: start_pt}
        for row in in_range:
            pts_by_date[row.snapshot_date] = _Point(
                date_str=row.snapshot_date,
                eval_krw=Decimal(row.total_eval_krw),
                principal_krw=Decimal(row.cumulative_principal_krw),
                source="DAILY",
            )
        pts_by_date[end_pt.date_str] = end_pt
        ordered_pts = [pts_by_date[d] for d in sorted(pts_by_date.keys())]

        # 일별 연결 시간가중수익률 (TWR)
        twr_pct: Decimal | None = None
        if len(ordered_pts) >= 2:
            factor = Decimal("1")
            steps = 0
            for prev_p, curr_p in zip(ordered_pts[:-1], ordered_pts[1:]):
                if has_cash_flows:
                    step_cf = sum(
                        (
                            signed_flow_amount(f.flow_type, Decimal(f.amount_krw))
                            for f in scope_flows
                            if prev_p.date_str < f.flow_date <= curr_p.date_str
                        ),
                        ZERO,
                    )
                else:
                    step_cf = curr_p.principal_krw - prev_p.principal_krw
                denom = prev_p.eval_krw + HALF * step_cf
                if denom <= ZERO:
                    continue
                r_step = (curr_p.eval_krw - prev_p.eval_krw - step_cf) / denom
                if r_step <= Decimal("-1"):
                    twr_pct = Decimal("-100.00")
                    steps = -1
                    break
                factor *= Decimal("1") + r_step
                steps += 1
            if steps > 0:
                twr_pct = ((factor - Decimal("1")) * HUNDRED).quantize(Q2, rounding=ROUND_HALF_UP)
        elif ret_pct is not None:
            twr_pct = ret_pct

        series: list[DailySeriesPoint] = []
        if build_series:
            for pt in ordered_pts:
                if has_cash_flows:
                    cum_cf = sum(
                        (
                            signed_flow_amount(f.flow_type, Decimal(f.amount_krw))
                            for f in scope_flows
                            if start_pt.date_str < f.flow_date <= pt.date_str
                        ),
                        ZERO,
                    )
                else:
                    cum_cf = pt.principal_krw - start_pt.principal_krw
                p_profit = pt.eval_krw - start_pt.eval_krw - cum_cf
                p_denom = start_pt.eval_krw + HALF * cum_cf
                p_ret = (
                    (p_profit / p_denom * HUNDRED).quantize(Q2, rounding=ROUND_HALF_UP)
                    if p_denom > ZERO
                    else None
                )
                series.append(
                    DailySeriesPoint(
                        date=pt.date_str,
                        eval_krw=pt.eval_krw.quantize(Q4, rounding=ROUND_HALF_UP),
                        principal_krw=pt.principal_krw.quantize(Q4, rounding=ROUND_HALF_UP),
                        period_profit_krw=p_profit.quantize(Q4, rounding=ROUND_HALF_UP),
                        period_return_pct=p_ret,
                        is_live=(pt.source == "LIVE"),
                    )
                )

        row_summary = ScopePerformanceRow(
            scope_type=scope_type,
            portfolio_id=portfolio_id,
            name=name,
            resolved_start_date=start_pt.date_str,
            resolved_end_date=end_pt.date_str,
            is_live_end=(end_pt.source == "LIVE"),
            start_source=start_pt.source,
            start_eval_krw=start_pt.eval_krw.quantize(Q4, rounding=ROUND_HALF_UP),
            end_eval_krw=end_pt.eval_krw.quantize(Q4, rounding=ROUND_HALF_UP),
            net_cash_flow_krw=net_cf.quantize(Q4, rounding=ROUND_HALF_UP),
            weighted_principal_krw=weighted_principal.quantize(Q4, rounding=ROUND_HALF_UP),
            investment_profit_krw=profit.quantize(Q4, rounding=ROUND_HALF_UP),
            return_pct=ret_pct,
            twr_return_pct=twr_pct,
            has_data=True,
        )
        return row_summary, series

    def get_performance_report(
        self,
        *,
        from_date: str | None = None,
        to_date: str | None = None,
        scope_type: Literal["TOTAL", "PORTFOLIO"] = "TOTAL",
        portfolio_key: str | None = None,
    ) -> PerformanceReportResponse:
        today_kst = _today_kst_str()
        resolved_to = to_date or today_kst
        if from_date is None:
            resolved_from = (_parse_date(resolved_to) - timedelta(days=30)).isoformat()
        else:
            resolved_from = from_date

        d_from = _parse_date(resolved_from)
        d_to = _parse_date(resolved_to)
        if d_from > d_to:
            raise bad_request("시작일(from_date)은 종료일(to_date)보다 늦을 수 없습니다.", "INVALID_DATE_RANGE")

        dashboard = DashboardService(self.db, settings=self.settings).build_dashboard()
        all_flows = self.cash_flow_repo.list_all_asc()

        total_live: _Point | None = None
        if dashboard.portfolios:
            total_prin = (
                dashboard.net_contributed_krw
                if dashboard.has_cash_flows and dashboard.net_contributed_krw is not None
                else dashboard.total_invested_krw
            )
            total_live = _Point(
                date_str=today_kst,
                eval_krw=dashboard.total_eval_krw,
                principal_krw=total_prin,
                source="LIVE",
            )

        total_row, total_series = self._compute_scope_performance(
            scope_type="TOTAL",
            portfolio_id=None,
            name="전체 통합",
            key=TOTAL_KEY,
            from_date=resolved_from,
            to_date=resolved_to,
            today_kst=today_kst,
            live_point=total_live,
            all_flows=all_flows,
            has_cash_flows=dashboard.has_cash_flows,
            build_series=(scope_type == "TOTAL"),
        )

        pf_rows: list[ScopePerformanceRow] = []
        selected_summary = total_row
        selected_series = total_series

        for pf in dashboard.portfolios:
            pf_prin = (
                pf.net_contributed_krw
                if pf.has_cash_flows and pf.net_contributed_krw is not None
                else pf.total_invested_krw
            )
            pf_live = _Point(
                date_str=today_kst,
                eval_krw=pf.total_eval_krw,
                principal_krw=pf_prin,
                source="LIVE",
            )
            is_selected = scope_type == "PORTFOLIO" and portfolio_key == pf.name
            pf_row, pf_series = self._compute_scope_performance(
                scope_type="PORTFOLIO",
                portfolio_id=pf.portfolio_id,
                name=pf.name,
                key=pf.name,
                from_date=resolved_from,
                to_date=resolved_to,
                today_kst=today_kst,
                live_point=pf_live,
                all_flows=all_flows,
                has_cash_flows=pf.has_cash_flows,
                build_series=is_selected,
            )
            pf_rows.append(pf_row)
            if is_selected:
                selected_summary = pf_row
                selected_series = pf_series

        avail_from, avail_to, recorded_days = self.daily_repo.get_total_date_bounds()

        return PerformanceReportResponse(
            from_date=resolved_from,
            to_date=resolved_to,
            today_kst=today_kst,
            selected_scope_type=scope_type,
            selected_portfolio_key=None if scope_type == "TOTAL" else portfolio_key,
            available_from=avail_from,
            available_to=avail_to,
            recorded_days=recorded_days,
            total=total_row,
            summary=selected_summary,
            portfolios=pf_rows,
            daily_series=selected_series,
        )
