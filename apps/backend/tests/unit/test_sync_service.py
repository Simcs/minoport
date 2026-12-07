"""SyncService Mock 기반 단위 테스트: 매핑, 부분실패 Fallback, 잠금/쿨다운, 수동 보정."""
from datetime import datetime, timezone
from decimal import Decimal
import asyncio

import pytest

from app.adapters.broker_base import BrokerAccountSnapshot, BrokerHoldingItem
from app.adapters.market_data_base import FxRateResult, QuoteResult
from app.core.config import Settings
from app.core.errors import AppError
from app.models import Account, AssetClass, BrokerCredential, Holding, Portfolio
from app.repositories.quote_cache_repo import QuoteCacheRepo
from app.services.sync_service import SyncCoordinator, SyncService


class FakeMarketClient:
    def __init__(self, fx_res: FxRateResult, quote_results: list[QuoteResult]):
        self._fx = fx_res
        self._quotes = quote_results

    async def fetch_usd_krw(self) -> FxRateResult:
        return self._fx

    async def fetch_quotes(self, targets, usd_krw_rate=None):
        return self._quotes


class FakeBrokerAdapter:
    def __init__(self, snapshot: BrokerAccountSnapshot | None = None, error: Exception | None = None):
        self._snapshot = snapshot
        self._error = error

    def fetch_account_snapshot(self, **kwargs) -> BrokerAccountSnapshot:
        if self._error is not None:
            raise self._error
        assert self._snapshot is not None
        return self._snapshot


def _seed_base_data(db, vault):
    cred = BrokerCredential(
        provider="UPBIT",
        label="업비트",
        encrypted_app_key=vault.encrypt_secret("ak"),
        encrypted_app_secret=vault.encrypt_secret("sk"),
        masked_app_key="ak****",
    )
    db.add(cred)
    db.flush()

    acc_upbit = Account(
        name="업비트계좌",
        institution_name="업비트",
        account_type="CRYPTO",
        sync_mode="FULL_AUTO",
        credential_id=cred.id,
    )
    acc_manual = Account(
        name="삼성CMA",
        institution_name="삼성증권",
        account_type="CMA",
        sync_mode="MANUAL",
    )
    db.add_all([acc_upbit, acc_manual])
    db.flush()

    p = Portfolio(name="메인")
    db.add(p)
    db.flush()

    ac = AssetClass(portfolio_id=p.id, name="암호화폐", target_weight_pct=Decimal("100.00"))
    db.add(ac)
    db.flush()

    h_btc = Holding(
        asset_class_id=ac.id,
        account_id=acc_upbit.id,
        name="비트코인",
        ticker="KRW-BTC",
        market_type="UPBIT_CRYPTO",
        currency="KRW",
        sub_target_weight_pct=Decimal("50.00"),
        quantity=Decimal("1"),
        invested_amount_krw=Decimal("50000000"),
        avg_buy_price_krw=Decimal("50000000"),
    )
    h_eth = Holding(
        asset_class_id=ac.id,
        account_id=acc_upbit.id,
        name="이더리움",
        ticker="KRW-ETH",
        market_type="UPBIT_CRYPTO",
        currency="KRW",
        sub_target_weight_pct=Decimal("50.00"),
        quantity=Decimal("2"),
        invested_amount_krw=Decimal("6000000"),
        avg_buy_price_krw=Decimal("3000000"),
    )
    h_manual = Holding(
        asset_class_id=ac.id,
        account_id=acc_manual.id,
        name="발행어음",
        ticker="RP",
        market_type="FIXED_CASH",
        currency="KRW",
        sub_target_weight_pct=Decimal("0.00"),
        quantity=Decimal("1000000"),
        invested_amount_krw=Decimal("1000000"),
        avg_buy_price_krw=Decimal("1"),
    )
    db.add_all([h_btc, h_eth, h_manual])
    db.commit()
    return acc_upbit, acc_manual, h_btc, h_eth, h_manual


def _test_settings() -> Settings:
    return Settings(
        master_encryption_key="a" * 44,
        jwt_secret="b" * 40,
        sync_manual_cooldown_seconds=10,
        default_usd_krw_rate=Decimal("1350.0000"),
    )


