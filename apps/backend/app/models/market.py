from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.security import utcnow
from app.models import enums as e
from app.models.auth import enum_col


class MarketQuote(Base):
    __tablename__ = "market_quotes"
    __table_args__ = (UniqueConstraint("ticker", "market_type", name="uq_quote_ticker_market"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ticker: Mapped[str] = mapped_column(String(50), nullable=False)
    market_type: Mapped[str] = mapped_column(enum_col(e.MARKET_TYPES, "market_type"), nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(20, 4), nullable=False)
    currency: Mapped[str] = mapped_column(enum_col(e.CURRENCIES, "currency"), nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    fetch_status: Mapped[str] = mapped_column(
        enum_col(e.FETCH_STATUSES, "fetch_status"), default="SUCCESS", nullable=False
    )
    error_message: Mapped[str | None] = mapped_column(String(500))


class FxRate(Base):
    __tablename__ = "fx_rates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pair: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    rate: Mapped[Decimal] = mapped_column(Numeric(20, 4), nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    fetch_status: Mapped[str] = mapped_column(
        enum_col(e.FETCH_STATUSES, "fetch_status"), default="SUCCESS", nullable=False
    )
    error_message: Mapped[str | None] = mapped_column(String(500))
