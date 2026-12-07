"""Unit 2 API 통합 테스트 (TestClient + 외부 시세/브로커 Mock)."""
from __future__ import annotations

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.adapters.broker_base import BrokerAccountSnapshot, BrokerHoldingItem
from app.adapters.market_data_base import FxRateResult, QuoteResult
from app.core.deps import get_db, get_vault
from app.main import create_app
from app.models import Account, AssetClass, BrokerCredential, Holding, Portfolio
from app.routers.sync import get_sync_service
from app.services.sync_service import SyncCoordinator, SyncService


class _FakeMarketClient:
    def __init__(self, fail_quote_ticker: str | None = None):
        self.fail_quote_ticker = fail_quote_ticker

    async def fetch_usd_krw(self) -> FxRateResult:
        return FxRateResult(pair="USD_KRW", success=True, rate=Decimal("1400.0000"))

    async def fetch_quotes(self, targets, usd_krw_rate=None):
        results = []
        for t in targets:
            if self.fail_quote_ticker and t.ticker == self.fail_quote_ticker:
                results.append(
                    QuoteResult(
                        ticker=t.ticker,
                        market_type=t.market_type,
                        success=False,
                        currency=t.currency,
                        error_message="mock upstream error",
                    )
                )
            else:
                price = Decimal("400.0000") if t.currency == "USD" else Decimal("75000.0000")
                results.append(
                    QuoteResult(
                        ticker=t.ticker,
                        market_type=t.market_type,
                        success=True,
                        price=price,
                        currency=t.currency,
                    )
                )
        return results


class _FakeAdapter:
    def fetch_account_snapshot(self, **kwargs):
        return BrokerAccountSnapshot(
            cash_balance_krw=Decimal("300000.0000"),
            cash_balance_usd=None,
            holdings=[
                BrokerHoldingItem(
                    ticker="KRW-BTC",
                    quantity=Decimal("1.00000000"),
                    invested_amount_krw=Decimal("50000000.0000"),
                    avg_buy_price_krw=Decimal("50000000.0000"),
                )
            ],
        )


@pytest.fixture()
def unit2_client(session_factory, vault):
    application = create_app()
    coordinator = SyncCoordinator()
    fake_market = _FakeMarketClient()

    def _override_db():
        s = session_factory()
        try:
            yield s
        finally:
            s.close()

    def _override_sync_service():
        s = session_factory()
        try:
            yield SyncService(
                s,
                vault,
                market_client=fake_market,
                coordinator=coordinator,
                adapter_factory=lambda *args, **kwargs: _FakeAdapter(),
            )
        finally:
            s.close()

    application.dependency_overrides[get_db] = _override_db
    application.dependency_overrides[get_vault] = lambda: vault
    application.dependency_overrides[get_sync_service] = _override_sync_service
    with TestClient(application) as tc:
        yield tc, session_factory, vault, fake_market
    application.dependency_overrides.clear()


