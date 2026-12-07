from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import utcnow
from app.models import MonthlySnapshot

TOTAL_KEY = "__TOTAL__"


class SnapshotRepo:
    def __init__(self, db: Session) -> None:
        self.db = db

    def find(self, year_month: str, scope_type: str, key: str) -> MonthlySnapshot | None:
        return self.db.scalar(
            select(MonthlySnapshot).where(
                MonthlySnapshot.year_month == year_month,
                MonthlySnapshot.scope_type == scope_type,
                MonthlySnapshot.portfolio_key_snapshot == key,
            )
        )

    def upsert(
        self,
        *,
        year_month: str,
        scope_type: str,
        portfolio_id: int | None,
        portfolio_key: str,
        monthly_contribution_krw,
        cumulative_principal_krw,
        total_eval_krw,
        profit_krw,
        return_pct,
        source: str,
        captured_at: datetime | None = None,
    ) -> MonthlySnapshot:
        row = self.find(year_month, scope_type, portfolio_key)
        if row is None:
            row = MonthlySnapshot(
                year_month=year_month, scope_type=scope_type, portfolio_key_snapshot=portfolio_key
            )
            self.db.add(row)
        row.portfolio_id = portfolio_id
        row.monthly_contribution_krw = monthly_contribution_krw
        row.cumulative_principal_krw = cumulative_principal_krw
        row.total_eval_krw = total_eval_krw
        row.profit_krw = profit_krw
        row.return_pct = return_pct
        row.source = source
        row.captured_at = captured_at or utcnow()
        self.db.flush()
        return row

    def get(self, snapshot_id: int) -> MonthlySnapshot | None:
        return self.db.get(MonthlySnapshot, snapshot_id)

    def delete(self, row: MonthlySnapshot) -> None:
        self.db.delete(row)
        self.db.flush()

    def get_previous_snapshot(
        self, year_month: str, scope_type: str, portfolio_key: str
    ) -> MonthlySnapshot | None:
        return self.db.scalar(
            select(MonthlySnapshot)
            .where(
                MonthlySnapshot.year_month < year_month,
                MonthlySnapshot.scope_type == scope_type,
                MonthlySnapshot.portfolio_key_snapshot == portfolio_key,
            )
            .order_by(MonthlySnapshot.year_month.desc())
            .limit(1)
        )

    def list_by_scope(
        self, scope_type: str = "TOTAL", portfolio_key: str | None = None
    ) -> list[MonthlySnapshot]:
        stmt = select(MonthlySnapshot).where(MonthlySnapshot.scope_type == scope_type)
        if scope_type == "TOTAL":
            stmt = stmt.where(MonthlySnapshot.portfolio_key_snapshot == TOTAL_KEY)
        elif portfolio_key is not None:
            stmt = stmt.where(MonthlySnapshot.portfolio_key_snapshot == portfolio_key)
        return list(self.db.scalars(stmt.order_by(MonthlySnapshot.year_month.asc())))

    def list_portfolio_keys(self) -> list[str]:
        rows = self.db.scalars(
            select(MonthlySnapshot.portfolio_key_snapshot)
            .where(MonthlySnapshot.scope_type == "PORTFOLIO")
            .distinct()
            .order_by(MonthlySnapshot.portfolio_key_snapshot)
        )
        return list(rows)

    def update_snapshot(
        self,
        row: MonthlySnapshot,
        *,
        monthly_contribution_krw,
        cumulative_principal_krw,
        total_eval_krw,
        profit_krw,
        return_pct,
        captured_at: datetime | None = None,
    ) -> MonthlySnapshot:
        row.monthly_contribution_krw = monthly_contribution_krw
        row.cumulative_principal_krw = cumulative_principal_krw
        row.total_eval_krw = total_eval_krw
        row.profit_krw = profit_krw
        row.return_pct = return_pct
        row.captured_at = captured_at or utcnow()
        self.db.flush()
        return row

    def list_all(self) -> list[MonthlySnapshot]:
        return list(
            self.db.scalars(
                select(MonthlySnapshot).order_by(
                    MonthlySnapshot.year_month, MonthlySnapshot.portfolio_key_snapshot
                )
            )
        )
