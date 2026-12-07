"""읽기 전용 공유 링크 API 통합 테스트 (서버 단 1,000만 원 환산 & 민감정보 완전 제외 검증)."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.core.deps import get_db, get_vault
from app.main import create_app
from app.models import (
    Account,
    AssetClass,
    BrokerCredential,
    Holding,
    MarketQuote,
    MonthlySnapshot,
    Portfolio,
)


@pytest.fixture()
def share_client(session_factory, vault):
    app = create_app()

    def _override_db():
        s = session_factory()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_vault] = lambda: vault

    with TestClient(app) as client:
        client.post("/api/auth/setup", json={"username": "admin", "password": "Password123!"})
        token = client.post("/api/auth/login", json={"username": "admin", "password": "Password123!"}).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        s = session_factory()
        cred = BrokerCredential(
            provider="UPBIT", label="업비트시크릿",
            encrypted_app_key=vault.encrypt_secret("UPBIT_REAL_KEY_999"),
            encrypted_app_secret=vault.encrypt_secret("UPBIT_REAL_SEC_999"),
            masked_app_key="UPBI****",
        )
        s.add(cred)
        s.flush()
        acc = Account(
            name="비밀계좌명_9876", institution_name="삼성증권", account_type="BROKERAGE",
            sync_mode="MANUAL", encrypted_account_number=vault.encrypt_secret("1122334455"),
            account_number_masked="****4455", cash_balance_krw=Decimal("9876543"),
        )
        s.add(acc)
        s.flush()
        pf = Portfolio(name="메인포트")
        s.add(pf)
        s.flush()
        ac = AssetClass(portfolio_id=pf.id, name="국내지수", target_weight_pct=Decimal("100.00"))
        s.add(ac)
        s.flush()
        # 실제 평가금: 500주 * 100,000원 = 50,000,000원 (투자금 34,567,890원, 수익금 15,432,110원)
        h = Holding(
            asset_class_id=ac.id, account_id=acc.id, name="삼성전자", ticker="005930",
            market_type="KRX_EQUITY", currency="KRW", sub_target_weight_pct=Decimal("100.00"),
            quantity=Decimal("500"), invested_amount_krw=Decimal("34567890"), avg_buy_price_krw=Decimal("69135.78"),
        )
        s.add(h)
        s.add(
            MarketQuote(
                ticker="005930", market_type="KRX_EQUITY", price=Decimal("100000"),
                currency="KRW", fetched_at=datetime.now(timezone.utc), fetch_status="SUCCESS",
            )
        )
        s.add(
            MonthlySnapshot(
                year_month="2026-12", scope_type="TOTAL", portfolio_key_snapshot="__TOTAL__",
                monthly_contribution_krw=Decimal("5000000"),
                cumulative_principal_krw=Decimal("34567890"),
                total_eval_krw=Decimal("50000000"),
                profit_krw=Decimal("15432110"),
                return_pct=Decimal("44.6429"),
                source="MANUAL_CAPTURE",
            )
        )
        s.commit()
        s.close()

        yield client, headers


def test_share_link_lifecycle_and_strict_sanitization(share_client):
    client, headers = share_client

    # 비인증 관리 엔드포인트 401
    assert client.get("/api/share-links").status_code == 401

    # 공유 링크 생성
    created = client.post(
        "/api/share-links",
        json={"name": "지인 공유용", "expires_in_days": 7},
        headers=headers,
    )
    assert created.status_code == 201
    data = created.json()
    raw_token = data["token"]
    link_id = data["id"]

    # 비로그인으로 공개 공유 API 호출 성공
    pub = client.get(f"/api/public/share/{raw_token}")
    assert pub.status_code == 200
    body = pub.json()
    raw_text = pub.text

    # 1,000만 원 기준 비율 환산 검증 (50,000,000 -> 10,000,000, 수량 500 -> 100)
    assert Decimal(body["total_eval_krw"]) == Decimal("10000000.0000")
    h_out = body["portfolios"][0]["asset_classes"][0]["holdings"][0]
    assert Decimal(h_out["scaled_eval_krw"]) == Decimal("10000000.0000")
    assert Decimal(h_out["scaled_quantity"]) == Decimal("100.00000000")
    assert Decimal(h_out["applied_price_krw"]) == Decimal("100000.0000")
    # 월별 추이: 50,000,000 -> 10,000,000, 월순투자금 5,000,000 -> 1,000,000
    assert Decimal(body["monthly_trend"][0]["scaled_eval_krw"]) == Decimal("10000000.0000")
    assert Decimal(body["monthly_trend"][0]["scaled_monthly_contribution_krw"]) == Decimal("1000000.0000")

    # 서버 응답에 실제 금액·투자금·평단가·수익금·수익률·계좌·비밀키가 단 하나도 포함되지 않음
    for forbidden in (
        "50000000", "34567890", "15432110", "44.6429", "69135",
        "비밀계좌명_9876", "1122334455", "9876543", "UPBIT_REAL_KEY_999",
        "invested_amount", "profit_krw", "return_pct", "avg_buy_price", "cumulative_principal",
    ):
        assert forbidden not in raw_text

    # 링크 폐기 후 즉시 404 차단
    rev = client.delete(f"/api/share-links/{link_id}", headers=headers)
    assert rev.status_code == 200
    assert rev.json()["revoked_at"] is not None

    assert client.get(f"/api/public/share/{raw_token}").status_code == 404
    assert client.get("/api/public/share/invalid-token-xyz").status_code == 404