def test_sync_mapping_sold_to_zero_and_unmatched_ignored(db, vault):
    acc_upbit, _, h_btc, h_eth, _ = _seed_base_data(db, vault)
    # 직전 유효 환율 캐시 심기
    QuoteCacheRepo(db).upsert_fx_success(
        "USD_KRW", Decimal("1380.0000"), fetched_at=datetime(2026, 12, 4, 0, 0, tzinfo=timezone.utc)
    )
    QuoteCacheRepo(db).upsert_quote_success(
        "KRW-ETH", "UPBIT_CRYPTO", Decimal("3500000"), "KRW"
    )
    db.commit()

    market_client = FakeMarketClient(
        fx_res=FxRateResult("USD_KRW", False, error_message="timeout"),
        quote_results=[
            QuoteResult("KRW-BTC", "UPBIT_CRYPTO", True, Decimal("120000000"), "KRW"),
            QuoteResult("KRW-ETH", "UPBIT_CRYPTO", False, currency="KRW", error_message="rate limit"),
        ],
    )
    snapshot = BrokerAccountSnapshot(
        cash_balance_krw=Decimal("500000"),
        cash_balance_usd=None,
        holdings=[
            BrokerHoldingItem("KRW-BTC", Decimal("1.5"), Decimal("75000000"), Decimal("50000000")),
            BrokerHoldingItem("KRW-XRP", Decimal("100"), Decimal("100000"), Decimal("1000")),
        ],
    )
    coordinator = SyncCoordinator()
    svc = SyncService(
        db,
        vault,
        market_client=market_client,
        coordinator=coordinator,
        settings=_test_settings(),
        adapter_factory=lambda *args, **kwargs: FakeBrokerAdapter(snapshot=snapshot),
    )

    res = asyncio.run(svc.run_sync(manual=True))
    assert res.quotes_succeeded == 1
    assert res.quotes_failed == 1
    assert res.accounts_succeeded == 1
    assert res.unmatched_tickers == {"업비트계좌": ["KRW-XRP"]}

    db.refresh(h_btc)
    db.refresh(h_eth)
    assert h_btc.quantity == Decimal("1.50000000")
    # 브로커 응답에 없는 등록 종목(KRW-ETH)은 삭제되지 않고 0으로 갱신
    assert h_eth.quantity == Decimal("0.00000000")
    assert h_eth.invested_amount_krw == Decimal("0.0000")

    # 부분 실패 시 직전 환율 및 시세 가격 보존
    fx = QuoteCacheRepo(db).get_fx_rate("USD_KRW")
    assert fx.rate == Decimal("1380.0000")
    assert fx.fetch_status == "FAILED"
    eth_q = QuoteCacheRepo(db).get_quote("KRW-ETH", "UPBIT_CRYPTO")
    assert eth_q.price == Decimal("3500000.0000")
    assert eth_q.fetch_status == "FAILED"

    # 10초 쿨다운 내 수동 재요청 -> 429
    with pytest.raises(AppError) as exc_info:
        asyncio.run(svc.run_sync(manual=True))
    assert exc_info.value.status_code == 429
    assert exc_info.value.code == "SYNC_COOLDOWN_ACTIVE"


def test_sync_lock_conflict_and_manual_edits(db, vault):
    _, _, h_btc, _, h_manual = _seed_base_data(db, vault)
    coordinator = SyncCoordinator()
    svc = SyncService(
        db,
        vault,
        market_client=FakeMarketClient(FxRateResult("USD_KRW", True, Decimal("1350")), []),
        coordinator=coordinator,
        settings=_test_settings(),
    )

    async def _acquire_and_conflict():
        async with coordinator.lock:
            with pytest.raises(AppError) as exc_info:
                await svc.run_sync(manual=True)
            assert exc_info.value.status_code == 409
            assert exc_info.value.code == "SYNC_ALREADY_IN_PROGRESS"

    asyncio.run(_acquire_and_conflict())

    # MANUAL 계좌 수정 성공
    updated = svc.update_manual_holding(h_manual.id, Decimal("2"), Decimal("2000000"))
    assert updated.avg_buy_price_krw == Decimal("1000000.0000")

    # FULL_AUTO 계좌 수동 잔고 수정 차단 -> 422
    with pytest.raises(AppError) as exc_info:
        svc.update_manual_holding(h_btc.id, Decimal("1"), Decimal("1000"))
    assert exc_info.value.status_code == 422
    assert exc_info.value.code == "MANUAL_EDIT_NOT_ALLOWED"

    # 수동 현재가 오버라이드: 0 이하 차단, 양수 설정, None 해제
    with pytest.raises(AppError) as exc_info:
        svc.override_manual_price(h_btc.id, Decimal("0"))
    assert exc_info.value.status_code == 422
    assert exc_info.value.code == "INVALID_MANUAL_PRICE"

    svc.override_manual_price(h_btc.id, Decimal("99000000"))
    assert h_btc.manual_price_override == Decimal("99000000.0000")
    svc.override_manual_price(h_btc.id, None)
    assert h_btc.manual_price_override is None
