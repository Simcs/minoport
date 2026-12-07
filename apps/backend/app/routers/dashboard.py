"""DB 캐시 기반 통합 대시보드 조회 라우터."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import get_current_admin, get_db
from app.models import AdminUser
from app.schemas.dashboard import FullDashboardResponse
from app.services.dashboard_service import DashboardService

router = APIRouter(prefix="/api", tags=["dashboard"])


@router.get("/dashboard", response_model=FullDashboardResponse)
def get_dashboard(
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return DashboardService(db).build_dashboard()
