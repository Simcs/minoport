"""수동 즉시 동기화 및 동기화 상태 조회 라우터."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import get_current_admin, get_db, get_vault
from app.core.security import SecurityVault
from app.models import AdminUser
from app.schemas.sync import SyncRunSummary, SyncStatusResponse
from app.services.sync_service import SyncService

router = APIRouter(prefix="/api/sync", tags=["sync"])


def get_sync_service(
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
) -> SyncService:
    return SyncService(db, vault)


@router.post("/refresh", response_model=SyncRunSummary)
async def refresh_sync(
    _: AdminUser = Depends(get_current_admin),
    service: SyncService = Depends(get_sync_service),
):
    return await service.run_sync(manual=True)


@router.get("/status", response_model=SyncStatusResponse)
def get_sync_status(
    _: AdminUser = Depends(get_current_admin),
    service: SyncService = Depends(get_sync_service),
):
    return service.get_sync_status()
