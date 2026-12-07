from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AdminUser


class AdminUserRepo:
    def __init__(self, db: Session) -> None:
        self.db = db

    def count(self) -> int:
        return self.db.scalar(select(func.count()).select_from(AdminUser)) or 0

    def get_first(self) -> AdminUser | None:
        return self.db.scalar(select(AdminUser).order_by(AdminUser.id).limit(1))

    def get_by_username(self, username: str) -> AdminUser | None:
        return self.db.scalar(select(AdminUser).where(AdminUser.username == username))

    def add(self, username: str, password_hash: str) -> AdminUser:
        admin = AdminUser(username=username, password_hash=password_hash)
        self.db.add(admin)
        self.db.flush()
        return admin
