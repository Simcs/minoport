from datetime import timedelta
from decimal import Decimal

import httpx
import pytest
from sqlalchemy import func, select

from app.adapters import registry
from app.core.errors import AppError
from app.core.security import utcnow
from app.models import (
    Account, ApiToken, AssetClass, BrokerCredential, Holding, MonthlySnapshot, Portfolio,
)
from app.services.auth_service import AuthService
from app.services.credential_service import CredentialService
from app.services.portfolio_config_service import PortfolioConfigService
from app.services.sheet_import_export_service import SheetImportExportService
from tests.sample_sheet import SAMPLE_ROWS, sample_csv_bytes, sample_xlsx_bytes


def count(db, model):
    return db.scalar(select(func.count()).select_from(model))


# ---------------------------------------------------------------- auth
def test_setup_once_then_blocked(db, vault):
    svc = AuthService(db, vault)
    assert svc.needs_setup()
    token = svc.setup("admin", "password123")
    assert vault.decode_access_token(token) == "admin"
    assert not svc.needs_setup()
    with pytest.raises(AppError) as e:
        svc.setup("other", "password123")
    assert e.value.status_code == 409 and e.value.code == "SETUP_ALREADY_COMPLETED"


def test_seed_initial_admin(db, vault):
    svc = AuthService(db, vault)
    assert svc.seed_initial_admin("root", "password123") is True
    assert svc.seed_initial_admin("root2", "password123") is False
    assert svc.login("root", "password123")


def test_login_and_wrong_password(db, vault):
    svc = AuthService(db, vault)
    svc.setup("admin", "password123")
    assert svc.login("admin", "password123")
    with pytest.raises(AppError) as e:
        svc.login("admin", "wrong-password")
    assert e.value.status_code == 401


def test_password_policy(db, vault):
    svc = AuthService(db, vault)
    with pytest.raises(AppError):
        svc.setup("admin", "short")
    with pytest.raises(AppError):
        svc.setup("admin", " " * 10)


def test_change_password_requires_current(db, vault):
    svc = AuthService(db, vault)
    svc.setup("admin", "password123")
    admin = svc.admins.get_first()
    with pytest.raises(AppError) as e:
        svc.change_password(admin, "bad-current", "newpassword1")
    assert e.value.code == "INVALID_CURRENT_PASSWORD" and e.value.status_code == 400
    svc.change_password(admin, "password123", "newpassword1")
    assert svc.login("admin", "newpassword1")


def test_expired_jwt_rejected(vault):
    from app.core.security import TokenError

    old = utcnow() - timedelta(minutes=61)
    token = vault.create_access_token("admin", now=old)
    with pytest.raises(TokenError):
        vault.decode_access_token(token)


def test_api_token_issue_hash_revoke(db, vault):
    svc = AuthService(db, vault)
    svc.setup("admin", "password123")
    admin = svc.admins.get_first()
    row, raw = svc.issue_api_token(admin, "cli")
    assert raw.startswith("mpk_") and row.token_hash == vault.hash_api_token(raw)
    assert raw not in (row.token_hash, row.token_prefix)
    svc.revoke_api_token(row.id)
    assert db.get(ApiToken, row.id).revoked_at is not None


# --------------------------------------------------------- credentials
def _kis_transport(counter):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/oauth2/tokenP":
            counter["token"] += 1
            return httpx.Response(200, json={"access_token": f"tok{counter['token']}", "expires_in": 86400})
        if "inquire-price" in request.url.path:
            counter["check"] += 1
            return httpx.Response(200, json={"rt_cd": "0"})
        return httpx.Response(404)

    return httpx.MockTransport(handler)


@pytest.fixture()
def kis_counter():
    c = {"token": 0, "check": 0}
    registry.set_transport_override(_kis_transport(c))
    yield c
    registry.set_transport_override(None)


def test_credential_encrypted_and_masked(db, vault):
    svc = CredentialService(db, vault)
    cred = svc.create("KIS_REAL", "한투", "PSabcdefghijklmnop", "super-secret-value")
    assert cred.encrypted_app_key != "PSabcdefghijklmnop"
    assert vault.decrypt_secret(cred.encrypted_app_key) == "PSabcdefghijklmnop"
    assert "****" in cred.masked_app_key and "PSabcdefghijklmnop" != cred.masked_app_key


