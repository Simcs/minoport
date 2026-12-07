"""일별 스냅샷 캡처 및 From~To 기간 투자성과 리포트 라우터."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import get_current_admin, get_db
from app.models import AdminUser
from app.schemas.performance import DailySnapshotResponse, PerformanceReportResponse
from app.services.daily_performance_service import DailyPerformanceService

router = APIRouter(prefix="/api/performance", tags=["performance"])


@router.get("", response_model=PerformanceReportResponse)
def get_performance_report(
    from_date: str | None = Query(default=None, pattern=r"^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$"),
    to_date: str | None = Query(default=None, pattern=r"^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$"),
    scope_type: Literal["TOTAL", "PORTFOLIO"] = Query(default="TOTAL"),
    portfolio_key: str | None = Query(default=None),
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return DailyPerformanceService(db).get_performance_report(
        from_date=from_date,
        to_date=to_date,
        scope_type=scope_type,
        portfolio_key=portfolio_key,
    )


@router.post("/capture-daily", response_model=list[DailySnapshotResponse])
def capture_daily_snapshot(
    snapshot_date: str | None = Query(
        default=None, pattern=r"^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$"
    ),
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return DailyPerformanceService(db).capture_daily_snapshot(
        snapshot_date=snapshot_date, source="MANUAL_CAPTURE"
    )
