"""시세·환율·브로커 잔고 동기화 및 수동 보정 서비스."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
import math
from typing import Callable

from sqlalchemy.orm import Session

from app.adapters.composite_market_data import CompositeMarketDataClient
from app.adapters.kis_adapter import KisBrokerAdapter
from app.adapters.market_data_base import QuoteTarget
from app.adapters.registry import build_adapter
from app.core.config import Settings, get_settings
from app.core.errors import (
    HOLDING_NOT_FOUND,
    INVALID_MANUAL_PRICE,
    MANUAL_EDIT_NOT_ALLOWED,
    SYNC_ALREADY_IN_PROGRESS,
    SYNC_COOLDOWN_ACTIVE,
    conflict,
    not_found,
    too_many_requests,
    unprocessable,
)
from app.core.market_hours import ALL_MARKET_SCOPES
from app.core.security import SecurityVault, ensure_utc, utcnow
from app.models import Holding
from app.repositories.account_repo import AccountRepo
from app.repositories.credential_repo import CredentialRepo
from app.repositories.holding_repo import HoldingRepo
from app.repositories.quote_cache_repo import QuoteCacheRepo
from app.services.credential_service import CredentialService


@dataclass
class SyncCoordinator:
    """프로세스 내 동기화 중복 잠금 및 수동 쿨다운 상태 관리자."""

    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    last_manual_finished_at: datetime | None = None

    def cooldown_remaining_seconds(
        self, cooldown_seconds: int, now: datetime | None = None
    ) -> int:
        if self.last_manual_finished_at is None or cooldown_seconds <= 0:
            return 0
        current = ensure_utc(now or utcnow())
        last = ensure_utc(self.last_manual_finished_at)
        assert current is not None and last is not None
        elapsed = (current - last).total_seconds()
        if elapsed >= cooldown_seconds:
            return 0
        return max(1, math.ceil(cooldown_seconds - elapsed))

    def mark_manual_completed(self, finished_at: datetime | None = None) -> None:
        self.last_manual_finished_at = ensure_utc(finished_at or utcnow())

    def reset(self) -> None:
        self.last_manual_finished_at = None


default_sync_coordinator = SyncCoordinator()


@dataclass(frozen=True)
class SyncRunSummaryData:
    synced_at: datetime
    scopes: list[str]
    fx_updated: bool
    fx_error: str | None
    quotes_succeeded: int
    quotes_failed: int
    accounts_succeeded: int
    accounts_failed: int
    unmatched_tickers: dict[str, list[str]]
    skipped_due_to_lock: bool = False


@dataclass(frozen=True)
class SyncStatusData:
    sync_in_progress: bool
    cooldown_remaining_seconds: int
    last_account_synced_at: datetime | None
    last_quote_synced_at: datetime | None
    fx_status: str
    fx_fetched_at: datetime | None


def _sanitize_error(msg: str) -> str:
    return msg.replace("\n", " ").strip()[:500]


class SyncService:
    def __init__(
        self,
        db: Session,
        vault: SecurityVault,
        *,
        market_client: CompositeMarketDataClient | None = None,
        coordinator: SyncCoordinator | None = None,
        settings: Settings | None = None,
        adapter_factory: Callable[..., object] = build_adapter,
    ) -> None:
        self.db = db
        self.vault = vault
        self.market_client = market_client or CompositeMarketDataClient()
        self.coordinator = coordinator or default_sync_coordinator
        self.settings = settings or get_settings()
        self.adapter_factory = adapter_factory
        self.account_repo = AccountRepo(db)
        self.holding_repo = HoldingRepo(db)
        self.quote_repo = QuoteCacheRepo(db)
        self.cred_repo = CredentialRepo(db)

    def get_sync_status(self) -> SyncStatusData:
        fx = self.quote_repo.get_fx_rate("USD_KRW")
        return SyncStatusData(
            sync_in_progress=self.coordinator.lock.locked(),
            cooldown_remaining_seconds=self.coordinator.cooldown_remaining_seconds(
                self.settings.sync_manual_cooldown_seconds
            ),
            last_account_synced_at=self.account_repo.get_latest_account_sync_time(),
            last_quote_synced_at=self.quote_repo.get_latest_quote_sync_time(),
            fx_status=fx.fetch_status if fx else "MISSING",
            fx_fetched_at=fx.fetched_at if fx else None,
        )

    async def run_sync(
        self, *, scopes: set[str] | None = None, manual: bool = False
    ) -> SyncRunSummaryData:
        target_scopes = set(ALL_MARKET_SCOPES) if manual or scopes is None else set(scopes)

        if self.coordinator.lock.locked():
            if manual:
                raise conflict(
                    "이미 동기화가 진행 중입니다.",
                    SYNC_ALREADY_IN_PROGRESS,
                )
            return SyncRunSummaryData(
                synced_at=utcnow(),
                scopes=sorted(target_scopes),
                fx_updated=False,
                fx_error=None,
                quotes_succeeded=0,
                quotes_failed=0,
                accounts_succeeded=0,
                accounts_failed=0,
                unmatched_tickers={},
                skipped_due_to_lock=True,
            )

        if manual:
            remaining = self.coordinator.cooldown_remaining_seconds(
                self.settings.sync_manual_cooldown_seconds
            )
            if remaining > 0:
                raise too_many_requests(
                    f"수동 동기화는 {remaining}초 후에 다시 시도할 수 있습니다.",
                    SYNC_COOLDOWN_ACTIVE,
                    {"retry_after_seconds": remaining},
                )

        async with self.coordinator.lock:
            now = utcnow()
            fx_updated = False
            fx_error: str | None = None

            # 1. 환율(USD/KRW) 동기화
            if "FX" in target_scopes:
                fx_res = await self.market_client.fetch_usd_krw()
                if fx_res.success and fx_res.rate is not None:
                    self.quote_repo.upsert_fx_success("USD_KRW", fx_res.rate, fetched_at=now)
                    fx_updated = True
                else:
                    fx_error = _sanitize_error(fx_res.error_message or "USD/KRW 환율 조회 실패")
                    self.quote_repo.upsert_fx_failure(
                        "USD_KRW",
                        fx_error,
                        default_rate=self.settings.default_usd_krw_rate,
                        fetched_at=now,
                    )

            fx_row = self.quote_repo.get_fx_rate("USD_KRW")
            effective_fx_rate = (
                fx_row.rate
                if fx_row is not None and fx_row.rate > 0
                else self.settings.default_usd_krw_rate
            )

            # 2. 등록 활성 종목 공개 시세 동기화
            active_holdings = self.holding_repo.list_active_holdings()
            unique_targets: dict[tuple[str, str], QuoteTarget] = {}
            for h in active_holdings:
                if h.market_type == "FIXED_CASH" or h.market_type not in target_scopes:
                    continue
                key = (h.ticker, h.market_type)
                if key not in unique_targets:
                    unique_targets[key] = QuoteTarget(
                        ticker=h.ticker,
                        market_type=h.market_type,
                        currency=h.currency,
                        sub_exchange=h.sub_exchange,
                    )

            quotes_succeeded = 0
            quotes_failed = 0
            if unique_targets:
                quote_results = await self.market_client.fetch_quotes(
                    list(unique_targets.values()),
                    usd_krw_rate=effective_fx_rate,
                )
                for qr in quote_results:
                    if qr.success and qr.price is not None:
                        self.quote_repo.upsert_quote_success(
                            qr.ticker, qr.market_type, qr.price, qr.currency, fetched_at=now
                        )
                        quotes_succeeded += 1
                    else:
                        self.quote_repo.upsert_quote_failure(
                            qr.ticker,
                            qr.market_type,
                            qr.currency,
                            _sanitize_error(qr.error_message or "시세 조회 실패"),
                            fetched_at=now,
                        )
                        quotes_failed += 1

            # 3. 연동 계좌(FULL_AUTO / SYNC_ONLY) 잔고 동기화
            accounts_succeeded = 0
            accounts_failed = 0
            unmatched_tickers: dict[str, list[str]] = {}
            cred_service = CredentialService(self.db, self.vault)

            for account in self.account_repo.list_active_linked():
                if account.credential_id is None:
                    continue
                cred = self.cred_repo.get(account.credential_id)
                if cred is None:
                    self.account_repo.update_sync_failure(account, "연결된 자격증명을 찾을 수 없습니다.")
                    accounts_failed += 1
                    continue

                if cred.provider == "UPBIT" and "UPBIT_CRYPTO" not in target_scopes:
                    continue
                if cred.provider in ("KIS_REAL", "KIS_PAPER") and not (
                    {"KRX_EQUITY", "US_EQUITY"} & target_scopes
                ):
                    continue

                try:
                    app_key = self.vault.decrypt_secret(cred.encrypted_app_key)
                    app_secret = self.vault.decrypt_secret(cred.encrypted_app_secret)
                    account_no = (
                        self.vault.decrypt_secret(account.encrypted_account_number)
                        if account.encrypted_account_number
                        else None
                    )
                    adapter = self.adapter_factory(
                        cred.provider, app_key, app_secret, account_number=account_no
                    )
                    access_token: str | None = None
                    if isinstance(adapter, KisBrokerAdapter):
                        access_token = cred_service.get_valid_kis_token(cred, adapter)

                    snapshot = await asyncio.to_thread(
                        adapter.fetch_account_snapshot,
                        access_token=access_token,
                        market_scopes=target_scopes,
                        usd_krw_rate=effective_fx_rate,
                    )

                    self.account_repo.update_sync_success(
                        account,
                        cash_balance_krw=snapshot.cash_balance_krw,
                        cash_balance_usd=snapshot.cash_balance_usd,
                        synced_at=now,
                    )

                    broker_by_ticker = {
                        item.ticker.strip().upper(): item for item in snapshot.holdings
                    }
                    account_holdings = self.holding_repo.list_active_by_account(account.id)
                    matched_keys: set[str] = set()

                    for h in account_holdings:
                        if h.market_type == "FIXED_CASH":
                            continue
                        if not manual and h.market_type not in target_scopes:
                            continue
                        t_key = h.ticker.strip().upper()
                        if t_key in broker_by_ticker:
                            item = broker_by_ticker[t_key]
                            self.holding_repo.update_balance(
                                h,
                                quantity=item.quantity,
                                invested_amount_krw=item.invested_amount_krw,
                                avg_buy_price_krw=item.avg_buy_price_krw,
                            )
                            matched_keys.add(t_key)
                        else:
                            # 등록 종목이 브로커 응답에 없으면(전량 매도) 0으로 갱신하고 삭제하지 않음
                            self.holding_repo.update_balance(
                                h,
                                quantity=Decimal("0.00000000"),
                                invested_amount_krw=Decimal("0.0000"),
                                avg_buy_price_krw=Decimal("0.0000"),
                            )

                    unmatched = [
                        item.ticker
                        for k, item in broker_by_ticker.items()
                        if k not in matched_keys and item.quantity > 0
                    ]
                    if unmatched:
                        unmatched_tickers[account.name] = unmatched

                    accounts_succeeded += 1
                except Exception as exc:  # noqa: BLE001
                    self.account_repo.update_sync_failure(
                        account, _sanitize_error(str(exc) or type(exc).__name__)
                    )
                    accounts_failed += 1

            self.db.commit()
            if manual:
                self.coordinator.mark_manual_completed(utcnow())

            return SyncRunSummaryData(
                synced_at=now,
                scopes=sorted(target_scopes),
                fx_updated=fx_updated,
                fx_error=fx_error,
                quotes_succeeded=quotes_succeeded,
                quotes_failed=quotes_failed,
                accounts_succeeded=accounts_succeeded,
                accounts_failed=accounts_failed,
                unmatched_tickers=unmatched_tickers,
            )

    def update_manual_holding(
        self,
        holding_id: int,
        quantity: Decimal,
        invested_amount_krw: Decimal,
    ) -> Holding:
        holding = self.holding_repo.get_with_account(holding_id)
        if holding is None:
            raise not_found("종목을 찾을 수 없습니다.", HOLDING_NOT_FOUND)
        if holding.account.sync_mode != "MANUAL":
            raise unprocessable(
                "수동 관리(MANUAL) 계좌의 종목만 직접 수량·원금을 수정할 수 있습니다.",
                MANUAL_EDIT_NOT_ALLOWED,
            )
        avg_buy = (
            Decimal("0.0000")
            if quantity == 0
            else (invested_amount_krw / quantity).quantize(
                Decimal("0.0001"), rounding=ROUND_HALF_UP
            )
        )
        self.holding_repo.update_balance(
            holding,
            quantity=quantity.quantize(Decimal("0.00000001"), rounding=ROUND_HALF_UP),
            invested_amount_krw=invested_amount_krw.quantize(
                Decimal("0.0001"), rounding=ROUND_HALF_UP
            ),
            avg_buy_price_krw=avg_buy,
        )
        self.db.commit()
        return holding

    def override_manual_price(
        self,
        holding_id: int,
        manual_price_override: Decimal | None,
    ) -> Holding:
        holding = self.holding_repo.get(holding_id)
        if holding is None:
            raise not_found("종목을 찾을 수 없습니다.", HOLDING_NOT_FOUND)
        if manual_price_override is not None and manual_price_override <= 0:
            raise unprocessable(
                "수동 현재가는 0보다 커야 합니다.",
                INVALID_MANUAL_PRICE,
            )
        val = (
            manual_price_override.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
            if manual_price_override is not None
            else None
        )
        self.holding_repo.update_manual_price_override(holding, val)
        self.db.commit()
        return holding
