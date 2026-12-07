from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ApiToken


class ApiTokenRepo:
    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, admin_user_id: int, name: str, prefix: str, token_hash: str) -> ApiToken:
        row = ApiToken(
            admin_user_id=admin_user_id, name=name, token_prefix=prefix, token_hash=token_hash
        )
        self.db.add(row)
        self.db.flush()
        return row

    def get(self, token_id: int) -> ApiToken | None:
        return self.db.get(ApiToken, token_id)

    def get_by_hash(self, token_hash: str) -> ApiToken | None:
        return self.db.scalar(select(ApiToken).where(ApiToken.token_hash == token_hash))

    def list_all(self) -> list[ApiToken]:
        return list(self.db.scalars(select(ApiToken).order_by(ApiToken.id.desc())))