def test_kis_token_cached_and_reused(db, vault, kis_counter):
    svc = CredentialService(db, vault)
    cred = svc.create("KIS_REAL", "한투", "PSabcdefghijklmnop", "super-secret-value")
    svc.verify(cred.id)
    svc.verify(cred.id)
    assert kis_counter["token"] == 1 and kis_counter["check"] == 2
    assert cred.last_verify_status == "SUCCESS"
    assert cred.encrypted_access_token and "tok1" not in cred.encrypted_access_token


def test_kis_token_reissued_when_near_expiry(db, vault, kis_counter):
    svc = CredentialService(db, vault)
    cred = svc.create("KIS_PAPER", "모의", "PSabcdefghijklmnop", "super-secret-value")
    svc.verify(cred.id)
    cred.access_token_expires_at = utcnow() + timedelta(minutes=5)  # 10분 버퍼 이내
    db.commit()
    svc.verify(cred.id)
    assert kis_counter["token"] == 2


def test_key_change_invalidates_token_cache(db, vault, kis_counter):
    svc = CredentialService(db, vault)
    cred = svc.create("KIS_REAL", "한투", "PSabcdefghijklmnop", "super-secret-value")
    svc.verify(cred.id)
    assert cred.encrypted_access_token
    svc.update(cred.id, app_secret="another-secret-value")
    assert cred.encrypted_access_token is None and cred.access_token_expires_at is None
    svc.update(cred.id, label="renamed")
    svc.verify(cred.id)
    assert kis_counter["token"] == 2


def test_verify_failure_recorded(db, vault):
    registry.set_transport_override(httpx.MockTransport(lambda r: httpx.Response(401, json={})))
    try:
        svc = CredentialService(db, vault)
        cred = svc.create("UPBIT", "업비트", "upbit-access-key-1", "upbit-secret-key-1")
        svc.verify(cred.id)
        assert cred.last_verify_status == "FAILED"
        assert "upbit-secret-key-1" not in (cred.last_verify_message or "")
    finally:
        registry.set_transport_override(None)


def test_upbit_verify_success(db, vault):
    registry.set_transport_override(httpx.MockTransport(lambda r: httpx.Response(200, json=[])))
    try:
        svc = CredentialService(db, vault)
        cred = svc.create("UPBIT", "업비트", "upbit-access-key-1", "upbit-secret-key-1")
        assert svc.verify(cred.id).last_verify_status == "SUCCESS"
    finally:
        registry.set_transport_override(None)


def test_credential_delete_blocked_when_in_use(db, vault):
    csvc = CredentialService(db, vault)
    cred = csvc.create("UPBIT", "업비트", "upbit-access-key-1", "upbit-secret-key-1")
    psvc = PortfolioConfigService(db, vault)
    psvc.create_account(
        dict(name="업비트계좌", institution_name="업비트", account_type="CRYPTO",
             sync_mode="FULL_AUTO", credential_id=cred.id)
    )
    with pytest.raises(AppError) as e:
        csvc.delete(cred.id)
    assert e.value.status_code == 409 and e.value.code == "ENTITY_IN_USE"


# ------------------------------------------------------------- accounts
def test_account_three_modes(db, vault):
    csvc = CredentialService(db, vault)
    kis = csvc.create("KIS_REAL", "한투", "PSabcdefghijklmnop", "super-secret-value")
    svc = PortfolioConfigService(db, vault)
    base = dict(institution_name="x", account_type="BROKERAGE")
    # MANUAL: 자격증명 없이 허용
    assert svc.create_account(dict(name="m", sync_mode="MANUAL", **base)).credential_id is None
    # FULL_AUTO: 자격증명 필수
    with pytest.raises(AppError) as e:
        svc.create_account(dict(name="f1", sync_mode="FULL_AUTO", **base))
    assert e.value.code == "INVALID_SYNC_MODE_CONFIG" and e.value.status_code == 422
    # KIS: 계좌번호 필수
    with pytest.raises(AppError):
        svc.create_account(dict(name="f2", sync_mode="SYNC_ONLY", credential_id=kis.id, **base))
    acc = svc.create_account(
        dict(name="f3", sync_mode="SYNC_ONLY", credential_id=kis.id, account_number="12345678-01", **base)
    )
    assert acc.account_number_masked == "****8-01"[-8:] or acc.account_number_masked.startswith("****")
    assert acc.encrypted_account_number != "12345678-01"


