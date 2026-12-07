"""공통 Pydantic v2 베이스 및 Decimal 문자열 직렬화."""
from __future__ import annotations

from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, PlainSerializer

DecimalStr = Annotated[
    Decimal,
    PlainSerializer(lambda v: str(v), return_type=str, when_used="json"),
]


class OrmBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class OkOut(BaseModel):
    ok: bool = True
    message: str | None = None
