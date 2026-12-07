"""일별 스냅샷 리포지토리."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import utcnow
from app.models import DailySnapshot
from app.repositories.snapshot_repo import TOTAL_KEY


class DailySnapshotRepo:
    def __init__(self, db: Session) -> None:
        self.db = db

    def find(self, snapshot_date: str, scope_type: str, key: str) -> DailySnapshot | None:
        return self.db.scalar(
            select(DailySnapshot).where(
                DailySnapshot.snapshot_date == snapshot_date,
                DailySnapshot.scope_type == scope_type,
                DailySnapshot.portfolio_key_snapshot == key,
            )
        )

    def upsert(
        self,
        *,
        snapshot_date: str,
        scope_type: str,
        portfolio_id: int | None,
        portfolio_key: str,
        total_eval_krw: Decimal,
        cumulative_principal_krw: Decimal,
        usd_krw_rate: Decimal,
        source: str,
        captured_at: datetime | None = None,
    ) -> DailySnapshot:
        row = self.find(snapshot_date, scope_type, portfolio_key)
        if row is None:
            row = DailySnapshot(
                snapshot_date=snapshot_date,
                scope_type=scope_type,
                portfolio_key_snapshot=portfolio_key,
            )
            self.db.add(row)
        row.portfolio_id = portfolio_id
        row.total_eval_krw = total_eval_krw
        row.cumulative_principal_krw = cumulative_principal_krw
        row.usd_krw_rate = usd_krw_rate
        row.source = source
        row.captured_at = captured_at or utcnow()
        self.db.flush()
        return row

    def get_on_or_before(
        self, target_date: str, scope_type: str, portfolio_key: str
    ) -> DailySnapshot | None:
        return self.db.scalar(
            select(DailySnapshot)
            .where(
                DailySnapshot.snapshot_date <= target_date,
                DailySnapshot.scope_type == scope_type,
                DailySnapshot.portfolio_key_snapshot == portfolio_key,
            )
            .order_by(DailySnapshot.snapshot_date.desc())
            .limit(1)
        )

    def get_first_in_range(
        self, from_date: str, to_date: str, scope_type: str, portfolio_key: str
    ) -> DailySnapshot | None:
        return self.db.scalar(
            select(DailySnapshot)
            .where(
                DailySnapshot.snapshot_date >= from_date,
                DailySnapshot.snapshot_date <= to_date,
                DailySnapshot.scope_type == scope_type,
                DailySnapshot.portfolio_key_snapshot == portfolio_key,
            )
            .order_by(DailySnapshot.snapshot_date.asc())
            .limit(1)
        )

    def list_range(
        self, from_date: str, to_date: str, scope_type: str, portfolio_key: str
    ) -> list[DailySnapshot]:
        return list(
            self.db.scalars(
                select(DailySnapshot)
                .where(
                    DailySnapshot.snapshot_date >= from_date,
                    DailySnapshot.snapshot_date <= to_date,
                    DailySnapshot.scope_type == scope_type,
                    DailySnapshot.portfolio_key_snapshot == portfolio_key,
                )
                .order_by(DailySnapshot.snapshot_date.asc())
            )
        )

    def get_total_date_bounds(self) -> tuple[str | None, str | None, int]:
        row = self.db.execute(
            select(
                func.min(DailySnapshot.snapshot_date),
                func.max(DailySnapshot.snapshot_date),
                func.count(DailySnapshot.id),
            ).where(
                DailySnapshot.scope_type == "TOTAL",
                DailySnapshot.portfolio_key_snapshot == TOTAL_KEY,
            )
        ).one()
        return row[0], row[1], int(row[2] or 0)