# -------------------------------------------------- portfolio configuration
def _pf_with_accounts(db, vault):
    svc = PortfolioConfigService(db, vault)
    pf = svc.create_portfolio(dict(name="P", monthly_budget_krw=Decimal("1000000")))
    acc = svc.create_account(
        dict(name="A", institution_name="x", account_type="BROKERAGE", sync_mode="MANUAL")
    )
    return svc, pf, acc


def test_asset_class_weights_must_sum_100(db, vault):
    svc, pf, _ = _pf_with_accounts(db, vault)
    with pytest.raises(AppError) as e:
        svc.replace_asset_classes(
            pf.id, [dict(name="a", target_weight_pct=Decimal("60")), dict(name="b", target_weight_pct=Decimal("30"))]
        )
    assert e.value.status_code == 422 and e.value.code == "WEIGHT_SUM_NOT_100"
    assert e.value.details["diff"] == "10.00"
    out = svc.replace_asset_classes(
        pf.id,
        [dict(name="a", target_weight_pct=Decimal("100.00")), dict(name="b", target_weight_pct=Decimal("0.00"))],
    )
    assert [a.name for a in out.asset_classes] == ["a", "b"]


def test_holdings_sub_weights(db, vault):
    svc, pf, acc = _pf_with_accounts(db, vault)
    out = svc.replace_asset_classes(pf.id, [dict(name="a", target_weight_pct=Decimal("100.00"))])
    ac_id = out.asset_classes[0].id

    def item(name, ticker, w):
        return dict(account_id=acc.id, name=name, ticker=ticker, market_type="KRX_EQUITY",
                    currency="KRW", sub_target_weight_pct=Decimal(w), quantity=Decimal("1"),
                    invested_amount_krw=Decimal("1000"))

    # 단일 종목은 100.00 으로 자동 정규화
    ac = svc.replace_holdings(ac_id, [item("one", "000001", "37")])
    assert ac.holdings[0].sub_target_weight_pct == Decimal("100.00")
    with pytest.raises(AppError) as e:
        svc.replace_holdings(ac_id, [item("one", "000001", "50"), item("two", "000002", "40")])
    assert e.value.code == "WEIGHT_SUM_NOT_100"
    ac = svc.replace_holdings(ac_id, [item("one", "000001", "60"), item("two", "000002", "40")])
    assert len(ac.holdings) == 2


def test_account_delete_blocked_with_holdings(db, vault):
    svc, pf, acc = _pf_with_accounts(db, vault)
    ac = svc.replace_asset_classes(pf.id, [dict(name="a", target_weight_pct=Decimal("100.00"))]).asset_classes[0]
    svc.replace_holdings(ac.id, [dict(account_id=acc.id, name="n", ticker="t", market_type="KRX_EQUITY",
                                      currency="KRW", sub_target_weight_pct=Decimal("100"))])
    with pytest.raises(AppError) as e:
        svc.delete_account(acc.id)
    assert e.value.status_code == 409 and e.value.code == "ENTITY_IN_USE"
    with pytest.raises(AppError) as e2:
        svc.replace_asset_classes(pf.id, [dict(name="z", target_weight_pct=Decimal("100.00"))])
    assert e2.value.code == "ENTITY_IN_USE"


def test_holding_market_mapping_for_upbit_account(db, vault):
    csvc = CredentialService(db, vault)
    cred = csvc.create("UPBIT", "업비트", "upbit-access-key-1", "upbit-secret-key-1")
    svc = PortfolioConfigService(db, vault)
    acc = svc.create_account(dict(name="U", institution_name="업비트", account_type="CRYPTO",
                                  sync_mode="FULL_AUTO", credential_id=cred.id))
    pf = svc.create_portfolio(dict(name="P"))
    ac = svc.replace_asset_classes(pf.id, [dict(name="c", target_weight_pct=Decimal("100.00"))]).asset_classes[0]
    with pytest.raises(AppError) as e:
        svc.replace_holdings(ac.id, [dict(account_id=acc.id, name="s", ticker="005930", market_type="KRX_EQUITY",
                                          currency="KRW", sub_target_weight_pct=Decimal("100"))])
    assert e.value.code == "INVALID_SYNC_MODE_CONFIG"


