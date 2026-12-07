"""Unit 3 TradingService · SnapshotService · MarketHours · Export 단위 테스트."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app.adapters.broker_base import (
    BrokerAdapter,
    BrokerCancelResult,
    BrokerOrderRequest,
    BrokerOrderResult,
    BrokerOrderStatus,
    VerifyResult,
)
from app.core.errors import AppError
from app.core.market_hours import is_month_end_kst, is_rebalance_due
from app.models import Account, AssetClass, BrokerCredential, Holding, MarketQuote, Portfolio
from app.services.sheet_import_export_service import SheetImportExportService
from app.services.snapshot_service import SnapshotService
from app.services.trading_service import TradingService


class FakeBrokerAdapter(BrokerAdapter):
    provider = "UPBIT"

    def __init__(self, *, fail_symbols: set[str] | None = None) -> None:
        self.fail_symbols = fail_symbols or set()
        self.placed: list[BrokerOrderRequest] = []
        self.cancelled: list[str] = []

    def verify_connection(self) -> VerifyResult:
        return VerifyResult(True, "ok")

    def place_order(self, order: BrokerOrderRequest, *, access_token: str | None = None) -> BrokerOrderResult:
        self.placed.append(order)
        if order.symbol in self.fail_symbols:
            return BrokerOrderResult(False, None, "REJECTED", Decimal("0"), None, "잔고 부족 모의 거절")
        return BrokerOrderResult(
            True, f"ORD-{len(self.placed)}", "SUBMITTED", order.quantity, order.limit_price_native, "접수 완료"
        )

    def get_order_status(self, broker_order_id: str, **kwargs) -> BrokerOrderStatus:
        return BrokerOrderStatus(broker_order_id, "FILLED", Decimal("1"), Decimal("50000"), Decimal("0"))

    def cancel_order(self, broker_order_id: str, **kwargs) -> BrokerCancelResult:
        self.cancelled.append(broker_order_id)
        return BrokerCancelResult(True, broker_order_id, "취소 완료")


def _seed_trading_data(db, vault):
    cred = BrokerCredential(
        provider="UPBIT",
        label="업비트테스트",
        encrypted_app_key=vault.encrypt_secret("REAL_ACCESS_KEY_SECRET_123"),
        encrypted_app_secret=vault.encrypt_secret("REAL_SECRET_KEY_SECRET_456"),
        masked_app_key="REAL****",
        last_verify_status="SUCCESS",
    )
    db.add(cred)
    db.flush()

    acc_auto = Account(
        name="업비트자동",
        institution_name="업비트",
        account_type="CRYPTO",
        sync_mode="FULL_AUTO",
        credential_id=cred.id,
        cash_balance_krw=Decimal("1000000"),
    )
    acc_cma = Account(
        name="CMA계좌",
        institution_name="미래에셋",
        account_type="CMA",
        sync_mode="MANUAL",
        encrypted_account_number=vault.encrypt_secret("1234567890"),
        account_number_masked="****7890",
    )
    db.add_all([acc_auto, acc_cma])
    db.flush()

    pf = Portfolio(name="테스트포트", rebalance_month=12, rebalance_day=4)
    db.add(pf)
    db.flush()

    ac1 = AssetClass(portfolio_id=pf.id, name="암호화폐", target_weight_pct=Decimal("60.00"))
    ac2 = AssetClass(portfolio_id=pf.id, name="현금", target_weight_pct=Decimal("40.00"))
    db.add_all([ac1, ac2])
    db.flush()

    h_btc = Holding(
        asset_class_id=ac1.id, account_id=acc_auto.id, name="비트코인", ticker="KRW-BTC",
        market_type="UPBIT_CRYPTO", currency="KRW", sub_target_weight_pct=Decimal("100.00"),
        quantity=Decimal("0.01"), invested_amount_krw=Decimal("1000000"), avg_buy_price_krw=Decimal("100000000"),
    )
    h_cma = Holding(
        asset_class_id=ac2.id, account_id=acc_cma.id, name="CMA RP", ticker="CASH_RP",
        market_type="FIXED_CASH", currency="KRW", sub_target_weight_pct=Decimal("100.00"),
        quantity=Decimal("500000"), invested_amount_krw=Decimal("500000"), avg_buy_price_krw=Decimal("1"),
        manual_price_override=Decimal("1"),
    )
    db.add_all([h_btc, h_cma])
    db.add(
        MarketQuote(
            ticker="KRW-BTC", market_type="UPBIT_CRYPTO", price=Decimal("100000000"),
            currency="KRW", fetched_at=datetime.now(timezone.utc), fetch_status="SUCCESS",
        )
    )
    db.commit()
    return pf, h_btc, h_cma


def test_market_hours_month_end_and_rebalance_due():
    # KST 2026-02-28 23:30 == UTC 2026-02-28 14:30 -> 말일 True
    assert is_month_end_kst(datetime(2026, 2, 28, 14, 30, tzinfo=timezone.utc)) is True
    # KST 2026-02-27 23:30 -> False
    assert is_month_end_kst(datetime(2026, 2, 27, 14, 30, tzinfo=timezone.utc)) is False

    due, label = is_rebalance_due(12, 10, datetime(2026, 12, 4, 5, 0, tzinfo=timezone.utc))
    assert due is True
    assert label is not None
    due2, _ = is_rebalance_due(6, 15, datetime(2026, 12, 4, 5, 0, tzinfo=timezone.utc))
    assert due2 is False


def test_trading_dry_run_and_duplicate_lock(db, vault):
    pf, _, _ = _seed_trading_data(db, vault)
    fake = FakeBrokerAdapter()
    svc = TradingService(db, vault, adapter_factory=lambda *_: fake)

    sources = svc.get_funding_sources()
    assert len(sources["sources"]) == 2

    preview = svc.create_plan_preview(
        portfolio_id=pf.id,
        batch_type="MONTHLY_BUY",
        deposit_amount_krw=Decimal("1000000"),
        persist=True,
    )
    batch_id = preview["batch_id"]
    assert batch_id is not None

    batch, _ = svc.execute_batch(batch_id, execution_mode="DRY_RUN")
    assert batch.status == "DRY_RUN"
    assert len(fake.placed) == 0  # BR-EX-02

    with pytest.raises(AppError) as exc:
        svc.execute_batch(batch_id, execution_mode="APPROVAL_EXECUTE")
    assert exc.value.status_code == 409


def test_trading_approval_partial_failure_retry_and_manual_confirm(db, vault):
    pf, _, _ = _seed_trading_data(db, vault)
    fake = FakeBrokerAdapter(fail_symbols={"KRW-BTC"})
    svc = TradingService(db, vault, adapter_factory=lambda *_: fake)

    preview = svc.create_plan_preview(
        portfolio_id=pf.id,
        batch_type="MONTHLY_BUY",
        deposit_amount_krw=Decimal("1000000"),
        persist=True,
    )
    batch, items = svc.execute_batch(preview["batch_id"], execution_mode="APPROVAL_EXECUTE")
    assert batch.status == "PARTIAL_FAILED"
    auto_item = next(i for i in items if i.channel == "AUTO_API")
    manual_item = next(i for i in items if i.channel == "MANUAL_GUIDE")
    assert auto_item.status == "REJECTED"

    # 재시도 성공 -> 배치 COMPLETED 승격
    fake.fail_symbols.clear()
    retried = svc.retry_order_item(auto_item.id)
    assert retried.status == "SUBMITTED"
    db.refresh(batch)
    assert batch.status == "COMPLETED"

    # 수동 체결 반영
    confirmed, holding = svc.confirm_manual_guide_item(
        manual_item.id, executed_qty=Decimal("200000"), executed_price_krw=Decimal("1")
    )
    assert confirmed.status == "MANUAL_CONFIRMED"
    assert holding.quantity == Decimal("700000.00000000")

    # 중복 반영 차단 (409)
    with pytest.raises(AppError) as dup_exc:
        svc.confirm_manual_guide_item(manual_item.id)
    assert dup_exc.value.status_code == 409


def test_snapshot_upsert_contribution_and_backup_export_no_secrets(db, vault):
    _seed_trading_data(db, vault)
    snap_svc = SnapshotService(db)
    s1 = snap_svc.capture_monthly_snapshot(year_month="2026-11", source="MANUAL_CAPTURE")
    assert len(s1) == 2  # PORTFOLIO + TOTAL

    # 다음 달 캡처 시 직전 월 대비 순투자금 자동 산출
    s2 = snap_svc.capture_monthly_snapshot(year_month="2026-12", source="AUTO_SCHEDULER")
    total_row = next(r for r in s2 if r.scope_type == "TOTAL")
    assert total_row.monthly_contribution_krw == Decimal("0.0000")

    # 과거 월 보정
    updated = snap_svc.update_snapshot(
        total_row.id,
        monthly_contribution_krw=Decimal("500000"),
        cumulative_principal_krw=Decimal("2000000"),
        total_eval_krw=Decimal("2200000"),
    )
    assert updated.profit_krw == Decimal("200000.0000")
    assert updated.return_pct == Decimal("10.0000")

    # 백업 Export 비밀키 비포함 검증
    export_svc = SheetImportExportService(db)
    backup = export_svc.export_backup_json()
    import json
    raw = json.dumps(backup, ensure_ascii=False)
    assert "REAL_ACCESS_KEY_SECRET_123" not in raw
    assert "REAL_SECRET_KEY_SECRET_456" not in raw
    assert "1234567890" not in raw
    assert "encrypted_app_key" not in raw
    assert "encrypted_account_number" not in raw

    zip_bytes, media, fname = export_svc.export_backup_csv("all")
    assert media == "application/zip"
    assert fname.endswith(".zip")
    assert len(zip_bytes) > 0
