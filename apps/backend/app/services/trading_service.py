"""여유금 배분 매수 · 정기 리밸런싱 · 수동 매매 가이드 체결 반영 서비스."""
from __future__ import annotations

from dataclasses import replace
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Callable, Literal

from sqlalchemy.orm import Session

from app.adapters.broker_base import BrokerAdapter, BrokerOrderRequest
from app.adapters.registry import build_adapter
from app.core.config import Settings, get_settings
from app.core.errors import (
    HOLDING_NOT_FOUND,
    INSUFFICIENT_HOLDING_QUANTITY,
    INVALID_DEPOSIT_AMOUNT,
    INVALID_ORDER_STATE,
    MANUAL_ITEM_ALREADY_CONFIRMED,
    NO_EXECUTABLE_ORDERS,
    TRADE_BATCH_ALREADY_EXECUTING,
    TRADE_BATCH_NOT_FOUND,
    TRADE_ITEM_NOT_FOUND,
    bad_request,
    conflict,
    not_found,
)
from app.core.security import SecurityVault, utcnow
from app.domain.allocation_planner import (
    PlannedOrderLine,
    PlannedTradeResult,
    PlannerHoldingInput,
    apply_manual_fill_moving_avg,
    normalize_limit_price,
    plan_monthly_investment,
    plan_rebalancing,
    quantize_order_quantity,
)
from app.domain.portfolio_calculator import EvaluatedHolding, EvaluatedPortfolio
from app.models import Account, BrokerCredential, Holding, TradeBatch, TradeOrderItem
from app.repositories.account_repo import AccountRepo
from app.repositories.credential_repo import CredentialRepo
from app.repositories.holding_repo import HoldingRepo
from app.repositories.trade_repo import TradeRepo
from app.services.credential_service import CredentialService
from app.services.dashboard_service import DashboardService

ZERO = Decimal("0")
Q4 = Decimal("0.0001")

AdapterFactory = Callable[[BrokerCredential, str | None], BrokerAdapter]


def _default_adapter_factory(cred: BrokerCredential, account_number: str | None, vault: SecurityVault) -> BrokerAdapter:
    app_key = vault.decrypt_secret(cred.encrypted_app_key)
    app_secret = vault.decrypt_secret(cred.encrypted_app_secret)
    return build_adapter(cred.provider, app_key, app_secret, account_number=account_number)


