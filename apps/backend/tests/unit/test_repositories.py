from decimal import Decimal

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.models import (
    Account, AssetClass, BrokerCredential, Holding, MonthlySnapshot, Portfolio,
    TradeBatch, TradeOrderItem,
)
from app.repositories.account_repo import AccountRepo
from app.repositories.admin_user_repo import AdminUserRepo
from app.repositories.api_token_repo import ApiTokenRepo
from app.repositories.credential_repo import CredentialRepo
from app.repositories.holding_repo import HoldingRepo
from app.repositories.portfolio_repo import PortfolioRepo
from app.repositories.snapshot_repo import SnapshotRepo


def _cred(label="c1"):
    return BrokerCredential(
        provider="KIS_REAL", label=label, encrypted_app_key="x", encrypted_app_secret="y",
        masked_app_key="abcd****xyz",
    )


def _account(name="A", cred_id=None, mode="MANUAL"):
    return Account(
        name=name, institution_name="inst", account_type="BROKERAGE", sync_mode=mode,
        credential_id=cred_id,
    )


def _setup_portfolio(db):
    acc = AccountRepo(db).add(_account())
    pf = PortfolioRepo(db).add(Portfolio(name="P"))
    ac = AssetClass(portfolio_id=pf.id, name="개별주", target_weight_pct=Decimal("100.00"))
    db.add(ac)
    db.flush()
    h = HoldingRepo(db).add(
        Holding(
            asset_class_id=ac.id, account_id=acc.id, name="삼성전자", ticker="005930",
            market_type="KRX_EQUITY", currency="KRW", sub_target_weight_pct=Decimal("100.00"),
        )
    )
    return acc, pf, ac, h


def test_foreign_keys_and_wal_enabled(db):
    assert db.execute(text("PRAGMA foreign_keys")).scalar() == 1
    assert db.execute(text("PRAGMA journal_mode")).scalar().lower() == "wal"


def test_admin_and_token_repo(db):
    repo = AdminUserRepo(db)
    assert repo.count() == 0
    admin = repo.add("admin", "hash")
    assert repo.count() == 1 and repo.get_by_username("admin").id == admin.id
    tr = ApiTokenRepo(db)
    t = tr.add(admin.id, "cli", "mpk_abcdefgh", "h" * 64)
    assert tr.get_by_hash("h" * 64).id == t.id
    with pytest.raises(IntegrityError):
        tr.add(admin.id, "dup", "mpk_x", "h" * 64)


def test_unique_constraints(db):
    CredentialRepo(db).add(_cred("dup"))
    with pytest.raises(IntegrityError):
        CredentialRepo(db).add(_cred("dup"))
    db.rollback()
    PortfolioRepo(db).add(Portfolio(name="P1"))
    with pytest.raises(IntegrityError):
        PortfolioRepo(db).add(Portfolio(name="P1"))


def test_reference_counts(db):
    cred = CredentialRepo(db).add(_cred())
    acc = AccountRepo(db).add(_account("linked", cred.id, "FULL_AUTO"))
    assert CredentialRepo(db).count_accounts(cred.id) == 1
    assert AccountRepo(db).count_holdings(acc.id) == 0
    _, pf, ac, _h = _setup_portfolio(db)
    assert PortfolioRepo(db).count_holdings_in_asset_class(ac.id) == 1
    with pytest.raises(IntegrityError):  # RESTRICT
        CredentialRepo(db).delete(cred)


def test_restrict_account_and_asset_class_with_holdings(db):
    acc, pf, ac, h = _setup_portfolio(db)
    with pytest.raises(IntegrityError):
        AccountRepo(db).delete(acc)
    db.rollback()


def _add_history(db, pf, acc, ac, h):
    b = TradeBatch(
        portfolio_id=pf.id, portfolio_name_snapshot=pf.name, batch_type="MONTHLY_BUY",
        allocation_mode="FIXED_WEIGHT", execution_mode="DRY_RUN", status="DRY_RUN",
        usd_krw_rate_snapshot=Decimal("1400"),
    )
    db.add(b)
    db.flush()
    item = TradeOrderItem(
        batch_id=b.id, holding_id=h.id, account_id=acc.id, account_name_snapshot=acc.name,
        asset_class_name_snapshot=ac.name, holding_name_snapshot=h.name, ticker_snapshot=h.ticker,
        channel="MANUAL_GUIDE", side="BUY", price_type="MARKET", requested_qty=Decimal("1"),
        requested_price_krw=Decimal("70000"), requested_amount_krw=Decimal("70000"),
        status="DRY_RUN",
    )
    db.add(item)
    SnapshotRepo(db).upsert(
        year_month="2024-05", scope_type="PORTFOLIO", portfolio_id=pf.id, portfolio_key=pf.name,
        monthly_contribution_krw=Decimal("1000"), cumulative_principal_krw=Decimal("1000"),
        total_eval_krw=Decimal("1100"), profit_krw=Decimal("100"), return_pct=Decimal("10"),
        source="SHEET_IMPORT",
    )
    db.commit()
    return b, item


def test_history_preserved_on_holding_delete(db):
    acc, pf, ac, h = _setup_portfolio(db)
    b, item = _add_history(db, pf, acc, ac, h)
    HoldingRepo(db).delete(h)
    db.commit()
    db.expire_all()
    item = db.get(TradeOrderItem, item.id)
    assert item is not None and item.holding_id is None
    assert item.holding_name_snapshot == "삼성전자" and item.ticker_snapshot == "005930"


def test_history_preserved_on_portfolio_delete_br_del_02(db):
    acc, pf, ac, h = _setup_portfolio(db)
    b, item = _add_history(db, pf, acc, ac, h)
    PortfolioRepo(db).delete(pf)
    db.commit()
    db.expire_all()
    b = db.get(TradeBatch, b.id)
    assert b.portfolio_id is None and b.portfolio_name_snapshot == "P"
    item = db.get(TradeOrderItem, item.id)
    assert item.holding_id is None and item.account_name_snapshot == "A"
    snaps = db.scalars(select(MonthlySnapshot)).all()
    assert len(snaps) == 1 and snaps[0].portfolio_id is None
    assert snaps[0].portfolio_key_snapshot == "P"
    assert db.scalars(select(Holding)).all() == []
    assert db.scalars(select(AssetClass)).all() == []


def test_snapshot_upsert_is_idempotent(db):
    repo = SnapshotRepo(db)
    kw = dict(
        year_month="2024-01", scope_type="TOTAL", portfolio_id=None, portfolio_key="__TOTAL__",
        monthly_contribution_krw=Decimal("1"), cumulative_principal_krw=Decimal("1"),
        total_eval_krw=Decimal("2"), profit_krw=Decimal("1"), return_pct=None,
        source="SHEET_IMPORT",
    )
    repo.upsert(**kw)
    kw["total_eval_krw"] = Decimal("5")
    repo.upsert(**kw)
    rows = repo.list_all()
    assert len(rows) == 1 and rows[0].total_eval_krw == Decimal("5.0000")
