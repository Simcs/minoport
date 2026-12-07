"""FastAPI 의존성: DB 세션, SecurityVault, 현재 관리자 인증."""
from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_sessionmaker
from app.core.errors import unauthorized
from app.core.security import SecurityVault, TokenError, utcnow
from app.models import AdminUser, ApiToken

_bearer = HTTPBearer(auto_error=False)


def get_db() -> Iterator[Session]:
    db = get_sessionmaker()()
    try:
        yield db
    finally:
        db.close()


@lru_cache
def _vault() -> SecurityVault:
    s = get_settings()
    return SecurityVault(
        s.master_encryption_key, s.jwt_secret, s.jwt_expire_minutes, s.bcrypt_rounds
    )


def get_vault() -> SecurityVault:
    return _vault()


def get_current_admin(
    cred: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
    vault: SecurityVault = Depends(get_vault),
) -> AdminUser:
    if cred is None or cred.scheme.lower() != "bearer" or not cred.credentials:
        raise unauthorized()
    token = cred.credentials
    if vault.is_api_token(token):
        row = db.scalar(
            select(ApiToken).where(ApiToken.token_hash == vault.hash_api_token(token))
        )
        if row is None or row.revoked_at is not None:
            raise unauthorized("Invalid or revoked API token")
        admin = db.get(AdminUser, row.admin_user_id)
        if admin is None:
            raise unauthorized()
        row.last_used_at = utcnow()
        db.commit()
        return admin
    try:
        username = vault.decode_access_token(token)
    except TokenError:
        raise unauthorized("Invalid or expired token") from None
    admin = db.scalar(select(AdminUser).where(AdminUser.username == username))
    if admin is None:
        raise unauthorized()
    return admin