# --------------------------------------------------------- sheet import
def test_sheet_preview_csv(db):
    res, summary = SheetImportExportService(db).preview_sheet_import(sample_csv_bytes(), "sheet.csv")
    assert res.errors == []
    assert summary["portfolio_count"] == 2 and summary["snapshot_count"] == 2
    main = res.portfolios[0]
    assert main.name == "메인 포트폴리오" and main.monthly_budget_krw == Decimal("2000000")
    assert [a.name for a in main.asset_classes] == ["현금", "개별주", "금", "달러", "암호화폐"]
    stocks = main.asset_classes[1]
    assert [h.sub_target_weight_pct for h in stocks.holdings] == [Decimal("41.18"), Decimal("58.82")]
    assert main.asset_classes[3].target_weight_pct == Decimal("0.00") and main.asset_classes[3].holdings == []
    assert res.portfolios[1].name == "연금저축 포트폴리오"
    assert any("1234567890" in a.name for a in res.accounts) is False  # 계좌번호 마스킹
    assert res.snapshots[1].cumulative_principal_krw == Decimal("4000000")


def test_sheet_preview_cp949_csv(db):
    data = sample_csv_bytes(encoding="cp949")
    res, _ = SheetImportExportService(db).preview_sheet_import(data, "s.csv")
    assert res.errors == [] and len(res.portfolios) == 2


def test_sheet_xlsx_formulas_and_percent(db):
    res, _ = SheetImportExportService(db).preview_sheet_import(sample_xlsx_bytes(), "s.xlsx")
    assert res.errors == []
    stocks = res.portfolios[0].asset_classes[1].holdings
    assert (stocks[0].ticker, stocks[0].market_type) == ("005930", "KRX_EQUITY")
    assert (stocks[1].ticker, stocks[1].market_type, stocks[1].sub_exchange) == ("MSFT", "US_EQUITY", "NASDAQ")
    assert res.portfolios[0].asset_classes[0].target_weight_pct == Decimal("20.00")


def test_sheet_execute_replace_and_upsert(db):
    svc = SheetImportExportService(db)
    out = svc.execute_sheet_import(sample_csv_bytes(), "s.csv", "REPLACE")
    assert out["portfolios_created"] == 2 and out["snapshots_upserted"] == 2
    assert count(db, Portfolio) == 2 and count(db, MonthlySnapshot) == 2
    n_holdings = count(db, Holding)
    assert n_holdings == 6 and count(db, Account) >= 4
    # UPSERT 재실행은 멱등
    out2 = svc.execute_sheet_import(sample_csv_bytes(), "s.csv", "UPSERT")
    assert count(db, Holding) == n_holdings and count(db, Portfolio) == 2
    assert out2["holdings_updated"] == n_holdings
    # REPLACE 재실행 후에도 동일 구조
    svc.execute_sheet_import(sample_csv_bytes(), "s.csv", "REPLACE")
    assert count(db, Holding) == n_holdings and count(db, MonthlySnapshot) == 2
    snap = db.scalars(select(MonthlySnapshot).order_by(MonthlySnapshot.year_month)).first()
    assert snap.profit_krw == Decimal("100000.0000") and snap.scope_type == "TOTAL"


def test_sheet_error_rolls_back_everything(db):
    svc = SheetImportExportService(db)
    svc.execute_sheet_import(sample_csv_bytes(), "s.csv", "REPLACE")
    before = (count(db, Portfolio), count(db, Holding), count(db, MonthlySnapshot))
    bad = [list(r) for r in SAMPLE_ROWS]
    bad[3][5] = "abc"          # 수량 형식 오류
    bad[6][6] = "(1,000)"     # 음수 투자금
    with pytest.raises(AppError) as e:
        svc.execute_sheet_import(sample_csv_bytes(bad), "s.csv", "REPLACE")
    assert e.value.code == "SHEET_PARSE_ERROR" and e.value.status_code == 400
    errs = e.value.details["errors"]
    assert {x["row"] for x in errs} >= {4, 7} and all("column" in x for x in errs)
    assert (count(db, Portfolio), count(db, Holding), count(db, MonthlySnapshot)) == before


