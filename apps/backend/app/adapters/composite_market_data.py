"""전 시장 공개 시세 및 환율 통합 클라이언트 (제공자별 예외 격리)."""
from __future__ import annotations

from decimal import Decimal
from typing import Sequence

from app.adapters.krx_gold_quote_provider import KrxGoldQuoteProvider
from app.adapters.market_data_base import FxRateResult, QuoteResult, QuoteTarget
from app.adapters.upbit_quote_provider import UpbitQuoteProvider
from app.adapters.yahoo_quote_provider import YahooQuoteProvider


class CompositeMarketDataClient:
    def __init__(
        self,
        yahoo_provider: YahooQuoteProvider | None = None,
        upbit_provider: UpbitQuoteProvider | None = None,
        krx_gold_provider: KrxGoldQuoteProvider | None = None,
    ) -> None:
        self.yahoo = yahoo_provider or YahooQuoteProvider()
        self.upbit = upbit_provider or UpbitQuoteProvider()
        self.krx_gold = krx_gold_provider or KrxGoldQuoteProvider(yahoo_provider=self.yahoo)

    async def fetch_usd_krw(self) -> FxRateResult:
        try:
            return await self.yahoo.fetch_usd_krw()
        except Exception as exc:  # noqa: BLE001
            return FxRateResult(
                pair="USD_KRW",
                success=False,
                error_message=f"환율 조회 예외: {type(exc).__name__}",
            )

    async def fetch_quotes(
        self,
        targets: Sequence[QuoteTarget],
        usd_krw_rate: Decimal | None = None,
    ) -> list[QuoteResult]:
        if not targets:
            return []

        yahoo_targets: list[QuoteTarget] = []
        upbit_targets: list[QuoteTarget] = []
        gold_targets: list[QuoteTarget] = []

        for t in targets:
            if t.market_type in ("KRX_EQUITY", "US_EQUITY"):
                yahoo_targets.append(t)
            elif t.market_type == "UPBIT_CRYPTO":
                upbit_targets.append(t)
            elif t.market_type == "KRX_GOLD":
                gold_targets.append(t)
            # FIXED_CASH 는 외부 시세 조회 생략

        results: list[QuoteResult] = []
        if yahoo_targets:
            results.extend(await self._safe_fetch(self.yahoo.fetch_quotes, yahoo_targets))
        if upbit_targets:
            results.extend(await self._safe_fetch(self.upbit.fetch_quotes, upbit_targets))
        if gold_targets:
            if usd_krw_rate is not None:
                self.krx_gold.set_usd_krw_rate(usd_krw_rate)
            results.extend(await self._safe_fetch(self.krx_gold.fetch_quotes, gold_targets))
        return results

    @staticmethod
    async def _safe_fetch(fn, targets: Sequence[QuoteTarget]) -> list[QuoteResult]:
        try:
            return await fn(targets)
        except Exception as exc:  # noqa: BLE001
            msg = f"시세 제공자 예외: {type(exc).__name__}"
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
