"""공개 시세·환율 수집 추상 인터페이스 및 결과 DTO."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal
from typing import Sequence


@dataclass(frozen=True)
class QuoteTarget:
    ticker: str
    market_type: str
    currency: str
    sub_exchange: str | None = None


@dataclass(frozen=True)
class QuoteResult:
    ticker: str
    market_type: str
    success: bool
    price: Decimal | None = None
    currency: str = "KRW"
    error_message: str | None = None


@dataclass(frozen=True)
class FxRateResult:
    pair: str
    success: bool
    rate: Decimal | None = None
    error_message: str | None = None


class MarketDataProvider(ABC):
    @abstractmethod
    async def fetch_quotes(self, targets: Sequence[QuoteTarget]) -> list[QuoteResult]:
        """대상 종목들의 최신 시세를 조회해 QuoteResult 목록으로 반환한다."""
