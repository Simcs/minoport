"""자격증명 서비스: Fernet 암호화 저장, 마스킹, KIS 토큰 캐싱, 연동 테스트."""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.adapters.kis_adapter import KisBrokerAdapter
from app.adapters.registry import build_adapter
from app.core.errors import AppError, conflict, not_found
from app.core.security import SecurityVault, ensure_utc, utcnow
from app.models import BrokerCredential
from app.repositories.credential_repo import CredentialRepo

TOKEN_REUSE_BUFFER = timedelta(minutes=10)


class CredentialService:
    def __init__(self, db: Session, vault: SecurityVault) -> None:
        self.db = db
        self.vault = vault
        self.repo = CredentialRepo(db)

    def list(self) -> list[BrokerCredential]:
        return self.repo.list_all()

    def get(self, cred_id: int) -> BrokerCredential:
        cred = self.repo.get(cred_id)
        if cred is None:
            raise not_found("자격증명을 찾을 수 없습니다.")
        return cred

    def create(self, provider: str, label: str, app_key: str, app_secret: str) -> BrokerCredential:
        if self.repo.get_by_label(label):
            raise conflict("이미 사용 중인 별칭입니다.", "DUPLICATE_NAME")
        cred = BrokerCredential(
            provider=provider,
            label=label,
            encrypted_app_key=self.vault.encrypt_secret(app_key),
            encrypted_app_secret=self.vault.encrypt_secret(app_secret),
            masked_app_key=self.vault.mask_secret(app_key),
        )
        try:
            self.repo.add(cred)
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise conflict("이미 사용 중인 별칭입니다.", "DUPLICATE_NAME") from None
        return cred

    def update(
        self,
        cred_id: int,
        *,
        label: str | None = None,
        app_key: str | None = None,
        app_secret: str | None = None,
    ) -> BrokerCredential:
        cred = self.get(cred_id)
        if label and label != cred.label:
            if self.repo.get_by_label(label):
                raise conflict("이미 사용 중인 별칭입니다.", "DUPLICATE_NAME")
            cred.label = label
        if app_key:
            cred.encrypted_app_key = self.vault.encrypt_secret(app_key)
            cred.masked_app_key = self.vault.mask_secret(app_key)
        if app_secret:
            cred.encrypted_app_secret = self.vault.encrypt_secret(app_secret)
        if app_key or app_secret:  # BR-AU-04: 키 변경 시 KIS 토큰 캐시 즉시 파기
            cred.encrypted_access_token = None
            cred.access_token_expires_at = None
            cred.last_verify_status = "UNVERIFIED"
            cred.last_verify_message = None
        cred.updated_at = utcnow()
        self.db.commit()
        return cred

    def delete(self, cred_id: int) -> None:
        cred = self.get(cred_id)
        n = self.repo.count_accounts(cred_id)
        if n > 0:
            raise conflict(
                f"이 자격증명을 사용하는 계좌가 {n}개 있어 삭제할 수 없습니다.",
                "ENTITY_IN_USE",
                {"account_count": n},
            )
        self.repo.delete(cred)
        self.db.commit()

    # --- KIS 토큰 캐싱 ---
    def get_valid_kis_token(self, cred: BrokerCredential, adapter: KisBrokerAdapter) -> str:
        """DB 캐시 토큰이 만료 10분 전 이상 남았으면 재사용, 아니면 재발급 후 암호화 캐싱."""
        expires = ensure_utc(cred.access_token_expires_at)
        if cred.encrypted_access_token and expires and expires > utcnow() + TOKEN_REUSE_BUFFER:
            try:
                return self.vault.decrypt_secret(cred.encrypted_access_token)
            except ValueError:
                pass
        token, expires_at = adapter.issue_token()
        cred.encrypted_access_token = self.vault.encrypt_secret(token)
        cred.access_token_expires_at = expires_at
        self.db.flush()
        return token

    def verify(self, cred_id: int) -> BrokerCredential:
        cred = self.get(cred_id)
        app_key = self.vault.decrypt_secret(cred.encrypted_app_key)
        app_secret = self.vault.decrypt_secret(cred.encrypted_app_secret)
        adapter = build_adapter(cred.provider, app_key, app_secret)
        try:
            if isinstance(adapter, KisBrokerAdapter):
                token = self.get_valid_kis_token(cred, adapter)
                result = adapter.check_token(token)
            else:
                result = adapter.verify_connection()
        except RuntimeError as exc:
            from app.adapters.broker_base import VerifyResult

            result = VerifyResult(False, str(exc))
        cred.last_verified_at = utcnow()
        cred.last_verify_status = "SUCCESS" if result.success else "FAILED"
        cred.last_verify_message = result.message[:500]
        self.db.commit()
        return cred
