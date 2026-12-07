"""SecurityVault: bcrypt / JWT / ApiToken 해시 / Fernet 암복호화 / 마스킹."""
from __future__ import annotations

import base64
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from cryptography.fernet import Fernet, InvalidToken

API_TOKEN_PREFIX = "mpk_"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def ensure_utc(dt: datetime | None) -> datetime | None:
    """SQLite 는 tz 정보를 잃으므로 naive 값을 UTC 로 간주한다."""
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def mask_secret(secret: str) -> str:
    """원문 길이 > 10: 앞4+****+뒤3, 그 외: 앞2+**** (출력은 항상 원문보다 짧거나 같음)."""
    if len(secret) >= 11:
        return f"{secret[:4]}****{secret[-3:]}"
    return f"{secret[:2]}****"


class TokenError(Exception):
    pass


class SecurityVault:
    def __init__(
        self,
        master_key: str,
        jwt_secret: str,
        jwt_expire_minutes: int = 60,
        bcrypt_rounds: int = 12,
    ) -> None:
        self._fernet = Fernet(master_key.encode())
        self._jwt_secret = jwt_secret
        self._expire_minutes = jwt_expire_minutes
        self._rounds = bcrypt_rounds

    # --- password -------------------------------------------------------
    @staticmethod
    def _prehash(password: str) -> bytes:
        # bcrypt 72바이트 제한 회피: SHA-256 → base64 (44바이트)
        return base64.b64encode(hashlib.sha256(password.encode("utf-8")).digest())

    def hash_password(self, password: str) -> str:
        return bcrypt.hashpw(self._prehash(password), bcrypt.gensalt(self._rounds)).decode()

    def verify_password(self, password: str, hashed: str) -> bool:
        try:
            return bcrypt.checkpw(self._prehash(password), hashed.encode())
        except ValueError:
            return False

    # --- JWT ------------------------------------------------------------
    def create_access_token(self, subject: str, now: datetime | None = None) -> str:
        now = now or utcnow()
        payload = {
            "sub": subject,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=self._expire_minutes)).timestamp()),
        }
        return jwt.encode(payload, self._jwt_secret, algorithm="HS256")

    def decode_access_token(self, token: str) -> str:
        try:
            payload = jwt.decode(token, self._jwt_secret, algorithms=["HS256"])
        except jwt.PyJWTError as exc:
            raise TokenError(str(exc)) from exc
        sub = payload.get("sub")
        if not sub:
            raise TokenError("missing subject")
        return sub

    @property
    def expire_minutes(self) -> int:
        return self._expire_minutes

    # --- long-lived API token --------------------------------------------
    @staticmethod
    def generate_api_token() -> tuple[str, str, str]:
        """(원문, 프리픽스, SHA-256 해시)"""
        raw = API_TOKEN_PREFIX + secrets.token_urlsafe(32)
        return raw, raw[:12], SecurityVault.hash_api_token(raw)

    @staticmethod
    def hash_api_token(raw: str) -> str:
        return hashlib.sha256(raw.encode()).hexdigest()

    @staticmethod
    def is_api_token(raw: str) -> bool:
        return raw.startswith(API_TOKEN_PREFIX)

    # --- Fernet ---------------------------------------------------------
    def encrypt_secret(self, plain: str) -> str:
        return self._fernet.encrypt(plain.encode("utf-8")).decode()

    def decrypt_secret(self, cipher: str) -> str:
        try:
            return self._fernet.decrypt(cipher.encode()).decode("utf-8")
        except InvalidToken as exc:
            raise ValueError("cannot decrypt secret") from exc

    @staticmethod
    def mask_secret(secret: str) -> str:
        return mask_secret(secret)
