from __future__ import annotations

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models import Holding


class HoldingRepo:
    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, holding: Holding) -> Holding:
        self.db.add(holding)
        self.db.flush()
        return holding

    def get(self, holding_id: int) -> Holding | None:
        return self.db.get(Holding, holding_id)

    def get_with_account(self, holding_id: int) -> Holding | None:
        return self.db.scalar(
            select(Holding)
            .options(joinedload(Holding.account))
            .where(Holding.id == holding_id)
        )

    def list_by_asset_class(self, asset_class_id: int) -> list[Holding]:
        return list(
            self.db.scalars(
                select(Holding)
                .where(Holding.asset_class_id == asset_class_id)
                .order_by(Holding.display_order, Holding.id)
            )
        )

    def list_active_holdings(self) -> list[Holding]:
        return list(
            self.db.scalars(
                select(Holding)
                .options(joinedload(Holding.account))
                .where(Holding.is_active.is_(True))
                .order_by(Holding.display_order, Holding.id)
            )
        )

    def list_active_by_account(self, account_id: int) -> list[Holding]:
        return list(
            self.db.scalars(
                select(Holding)
                .where(Holding.account_id == account_id, Holding.is_active.is_(True))
                .order_by(Holding.display_order, Holding.id)
            )
        )

    def find_in_asset_class(self, asset_class_id: int, account_id: int, ticker: str) -> Holding | None:
        return self.db.scalar(
            select(Holding).where(
                Holding.asset_class_id == asset_class_id,
                Holding.account_id == account_id,
                Holding.ticker == ticker,
            )
        )

    def update_balance(
        self,
        holding: Holding,
        quantity: Decimal,
        invested_amount_krw: Decimal,
        avg_buy_price_krw: Decimal,
    ) -> Holding:
        holding.quantity = quantity
        holding.invested_amount_krw = invested_amount_krw
        holding.avg_buy_price_krw = avg_buy_price_krw
        self.db.flush()
        return holding

    def update_manual_price_override(
        self, holding: Holding, manual_price_override: Decimal | None
    ) -> Holding:
        holding.manual_price_override = manual_price_override
        self.db.flush()
        return holding

    def delete(self, holding: Holding) -> None:
        """종목 삭제. 주문 이력의 holding_id 는 FK SET NULL 로 보존."""
        self.db.delete(holding)
        self.db.flush()
