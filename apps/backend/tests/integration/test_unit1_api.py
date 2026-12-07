"""Unit 1 API 통합 테스트 (TestClient + 외부 브로커 Mock)."""
from __future__ import annotations

import json
from decimal import Decimal
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.adapters.broker_base import VerifyResult
from app.core.deps import get_db, get_vault
from app.main import create_app
from app.models import MonthlySnapshot, TradeBatch, TradeOrderItem
from tests.sample_sheet import sample_csv_bytes, sample_xlsx_bytes


@pytest.fixture()
def client(session_factory, vault):
    application = create_app()

    def _override_db():
        s = session_factory()
        try:
            yield s
        finally:
            s.close()

    application.dependency_overrides[get_db] = _override_db
    application.dependency_overrides[get_vault] = lambda: vault
    with TestClient(application) as tc:
        yield tc
    application.dependency_overrides.clear()


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _setup_and_login(client: TestClient) -> str:
    r = client.post("/api/auth/setup", json={"username": "admin", "password": "Password123!"})
    assert r.status_code == 201
    return r.json()["access_token"]


def test_health_and_setup_login_flow(client: TestClient):
    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get("/api/auth/setup-status").json() == {"needs_setup": True}
    assert client.get("/api/auth/me").status_code == 401

    token = _setup_and_login(client)
    assert client.get("/api/auth/setup-status").json() == {"needs_setup": False}

    # 중복 셋업 409 차단
    dup = client.post("/api/auth/setup", json={"username": "admin2", "password": "Password123!"})
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "SETUP_ALREADY_COMPLETED"

    # me 및 login 검증
    me = client.get("/api/auth/me", headers=_auth_header(token))
    assert me.status_code == 200
    assert me.json()["username"] == "admin"

    login_ok = client.post("/api/auth/login", json={"username": "admin", "password": "Password123!"})
    assert login_ok.status_code == 200
    assert "access_token" in login_ok.json()


def test_change_password_and_api_token_lifecycle(client: TestClient):
    token = _setup_and_login(client)
    headers = _auth_header(token)

    bad = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={"current_password": "wrong-password", "new_password": "NewPassword123!"},
    )
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "INVALID_CURRENT_PASSWORD"

    ok = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={"current_password": "Password123!", "new_password": "NewPassword123!"},
    )
    assert ok.status_code == 200

    # API 토큰 발급/인증/폐기
    created = client.post("/api/auth/api-tokens", headers=headers, json={"name": "cli-bot"})
    assert created.status_code == 201
    raw_token = created.json()["token"]
    token_id = created.json()["id"]
    assert raw_token.startswith("mpk_")

    # 목록에서는 원문 토큰 미노출
    listed = client.get("/api/auth/api-tokens", headers=headers).json()
    assert len(listed) == 1
    assert "token" not in listed[0]

    # 장기 토큰으로 인증 성공
    assert client.get("/api/auth/me", headers=_auth_header(raw_token)).status_code == 200

    # 폐기 후 즉시 401
    assert client.delete(f"/api/auth/api-tokens/{token_id}", headers=headers).status_code == 200
    assert client.get("/api/auth/me", headers=_auth_header(raw_token)).status_code == 401


def test_credentials_and_accounts_and_secret_non_exposure(client: TestClient):
    headers = _auth_header(_setup_and_login(client))
    raw_key = "MY_SUPER_SECRET_KEY_123456"
    raw_sec = "MY_SUPER_SECRET_VALUE_987654"
    c_res = client.post(
        "/api/credentials",
        headers=headers,
        json={"provider": "KIS_PAPER", "label": "모의계좌", "app_key": raw_key, "app_secret": raw_sec},
    )
    assert c_res.status_code == 201
    body_text = json.dumps(c_res.json())
    assert raw_key not in body_text
    assert raw_sec not in body_text
    assert "encrypted_" not in body_text
    cred_id = c_res.json()["id"]

    # 연동 테스트 (브로커 HTTP Mock)
    with patch("app.services.credential_service.KisBrokerAdapter.issue_token") as m_tok, patch(
        "app.services.credential_service.KisBrokerAdapter.check_token"
    ) as m_chk:
        from datetime import timedelta
        from app.core.security import utcnow

        m_tok.return_value = ("kis-tok-123", utcnow() + timedelta(hours=12))
        m_chk.return_value = VerifyResult(True, "KIS 연결 성공")
        v_res = client.post(f"/api/credentials/{cred_id}/verify", headers=headers)
        assert v_res.status_code == 200
        assert v_res.json()["success"] is True

    # FULL_AUTO 자격증명 누락 시 422
    bad_acc = client.post(
        "/api/accounts",
        headers=headers,
        json={
            "name": "불량계좌",
            "institution_name": "한투",
            "account_type": "BROKERAGE",
            "sync_mode": "FULL_AUTO",
        },
    )
    assert bad_acc.status_code == 422
    assert bad_acc.json()["error"]["code"] == "INVALID_SYNC_MODE_CONFIG"

    # KIS 계좌번호 누락 시 422
    bad_kis = client.post(
        "/api/accounts",
        headers=headers,
        json={
            "name": "번호누락",
            "institution_name": "한투",
            "account_type": "BROKERAGE",
            "sync_mode": "FULL_AUTO",
            "credential_id": cred_id,
        },
    )
    assert bad_kis.status_code == 422

    # 정상 계좌 생성 시 자격증명 삭제 409 차단
    acc_res = client.post(
        "/api/accounts",
        headers=headers,
        json={
            "name": "한투위탁",
            "institution_name": "한국투자증권",
            "account_type": "BROKERAGE",
            "sync_mode": "FULL_AUTO",
            "credential_id": cred_id,
            "account_number": "12345678-01",
        },
    )
    assert acc_res.status_code == 201
    assert acc_res.json()["account_number_masked"] == "****8-01"
    assert "12345678-01" not in json.dumps(acc_res.json())

    del_cred = client.delete(f"/api/credentials/{cred_id}", headers=headers)
    assert del_cred.status_code == 409
    assert del_cred.json()["error"]["code"] == "ENTITY_IN_USE"


