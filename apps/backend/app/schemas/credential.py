"""브로커 API 자격증명 스키마 (암호문/원문 비밀키 필드 원천 배제)."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import OrmBase

ProviderType = Literal["KIS_REAL", "KIS_PAPER", "UPBIT"]


class CredentialCreateRequest(BaseModel):
    provider: ProviderType
    label: str = Field(min_length=1, max_length=100)
    app_key: str = Field(min_length=1, max_length=512)
    app_secret: str = Field(min_length=1, max_length=512)


class CredentialUpdateRequest(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=100)
    app_key: str | None = Field(default=None, min_length=1, max_length=512)
    app_secret: str | None = Field(default=None, min_length=1, max_length=512)


class CredentialOut(OrmBase):
    id: int
    provider: str
    label: str
    masked_app_key: str
    last_verified_at: datetime | None
    last_verify_status: str
    last_verify_message: str | None
    created_at: datetime
    updated_at: datetime


class CredentialVerifyOut(BaseModel):
    success: bool
    message: str | None = None
    last_verify_status: str
    last_verified_at: datetime | None = None