def test_sheet_weight_sum_error(db):
    bad = [list(r) for r in SAMPLE_ROWS]
    bad[2][2] = "25%"  # 합계 105
    with pytest.raises(AppError) as e:
        SheetImportExportService(db).execute_sheet_import(sample_csv_bytes(bad), "s.csv", "REPLACE")
    assert e.value.code == "SHEET_PARSE_ERROR"
    assert count(db, Portfolio) == 0


def test_sheet_file_validation(db):
    svc = SheetImportExportService(db)
    with pytest.raises(AppError):
        svc.preview_sheet_import(b"x", "a.txt")
    with pytest.raises(AppError):
        svc.preview_sheet_import(b"not a zip", "a.xlsx")
    with pytest.raises(AppError):
        svc.preview_sheet_import(b"0" * (10 * 1024 * 1024 + 1), "a.csv")


def test_replace_preserves_trade_history(db):
    from app.models import TradeBatch

    svc = SheetImportExportService(db)
    svc.execute_sheet_import(sample_csv_bytes(), "s.csv", "REPLACE")
    pf = db.scalars(select(Portfolio)).first()
    db.add(TradeBatch(portfolio_id=pf.id, portfolio_name_snapshot=pf.name, batch_type="MONTHLY_BUY",
                      allocation_mode="FIXED_WEIGHT", execution_mode="DRY_RUN", status="DRY_RUN",
                      usd_krw_rate_snapshot=Decimal("1400")))
    db.commit()
    svc.execute_sheet_import(sample_csv_bytes(), "s.csv", "REPLACE")
    batch = db.scalars(select(TradeBatch)).one()
    assert batch.portfolio_name_snapshot == pf.name and batch.portfolio_id is None


def test_parse_excel_dummyfunction_second_block_and_headerless_snapshots():
    from app.domain.sheet_parser import parse_sheet_grid

    grid = [
        [None, "메인 포트폴리오", None, None, None, None, None, None, None, None],
        [None, "자산군", "계좌", "세팅비중", "월투자금", "종목명", "매수단가", "수량", "투자금", "현재가"],
        [None, "현금", "CMA(12345678-01)", "50%", "", "iShares SGOV", "", "10", "1,300,000", "130,000"],
        [None, "개별주", "위탁(12345678-02)", "50%", "", "알파벳 Class C", "", "5", "1,700,000", "340,000"],
        [None, "sum", None, "100%", "2,000,000", None, None, None, "3,000,000", None],
        [None, "해외주식", "연금저축 CMA(99998888-01)", "100%", "274,800", "KODEX 미국S&P500", "", "10", "215,000", "21,750"],
        [None, "sum", None, "100%", "274,800", None, None, None, "215,000", None],
        [None, None, None, "월투자금", "총잔고"],
        [None, "2024년", "5월", "6,000,000", "6,000,000"],
        [None, None, "6월", "4,000,000", "10,000,000"],
    ]
    formulas = [[None] * 10 for _ in grid]
    formulas[2][9] = '=IFERROR(__xludf.DUMMYFUNCTION("googlefinance(""SGOV"", ""price"") * $R$6"),130000)'
    formulas[3][9] = '=IFERROR(__xludf.DUMMYFUNCTION("googlefinance(""NASDAQ:GOOG"", ""price"") * $R$6"),340000)'
    formulas[5][9] = '=IFERROR(__xludf.DUMMYFUNCTION("googlefinance(""krx:379800"")"),21750)'

    res = parse_sheet_grid(grid, formulas)
    assert res.errors == []
    assert len(res.portfolios) == 2
    assert res.portfolios[0].asset_classes[0].holdings[0].ticker == "SGOV"
    assert res.portfolios[0].asset_classes[0].holdings[0].market_type == "US_EQUITY"
    assert res.portfolios[0].asset_classes[1].holdings[0].ticker == "GOOG"
    assert res.portfolios[1].monthly_budget_krw == Decimal("274800.0000")
    assert res.portfolios[1].asset_classes[0].holdings[0].ticker == "379800"
    assert [s.year_month for s in res.snapshots] == ["2024-05", "2024-06"]
