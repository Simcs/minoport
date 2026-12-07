"""인증 서비스: 시드, 최초 셋업, 로그인, 비밀번호 변경, 장기 ApiToken 관리."""
from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError, conflict, not_found, unauthorized, unprocessable
from app.core.security import SecurityVault, utcnow
from app.models import AdminUser, ApiToken
from app.repositories.admin_user_repo import AdminUserRepo
from app.repositories.api_token_repo import ApiTokenRepo


def validate_password(password: str) -> None:
    if not password or not password.strip() or not (8 <= len(password) <= 128):
        raise unprocessable(
            "비밀번호는 공백 제외 8자 이상 128자 이하여야 합니다.", "INVALID_PASSWORD"
        )


class AuthService:
    def __init__(self, db: Session, vault: SecurityVault) -> None:
        self.db = db
        self.vault = vault
        self.admins = AdminUserRepo(db)
        self.tokens = ApiTokenRepo(db)

    # --- setup ---
    def seed_initial_admin(self, username: str | None, password: str | None) -> bool:
        """ADMIN_INITIAL_* 가 모두 지정되고 관리자가 없을 때만 생성."""
        if not username or not password or self.admins.count() > 0:
            return False
        validate_password(password)
        self.admins.add(username, self.vault.hash_password(password))
        self.db.commit()
        return True

    def needs_setup(self) -> bool:
        return self.admins.count() == 0

    def setup(self, username: str, password: str) -> str:
        if self.admins.count() > 0:
            raise conflict("이미 관리자 계정이 등록되어 있습니다.", "SETUP_ALREADY_COMPLETED")
        validate_password(password)
        try:
            self.admins.add(username, self.vault.hash_password(password))
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise conflict("이미 관리자 계정이 등록되어 있습니다.", "SETUP_ALREADY_COMPLETED") from None
        return self.vault.create_access_token(username)

    # --- login / password ---
    def login(self, username: str, password: str) -> str:
        admin = self.admins.get_by_username(username)
        if admin is None or not self.vault.verify_password(password, admin.password_hash):
            raise unauthorized("사용자명 또는 비밀번호가 올바르지 않습니다.")
        return self.vault.create_access_token(admin.username)

    def change_password(self, admin: AdminUser, current_password: str, new_password: str) -> None:
        if not self.vault.verify_password(current_password, admin.password_hash):
            raise AppError(
                "현재 비밀번호가 일치하지 않습니다.", code="INVALID_CURRENT_PASSWORD", status_code=400
            )
        validate_password(new_password)
        admin.password_hash = self.vault.hash_password(new_password)
        admin.updated_at = utcnow()
        self.db.commit()

    # --- api tokens ---
    def issue_api_token(self, admin: AdminUser, name: str) -> tuple[ApiToken, str]:
        raw, prefix, token_hash = self.vault.generate_api_token()
        row = self.tokens.add(admin.id, name, prefix, token_hash)
        self.db.commit()
        return row, raw

    def list_api_tokens(self) -> list[ApiToken]:
        return self.tokens.list_all()

    def revoke_api_token(self, token_id: int) -> ApiToken:
        row = self.tokens.get(token_id)
        if row is None:
            raise not_found("API 토큰을 찾을 수 없습니다.")
        if row.revoked_at is None:
            row.revoked_at = utcnow()
            self.db.commit()
        return row
