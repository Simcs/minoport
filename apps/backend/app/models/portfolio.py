from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean, CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String, Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.security import utcnow
from app.models import enums as e
from app.models.auth import enum_col

ZERO = Decimal("0")


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    institution_name: Mapped[str] = mapped_column(String(100), nullable=False)
    account_type: Mapped[str] = mapped_column(enum_col(e.ACCOUNT_TYPES, "account_type"), nullable=False)
    sync_mode: Mapped[str] = mapped_column(enum_col(e.SYNC_MODES, "sync_mode"), nullable=False)
    credential_id: Mapped[int | None] = mapped_column(
        ForeignKey("broker_credentials.id", ondelete="RESTRICT")
    )
    account_number_masked: Mapped[str | None] = mapped_column(String(50))
    encrypted_account_number: Mapped[str | None] = mapped_column(Text)
    cash_balance_krw: Mapped[Decimal] = mapped_column(Numeric(20, 4), default=ZERO, nullable=False)
    cash_balance_usd: Mapped[Decimal] = mapped_column(Numeric(20, 4), default=ZERO, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_sync_status: Mapped[str] = mapped_column(
        enum_col(e.SYNC_STATUSES, "sync_status"), default="NEVER", nullable=False
    )
    last_sync_error: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class Portfolio(Base):
    __tablename__ = "portfolios"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    rebalance_month: Mapped[int | None] = mapped_column(Integer)
    rebalance_day: Mapped[int | None] = mapped_column(Integer)
    display_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    asset_classes: Mapped[list["AssetClass"]] = relationship(
        back_populates="portfolio",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="AssetClass.display_order, AssetClass.id",
    )


class AssetClass(Base):
    __tablename__ = "asset_classes"
    __table_args__ = (
        UniqueConstraint("portfolio_id", "name", name="uq_asset_class_portfolio_name"),
        CheckConstraint("target_weight_pct >= 0 AND target_weight_pct <= 100", name="ck_asset_weight"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    portfolio_id: Mapped[int] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    target_weight_pct: Mapped[Decimal] = mapped_column(Numeric(7, 2), nullable=False)
    display_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    portfolio: Mapped[Portfolio] = relationship(back_populates="asset_classes")
    holdings: Mapped[list["Holding"]] = relationship(
        back_populates="asset_class", order_by="Holding.display_order, Holding.id"
    )


class Holding(Base):
    __tablename__ = "holdings"
    __table_args__ = (
        CheckConstraint(
            "sub_target_weight_pct >= 0 AND sub_target_weight_pct <= 100", name="ck_holding_sub_weight"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    asset_class_id: Mapped[int] = mapped_column(
        ForeignKey("asset_classes.id", ondelete="RESTRICT"), nullable=False
    )
    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    ticker: Mapped[str] = mapped_column(String(50), nullable=False)
    market_type: Mapped[str] = mapped_column(enum_col(e.MARKET_TYPES, "market_type"), nullable=False)
    sub_exchange: Mapped[str | None] = mapped_column(String(20))
    currency: Mapped[str] = mapped_column(enum_col(e.CURRENCIES, "currency"), nullable=False)
    sub_target_weight_pct: Mapped[Decimal] = mapped_column(Numeric(7, 2), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(24, 8), default=ZERO, nullable=False)
    invested_amount_krw: Mapped[Decimal] = mapped_column(Numeric(20, 4), default=ZERO, nullable=False)
    avg_buy_price_krw: Mapped[Decimal] = mapped_column(Numeric(20, 4), default=ZERO, nullable=False)
    manual_price_override: Mapped[Decimal | None] = mapped_column(Numeric(20, 4))
    display_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    asset_class: Mapped[AssetClass] = relationship(back_populates="holdings")
    account: Mapped[Account] = relationship()
