from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Account, Holding


class AccountRepo:
    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, account: Account) -> Account:
        self.db.add(account)
        self.db.flush()
        return account

    def get(self, account_id: int) -> Account | None:
        return self.db.get(Account, account_id)

    def get_by_name(self, name: str) -> Account | None:
        return self.db.scalar(select(Account).where(Account.name == name))

    def list_all(self) -> list[Account]:
        return list(self.db.scalars(select(Account).order_by(Account.id)))

    def list_active(self) -> list[Account]:
        return list(
            self.db.scalars(
                select(Account).where(Account.is_active.is_(True)).order_by(Account.id)
            )
        )

    def list_active_linked(self) -> list[Account]:
        return list(
            self.db.scalars(
                select(Account)
                .where(
                    Account.is_active.is_(True),
                    Account.sync_mode.in_(("FULL_AUTO", "SYNC_ONLY")),
                )
                .order_by(Account.id)
            )
        )

    def update_sync_success(
        self,
        account: Account,
        *,
        cash_balance_krw: Decimal | None,
        cash_balance_usd: Decimal | None,
        synced_at: datetime,
    ) -> Account:
        if cash_balance_krw is not None:
            account.cash_balance_krw = cash_balance_krw
        if cash_balance_usd is not None:
            account.cash_balance_usd = cash_balance_usd
        account.last_synced_at = synced_at
        account.last_sync_status = "SUCCESS"
        account.last_sync_error = None
        self.db.flush()
        return account

    def update_sync_failure(self, account: Account, error_message: str) -> Account:
        account.last_sync_status = "FAILED"
        account.last_sync_error = error_message[:500]
        self.db.flush()
        return account

    def get_latest_account_sync_time(self) -> datetime | None:
        return self.db.scalar(
            select(func.max(Account.last_synced_at)).where(Account.last_sync_status == "SUCCESS")
        )

    def delete(self, account: Account) -> None:
        self.db.delete(account)
        self.db.flush()

    def count_holdings(self, account_id: int) -> int:
        return (
            self.db.scalar(
                select(func.count()).select_from(Holding).where(Holding.account_id == account_id)
            )
            or 0
        )