class TradingService:
    def __init__(
        self,
        db: Session,
        vault: SecurityVault,
        *,
        adapter_factory: Callable[[BrokerCredential, str | None], BrokerAdapter] | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.db = db
        self.vault = vault
        self.settings = settings or get_settings()
        self._adapter_factory = adapter_factory or (
            lambda cred, acc_no: _default_adapter_factory(cred, acc_no, self.vault)
        )
        self.trade_repo = TradeRepo(db)
        self.account_repo = AccountRepo(db)
        self.credential_repo = CredentialRepo(db)
        self.holding_repo = HoldingRepo(db)

    # -------------------------------------------------------- funding sources
    def get_funding_sources(self) -> dict[str, Any]:
        dashboard = DashboardService(self.db, settings=self.settings).build_dashboard()
        rate = dashboard.usd_krw_rate
        accounts = self.account_repo.list_active()

        # MANUAL 계좌 소속 FIXED_CASH 평가금 합산
        manual_fixed_cash_by_acc: dict[int, Decimal] = {}
        for pf in dashboard.portfolios:
            for ac in pf.asset_classes:
                for h in ac.holdings:
                    if h.market_type == "FIXED_CASH":
                        manual_fixed_cash_by_acc[h.account_id] = (
                            manual_fixed_cash_by_acc.get(h.account_id, ZERO) + h.eval_amount_krw
                        )

        sources: list[dict[str, Any]] = []
        for acc in accounts:
            if acc.sync_mode in ("FULL_AUTO", "SYNC_ONLY"):
                avail_krw = acc.cash_balance_krw.quantize(Q4, rounding=ROUND_HALF_UP)
                avail_usd = acc.cash_balance_usd.quantize(Q4, rounding=ROUND_HALF_UP)
                avail_usd_krw = (avail_usd * rate).quantize(Q4, rounding=ROUND_HALF_UP)
                total_avail = (avail_krw + avail_usd_krw).quantize(Q4, rounding=ROUND_HALF_UP)
                label = f"{acc.name} (계좌 예수금)"
            else:
                avail_krw = manual_fixed_cash_by_acc.get(acc.id, ZERO).quantize(Q4, rounding=ROUND_HALF_UP)
                avail_usd = ZERO.quantize(Q4)
                avail_usd_krw = ZERO.quantize(Q4)
                total_avail = avail_krw
                label = f"{acc.name} (CMA/현금성 자산)"

            sources.append(
                {
                    "account_id": acc.id,
                    "account_name": acc.name,
                    "account_type": acc.account_type,
                    "sync_mode": acc.sync_mode,
                    "available_krw": avail_krw,
                    "available_usd": avail_usd,
                    "available_usd_in_krw": avail_usd_krw,
                    "total_available_krw": total_avail,
                    "source_label": label,
                }
            )
        return {"usd_krw_rate": rate, "sources": sources}

    # -------------------------------------------------------- plan preview
    def _build_planner_inputs(
        self, pf: EvaluatedPortfolio, usd_krw_rate: Decimal
    ) -> list[PlannerHoldingInput]:
        items: list[PlannerHoldingInput] = []
        for ac in pf.asset_classes:
            for h in ac.holdings:
                items.append(
                    PlannerHoldingInput(
                        holding_id=h.holding_id,
                        account_id=h.account_id,
                        account_name=h.account_name,
                        sync_mode=h.account_sync_mode,  # type: ignore[arg-type]
                        asset_class_id=ac.asset_class_id,
                        asset_class_name=ac.name,
                        holding_name=h.name,
                        ticker=h.ticker,
                        market_type=h.market_type,  # type: ignore[arg-type]
                        currency=h.currency,  # type: ignore[arg-type]
                        target_portfolio_weight_pct=h.effective_target_weight_pct,
                        current_quantity=h.quantity,
                        current_eval_krw=h.eval_amount_krw,
                        current_price_krw=h.applied_price_krw,
                        current_price_native=h.applied_native_price,
                    )
                )
        return items

    def _apply_price_overrides(
        self,
        result: PlannedTradeResult,
        inputs: list[PlannerHoldingInput],
        overrides: dict[int, Literal["MARKET", "LIMIT"]],
    ) -> PlannedTradeResult:
        if not overrides:
            return result
        input_map = {h.holding_id: h for h in inputs}

        def _override_line(ln: PlannedOrderLine) -> PlannedOrderLine:
            ov = overrides.get(ln.holding_id)
            if ov is None or ov == ln.default_price_type or ln.market_type == "FIXED_CASH":
                return ln
            h = input_map.get(ln.holding_id)
            if h is None or h.current_price_krw <= ZERO or h.current_price_native <= ZERO:
                return ln
            if ov == "MARKET":
                norm_native = h.current_price_native.quantize(Q4, rounding=ROUND_HALF_UP)
                norm_krw = h.current_price_krw.quantize(Q4, rounding=ROUND_HALF_UP)
            else:
                norm_native = normalize_limit_price(h.current_price_native, h.market_type)
                if h.currency == "KRW":
                    norm_krw = norm_native
                else:
                    fx = h.current_price_krw / h.current_price_native
                    norm_krw = (norm_native * fx).quantize(Q4, rounding=ROUND_HALF_UP)
            qty, est, reason = quantize_order_quantity(
                target_krw=ln.target_delta_krw,
                unit_price_krw=norm_krw,
                market_type=h.market_type,
                side=ln.side,
                current_quantity=h.current_quantity,
                current_eval_krw=h.current_eval_krw,
            )
            return replace(
                ln,
                default_price_type=ov,
                normalized_price_native=norm_native,
                normalized_price_krw=norm_krw,
                order_qty=qty,
                estimated_amount_krw=est,
                skipped_reason=reason,
            )

        all_active = [_override_line(x) for x in (*result.auto_items, *result.manual_items)]
        new_auto: list[PlannedOrderLine] = []
        new_manual: list[PlannedOrderLine] = []
        new_skipped: list[PlannedOrderLine] = list(result.skipped_items)
        for ln in all_active:
            if ln.order_qty <= ZERO:
                new_skipped.append(ln)
            elif ln.channel == "AUTO_API":
                new_auto.append(ln)
            else:
                new_manual.append(ln)

        total_buy = sum((x.estimated_amount_krw for x in new_auto + new_manual if x.side == "BUY"), ZERO).quantize(Q4)
        total_sell = sum((x.estimated_amount_krw for x in new_auto + new_manual if x.side == "SELL"), ZERO).quantize(Q4)
        residual = (
            (result.deposit_amount_krw - total_buy).quantize(Q4)
            if result.batch_type == "MONTHLY_BUY"
            else (total_sell - total_buy).quantize(Q4)
        )
        return replace(
            result,
            total_buy_krw=total_buy,
            total_sell_krw=total_sell,
            estimated_residual_cash_krw=max(ZERO, residual) if result.batch_type == "MONTHLY_BUY" else residual,
            auto_items=tuple(new_auto),
            manual_items=tuple(new_manual),
            skipped_items=tuple(new_skipped),
            no_action_needed=(len(new_auto) == 0 and len(new_manual) == 0),
        )

    def create_plan_preview(
        self,
        *,
        portfolio_id: int,
        batch_type: Literal["MONTHLY_BUY", "REBALANCE"],
        allocation_mode: Literal["DEVIATION_ADJUSTED", "FIXED_WEIGHT"] = "DEVIATION_ADJUSTED",
        deposit_amount_krw: Decimal | None = None,
        price_type_overrides: dict[int, Literal["MARKET", "LIMIT"]] | None = None,
        persist: bool = True,
    ) -> dict[str, Any]:
        if batch_type == "MONTHLY_BUY":
            if deposit_amount_krw is None or deposit_amount_krw <= ZERO:
                raise bad_request("투입 금액은 0원보다 커야 합니다.", INVALID_DEPOSIT_AMOUNT)

        dashboard = DashboardService(self.db, settings=self.settings).build_dashboard()
        target_pf = next((p for p in dashboard.portfolios if p.portfolio_id == portfolio_id), None)
        if target_pf is None:
            raise not_found("포트폴리오를 찾을 수 없습니다.")

        inputs = self._build_planner_inputs(target_pf, dashboard.usd_krw_rate)
        if batch_type == "MONTHLY_BUY":
            assert deposit_amount_krw is not None
            planned = plan_monthly_investment(inputs, deposit_amount_krw, mode=allocation_mode)
        else:
            planned = plan_rebalancing(inputs)

        if price_type_overrides:
            planned = self._apply_price_overrides(planned, inputs, price_type_overrides)

        batch_id: int | None = None
        persisted_items: list[TradeOrderItem] = []
        if persist and not planned.no_action_needed:
            batch = TradeBatch(
                portfolio_id=target_pf.portfolio_id,
                portfolio_name_snapshot=target_pf.name,
                batch_type=planned.batch_type,
                allocation_mode=planned.allocation_mode,
                execution_mode="APPROVAL_EXECUTE",
                status="PENDING_APPROVAL",
                deposit_amount_krw=planned.deposit_amount_krw,
                usd_krw_rate_snapshot=dashboard.usd_krw_rate,
                created_at=utcnow(),
            )
            order_items: list[TradeOrderItem] = []
            for ln in (*planned.auto_items, *planned.manual_items):
                order_items.append(
                    TradeOrderItem(
                        holding_id=ln.holding_id,
                        account_id=ln.account_id,
                        account_name_snapshot=ln.account_name,
                        asset_class_name_snapshot=ln.asset_class_name,
                        holding_name_snapshot=ln.holding_name,
                        ticker_snapshot=ln.ticker,
                        channel=ln.channel,
                        side=ln.side,
                        price_type=ln.default_price_type,
                        requested_qty=ln.order_qty,
                        requested_price_krw=ln.normalized_price_krw,
                        requested_amount_krw=ln.estimated_amount_krw,
                        executed_qty=ZERO,
                        status="PENDING" if ln.channel == "AUTO_API" else "MANUAL_PENDING",
                    )
                )
            self.trade_repo.create_batch_with_items(batch, order_items)
            self.db.commit()
            batch_id = batch.id
            persisted_items = order_items

        return {
            "batch_id": batch_id,
            "portfolio_id": target_pf.portfolio_id,
            "portfolio_name": target_pf.name,
            "usd_krw_rate": dashboard.usd_krw_rate,
            "planned": planned,
            "persisted_items": persisted_items,
        }

    # -------------------------------------------------------- execute batch
    def _resolve_adapter_and_token(self, account_id: int | None) -> tuple[BrokerAdapter, str | None]:
        if account_id is None:
            raise RuntimeError("계좌 정보가 없습니다.")
        acc = self.account_repo.get(account_id)
        if acc is None or acc.credential_id is None:
            raise RuntimeError("연동 자격증명이 없는 계좌입니다.")
        cred = self.credential_repo.get(acc.credential_id)
        if cred is None:
            raise RuntimeError("자격증명을 찾을 수 없습니다.")
        acc_no = (
            self.vault.decrypt_secret(acc.encrypted_account_number)
            if acc.encrypted_account_number
            else None
        )
        adapter = self._adapter_factory(cred, acc_no)
        token: str | None = None
        if cred.provider.startswith("KIS"):
            cred_service = CredentialService(self.db, self.vault)
            token = cred_service.get_valid_kis_token(cred)
        return adapter, token

    def _build_broker_order_request(self, item: TradeOrderItem, usd_krw_rate: Decimal) -> BrokerOrderRequest:
        holding = self.holding_repo.get(item.holding_id) if item.holding_id else None
        market_type = holding.market_type if holding else "KRX_EQUITY"
        currency = holding.currency if holding else "KRW"
        sub_exchange = holding.sub_exchange if holding else None

        limit_native: Decimal | None = None
        if item.price_type == "LIMIT":
            if currency == "USD" and usd_krw_rate > ZERO:
                limit_native = normalize_limit_price(item.requested_price_krw / usd_krw_rate, market_type)
            else:
                limit_native = normalize_limit_price(item.requested_price_krw, market_type)

        amount_krw = item.requested_amount_krw if (market_type == "UPBIT_CRYPTO" and item.side == "BUY" and item.price_type == "MARKET") else None
        return BrokerOrderRequest(
            symbol=item.ticker_snapshot,
            market_type=market_type,
            side=item.side,  # type: ignore[arg-type]
            price_type=item.price_type,  # type: ignore[arg-type]
            quantity=item.requested_qty,
            limit_price_native=limit_native,
            amount_krw=amount_krw,
            sub_exchange=sub_exchange,
        )

    def execute_batch(
        self,
        batch_id: int,
        execution_mode: Literal["APPROVAL_EXECUTE", "DRY_RUN"] = "APPROVAL_EXECUTE",
    ) -> tuple[TradeBatch, list[TradeOrderItem]]:
        batch = self.trade_repo.get_batch(batch_id)
        if batch is None:
            raise not_found("매매 배치를 찾을 수 없습니다.", TRADE_BATCH_NOT_FOUND)
        items = self.trade_repo.get_items_by_batch(batch_id)
        if not items:
            raise bad_request("실행 가능한 주문 항목이 없습니다.", NO_EXECUTABLE_ORDERS)

        locked = self.trade_repo.transition_batch_to_executing(batch_id)
        if not locked:
            raise conflict("이미 실행 중이거나 처리된 배치입니다.", TRADE_BATCH_ALREADY_EXECUTING)

        self.db.refresh(batch)
        now = utcnow()
        batch.execution_mode = execution_mode

        if execution_mode == "DRY_RUN":
            for item in items:
                if item.channel == "AUTO_API":
                    item.status = "DRY_RUN"
                    item.executed_qty = item.requested_qty
                    item.executed_price_krw = item.requested_price_krw
                    item.updated_at = now
            batch.status = "DRY_RUN"
            batch.executed_at = now
            self.db.commit()
            return batch, items

        # APPROVAL_EXECUTE: SELL 우선 순차 실행, 개별 항목 오류 격리
        auto_items = [it for it in items if it.channel == "AUTO_API"]
        auto_items.sort(key=lambda x: (0 if x.side == "SELL" else 1, x.id))

        has_failure = False
        for item in auto_items:
            try:
                adapter, token = self._resolve_adapter_and_token(item.account_id)
                req = self._build_broker_order_request(item, batch.usd_krw_rate_snapshot)
                res = adapter.place_order(req, access_token=token)
                if res.success:
                    item.status = res.status
                    item.broker_order_id = res.broker_order_id
                    item.executed_qty = res.executed_qty
                    if res.executed_price_native is not None:
                        holding = self.holding_repo.get(item.holding_id) if item.holding_id else None
                        if holding and holding.currency == "USD":
                            item.executed_price_krw = (
                                res.executed_price_native * batch.usd_krw_rate_snapshot
                            ).quantize(Q4, rounding=ROUND_HALF_UP)
                        else:
                            item.executed_price_krw = res.executed_price_native
                    item.error_message = None
                else:
                    has_failure = True
                    item.status = "REJECTED"
                    item.error_message = res.message[:500]
            except Exception as exc:  # noqa: BLE001
                has_failure = True
                item.status = "REJECTED"
                item.error_message = str(exc)[:500]
            item.updated_at = utcnow()

        batch.status = "PARTIAL_FAILED" if has_failure else "COMPLETED"
        batch.executed_at = utcnow()
        self.db.commit()
        return batch, items

    def cancel_batch(self, batch_id: int) -> TradeBatch:
        batch = self.trade_repo.get_batch(batch_id)
        if batch is None:
            raise not_found("매매 배치를 찾을 수 없습니다.", TRADE_BATCH_NOT_FOUND)
        if batch.status != "PENDING_APPROVAL":
            raise bad_request("승인 대기 상태의 배치만 취소할 수 있습니다.", INVALID_ORDER_STATE)
        batch.status = "CANCELLED"
        self.db.commit()
        return batch

    # -------------------------------------------------------- single item ops
    def confirm_manual_guide_item(
        self,
        item_id: int,
        *,
        executed_qty: Decimal | None = None,
        executed_price_krw: Decimal | None = None,
    ) -> tuple[TradeOrderItem, Holding]:
        item = self.trade_repo.get_item(item_id)
        if item is None:
            raise not_found("매매 항목을 찾을 수 없습니다.", TRADE_ITEM_NOT_FOUND)
        if item.channel != "MANUAL_GUIDE":
            raise bad_request("수동 매매 가이드 항목만 체결 반영할 수 있습니다.", INVALID_ORDER_STATE)
        if item.status == "MANUAL_CONFIRMED":
            raise conflict("이미 체결 반영이 완료된 항목입니다.", MANUAL_ITEM_ALREADY_CONFIRMED)
        if item.status != "MANUAL_PENDING":
            raise bad_request("체결 반영 가능한 상태가 아닙니다.", INVALID_ORDER_STATE)

        qty = executed_qty if executed_qty is not None else item.requested_qty
        price = executed_price_krw if executed_price_krw is not None else item.requested_price_krw
        if qty <= ZERO or price <= ZERO:
            raise bad_request("체결 수량과 단가는 0보다 커야 합니다.", INVALID_ORDER_STATE)

        holding = self.holding_repo.get(item.holding_id) if item.holding_id else None
        if holding is None:
            raise not_found("연결된 보유 종목을 찾을 수 없습니다.", HOLDING_NOT_FOUND)

        if item.side == "SELL" and qty > holding.quantity:
            raise bad_request(
                f"보유 수량({holding.quantity})보다 많은 수량({qty})을 매도할 수 없습니다.",
                INSUFFICIENT_HOLDING_QUANTITY,
            )

        fill_res = apply_manual_fill_moving_avg(
            side=item.side,  # type: ignore[arg-type]
            current_qty=holding.quantity,
            current_invested_krw=holding.invested_amount_krw,
            executed_qty=qty,
            executed_price_krw=price,
        )
        holding.quantity = fill_res.new_quantity
        holding.invested_amount_krw = fill_res.new_invested_amount_krw
        holding.avg_buy_price_krw = fill_res.new_avg_buy_price_krw
        if holding.market_type == "FIXED_CASH":
            holding.manual_price_override = Decimal("1.0000")
        holding.updated_at = utcnow()

        item.status = "MANUAL_CONFIRMED"
        item.executed_qty = qty
        item.executed_price_krw = price.quantize(Q4, rounding=ROUND_HALF_UP)
        item.updated_at = utcnow()
        self.db.commit()
        return item, holding

    def retry_order_item(self, item_id: int) -> TradeOrderItem:
        item = self.trade_repo.get_item(item_id)
        if item is None:
            raise not_found("주문 항목을 찾을 수 없습니다.", TRADE_ITEM_NOT_FOUND)
        if item.channel != "AUTO_API" or item.status != "REJECTED":
            raise bad_request("실패(REJECTED) 상태의 자동 주문만 재시도할 수 있습니다.", INVALID_ORDER_STATE)
        batch = self.trade_repo.get_batch(item.batch_id)
        assert batch is not None

        try:
            adapter, token = self._resolve_adapter_and_token(item.account_id)
            req = self._build_broker_order_request(item, batch.usd_krw_rate_snapshot)
            res = adapter.place_order(req, access_token=token)
            if res.success:
                item.status = res.status
                item.broker_order_id = res.broker_order_id
                item.executed_qty = res.executed_qty
                item.error_message = None
            else:
                item.status = "REJECTED"
                item.error_message = res.message[:500]
        except Exception as exc:  # noqa: BLE001
            item.status = "REJECTED"
            item.error_message = str(exc)[:500]
        item.updated_at = utcnow()
        self.db.flush()

        if item.status != "REJECTED" and batch.status == "PARTIAL_FAILED":
            remaining_rejected = self.trade_repo.count_items_by_batch_and_status(batch.id, "REJECTED")
            if remaining_rejected == 0:
                batch.status = "COMPLETED"
        self.db.commit()
        return item

    def cancel_order_item(self, item_id: int) -> TradeOrderItem:
        item = self.trade_repo.get_item(item_id)
        if item is None:
            raise not_found("주문 항목을 찾을 수 없습니다.", TRADE_ITEM_NOT_FOUND)
        if item.status != "SUBMITTED" or not item.broker_order_id:
            raise bad_request("접수(SUBMITTED) 상태의 주문만 취소할 수 있습니다.", INVALID_ORDER_STATE)
        holding = self.holding_repo.get(item.holding_id) if item.holding_id else None
        market_type = holding.market_type if holding else "KRX_EQUITY"

        adapter, token = self._resolve_adapter_and_token(item.account_id)
        res = adapter.cancel_order(
            item.broker_order_id,
            symbol=item.ticker_snapshot,
            market_type=market_type,
            quantity=item.requested_qty,
            access_token=token,
        )
        if not res.success:
            raise bad_request(res.message, INVALID_ORDER_STATE)
        item.status = "CANCELLED"
        item.updated_at = utcnow()
        self.db.commit()
        return item

    def refresh_order_status(self, item_id: int) -> TradeOrderItem:
        item = self.trade_repo.get_item(item_id)
        if item is None:
            raise not_found("주문 항목을 찾을 수 없습니다.", TRADE_ITEM_NOT_FOUND)
        if item.status != "SUBMITTED" or not item.broker_order_id:
            raise bad_request("접수(SUBMITTED) 상태의 주문만 상태를 재조회할 수 있습니다.", INVALID_ORDER_STATE)
        holding = self.holding_repo.get(item.holding_id) if item.holding_id else None
        market_type = holding.market_type if holding else "KRX_EQUITY"
        batch = self.trade_repo.get_batch(item.batch_id)
        assert batch is not None

        adapter, token = self._resolve_adapter_and_token(item.account_id)
        st = adapter.get_order_status(
            item.broker_order_id,
            symbol=item.ticker_snapshot,
            market_type=market_type,
            access_token=token,
        )
        item.status = st.status
        item.executed_qty = st.executed_qty
        if st.executed_price_native is not None:
            if holding and holding.currency == "USD":
                item.executed_price_krw = (
                    st.executed_price_native * batch.usd_krw_rate_snapshot
                ).quantize(Q4, rounding=ROUND_HALF_UP)
            else:
                item.executed_price_krw = st.executed_price_native
        item.updated_at = utcnow()
        self.db.commit()
        return item

    # -------------------------------------------------------- queries
    def list_batches(
        self,
        *,
        portfolio_id: int | None = None,
        execution_mode: str | None = None,
        batch_type: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[TradeBatch]:
        return self.trade_repo.list_batches(
            portfolio_id=portfolio_id,
            execution_mode=execution_mode,
            batch_type=batch_type,
            limit=limit,
            offset=offset,
        )

    def get_batch_detail(self, batch_id: int) -> tuple[TradeBatch, list[TradeOrderItem]]:
        batch = self.trade_repo.get_batch(batch_id)
        if batch is None:
            raise not_found("매매 배치를 찾을 수 없습니다.", TRADE_BATCH_NOT_FOUND)
        items = self.trade_repo.get_items_by_batch(batch_id)
        return batch, items