def _auth_header(client: TestClient) -> dict[str, str]:
    r = client.post("/api/auth/setup", json={"username": "admin", "password": "Password123!"})
    assert r.status_code == 201
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _seed_portfolio(session_factory, vault):
    with session_factory() as db:
        cred = BrokerCredential(
            provider="UPBIT",
            label="업비트",
            encrypted_app_key=vault.encrypt_secret("ak"),
            encrypted_app_secret=vault.encrypt_secret("sk"),
            masked_app_key="ak****",
        )
        db.add(cred)
        db.flush()

        acc_auto = Account(
            name="업비트",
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
        db.add_all([acc_auto, acc_manual])
        db.flush()

        p = Portfolio(name="메인 포트폴리오")
        db.add(p)
        db.flush()

        ac1 = AssetClass(portfolio_id=p.id, name="해외주식", target_weight_pct=Decimal("60.00"))
        ac2 = AssetClass(portfolio_id=p.id, name="암호화폐", target_weight_pct=Decimal("40.00"))
        db.add_all([ac1, ac2])
        db.flush()

        h_us = Holding(
            asset_class_id=ac1.id,
            account_id=acc_manual.id,
            name="마이크로소프트",
            ticker="MSFT",
            market_type="US_EQUITY",
            currency="USD",
            sub_target_weight_pct=Decimal("100.00"),
            quantity=Decimal("2"),
            invested_amount_krw=Decimal("1000000"),
            avg_buy_price_krw=Decimal("500000"),
        )
        h_btc = Holding(
            asset_class_id=ac2.id,
            account_id=acc_auto.id,
            name="비트코인",
            ticker="KRW-BTC",
            market_type="UPBIT_CRYPTO",
            currency="KRW",
            sub_target_weight_pct=Decimal("100.00"),
            quantity=Decimal("0"),
            invested_amount_krw=Decimal("0"),
            avg_buy_price_krw=Decimal("0"),
        )
        db.add_all([h_us, h_btc])
        db.commit()
        return h_us.id, h_btc.id


def test_unit2_unauthenticated_blocked(unit2_client):
    tc, _, _, _ = unit2_client
    assert tc.get("/api/dashboard").status_code == 401
    assert tc.get("/api/sync/status").status_code == 401
    assert tc.post("/api/sync/refresh").status_code == 401
    assert tc.patch("/api/holdings/1/manual-balance", json={"quantity": "1", "invested_amount_krw": "100"}).status_code == 401
    assert tc.patch("/api/holdings/1/manual-price", json={"manual_price_override": "100"}).status_code == 401


def test_unit2_sync_dashboard_and_manual_overrides_flow(unit2_client):
    tc, session_factory, vault, fake_market = unit2_client
    headers = _auth_header(tc)
    h_us_id, h_btc_id = _seed_portfolio(session_factory, vault)

    # 1. 수동 동기화 정상 실행
    r_sync = tc.post("/api/sync/refresh", headers=headers)
    assert r_sync.status_code == 200
    body = r_sync.json()
    assert body["fx_updated"] is True
    assert body["quotes_succeeded"] == 2
    assert body["accounts_succeeded"] == 1

    # 2. 10초 쿨다운 내 재호출 -> 429
    r_cd = tc.post("/api/sync/refresh", headers=headers)
    assert r_cd.status_code == 429
    assert r_cd.json()["error"]["code"] == "SYNC_COOLDOWN_ACTIVE"

    # 3. 동기화 상태 및 대시보드 조회
    r_status = tc.get("/api/sync/status", headers=headers)
    assert r_status.status_code == 200
    assert r_status.json()["cooldown_remaining_seconds"] > 0

    r_dash = tc.get("/api/dashboard", headers=headers)
    assert r_dash.status_code == 200
    dash = r_dash.json()
    assert dash["usd_krw_rate"] == "1400.0000"
    assert len(dash["portfolios"]) == 1
    assert len(dash["accounts"]) == 2
    # MSFT: 2 * $400 * 1400 = 1,120,000 + BTC: 1 * 75,000 = 75,000 -> 총 평가 1,195,000 (예수금 30만 미합산)
    assert Decimal(dash["total_eval_krw"]) == Decimal("1195000.0000")

    # 4. MANUAL 계좌 잔고 보정 정상 / 음수 422 / FULL_AUTO 422 차단
    r_mb = tc.patch(
        f"/api/holdings/{h_us_id}/manual-balance",
        headers=headers,
        json={"quantity": "4", "invested_amount_krw": "2000000"},
    )
    assert r_mb.status_code == 200
    assert Decimal(r_mb.json()["avg_buy_price_krw"]) == Decimal("500000.0000")

    r_mb_neg = tc.patch(
        f"/api/holdings/{h_us_id}/manual-balance",
        headers=headers,
        json={"quantity": "-1", "invested_amount_krw": "2000000"},
    )
    assert r_mb_neg.status_code == 422

    r_mb_auto = tc.patch(
        f"/api/holdings/{h_btc_id}/manual-balance",
        headers=headers,
        json={"quantity": "1", "invested_amount_krw": "1000"},
    )
    assert r_mb_auto.status_code == 422
    assert r_mb_auto.json()["error"]["code"] == "MANUAL_EDIT_NOT_ALLOWED"

    # 5. 수동 현재가 오버라이드 설정, 0 이하 422, 해제
    r_mp_bad = tc.patch(
        f"/api/holdings/{h_btc_id}/manual-price",
        headers=headers,
        json={"manual_price_override": "0"},
    )
    assert r_mp_bad.status_code == 422
    assert r_mp_bad.json()["error"]["code"] == "INVALID_MANUAL_PRICE"

    r_mp_set = tc.patch(
        f"/api/holdings/{h_btc_id}/manual-price",
        headers=headers,
        json={"manual_price_override": "100000000"},
    )
    assert r_mp_set.status_code == 200
    assert Decimal(r_mp_set.json()["manual_price_override"]) == Decimal("100000000.0000")

    r_mp_clear = tc.patch(
        f"/api/holdings/{h_btc_id}/manual-price",
        headers=headers,
        json={"manual_price_override": None},
    )
    assert r_mp_clear.status_code == 200
    assert r_mp_clear.json()["manual_price_override"] is None

    # 존재하지 않는 holding -> 404
    r_404 = tc.patch(
        "/api/holdings/99999/manual-price",
        headers=headers,
        json={"manual_price_override": "100"},
    )
    assert r_404.status_code == 404
    assert r_404.json()["error"]["code"] == "HOLDING_NOT_FOUND"
