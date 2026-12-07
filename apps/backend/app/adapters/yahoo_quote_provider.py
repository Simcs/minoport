"""Yahoo Finance 공개 v8 Chart API 기반 국내/미국 주식 및 USD/KRW 환율 조회기."""
from __future__ import annotations

import asyncio
from decimal import Decimal, InvalidOperation
from typing import Sequence

import httpx

from app.adapters.market_data_base import FxRateResult, MarketDataProvider, QuoteResult, QuoteTarget

YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart"
DEFAULT_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; minoport/1.0)"}


def _to_decimal(val: object) -> Decimal | None:
    if val is None:
        return None
    try:
        d = Decimal(str(val))
    except (InvalidOperation, ValueError):
        return None
    if d <= 0:
        return None
    return d


class YahooQuoteProvider(MarketDataProvider):
    def __init__(
        self,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = 10.0,
        max_concurrency: int = 4,
    ) -> None:
        self._transport = transport
        self._timeout = timeout
        self._semaphore = asyncio.Semaphore(max_concurrency)

    def _candidate_symbols(self, target: QuoteTarget) -> list[str]:
        ticker = target.ticker.strip().upper()
        if target.market_type == "KRX_EQUITY":
            if ticker.endswith(".KS") or ticker.endswith(".KQ"):
                return [ticker]
            return [f"{ticker}.KS", f"{ticker}.KQ"]
        if target.market_type == "US_EQUITY":
            return [ticker.replace(".", "-")]
        return [ticker]

    async def _fetch_symbol_price(
        self, client: httpx.AsyncClient, symbol: str
    ) -> tuple[Decimal | None, str | None]:
        url = f"{YAHOO_CHART_URL}/{symbol}"
        params = {"interval": "1d", "range": "1d"}
        last_err: str | None = None

        async with self._semaphore:
            for attempt in range(2):
                try:
                    resp = await client.get(url, params=params)
                except httpx.HTTPError as exc:
                    last_err = f"Yahoo 요청 실패: {type(exc).__name__}"
                    if attempt == 0:
                        await asyncio.sleep(0.2)
                    continue

                if resp.status_code != 200:
                    last_err = f"Yahoo HTTP {resp.status_code}"
                    if resp.status_code >= 500 and attempt == 0:
                        await asyncio.sleep(0.2)
                        continue
                    return None, last_err

                try:
                    payload = resp.json()
                    result = (payload.get("chart") or {}).get("result") or []
                    if not result:
                        return None, "Yahoo 응답 result 비어있음"
                    meta = result[0].get("meta") or {}
                    price = _to_decimal(meta.get("regularMarketPrice")) or _to_decimal(
                        meta.get("previousClose")
                    )
                    if price is None:
                        return None, "Yahoo 응답에 유효한 가격 없음"
                    return price, None
                except (ValueError, KeyError, TypeError) as exc:
                    return None, f"Yahoo 응답 파싱 오류: {type(exc).__name__}"

        return None, last_err or "Yahoo 시세 조회 실패"

    async def _fetch_target(
        self, client: httpx.AsyncClient, target: QuoteTarget
    ) -> QuoteResult:
        symbols = self._candidate_symbols(target)
        last_err: str | None = None
        for sym in symbols:
            price, err = await self._fetch_symbol_price(client, sym)
            if price is not None:
                return QuoteResult(
                    ticker=target.ticker,
                    market_type=target.market_type,
                    success=True,
                    price=price,
                    currency=target.currency,
                )
            last_err = err
        return QuoteResult(
            ticker=target.ticker,
            market_type=target.market_type,
            success=False,
            currency=target.currency,
            error_message=last_err or "시세 조회 실패",
        )

    async def fetch_quotes(self, targets: Sequence[QuoteTarget]) -> list[QuoteResult]:
        if not targets:
            return []
        async with httpx.AsyncClient(
            timeout=self._timeout, transport=self._transport, headers=DEFAULT_HEADERS
        ) as client:
            tasks = [self._fetch_target(client, t) for t in targets]
            return list(await asyncio.gather(*tasks))

    async def fetch_usd_krw(self) -> FxRateResult:
        async with httpx.AsyncClient(
            timeout=self._timeout, transport=self._transport, headers=DEFAULT_HEADERS
        ) as client:
            price, err = await self._fetch_symbol_price(client, "USDKRW=X")
        if price is not None:
            return FxRateResult(pair="USD_KRW", success=True, rate=price)
        return FxRateResult(
            pair="USD_KRW", success=False, error_message=err or "USD/KRW 환율 조회 실패"
        )

    async def fetch_gold_futures_usd_per_oz(self) -> Decimal | None:
        async with httpx.AsyncClient(
            timeout=self._timeout, transport=self._transport, headers=DEFAULT_HEADERS
        ) as client:
            price, _ = await self._fetch_symbol_price(client, "GC=F")
        return price
