from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Account, BrokerCredential


class CredentialRepo:
    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, cred: BrokerCredential) -> BrokerCredential:
        self.db.add(cred)
        self.db.flush()
        return cred

    def get(self, cred_id: int) -> BrokerCredential | None:
        return self.db.get(BrokerCredential, cred_id)

    def get_by_label(self, label: str) -> BrokerCredential | None:
        return self.db.scalar(select(BrokerCredential).where(BrokerCredential.label == label))

    def list_all(self) -> list[BrokerCredential]:
        return list(self.db.scalars(select(BrokerCredential).order_by(BrokerCredential.id)))

    def delete(self, cred: BrokerCredential) -> None:
        self.db.delete(cred)
        self.db.flush()

    def count_accounts(self, cred_id: int) -> int:
        return (
            self.db.scalar(
                select(func.count()).select_from(Account).where(Account.credential_id == cred_id)
            )
            or 0
        )
