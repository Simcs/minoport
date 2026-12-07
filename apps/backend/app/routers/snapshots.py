"""월별 스냅샷 조회 · 수동 캡처 · 직접 추가 · 과거 보정 · 삭제 라우터."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_admin, get_db
from app.models import AdminUser
from app.schemas.snapshots import (
    MonthlySnapshotResponse,
    SnapshotCaptureRequest,
    SnapshotHistoryResponse,
    SnapshotManualCreateRequest,
    SnapshotUpdateRequest,
)
from app.services.snapshot_service import SnapshotService

router = APIRouter(prefix="/api/snapshots", tags=["snapshots"])


@router.get("", response_model=SnapshotHistoryResponse)
def get_snapshot_history(
    scope_type: Literal["TOTAL", "PORTFOLIO"] = Query(default="TOTAL"),
    portfolio_key: str | None = Query(default=None),
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return SnapshotService(db).get_snapshot_history(
        scope_type=scope_type, portfolio_key=portfolio_key
    )


@router.post("/capture", response_model=list[MonthlySnapshotResponse])
def capture_monthly_snapshot(
    body: SnapshotCaptureRequest,
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return SnapshotService(db).capture_monthly_snapshot(
        year_month=body.year_month,
        source="MANUAL_CAPTURE",
        monthly_contribution_overrides=body.monthly_contribution_overrides,
    )


@router.post("/manual", response_model=MonthlySnapshotResponse, status_code=status.HTTP_201_CREATED)
def create_manual_snapshot(
    body: SnapshotManualCreateRequest,
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return SnapshotService(db).create_manual_snapshot(
        year_month=body.year_month,
        scope_type=body.scope_type,
        portfolio_key=body.portfolio_key,
        monthly_contribution_krw=body.monthly_contribution_krw,
        cumulative_principal_krw=body.cumulative_principal_krw,
        total_eval_krw=body.total_eval_krw,
    )


@router.patch("/{snapshot_id}", response_model=MonthlySnapshotResponse)
def update_snapshot(
    snapshot_id: int,
    body: SnapshotUpdateRequest,
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return SnapshotService(db).update_snapshot(
        snapshot_id,
        monthly_contribution_krw=body.monthly_contribution_krw,
        cumulative_principal_krw=body.cumulative_principal_krw,
        total_eval_krw=body.total_eval_krw,
    )


@router.delete("/{snapshot_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_snapshot(
    snapshot_id: int,
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    SnapshotService(db).delete_snapshot(snapshot_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
