"""포트폴리오·자산군·계좌·종목 설정 서비스. 입력은 검증된 dict (pydantic model_dump)."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import conflict, not_found, unprocessable
from app.core.security import SecurityVault, utcnow
from app.domain.portfolio_calculator import HUNDRED, validate_weights_sum_100
from app.models import Account, AssetClass, Holding, Portfolio
from app.repositories.account_repo import AccountRepo
from app.repositories.credential_repo import CredentialRepo
from app.repositories.holding_repo import HoldingRepo
from app.repositories.portfolio_repo import PortfolioRepo

Q4 = Decimal("0.0001")
Q2 = Decimal("0.01")

PORTFOLIO_FIELDS = (
    "rebalance_month", "rebalance_day", "display_order", "is_active",
)


def mask_account_number(number: str) -> str:
    digits = number.strip()
    return "****" + digits[-4:] if len(digits) > 4 else "****"


class PortfolioConfigService:
    def __init__(self, db: Session, vault: SecurityVault) -> None:
        self.db = db
        self.vault = vault
        self.portfolios = PortfolioRepo(db)
        self.accounts = AccountRepo(db)
        self.credentials = CredentialRepo(db)
        self.holdings = HoldingRepo(db)

    # ------------------------------------------------------------ portfolios
    def list_portfolios(self) -> list[Portfolio]:
        return self.portfolios.list_all()

    def get_portfolio(self, portfolio_id: int) -> Portfolio:
        p = self.portfolios.get(portfolio_id)
        if p is None:
            raise not_found("포트폴리오를 찾을 수 없습니다.")
        return p

    def create_portfolio(self, data: dict[str, Any]) -> Portfolio:
        if self.portfolios.get_by_name(data["name"]):
            raise conflict("이미 존재하는 포트폴리오명입니다.", "DUPLICATE_NAME")
        p = Portfolio(name=data["name"], **{k: data[k] for k in PORTFOLIO_FIELDS if k in data})
        self.portfolios.add(p)
        self.db.commit()
        return p

    def update_portfolio(self, portfolio_id: int, data: dict[str, Any]) -> Portfolio:
        p = self.get_portfolio(portfolio_id)
        name = data.get("name")
        if name and name != p.name:
            if self.portfolios.get_by_name(name):
                raise conflict("이미 존재하는 포트폴리오명입니다.", "DUPLICATE_NAME")
            p.name = name
        for k in PORTFOLIO_FIELDS:
            if k in data:
                setattr(p, k, data[k])
        p.updated_at = utcnow()
        self.db.commit()
        return p

    def delete_portfolio(self, portfolio_id: int) -> None:
        """하위 종목/자산군 삭제, 이력(TradeBatch/Item/Snapshot)은 SET NULL + 스냅샷 명칭으로 보존."""
        p = self.get_portfolio(portfolio_id)
        self.portfolios.delete(p)
        self.db.commit()

    # ----------------------------------------------------------- asset classes
    def replace_asset_classes(self, portfolio_id: int, items: list[dict[str, Any]]) -> Portfolio:
        p = self.get_portfolio(portfolio_id)
        names = [i["name"] for i in items]
        if len(set(names)) != len(names):
            raise unprocessable("자산군명이 중복되었습니다.", "DUPLICATE_NAME")
        if items:
            chk = validate_weights_sum_100([Decimal(i["target_weight_pct"]) for i in items])
            if not chk.is_valid:
                raise unprocessable(
                    f"자산군 세팅비중 합계가 100.00% 가 아닙니다 (현재 {chk.total}%).",
                    "WEIGHT_SUM_NOT_100",
                    {"total": str(chk.total), "diff": str(chk.diff)},
                )
        existing = {a.id: a for a in p.asset_classes}
        by_name = {a.name: a for a in p.asset_classes}
        keep: set[int] = set()
        for order, item in enumerate(items):
            target = existing.get(item.get("id")) if item.get("id") else by_name.get(item["name"])
            if item.get("id") and target is None:
                raise not_found(f"자산군 id={item['id']} 를 찾을 수 없습니다.")
            if target is None:
                target = AssetClass(portfolio_id=p.id, name=item["name"], target_weight_pct=Decimal("0"))
                self.db.add(target)
            target.name = item["name"]
            target.target_weight_pct = Decimal(item["target_weight_pct"]).quantize(Q2, ROUND_HALF_UP)
            target.display_order = item.get("display_order", order)
            self.db.flush()
            keep.add(target.id)
        for ac in list(p.asset_classes):
            if ac.id in keep:
                continue
            n = self.portfolios.count_holdings_in_asset_class(ac.id)
            if n > 0:
                self.db.rollback()
                raise conflict(
                    f"자산군 '{ac.name}' 에 종목 {n}개가 있어 삭제할 수 없습니다.",
                    "ENTITY_IN_USE",
                    {"holding_count": n},
                )
            self.portfolios.delete_asset_class(ac)
        self.db.commit()
        self.db.refresh(p)
        return p

    # --------------------------------------------------------------- holdings
    def get_asset_class(self, asset_class_id: int) -> AssetClass:
        ac = self.portfolios.get_asset_class(asset_class_id)
        if ac is None:
            raise not_found("자산군을 찾을 수 없습니다.")
        return ac

    def _validate_holding_mapping(self, account: Account, market_type: str) -> None:
        if account.sync_mode == "MANUAL" or account.credential_id is None:
            return
        cred = self.credentials.get(account.credential_id)
        if cred is None:
            return
        if cred.provider == "UPBIT" and market_type != "UPBIT_CRYPTO":
            raise unprocessable(
                "업비트 연동 계좌에는 UPBIT_CRYPTO 종목만 매핑할 수 있습니다.", "INVALID_SYNC_MODE_CONFIG"
            )
        if cred.provider.startswith("KIS") and market_type not in ("KRX_EQUITY", "US_EQUITY"):
            raise unprocessable(
                "KIS 연동 계좌에는 KRX_EQUITY/US_EQUITY 종목만 매핑할 수 있습니다.",
                "INVALID_SYNC_MODE_CONFIG",
            )

    def replace_holdings(self, asset_class_id: int, items: list[dict[str, Any]]) -> AssetClass:
        ac = self.get_asset_class(asset_class_id)
        # 활성 종목 세부 비중 검증/정규화
        active = [i for i in items if i.get("is_active", True)]
        if len(active) == 1:
            active[0]["sub_target_weight_pct"] = HUNDRED
        elif len(active) >= 2:
            chk = validate_weights_sum_100([Decimal(i["sub_target_weight_pct"]) for i in active])
            if not chk.is_valid:
                raise unprocessable(
                    f"종목 세부 비중 합계가 100.00% 가 아닙니다 (현재 {chk.total}%).",
                    "WEIGHT_SUM_NOT_100",
                    {"scope": "sub_weights", "total": str(chk.total), "diff": str(chk.diff)},
                )
        existing = {h.id: h for h in self.holdings.list_by_asset_class(asset_class_id)}
        keep: set[int] = set()
        try:
            for order, item in enumerate(items):
                account = self.accounts.get(item["account_id"])
                if account is None:
                    raise not_found(f"계좌 id={item['account_id']} 를 찾을 수 없습니다.")
                self._validate_holding_mapping(account, item["market_type"])
                h = existing.get(item["id"]) if item.get("id") else None
                if item.get("id") and h is None:
                    raise not_found(f"종목 id={item['id']} 를 찾을 수 없습니다.")
                if h is None:
                    h = Holding(
                        asset_class_id=asset_class_id, account_id=account.id, name=item["name"],
                        ticker=item["ticker"], market_type=item["market_type"],
                        currency=item["currency"], sub_target_weight_pct=Decimal("0"),
                    )
                    self.db.add(h)
                qty = Decimal(item.get("quantity", 0))
                invested = Decimal(item.get("invested_amount_krw", 0))
                override = item.get("manual_price_override")
                if item["market_type"] == "FIXED_CASH":
                    if qty == 0:
                        qty = Decimal(1)
                    if override is None:
                        override = invested
                h.account_id = account.id
                h.name = item["name"]
                h.ticker = item["ticker"]
                h.market_type = item["market_type"]
                h.currency = item["currency"]
                h.sub_exchange = item.get("sub_exchange")
                h.sub_target_weight_pct = Decimal(item["sub_target_weight_pct"]).quantize(Q2, ROUND_HALF_UP)
                h.quantity = qty
                h.invested_amount_krw = invested
                h.avg_buy_price_krw = (invested / qty).quantize(Q4, ROUND_HALF_UP) if qty > 0 else Decimal("0")
                h.manual_price_override = Decimal(override) if override is not None else None
                h.is_active = item.get("is_active", True)
                h.display_order = item.get("display_order", order)
                h.updated_at = utcnow()
                self.db.flush()
                keep.add(h.id)
            for hid, h in existing.items():
                if hid not in keep:
                    self.holdings.delete(h)  # 이력 FK 는 SET NULL 로 보존
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        self.db.refresh(ac)
        return ac

    # --------------------------------------------------------------- accounts
    def list_accounts(self) -> list[Account]:
        return self.accounts.list_all()

    def get_account(self, account_id: int) -> Account:
        a = self.accounts.get(account_id)
        if a is None:
            raise not_found("계좌를 찾을 수 없습니다.")
        return a

    def _validate_account_mode(
        self, sync_mode: str, credential_id: int | None, has_account_number: bool
    ) -> None:
        if sync_mode in ("FULL_AUTO", "SYNC_ONLY"):
            if credential_id is None:
                raise unprocessable(
                    "FULL_AUTO/SYNC_ONLY 계좌에는 자격증명이 필요합니다.", "INVALID_SYNC_MODE_CONFIG"
                )
            cred = self.credentials.get(credential_id)
            if cred is None:
                raise unprocessable("존재하지 않는 자격증명입니다.", "INVALID_SYNC_MODE_CONFIG")
            if cred.provider.startswith("KIS") and not has_account_number:
                raise unprocessable(
                    "KIS 연동 계좌는 계좌번호가 필수입니다.", "INVALID_SYNC_MODE_CONFIG"
                )
        elif credential_id is not None and self.credentials.get(credential_id) is None:
            raise unprocessable("존재하지 않는 자격증명입니다.", "INVALID_SYNC_MODE_CONFIG")

    def create_account(self, data: dict[str, Any]) -> Account:
        if self.accounts.get_by_name(data["name"]):
            raise conflict("이미 존재하는 계좌명입니다.", "DUPLICATE_NAME")
        number = data.get("account_number")
        self._validate_account_mode(data["sync_mode"], data.get("credential_id"), bool(number))
        acc = Account(
            name=data["name"], institution_name=data["institution_name"],
            account_type=data["account_type"], sync_mode=data["sync_mode"],
            credential_id=data.get("credential_id"),
            cash_balance_krw=data.get("cash_balance_krw", Decimal("0")),
            cash_balance_usd=data.get("cash_balance_usd", Decimal("0")),
            is_active=data.get("is_active", True),
        )
        if number:
            acc.encrypted_account_number = self.vault.encrypt_secret(number)
            acc.account_number_masked = mask_account_number(number)
        try:
            self.accounts.add(acc)
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise conflict("이미 존재하는 계좌명입니다.", "DUPLICATE_NAME") from None
        return acc

    def update_account(self, account_id: int, data: dict[str, Any]) -> Account:
        acc = self.get_account(account_id)
        name = data.get("name")
        if name and name != acc.name:
            if self.accounts.get_by_name(name):
                raise conflict("이미 존재하는 계좌명입니다.", "DUPLICATE_NAME")
            acc.name = name
        sync_mode = data.get("sync_mode", acc.sync_mode)
        cred_id = data["credential_id"] if "credential_id" in data else acc.credential_id
        number = data.get("account_number")
        self._validate_account_mode(sync_mode, cred_id, bool(number) or bool(acc.encrypted_account_number))
        acc.sync_mode = sync_mode
        acc.credential_id = cred_id
        for k in (
            "institution_name", "account_type", "cash_balance_krw", "cash_balance_usd", "is_active",
        ):
            if k in data and data[k] is not None:
                setattr(acc, k, data[k])
        if number:
            acc.encrypted_account_number = self.vault.encrypt_secret(number)
            acc.account_number_masked = mask_account_number(number)
        acc.updated_at = utcnow()
        self.db.commit()
        return acc

    def delete_account(self, account_id: int) -> None:
        acc = self.get_account(account_id)
        n = self.accounts.count_holdings(account_id)
        if n > 0:
            raise conflict(
                f"계좌에 종목 {n}개가 연결되어 있어 삭제할 수 없습니다. 비활성화하거나 종목을 정리하세요.",
                "ENTITY_IN_USE",
                {"holding_count": n},
            )
        self.accounts.delete(acc)
        self.db.commit()
