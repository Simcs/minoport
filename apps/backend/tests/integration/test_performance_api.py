"""일별 자동 스냅샷 & 삼성증권 스타일 From~To 기간 투자성과 API 통합 테스트."""
from __future__ import annotations

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.core.deps import get_db, get_vault
from app.core.security import utcnow
from app.main import create_app
from app.models import (
    Account,
    AssetClass,
    DailySnapshot,
    Holding,
    MarketQuote,
    Portfolio,
    PortfolioCashFlow,
)


@pytest.fixture()
def perf_client(session_factory, vault):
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
        pf1 = Portfolio(name="메인 포트폴리오", display_order=1)
        pf2 = Portfolio(name="연금저축 포트폴리오", display_order=2)
        s.add_all([pf1, pf2])
        s.flush()

        ac1 = AssetClass(portfolio_id=pf1.id, name="주식", target_weight_pct=Decimal("100.00"), display_order=1)
        ac2 = AssetClass(portfolio_id=pf2.id, name="ETF", target_weight_pct=Decimal("100.00"), display_order=1)
        s.add_all([ac1, ac2])
        s.flush()

        # 현재 보유: 메인 평가 13,000,000 / 연금 평가 5,500,000
        s.add_all([
            Holding(
                asset_class_id=ac1.id, account_id=acc.id, name="삼성전자", ticker="005930",
                market_type="KRX_EQUITY", currency="KRW", sub_target_weight_pct=Decimal("100.00"),
                quantity=Decimal("130"), invested_amount_krw=Decimal("12000000"),
            ),
            Holding(
                asset_class_id=ac2.id, account_id=acc.id, name="TIGER S&P500", ticker="360750",
                market_type="KRX_EQUITY", currency="KRW", sub_target_weight_pct=Decimal("100.00"),
                quantity=Decimal("55"), invested_amount_krw=Decimal("5000000"),
            ),
            MarketQuote(
                ticker="005930", market_type="KRX_EQUITY", currency="KRW",
                price=Decimal("100000"), fetch_status="SUCCESS", fetched_at=utcnow(),
            ),
            MarketQuote(
                ticker="360750", market_type="KRX_EQUITY", currency="KRW",
                price=Decimal("100000"), fetch_status="SUCCESS", fetched_at=utcnow(),
            ),
        ])

        # 순입금 원장: 메인 초기 10M (11/01) + 12/03 중간 입금 2M; 연금 초기 5M (11/01)
        s.add_all([
            PortfolioCashFlow(
                portfolio_id=pf1.id, flow_date="2026-11-01",
                flow_type="INITIAL_PRINCIPAL", amount_krw=Decimal("10000000"),
            ),
            PortfolioCashFlow(
                portfolio_id=pf1.id, flow_date="2026-12-03",
                flow_type="DEPOSIT", amount_krw=Decimal("2000000"),
            ),
            PortfolioCashFlow(
                portfolio_id=pf2.id, flow_date="2026-11-01",
                flow_type="INITIAL_PRINCIPAL", amount_krw=Decimal("5000000"),
            ),
        ])

        # 일별 스냅샷 시드 (2026-12-01 기초, 2026-12-05 기말)
        s.add_all([
            DailySnapshot(
                snapshot_date="2026-12-01", portfolio_id=None, scope_type="TOTAL",
                portfolio_key_snapshot="__TOTAL__", total_eval_krw=Decimal("15000000"),
                cumulative_principal_krw=Decimal("15000000"), usd_krw_rate=Decimal("1380"),
                source="AUTO_SCHEDULER",
            ),
            DailySnapshot(
                snapshot_date="2026-12-01", portfolio_id=pf1.id, scope_type="PORTFOLIO",
                portfolio_key_snapshot="메인 포트폴리오", total_eval_krw=Decimal("10000000"),
                cumulative_principal_krw=Decimal("10000000"), usd_krw_rate=Decimal("1380"),
                source="AUTO_SCHEDULER",
            ),
            DailySnapshot(
                snapshot_date="2026-12-01", portfolio_id=pf2.id, scope_type="PORTFOLIO",
                portfolio_key_snapshot="연금저축 포트폴리오", total_eval_krw=Decimal("5000000"),
                cumulative_principal_krw=Decimal("5000000"), usd_krw_rate=Decimal("1380"),
                source="AUTO_SCHEDULER",
            ),
            DailySnapshot(
                snapshot_date="2026-12-05", portfolio_id=None, scope_type="TOTAL",
                portfolio_key_snapshot="__TOTAL__", total_eval_krw=Decimal("18500000"),
                cumulative_principal_krw=Decimal("17000000"), usd_krw_rate=Decimal("1380"),
                source="AUTO_SCHEDULER",
            ),
            DailySnapshot(
                snapshot_date="2026-12-05", portfolio_id=pf1.id, scope_type="PORTFOLIO",
                portfolio_key_snapshot="메인 포트폴리오", total_eval_krw=Decimal("13000000"),
                cumulative_principal_krw=Decimal("12000000"), usd_krw_rate=Decimal("1380"),
                source="AUTO_SCHEDULER",
            ),
            DailySnapshot(
                snapshot_date="2026-12-05", portfolio_id=pf2.id, scope_type="PORTFOLIO",
                portfolio_key_snapshot="연금저축 포트폴리오", total_eval_krw=Decimal("5500000"),
                cumulative_principal_krw=Decimal("5000000"), usd_krw_rate=Decimal("1380"),
                source="AUTO_SCHEDULER",
            ),
        ])
        s.commit()
        s.close()

        yield client, headers


