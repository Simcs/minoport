"""인증 · 초기 셋업 · 비밀번호 변경 · 장기 API 토큰 라우터."""
from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import get_current_admin, get_db, get_vault
from app.core.security import SecurityVault
from app.models import AdminUser
from app.schemas.auth import (
    AdminMeOut,
    ApiTokenCreatedOut,
    ApiTokenCreateRequest,
    ApiTokenOut,
    ChangePasswordRequest,
    LoginRequest,
    SetupRequest,
    SetupStatusOut,
    TokenOut,
)
from app.schemas.common import OkOut
from app.services.auth_service import AuthService

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _svc(db: Session, vault: SecurityVault) -> AuthService:
    return AuthService(db, vault)


@router.get("/setup-status", response_model=SetupStatusOut)
def setup_status(db: Session = Depends(get_db), vault: SecurityVault = Depends(get_vault)):
    return SetupStatusOut(needs_setup=_svc(db, vault).needs_setup())


@router.post("/setup", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def setup_admin(
    body: SetupRequest,
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    token = _svc(db, vault).setup(body.username, body.password)
    return TokenOut(access_token=token, expires_in=get_settings().jwt_expire_minutes * 60)


@router.post("/login", response_model=TokenOut)
def login(
    body: LoginRequest,
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    token = _svc(db, vault).login(body.username, body.password)
    return TokenOut(access_token=token, expires_in=get_settings().jwt_expire_minutes * 60)


@router.get("/me", response_model=AdminMeOut)
def me(admin: AdminUser = Depends(get_current_admin)):
    return admin


@router.post("/change-password", response_model=OkOut)
def change_password(
    body: ChangePasswordRequest,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    _svc(db, vault).change_password(admin, body.current_password, body.new_password)
    return OkOut(message="비밀번호가 변경되었습니다.")


@router.get("/api-tokens", response_model=list[ApiTokenOut])
def list_api_tokens(
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    return _svc(db, vault).list_api_tokens()


@router.post("/api-tokens", response_model=ApiTokenCreatedOut, status_code=status.HTTP_201_CREATED)
def create_api_token(
    body: ApiTokenCreateRequest,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    row, raw = _svc(db, vault).issue_api_token(admin, body.name)
    return ApiTokenCreatedOut(
        id=row.id,
        name=row.name,
        token_prefix=row.token_prefix,
        created_at=row.created_at,
        last_used_at=row.last_used_at,
        revoked_at=row.revoked_at,
        token=raw,
    )


@router.delete("/api-tokens/{token_id}", response_model=ApiTokenOut)
def revoke_api_token(
    token_id: int,
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
):
    return _svc(db, vault).revoke_api_token(token_id)
