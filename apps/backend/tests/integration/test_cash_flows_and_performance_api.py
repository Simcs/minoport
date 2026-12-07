"""포트폴리오 순입금 원장 · 수동 스냅샷 추가/삭제 · 구간 수익률 통합 테스트."""
from __future__ import annotations

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.core.deps import get_db, get_vault
from app.core.security import utcnow
from app.main import create_app
from app.models import Account, AssetClass, Holding, MarketQuote, Portfolio


@pytest.fixture()
def cf_client(session_factory, vault):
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
        token = client.post(
            "/api/auth/login", json={"username": "admin", "password": "Password123!"}
        ).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        s = session_factory()
        acc = Account(
            name="삼성위탁",
            institution_name="삼성증권",
            account_type="BROKERAGE",
            sync_mode="MANUAL",
        )
        s.add(acc)
        pf = Portfolio(name="메인 포트폴리오", display_order=1)
        s.add(pf)
        s.flush()
        ac = AssetClass(
            portfolio_id=pf.id,
            name="국내주식",
            target_weight_pct=Decimal("100.00"),
            display_order=1,
        )
        s.add(ac)
        s.flush()
        # 리밸런싱으로 매수원가(15M)가 실제 순입금(10M)보다 커진 상태 시뮬레이션
        h = Holding(
            asset_class_id=ac.id,
            account_id=acc.id,
            name="삼성전자",
            ticker="005930",
            market_type="KRX_EQUITY",
            currency="KRW",
            sub_target_weight_pct=Decimal("100.00"),
            quantity=Decimal("140"),
            invested_amount_krw=Decimal("15000000"),
        )
        s.add(h)
        s.add(
            MarketQuote(
                ticker="005930",
                market_type="KRX_EQUITY",
                currency="KRW",
                price=Decimal("100000"),  # 평가금 = 14,000,000원
                fetch_status="SUCCESS",
                fetched_at=utcnow(),
            )
        )
        s.commit()
        pf_id = pf.id
        s.close()

        yield client, headers, pf_id


def test_cash_flow_net_principal_dashboard_and_snapshot_capture(cf_client):
    client, auth_headers, pf_id = cf_client

    # 1) 초기 기준 순입금 12,000,000 + 입금 1,000,000 - 출금 3,000,000 = 순입금 10,000,000원
    r1 = client.post(
        "/api/cash-flows",
        headers=auth_headers,
        json={
            "portfolio_id": pf_id,
            "flow_date": "2026-01-01",
            "flow_type": "INITIAL_PRINCIPAL",
            "amount_krw": 12000000,
            "memo": "초기 기준",
        },
    )
    assert r1.status_code == 201
    r2 = client.post(
        "/api/cash-flows",
        headers=auth_headers,
        json={
            "portfolio_id": pf_id,
            "flow_date": "2026-06-10",
            "flow_type": "DEPOSIT",
            "amount_krw": 1000000,
        },
    )
    assert r2.status_code == 201
    r3 = client.post(
        "/api/cash-flows",
        headers=auth_headers,
        json={
            "portfolio_id": pf_id,
            "flow_date": "2026-06-20",
            "flow_type": "WITHDRAWAL",
            "amount_krw": 3000000,
        },
    )
    assert r3.status_code == 201

    list_res = client.get("/api/cash-flows", headers=auth_headers)
    assert list_res.status_code == 200
    body = list_res.json()
    assert Decimal(body["total_net_contributed_krw"]) == Decimal("10000000.0000")
    assert len(body["items"]) == 3

    # 2) 대시보드: 보유원가 기준은 -100만(-6.67%)이지만 순입금 기준은 +400만(+40.00%)
    dash = client.get("/api/dashboard", headers=auth_headers).json()
    assert dash["has_cash_flows"] is True
    assert Decimal(dash["total_invested_krw"]) == Decimal("15000000.0000")
    assert Decimal(dash["net_contributed_krw"]) == Decimal("10000000.0000")
    assert Decimal(dash["net_profit_krw"]) == Decimal("4000000.0000")
    assert Decimal(dash["net_return_pct"]) == Decimal("40.00")

    # 3) 스냅샷 캡처 시 보유원가(15M) 대신 순입금(10M)을 누적 투자원금으로 저장
    cap = client.post(
        "/api/snapshots/capture",
        headers=auth_headers,
        json={"year_month": "2026-06", "monthly_contribution_overrides": {}},
    )
    assert cap.status_code == 200
    total_snap = next(s for s in cap.json() if s["scope_type"] == "TOTAL")
    assert Decimal(total_snap["cumulative_principal_krw"]) == Decimal("10000000.0000")
    assert Decimal(total_snap["monthly_contribution_krw"]) == Decimal("-2000000.0000")
    assert Decimal(total_snap["profit_krw"]) == Decimal("4000000.0000")

    # 4) 삭제 검증
    del_res = client.delete(f"/api/cash-flows/{r3.json()['id']}", headers=auth_headers)
    assert del_res.status_code == 204
    dash_after = client.get("/api/dashboard", headers=auth_headers).json()
    assert Decimal(dash_after["net_contributed_krw"]) == Decimal("13000000.0000")


def test_manual_snapshot_crud_and_period_returns(cf_client):
    client, auth_headers, _ = cf_client

    # 수동으로 과거 2개 월 생성
    s1 = client.post(
        "/api/snapshots/manual",
        headers=auth_headers,
        json={
            "year_month": "2025-12",
            "scope_type": "TOTAL",
            "monthly_contribution_krw": 1000000,
            "cumulative_principal_krw": 10000000,
            "total_eval_krw": 10000000,
        },
    )
    assert s1.status_code == 201
    s2 = client.post(
        "/api/snapshots/manual",
        headers=auth_headers,
        json={
            "year_month": "2026-06",
            "scope_type": "TOTAL",
            "monthly_contribution_krw": 2000000,
            "cumulative_principal_krw": 12000000,
            "total_eval_krw": 13300000,
        },
    )
    assert s2.status_code == 201
    snap2_id = s2.json()["id"]

    hist = client.get("/api/snapshots?scope_type=TOTAL", headers=auth_headers)
    assert hist.status_code == 200
    data = hist.json()
    assert len(data["items"]) == 2
    by_period = {p["period"]: p for p in data["period_returns"]}
    assert by_period["ALL"]["has_sufficient_data"] is True
    assert by_period["YTD"]["has_sufficient_data"] is True
    assert by_period["YTD"]["start_label"] == "2025-12"
    assert by_period["YTD"]["dietz_return_pct"] is not None
    assert by_period["YTD"]["twr_return_pct"] is not None

    # 삭제 검증
    del_res = client.delete(f"/api/snapshots/{snap2_id}", headers=auth_headers)
    assert del_res.status_code == 204
    hist_after = client.get("/api/snapshots?scope_type=TOTAL", headers=auth_headers).json()
    assert len(hist_after["items"]) == 1
