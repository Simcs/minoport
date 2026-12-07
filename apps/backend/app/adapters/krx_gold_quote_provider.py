"""KRX 금현물 1g 원화 시세 조회기 (1차 네이버 금융 공개 JSON + 2차 GC=F 환산 Fallback)."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Sequence

import httpx

from app.adapters.market_data_base import MarketDataProvider, QuoteResult, QuoteTarget
from app.adapters.yahoo_quote_provider import YahooQuoteProvider

NAVER_GOLD_API_URL = (
    "https://m.stock.naver.com/front-api/marketIndex/productDetail"
    "?category=metals&reutersCode=CMDT_GD"
)
TROY_OUNCE_IN_GRAMS = Decimal("31.1034768")


def _parse_price(raw: object) -> Decimal | None:
    if raw is None:
        return None
    text = str(raw).replace(",", "").replace("원", "").strip()
    if not text:
        return None
    try:
        d = Decimal(text)
    except InvalidOperation:
        return None
    return d if d > 0 else None


class KrxGoldQuoteProvider(MarketDataProvider):
    def __init__(
        self,
        yahoo_provider: YahooQuoteProvider | None = None,
        usd_krw_rate: Decimal | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = 10.0,
    ) -> None:
        self._yahoo = yahoo_provider or YahooQuoteProvider()
        self._usd_krw_rate = usd_krw_rate
        self._transport = transport
        self._timeout = timeout

    def set_usd_krw_rate(self, rate: Decimal | None) -> None:
        self._usd_krw_rate = rate

    async def _fetch_naver_gold_1g(self) -> tuple[Decimal | None, str | None]:
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout,
                transport=self._transport,
                headers={"User-Agent": "Mozilla/5.0 (compatible; minoport/1.0)"},
            ) as client:
                resp = await client.get(NAVER_GOLD_API_URL)
        except httpx.HTTPError as exc:
            return None, f"네이버 금시세 요청 실패: {type(exc).__name__}"

        if resp.status_code != 200:
            return None, f"네이버 금시세 HTTP {resp.status_code}"

        try:
            body = resp.json()
            result = body.get("result") if isinstance(body, dict) else None
            data = result if isinstance(result, dict) else body
            if isinstance(data, dict):
                for key in ("closePrice", "calcPrice", "price", "tradePrice"):
                    parsed = _parse_price(data.get(key))
                    if parsed is not None:
                        return parsed, None
        except (ValueError, TypeError):
            return None, "네이버 금시세 파싱 오류"

        return None, "네이버 금시세 유효 가격 없음"

    async def _fetch_fallback_gold_1g(self) -> tuple[Decimal | None, str | None]:
        if self._usd_krw_rate is None or self._usd_krw_rate <= 0:
            return None, "금시세 Fallback용 USD/KRW 환율 없음"
        gc_usd = await self._yahoo.fetch_gold_futures_usd_per_oz()
        if gc_usd is None:
            return None, "GC=F 금선물 조회 실패"
        krw_per_g = (gc_usd * self._usd_krw_rate / TROY_OUNCE_IN_GRAMS).quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP
        )
        return krw_per_g, None

    async def fetch_quotes(self, targets: Sequence[QuoteTarget]) -> list[QuoteResult]:
        if not targets:
            return []
        price, err1 = await self._fetch_naver_gold_1g()
        if price is None:
            price, err2 = await self._fetch_fallback_gold_1g()
            err = f"{err1}; {err2}" if err2 else err1
        else:
            err = None

        if price is not None:
            return [
                QuoteResult(
                    ticker=t.ticker,
                    market_type=t.market_type,
                    success=True,
                    price=price,
                    currency="KRW",
                )
                for t in targets
            ]
        return [
            QuoteResult(
                ticker=t.ticker,
                market_type=t.market_type,
                success=False,
                currency=t.currency,
                error_message=err or "KRX 금현물 시세 조회 실패",
            )
            for t in targets
        ]
