"""MarketQuote 및 FxRate DB 캐시 조회·Upsert 리포지토리."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import utcnow
from app.models import FxRate, MarketQuote


class QuoteCacheRepo:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_quote(self, ticker: str, market_type: str) -> MarketQuote | None:
        return self.db.scalar(
            select(MarketQuote).where(
                MarketQuote.ticker == ticker,
                MarketQuote.market_type == market_type,
            )
        )

    def list_all_quotes(self) -> list[MarketQuote]:
        return list(self.db.scalars(select(MarketQuote)))

    def get_quote_map(self) -> dict[tuple[str, str], MarketQuote]:
        return {(q.ticker, q.market_type): q for q in self.list_all_quotes()}

    def upsert_quote_success(
        self,
        ticker: str,
        market_type: str,
        price: Decimal,
        currency: str,
        fetched_at: datetime | None = None,
    ) -> MarketQuote:
        ts = fetched_at or utcnow()
        existing = self.get_quote(ticker, market_type)
        if existing is not None:
            existing.price = price
            existing.currency = currency
            existing.fetched_at = ts
            existing.fetch_status = "SUCCESS"
            existing.error_message = None
            self.db.flush()
            return existing

        quote = MarketQuote(
            ticker=ticker,
            market_type=market_type,
            price=price,
            currency=currency,
            fetched_at=ts,
            fetch_status="SUCCESS",
            error_message=None,
        )
        self.db.add(quote)
        self.db.flush()
        return quote

    def upsert_quote_failure(
        self,
        ticker: str,
        market_type: str,
        currency: str,
        error_message: str,
        fetched_at: datetime | None = None,
    ) -> MarketQuote:
        """실패 시 기존 레코드의 직전 성공 가격과 fetched_at 을 보존한다."""
        ts = fetched_at or utcnow()
        msg = error_message[:500]
        existing = self.get_quote(ticker, market_type)
        if existing is not None:
            existing.fetch_status = "FAILED"
            existing.error_message = msg
            self.db.flush()
            return existing

        quote = MarketQuote(
            ticker=ticker,
            market_type=market_type,
            price=Decimal("0.0000"),
            currency=currency,
            fetched_at=ts,
            fetch_status="FAILED",
            error_message=msg,
        )
        self.db.add(quote)
        self.db.flush()
        return quote

    def get_latest_quote_sync_time(self) -> datetime | None:
        return self.db.scalar(
            select(func.max(MarketQuote.fetched_at)).where(MarketQuote.fetch_status == "SUCCESS")
        )

    def get_fx_rate(self, pair: str = "USD_KRW") -> FxRate | None:
        return self.db.scalar(select(FxRate).where(FxRate.pair == pair))

    def upsert_fx_success(
        self,
        pair: str,
        rate: Decimal,
        fetched_at: datetime | None = None,
    ) -> FxRate:
        ts = fetched_at or utcnow()
        existing = self.get_fx_rate(pair)
        if existing is not None:
            existing.rate = rate
            existing.fetched_at = ts
            existing.fetch_status = "SUCCESS"
            existing.error_message = None
            self.db.flush()
            return existing

        fx = FxRate(
            pair=pair,
            rate=rate,
            fetched_at=ts,
            fetch_status="SUCCESS",
            error_message=None,
        )
        self.db.add(fx)
        self.db.flush()
        return fx

    def upsert_fx_failure(
        self,
        pair: str,
        error_message: str,
        default_rate: Decimal,
        fetched_at: datetime | None = None,
    ) -> FxRate:
        """실패 시 기존 유효 환율과 fetched_at 을 보존하고 상태/오류만 기록한다."""
        ts = fetched_at or utcnow()
        msg = error_message[:500]
        existing = self.get_fx_rate(pair)
        if existing is not None:
            existing.fetch_status = "FAILED"
            existing.error_message = msg
            self.db.flush()
            return existing

        fx = FxRate(
            pair=pair,
            rate=default_rate,
            fetched_at=ts,
            fetch_status="FAILED",
            error_message=msg,
        )
        self.db.add(fx)
        self.db.flush()
        return fx


QuoteCacheRepository = QuoteCacheRepo
