from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models import AssetClass, Holding, Portfolio


class PortfolioRepo:
    def __init__(self, db: Session) -> None:
        self.db = db

    # --- Portfolio ---
    def add(self, portfolio: Portfolio) -> Portfolio:
        self.db.add(portfolio)
        self.db.flush()
        return portfolio

    def get(self, portfolio_id: int) -> Portfolio | None:
        return self.db.get(Portfolio, portfolio_id)

    def get_by_name(self, name: str) -> Portfolio | None:
        return self.db.scalar(select(Portfolio).where(Portfolio.name == name))

    def list_all(self) -> list[Portfolio]:
        return list(self.db.scalars(select(Portfolio).order_by(Portfolio.display_order, Portfolio.id)))

    def list_active_with_tree(self) -> list[Portfolio]:
        return list(
            self.db.scalars(
                select(Portfolio)
                .options(
                    selectinload(Portfolio.asset_classes)
                    .selectinload(AssetClass.holdings)
                    .joinedload(Holding.account)
                )
                .where(Portfolio.is_active.is_(True))
                .order_by(Portfolio.display_order, Portfolio.id)
            )
        )

    def delete(self, portfolio: Portfolio) -> None:
        """하위 종목(Holding)을 먼저 제거한 뒤 포트폴리오(자산군 CASCADE)를 삭제한다.

        이력 테이블(TradeBatch/TradeOrderItem/MonthlySnapshot)은 FK SET NULL 로 보존된다.
        """
        for ac in list(portfolio.asset_classes):
            for h in list(ac.holdings):
                self.db.delete(h)
        self.db.flush()
        self.db.expire(portfolio)
        self.db.delete(portfolio)
        self.db.flush()

    # --- AssetClass ---
    def get_asset_class(self, asset_class_id: int) -> AssetClass | None:
        return self.db.get(AssetClass, asset_class_id)

    def count_holdings_in_asset_class(self, asset_class_id: int) -> int:
        return (
            self.db.scalar(
                select(func.count())
                .select_from(Holding)
                .where(Holding.asset_class_id == asset_class_id)
            )
            or 0
        )

    def delete_asset_class(self, asset_class: AssetClass) -> None:
        self.db.delete(asset_class)
        self.db.flush()
