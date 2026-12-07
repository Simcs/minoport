"""외부 읽기 전용 공유 링크 관리(인증 필요) 및 공개 조회(비로그인) 라우터."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import get_current_admin, get_db
from app.models import AdminUser
from app.schemas.share import (
    PublicSharedDashboardResponse,
    ShareLinkCreatedOut,
    ShareLinkCreateRequest,
    ShareLinkOut,
)
from app.services.share_link_service import ShareLinkService

admin_router = APIRouter(prefix="/api/share-links", tags=["share-links"])
public_router = APIRouter(prefix="/api/public/share", tags=["public-share"])


@admin_router.get("", response_model=list[ShareLinkOut])
def list_share_links(
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return ShareLinkService(db).list_links(admin.id)


@admin_router.post("", response_model=ShareLinkCreatedOut, status_code=201)
def create_share_link(
    body: ShareLinkCreateRequest,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    row, raw_token = ShareLinkService(db).create_link(
        admin_user_id=admin.id,
        name=body.name,
        expires_in_days=body.expires_in_days,
    )
    return ShareLinkCreatedOut(
        id=row.id,
        name=row.name,
        token_prefix=row.token_prefix,
        target_total_krw=row.target_total_krw,
        expires_at=row.expires_at,
        last_accessed_at=row.last_accessed_at,
        revoked_at=row.revoked_at,
        created_at=row.created_at,
        token=raw_token,
    )


@admin_router.delete("/{link_id}", response_model=ShareLinkOut)
def revoke_share_link(
    link_id: int,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return ShareLinkService(db).revoke_link(admin.id, link_id)


@public_router.get("/{token}", response_model=PublicSharedDashboardResponse)
def get_public_shared_dashboard(
    token: str,
    db: Session = Depends(get_db),
):
    return ShareLinkService(db).get_public_shared_dashboard(token)
