"""환경변수 로드 및 기동 시 필수 키 검증."""
from __future__ import annotations

from decimal import Decimal
from functools import lru_cache

from cryptography.fernet import Fernet
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class ConfigurationError(RuntimeError):
    """필수 환경설정 누락/형식 오류 — 기동 즉시 중단."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"), extra="ignore", case_sensitive=False
    )

    database_url: str = "sqlite:///./data/minoport.db"
    master_encryption_key: str = ""
    jwt_secret: str = ""
    jwt_expire_minutes: int = 60
    cors_origins: str = "http://localhost:3000"
    admin_initial_username: str | None = None
    admin_initial_password: str | None = None
    bcrypt_rounds: int = 12
    poll_interval_open_minutes: int = 5
    poll_interval_off_minutes: int = 60
    sync_manual_cooldown_seconds: int = 10
    scheduler_enabled: bool = True
    default_usd_krw_rate: Decimal = Decimal("1350.0000")

    @field_validator("admin_initial_username", "admin_initial_password", mode="before")
    @classmethod
    def _blank_to_none(cls, v):
        if isinstance(v, str) and not v.strip():
            return None
        return v

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def validate_required(self) -> None:
        """MASTER_ENCRYPTION_KEY(Fernet 형식) / JWT_SECRET(>=32자) 검증."""
        if not self.master_encryption_key:
            raise ConfigurationError("MASTER_ENCRYPTION_KEY is missing")
        try:
            Fernet(self.master_encryption_key.encode())
        except Exception as exc:  # noqa: BLE001
            raise ConfigurationError(
                "MASTER_ENCRYPTION_KEY is not a valid Fernet key (32-byte url-safe base64)"
            ) from exc
        if not self.jwt_secret:
            raise ConfigurationError("JWT_SECRET is missing")
        if len(self.jwt_secret) < 32:
            raise ConfigurationError("JWT_SECRET must be at least 32 characters")
        if self.jwt_expire_minutes <= 0:
            raise ConfigurationError("JWT_EXPIRE_MINUTES must be positive")


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.validate_required()
    return settings
