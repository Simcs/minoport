from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.security import utcnow
from app.models import enums as e
from app.models.auth import enum_col


class TradeBatch(Base):
    __tablename__ = "trade_batches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    portfolio_id: Mapped[int | None] = mapped_column(ForeignKey("portfolios.id", ondelete="SET NULL"))
    portfolio_name_snapshot: Mapped[str] = mapped_column(String(100), nullable=False)
    batch_type: Mapped[str] = mapped_column(enum_col(e.BATCH_TYPES, "batch_type"), nullable=False)
    allocation_mode: Mapped[str] = mapped_column(
        enum_col(e.ALLOCATION_MODES, "allocation_mode"), nullable=False
    )
    execution_mode: Mapped[str] = mapped_column(
        enum_col(e.EXECUTION_MODES, "execution_mode"), nullable=False
    )
    status: Mapped[str] = mapped_column(enum_col(e.BATCH_STATUSES, "batch_status"), nullable=False)
    deposit_amount_krw: Mapped[Decimal] = mapped_column(Numeric(20, 4), default=Decimal("0"), nullable=False)
    usd_krw_rate_snapshot: Mapped[Decimal] = mapped_column(Numeric(20, 4), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TradeOrderItem(Base):
    __tablename__ = "trade_order_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    batch_id: Mapped[int] = mapped_column(
        ForeignKey("trade_batches.id", ondelete="CASCADE"), nullable=False
    )
    holding_id: Mapped[int | None] = mapped_column(ForeignKey("holdings.id", ondelete="SET NULL"))
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id", ondelete="SET NULL"))
    account_name_snapshot: Mapped[str] = mapped_column(String(100), nullable=False)
    asset_class_name_snapshot: Mapped[str] = mapped_column(String(100), nullable=False)
    holding_name_snapshot: Mapped[str] = mapped_column(String(150), nullable=False)
    ticker_snapshot: Mapped[str] = mapped_column(String(50), nullable=False)
    channel: Mapped[str] = mapped_column(enum_col(e.CHANNELS, "channel"), nullable=False)
    side: Mapped[str] = mapped_column(enum_col(e.SIDES, "side"), nullable=False)
    price_type: Mapped[str] = mapped_column(enum_col(e.PRICE_TYPES, "price_type"), nullable=False)
    requested_qty: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    requested_price_krw: Mapped[Decimal] = mapped_column(Numeric(20, 4), nullable=False)
    requested_amount_krw: Mapped[Decimal] = mapped_column(Numeric(20, 4), nullable=False)
    executed_qty: Mapped[Decimal] = mapped_column(Numeric(24, 8), default=Decimal("0"), nullable=False)
    executed_price_krw: Mapped[Decimal | None] = mapped_column(Numeric(20, 4))
    broker_order_id: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(enum_col(e.ORDER_STATUSES, "order_status"), nullable=False)
    error_message: Mapped[str | None] = mapped_column(String(500))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class MonthlySnapshot(Base):
    __tablename__ = "monthly_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "year_month", "scope_type", "portfolio_key_snapshot", name="uq_snapshot_month_scope_key"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    year_month: Mapped[str] = mapped_column(String(7), nullable=False)
    portfolio_id: Mapped[int | None] = mapped_column(ForeignKey("portfolios.id", ondelete="SET NULL"))
    scope_type: Mapped[str] = mapped_column(enum_col(e.SCOPE_TYPES, "scope_type"), nullable=False)
    portfolio_key_snapshot: Mapped[str] = mapped_column(String(100), nullable=False)
    monthly_contribution_krw: Mapped[Decimal] = mapped_column(Numeric(20, 4), nullable=False)
    cumulative_principal_krw: Mapped[Decimal] = mapped_column(Numeric(20, 4), nullable=False)
    total_eval_krw: Mapped[Decimal] = mapped_column(Numeric(20, 4), nullable=False)
    profit_krw: Mapped[Decimal] = mapped_column(Numeric(20, 4), nullable=False)
    return_pct: Mapped[Decimal | None] = mapped_column(Numeric(9, 4))
    source: Mapped[str] = mapped_column(enum_col(e.SNAPSHOT_SOURCES, "snapshot_source"), nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class PortfolioCashFlow(Base):
    """포트폴리오별 외부 순입금(초기 기준 원금 · 입금 · 출금) 원장."""

    __tablename__ = "portfolio_cash_flows"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    portfolio_id: Mapped[int] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    flow_date: Mapped[str] = mapped_column(String(10), nullable=False, index=True)  # YYYY-MM-DD
    flow_type: Mapped[str] = mapped_column(
        enum_col(e.CASH_FLOW_TYPES, "cash_flow_type"), nullable=False
    )
    amount_krw: Mapped[Decimal] = mapped_column(Numeric(20, 4), nullable=False)
    memo: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class DailySnapshot(Base):
    """매일 자동/수동 저장되는 일별 평가금·누적 순입금 스냅샷 (From~To 기간 투자성과용)."""

    __tablename__ = "daily_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "snapshot_date",
            "scope_type",
            "portfolio_key_snapshot",
            name="uq_daily_snapshot_date_scope_key",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    snapshot_date: Mapped[str] = mapped_column(String(10), nullable=False, index=True)  # YYYY-MM-DD
    portfolio_id: Mapped[int | None] = mapped_column(ForeignKey("portfolios.id", ondelete="SET NULL"))
    scope_type: Mapped[str] = mapped_column(enum_col(e.SCOPE_TYPES, "daily_scope_type"), nullable=False)
    portfolio_key_snapshot: Mapped[str] = mapped_column(String(100), nullable=False)
    total_eval_krw: Mapped[Decimal] = mapped_column(Numeric(20, 4), nullable=False)
    cumulative_principal_krw: Mapped[Decimal] = mapped_column(Numeric(20, 4), nullable=False)
    usd_krw_rate: Mapped[Decimal] = mapped_column(Numeric(20, 4), nullable=False)
    source: Mapped[str] = mapped_column(
        enum_col(e.SNAPSHOT_SOURCES, "daily_snapshot_source"), nullable=False
    )
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