def test_from_to_performance_report_samsung_style(perf_client):
    client, headers = perf_client

    # 2026-12-01 ~ 2026-12-05 (총 4일, 중간 12/03에 +2,000,000 입금 -> 일수 가중치 (4-2)/4 = 0.5)
    # TOTAL: 기초 15M, 기말 18.5M, 순입출금 +2M -> 투자손익 = 18.5M - 15M - 2M = +1.5M
    #        투자원금 = 15M + 2M * 0.5 = 16M -> 투자수익률 = 1.5M / 16M * 100 = 9.38%
    res = client.get(
        "/api/performance?from_date=2026-12-01&to_date=2026-12-05&scope_type=TOTAL",
        headers=headers,
    )
    assert res.status_code == 200
    body = res.json()
    assert body["recorded_days"] == 2
    s = body["summary"]
    assert s["has_data"] is True
    assert Decimal(s["start_eval_krw"]) == Decimal("15000000.0000")
    assert Decimal(s["end_eval_krw"]) == Decimal("18500000.0000")
    assert Decimal(s["net_cash_flow_krw"]) == Decimal("2000000.0000")
    assert Decimal(s["weighted_principal_krw"]) == Decimal("16000000.0000")
    assert Decimal(s["investment_profit_krw"]) == Decimal("1500000.0000")
    assert Decimal(s["return_pct"]) == Decimal("9.38")
    assert len(body["daily_series"]) == 2

    # 포트폴리오별 분해 검증
    by_name = {p["name"]: p for p in body["portfolios"]}
    # 메인: 기초 10M, 기말 13M, 순입출금 +2M -> 손익 +1M, 가중원금 11M -> 수익률 9.09%
    assert Decimal(by_name["메인 포트폴리오"]["investment_profit_krw"]) == Decimal("1000000.0000")
    assert Decimal(by_name["메인 포트폴리오"]["weighted_principal_krw"]) == Decimal("11000000.0000")
    assert Decimal(by_name["메인 포트폴리오"]["return_pct"]) == Decimal("9.09")
    # 연금저축: 기초 5M, 기말 5.5M, 순입출금 0 -> 손익 +0.5M, 가중원금 5M -> 수익률 10.00%
    assert Decimal(by_name["연금저축 포트폴리오"]["investment_profit_krw"]) == Decimal("500000.0000")
    assert Decimal(by_name["연금저축 포트폴리오"]["return_pct"]) == Decimal("10.00")


def test_capture_daily_snapshot_endpoint(perf_client):
    client, headers = perf_client
    cap = client.post("/api/performance/capture-daily?snapshot_date=2026-12-07", headers=headers)
    assert cap.status_code == 200
    rows = cap.json()
    assert len(rows) == 3  # 2 portfolios + TOTAL
    total = next(r for r in rows if r["scope_type"] == "TOTAL")
    assert total["snapshot_date"] == "2026-12-07"
    assert Decimal(total["total_eval_krw"]) == Decimal("18500000.0000")
    assert Decimal(total["cumulative_principal_krw"]) == Decimal("17000000.0000")
