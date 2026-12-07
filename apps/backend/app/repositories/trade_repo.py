"""TradeBatch 및 TradeOrderItem 영속성 리포지토리."""
from __future__ import annotations

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models import TradeBatch, TradeOrderItem


class TradeRepo:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create_batch_with_items(
        self, batch: TradeBatch, items: list[TradeOrderItem]
    ) -> TradeBatch:
        self.db.add(batch)
        self.db.flush()
        for item in items:
            item.batch_id = batch.id
            self.db.add(item)
        self.db.flush()
        return batch

    def get_batch(self, batch_id: int) -> TradeBatch | None:
        return self.db.get(TradeBatch, batch_id)

    def get_items_by_batch(self, batch_id: int) -> list[TradeOrderItem]:
        return list(
            self.db.scalars(
                select(TradeOrderItem)
                .where(TradeOrderItem.batch_id == batch_id)
                .order_by(TradeOrderItem.id)
            )
        )

    def list_batches(
        self,
        *,
        portfolio_id: int | None = None,
        execution_mode: str | None = None,
        batch_type: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[TradeBatch]:
        stmt = select(TradeBatch)
        if portfolio_id is not None:
            stmt = stmt.where(TradeBatch.portfolio_id == portfolio_id)
        if execution_mode is not None:
            stmt = stmt.where(TradeBatch.execution_mode == execution_mode)
        if batch_type is not None:
            stmt = stmt.where(TradeBatch.batch_type == batch_type)
        stmt = stmt.order_by(TradeBatch.created_at.desc(), TradeBatch.id.desc())
        stmt = stmt.limit(limit).offset(offset)
        return list(self.db.scalars(stmt))

    def transition_batch_to_executing(self, batch_id: int) -> bool:
        """PENDING_APPROVAL -> EXECUTING 원자적 조건부 전이. 성공 시 True."""
        res = self.db.execute(
            update(TradeBatch)
            .where(TradeBatch.id == batch_id, TradeBatch.status == "PENDING_APPROVAL")
            .values(status="EXECUTING")
        )
        self.db.flush()
        return (res.rowcount or 0) == 1

    def get_item(self, item_id: int) -> TradeOrderItem | None:
        return self.db.get(TradeOrderItem, item_id)

    def count_items_by_batch_and_status(self, batch_id: int, status: str) -> int:
        cnt = self.db.scalar(
            select(func.count(TradeOrderItem.id)).where(
                TradeOrderItem.batch_id == batch_id,
                TradeOrderItem.status == status,
            )
        )
        return int(cnt or 0)
