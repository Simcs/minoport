"""Unit 3 API 통합 테스트 (TestClient + Mock 브로커)."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.adapters.broker_base import (
    BrokerAdapter,
    BrokerCancelResult,
    BrokerOrderRequest,
    BrokerOrderResult,
    BrokerOrderStatus,
    VerifyResult,
)
from app.core.deps import get_db, get_vault
from app.main import create_app
from app.models import Account, AssetClass, BrokerCredential, Holding, MarketQuote, Portfolio


class _MockTradeAdapter(BrokerAdapter):
    provider = "UPBIT"

    def verify_connection(self) -> VerifyResult:
        return VerifyResult(True, "ok")

    def place_order(self, order: BrokerOrderRequest, *, access_token: str | None = None) -> BrokerOrderResult:
        return BrokerOrderResult(
            True, "MOCK-ORD-1", "SUBMITTED", order.quantity, order.limit_price_native, "ok"
        )

    def get_order_status(self, broker_order_id: str, **kwargs) -> BrokerOrderStatus:
        return BrokerOrderStatus(broker_order_id, "FILLED", Decimal("1"), Decimal("100000"), Decimal("0"))

    def cancel_order(self, broker_order_id: str, **kwargs) -> BrokerCancelResult:
        return BrokerCancelResult(True, broker_order_id, "cancelled")


@pytest.fixture()
def client_and_seed(session_factory, vault):
    app = create_app()

    def _override_db():
        s = session_factory()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_vault] = lambda: vault
    app.state.trading_adapter_factory = lambda *_: _MockTradeAdapter()

    with TestClient(app) as client:
        # 관리자 등록 및 로그인
        client.post("/api/auth/setup", json={"username": "admin", "password": "Password123!"})
        login = client.post("/api/auth/login", json={"username": "admin", "password": "Password123!"})
        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        s = session_factory()
        cred = BrokerCredential(
            provider="UPBIT",
            label="업비트",
            encrypted_app_key=vault.encrypt_secret("SUPER_SECRET_APP_KEY_XYZ"),
            encrypted_app_secret=vault.encrypt_secret("SUPER_SECRET_APP_SEC_XYZ"),
            masked_app_key="SUPE****",
            last_verify_status="SUCCESS",
        )
        s.add(cred)
        s.flush()
        acc_auto = Account(
            name="업비트자동", institution_name="업비트", account_type="CRYPTO",
            sync_mode="FULL_AUTO", credential_id=cred.id, cash_balance_krw=Decimal("1000000"),
        )
        acc_manual = Account(
            name="CMA수동", institution_name="미래에셋", account_type="CMA",
            sync_mode="MANUAL", encrypted_account_number=vault.encrypt_secret("9988776655"),
            account_number_masked="****6655",
        )
        s.add_all([acc_auto, acc_manual])
        s.flush()

        pf = Portfolio(name="메인포트", rebalance_month=12, rebalance_day=5)
        s.add(pf)
        s.flush()
        ac1 = AssetClass(portfolio_id=pf.id, name="암호화폐", target_weight_pct=Decimal("50.00"))
        ac2 = AssetClass(portfolio_id=pf.id, name="현금", target_weight_pct=Decimal("50.00"))
        s.add_all([ac1, ac2])
        s.flush()

        h1 = Holding(
            asset_class_id=ac1.id, account_id=acc_auto.id, name="비트코인", ticker="KRW-BTC",
            market_type="UPBIT_CRYPTO", currency="KRW", sub_target_weight_pct=Decimal("100.00"),
            quantity=Decimal("0.01"), invested_amount_krw=Decimal("1000000"), avg_buy_price_krw=Decimal("100000000"),
        )
        h2 = Holding(
            asset_class_id=ac2.id, account_id=acc_manual.id, name="CMA RP", ticker="CASH_RP",
            market_type="FIXED_CASH", currency="KRW", sub_target_weight_pct=Decimal("100.00"),
            quantity=Decimal("500000"), invested_amount_krw=Decimal("500000"), avg_buy_price_krw=Decimal("1"),
            manual_price_override=Decimal("1"),
        )
        s.add_all([h1, h2])
        s.add(
            MarketQuote(
                ticker="KRW-BTC", market_type="UPBIT_CRYPTO", price=Decimal("100000000"),
                currency="KRW", fetched_at=datetime.now(timezone.utc), fetch_status="SUCCESS",
            )
        )
        s.commit()
        pf_id = pf.id
        s.close()

        yield client, headers, pf_id


def test_unit3_unauthenticated_returns_401(client_and_seed):
    client, _, _ = client_and_seed
    assert client.get("/api/trading/funding-sources").status_code == 401
    assert client.get("/api/snapshots").status_code == 401
    assert client.get("/api/data/export?format=json").status_code == 401


def test_unit3_trading_snapshots_and_export_flow(client_and_seed):
    client, headers, pf_id = client_and_seed

    # 1. 여유금 소스 조회
    fs = client.get("/api/trading/funding-sources", headers=headers)
    assert fs.status_code == 200
    assert len(fs.json()["sources"]) == 2

    # 2. 계획 산출 (0원 입력 400 차단)
    bad = client.post(
        "/api/trading/plan",
        json={"portfolio_id": pf_id, "batch_type": "MONTHLY_BUY", "deposit_amount_krw": 0},
        headers=headers,
    )
    assert bad.status_code == 400

    plan = client.post(
        "/api/trading/plan",
        json={"portfolio_id": pf_id, "batch_type": "MONTHLY_BUY", "deposit_amount_krw": 1000000, "persist": True},
        headers=headers,
    )
    assert plan.status_code == 200
    batch_id = plan.json()["batch_id"]
    assert batch_id is not None

    # 3. 승인 후 실주문 실행 + 중복 실행 409 차단
    exec_res = client.post(
        f"/api/trading/batches/{batch_id}/execute",
        json={"execution_mode": "APPROVAL_EXECUTE"},
        headers=headers,
    )
    assert exec_res.status_code == 200
    assert exec_res.json()["batch"]["status"] == "COMPLETED"

    dup_res = client.post(
        f"/api/trading/batches/{batch_id}/execute",
        json={"execution_mode": "DRY_RUN"},
        headers=headers,
    )
    assert dup_res.status_code == 409

    # 4. 수동 가이드 체결 반영 + 초과 매도/중복 반영 검증
    manual_item = next(i for i in exec_res.json()["items"] if i["channel"] == "MANUAL_GUIDE")
    confirm_res = client.post(
        f"/api/trading/items/{manual_item['id']}/confirm-manual",
        json={"executed_qty": "100000", "executed_price_krw": "1"},
        headers=headers,
    )
    assert confirm_res.status_code == 200
    assert confirm_res.json()["status"] == "MANUAL_CONFIRMED"

    dup_confirm = client.post(
        f"/api/trading/items/{manual_item['id']}/confirm-manual",
        json={},
        headers=headers,
    )
    assert dup_confirm.status_code == 409

    # 5. 월별 스냅샷 캡처 + 과거 보정
    cap = client.post("/api/snapshots/capture", json={"year_month": "2026-12"}, headers=headers)
    assert cap.status_code == 200
    assert len(cap.json()) == 2
    snap_id = cap.json()[0]["id"]

    patch_res = client.patch(
        f"/api/snapshots/{snap_id}",
        json={"monthly_contribution_krw": "500000", "cumulative_principal_krw": "1500000", "total_eval_krw": "1650000"},
        headers=headers,
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["return_pct"] == "10.0000"

    hist = client.get("/api/snapshots?scope_type=TOTAL", headers=headers)
    assert hist.status_code == 200
    assert len(hist.json()["items"]) == 1

    # 6. JSON/CSV 백업 다운로드 (비밀키 미포함)
    exp_json = client.get("/api/data/export?format=json", headers=headers)
    assert exp_json.status_code == 200
    raw_json = exp_json.text
    assert "SUPER_SECRET_APP_KEY_XYZ" not in raw_json
    assert "9988776655" not in raw_json
    assert "encrypted_app_key" not in raw_json

    exp_csv = client.get("/api/data/export?format=csv&target=all", headers=headers)
    assert exp_csv.status_code == 200
    assert exp_csv.headers["content-type"].startswith("application/zip")