def test_portfolio_weights_and_delete_preserves_history(client: TestClient, db):
    headers = _auth_header(_setup_and_login(client))
    acc = client.post(
        "/api/accounts",
        headers=headers,
        json={
            "name": "수동계좌",
            "institution_name": "삼성증권",
            "account_type": "ISA",
            "sync_mode": "MANUAL",
        },
    ).json()

    pf = client.post(
        "/api/portfolios",
        headers=headers,
        json={"name": "은퇴포트폴리오", "monthly_budget_krw": "1000000"},
    ).json()
    pid = pf["id"]

    # 비중 합 != 100 -> 422
    bad_w = client.put(
        f"/api/portfolios/{pid}/asset-classes",
        headers=headers,
        json={"asset_classes": [{"name": "주식", "target_weight_pct": "60.00"}]},
    )
    assert bad_w.status_code == 422
    assert bad_w.json()["error"]["code"] == "WEIGHT_SUM_NOT_100"

    # 비중 합 == 100 -> 200
    ok_w = client.put(
        f"/api/portfolios/{pid}/asset-classes",
        headers=headers,
        json={
            "asset_classes": [
                {"name": "주식", "target_weight_pct": "70.00"},
                {"name": "현금", "target_weight_pct": "30.00"},
            ]
        },
    )
    assert ok_w.status_code == 200
    ac_id = ok_w.json()["asset_classes"][0]["id"]

    # 하위 종목 1개 저장 시 자동 100.00 정규화
    h_res = client.put(
        f"/api/asset-classes/{ac_id}/holdings",
        headers=headers,
        json={
            "holdings": [
                {
                    "account_id": acc["id"],
                    "name": "삼성전자",
                    "ticker": "005930",
                    "market_type": "KRX_EQUITY",
                    "currency": "KRW",
                    "sub_target_weight_pct": "50.00",
                    "quantity": "10",
                    "invested_amount_krw": "700000",
                }
            ]
        },
    )
    assert h_res.status_code == 200
    assert h_res.json()["holdings"][0]["sub_target_weight_pct"] == "100.00"
    holding_id = h_res.json()["holdings"][0]["id"]

    # 하위 종목이 있는 계좌 삭제 시 409 차단
    assert client.delete(f"/api/accounts/{acc['id']}", headers=headers).status_code == 409

    # 과거 매매 이력 및 스냅샷 생성 후 포트폴리오 삭제 -> 이력 SET NULL 보존 검증
    batch = TradeBatch(
        portfolio_id=pid,
        portfolio_name_snapshot="은퇴포트폴리오",
        batch_type="MONTHLY_BUY",
        allocation_mode="FIXED_WEIGHT",
        execution_mode="DRY_RUN",
        deposit_amount_krw=Decimal("1000000"),
        usd_krw_rate_snapshot=Decimal("1350.0000"),
        status="DRY_RUN",
    )
    db.add(batch)
    db.flush()
    db.add(
        TradeOrderItem(
            batch_id=batch.id,
            holding_id=holding_id,
            account_id=acc["id"],
            account_name_snapshot="수동계좌",
            asset_class_name_snapshot="주식",
            holding_name_snapshot="삼성전자",
            ticker_snapshot="005930",
            channel="MANUAL_GUIDE",
            side="BUY",
            price_type="MARKET",
            requested_qty=Decimal("10"),
            requested_price_krw=Decimal("70000"),
            requested_amount_krw=Decimal("700000"),
            status="DRY_RUN",
        )
    )
    db.add(
        MonthlySnapshot(
            year_month="2026-11",
            scope_type="PORTFOLIO",
            portfolio_id=pid,
            portfolio_key_snapshot=f"PORTFOLIO:{pid}",
            monthly_contribution_krw=Decimal("1000000"),
            cumulative_principal_krw=Decimal("1000000"),
            total_eval_krw=Decimal("1050000"),
            profit_krw=Decimal("50000"),
            source="MANUAL_CAPTURE",
        )
    )
    db.commit()

    assert client.delete(f"/api/portfolios/{pid}", headers=headers).status_code == 204
    db.expire_all()
    preserved_batch = db.get(TradeBatch, batch.id)
    assert preserved_batch is not None
    assert preserved_batch.portfolio_id is None
    assert preserved_batch.portfolio_name_snapshot == "은퇴포트폴리오"


def test_sheet_import_preview_and_execute_api(client: TestClient):
    headers = _auth_header(_setup_and_login(client))

    # XLSX 미리보기
    xlsx = sample_xlsx_bytes()
    prev = client.post(
        "/api/data/sheet-import/preview",
        headers=headers,
        files={"file": ("minoport.xlsx", xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert prev.status_code == 200
    pdata = prev.json()
    assert pdata["errors"] == []
    assert pdata["snapshot_count"] == 2
    assert len(pdata["portfolios"]) == 2

    # CSV REPLACE 이관 실행
    csv_bytes = sample_csv_bytes()
    exe = client.post(
        "/api/data/sheet-import/execute",
        headers=headers,
        files={"file": ("minoport.csv", csv_bytes, "text/csv")},
        data={"mode": "REPLACE"},
    )
    assert exe.status_code == 200
    edata = exe.json()
    assert edata["portfolios_created"] == 2
    assert edata["snapshots_upserted"] == 2

    # 이관된 포트폴리오 조회 확인
    pfs = client.get("/api/portfolios", headers=headers).json()
    assert len(pfs) == 2
