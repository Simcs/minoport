"""DB 캐시 기반 대시보드 평가 조립 서비스 (외부 네트워크 호출 없음)."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.market_hours import is_rebalance_due
from app.core.security import utcnow
from app.domain.portfolio_calculator import (
    AccountSummaryInput,
    AssetClassEvalInput,
    HoldingEvalInput,
    PortfolioEvalInput,
    TotalDashboardSummary,
    aggregate_total_summary,
)
from app.repositories.account_repo import AccountRepo
from app.repositories.cash_flow_repo import CashFlowRepo
from app.repositories.portfolio_repo import PortfolioRepo
from app.repositories.quote_cache_repo import QuoteCacheRepo
from app.services.sync_service import SyncCoordinator, default_sync_coordinator


class DashboardService:
    def __init__(
        self,
        db: Session,
        *,
        coordinator: SyncCoordinator | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.db = db
        self.coordinator = coordinator or default_sync_coordinator
        self.settings = settings or get_settings()
        self.portfolio_repo = PortfolioRepo(db)
        self.account_repo = AccountRepo(db)
        self.quote_repo = QuoteCacheRepo(db)
        self.cash_flow_repo = CashFlowRepo(db)

    def build_dashboard(self) -> TotalDashboardSummary:
        portfolios = self.portfolio_repo.list_active_with_tree()
        accounts = self.account_repo.list_active()
        quote_map = self.quote_repo.get_quote_map()
        fx_row = self.quote_repo.get_fx_rate("USD_KRW")
        net_by_portfolio = self.cash_flow_repo.net_by_portfolio()

        usd_krw_rate = (
            fx_row.rate
            if fx_row is not None and fx_row.rate > 0
            else self.settings.default_usd_krw_rate
        )
        fx_fetched_at = fx_row.fetched_at if fx_row is not None else None
        fx_status = fx_row.fetch_status if fx_row is not None else "MISSING"

        portfolio_inputs: list[PortfolioEvalInput] = []
        for p in portfolios:
            ac_inputs: list[AssetClassEvalInput] = []
            for ac in p.asset_classes:
                holding_inputs: list[HoldingEvalInput] = []
                for h in ac.holdings:
                    if not h.is_active:
                        continue
                    q = quote_map.get((h.ticker, h.market_type))
                    holding_inputs.append(
                        HoldingEvalInput(
                            holding_id=h.id,
                            asset_class_id=ac.id,
                            account_id=h.account_id,
                            account_name=h.account.name,
                            account_sync_mode=h.account.sync_mode,
                            name=h.name,
                            ticker=h.ticker,
                            market_type=h.market_type,
                            currency=h.currency,
                            sub_target_weight_pct=h.sub_target_weight_pct,
                            quantity=h.quantity,
                            invested_amount_krw=h.invested_amount_krw,
                            manual_price_override=h.manual_price_override,
                            cached_quote_price=q.price if q is not None else None,
                            quote_status=q.fetch_status if q is not None else "MISSING",
                            quote_error=q.error_message if q is not None else None,
                            quote_fetched_at=q.fetched_at if q is not None else None,
                        )
                    )
                ac_inputs.append(
                    AssetClassEvalInput(
                        asset_class_id=ac.id,
                        name=ac.name,
                        target_weight_pct=ac.target_weight_pct,
                        display_order=ac.display_order,
                        holdings=tuple(holding_inputs),
                    )
                )
            due, due_label = is_rebalance_due(p.rebalance_month, p.rebalance_day, utcnow())
            portfolio_inputs.append(
                PortfolioEvalInput(
                    portfolio_id=p.id,
                    name=p.name,
                    display_order=p.display_order,
                    asset_classes=tuple(ac_inputs),
                    rebalance_due=due,
                    rebalance_due_label=due_label,
                    net_contributed_krw=net_by_portfolio.get(p.id),
                )
            )

        account_inputs = [
            AccountSummaryInput(
                account_id=acc.id,
                name=acc.name,
                institution_name=acc.institution_name,
                account_type=acc.account_type,
                sync_mode=acc.sync_mode,
                cash_balance_krw=acc.cash_balance_krw,
                cash_balance_usd=acc.cash_balance_usd,
                last_synced_at=acc.last_synced_at,
                last_sync_status=acc.last_sync_status,
                last_sync_error=acc.last_sync_error,
            )
            for acc in accounts
        ]

        return aggregate_total_summary(
            portfolios=portfolio_inputs,
            accounts=account_inputs,
            usd_krw_rate=usd_krw_rate,
            fx_fetched_at=fx_fetched_at,
            fx_status=fx_status,
            last_account_synced_at=self.account_repo.get_latest_account_sync_time(),
            last_quote_synced_at=self.quote_repo.get_latest_quote_sync_time(),
            sync_in_progress=self.coordinator.lock.locked(),
            cooldown_remaining_seconds=self.coordinator.cooldown_remaining_seconds(
                self.settings.sync_manual_cooldown_seconds
            ),
        )
