"""업비트 공개 시세 API 배치 조회기 (GET /v1/ticker)."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Sequence

import httpx

from app.adapters.market_data_base import MarketDataProvider, QuoteResult, QuoteTarget

UPBIT_TICKER_URL = "https://api.upbit.com/v1/ticker"


class UpbitQuoteProvider(MarketDataProvider):
    def __init__(
        self,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = 10.0,
    ) -> None:
        self._transport = transport
        self._timeout = timeout

    async def fetch_quotes(self, targets: Sequence[QuoteTarget]) -> list[QuoteResult]:
        if not targets:
            return []
        markets = ",".join(t.ticker.strip().upper() for t in targets)
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout, transport=self._transport
            ) as client:
                resp = await client.get(UPBIT_TICKER_URL, params={"markets": markets})
        except httpx.HTTPError as exc:
            msg = f"업비트 공개 시세 요청 실패: {type(exc).__name__}"
            return [
                QuoteResult(
                    ticker=t.ticker,
                    market_type=t.market_type,
                    success=False,
                    currency=t.currency,
                    error_message=msg,
                )
                for t in targets
            ]

        if resp.status_code != 200:
            msg = f"업비트 공개 시세 HTTP {resp.status_code}"
            return [
                QuoteResult(
                    ticker=t.ticker,
                    market_type=t.market_type,
                    success=False,
                    currency=t.currency,
                    error_message=msg,
                )
                for t in targets
            ]

        try:
            rows = resp.json()
            price_by_market: dict[str, Decimal] = {}
            for row in rows:
                market = str(row.get("market", "")).upper()
                raw_price = row.get("trade_price")
                if market and raw_price is not None:
                    d = Decimal(str(raw_price))
                    if d > 0:
                        price_by_market[market] = d
        except (ValueError, TypeError, InvalidOperation) as exc:
            msg = f"업비트 시세 파싱 오류: {type(exc).__name__}"
            return [
                QuoteResult(
                    ticker=t.ticker,
                    market_type=t.market_type,
                    success=False,
                    currency=t.currency,
                    error_message=msg,
                )
                for t in targets
            ]

        results: list[QuoteResult] = []
        for t in targets:
            key = t.ticker.strip().upper()
            if key in price_by_market:
                results.append(
                    QuoteResult(
                        ticker=t.ticker,
                        market_type=t.market_type,
                        success=True,
                        price=price_by_market[key],
                        currency="KRW",
                    )
                )
            else:
                results.append(
                    QuoteResult(
                        ticker=t.ticker,
                        market_type=t.market_type,
                        success=False,
                        currency=t.currency,
                        error_message=f"업비트 응답에 {key} 없음",
                    )
                )
        return results
