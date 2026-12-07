"""업비트 어댑터: 요청 서명 JWT 생성 및 GET /v1/accounts 연결 검증."""
from __future__ import annotations

import hashlib
import uuid
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from urllib.parse import urlencode

import httpx
import jwt

from app.adapters.broker_base import (
    BrokerAccountSnapshot,
    BrokerAdapter,
    BrokerCancelResult,
    BrokerHoldingItem,
    BrokerOrderRequest,
    BrokerOrderResult,
    BrokerOrderStatus,
    VerifyResult,
)

UPBIT_BASE_URL = "https://api.upbit.com"


class UpbitBrokerAdapter(BrokerAdapter):
    provider = "UPBIT"

    def __init__(
        self,
        access_key: str,
        secret_key: str,
        transport: httpx.BaseTransport | None = None,
        timeout: float = 10.0,
    ) -> None:
        self._access_key = access_key
        self._secret_key = secret_key
        self._transport = transport
        self._timeout = timeout

    def build_jwt(self, query_params: dict[str, str] | None = None) -> str:
        payload: dict[str, str] = {"access_key": self._access_key, "nonce": str(uuid.uuid4())}
        if query_params:
            qs = urlencode(query_params).encode()
            m = hashlib.sha512()
            m.update(qs)
            payload["query_hash"] = m.hexdigest()
            payload["query_hash_alg"] = "SHA512"
        return jwt.encode(payload, self._secret_key, algorithm="HS256")

    def verify_connection(self) -> VerifyResult:
        headers = {"Authorization": f"Bearer {self.build_jwt()}"}
        try:
            with httpx.Client(
                base_url=UPBIT_BASE_URL, timeout=self._timeout, transport=self._transport
            ) as c:
                r = c.get("/v1/accounts", headers=headers)
        except httpx.HTTPError as exc:
            return VerifyResult(False, f"업비트 연결 실패: {type(exc).__name__}")
        if r.status_code == 200:
            return VerifyResult(True, "업비트 연동 성공")
        return VerifyResult(False, f"업비트 응답 오류 (HTTP {r.status_code})")

    def fetch_account_snapshot(
        self,
        *,
        access_token: str | None = None,
        market_scopes: set[str] | None = None,
        usd_krw_rate: Decimal | None = None,
    ) -> BrokerAccountSnapshot:
        headers = {"Authorization": f"Bearer {self.build_jwt()}"}
        try:
            with httpx.Client(
                base_url=UPBIT_BASE_URL, timeout=self._timeout, transport=self._transport
            ) as c:
                r = c.get("/v1/accounts", headers=headers)
        except httpx.HTTPError as exc:
            raise RuntimeError(f"업비트 잔고조회 실패: {type(exc).__name__}") from None
        if r.status_code != 200:
            raise RuntimeError(f"업비트 잔고조회 오류 (HTTP {r.status_code})")

        cash_krw = Decimal("0.0000")
        holdings: list[BrokerHoldingItem] = []
        for row in r.json():
            currency = str(row.get("currency", "")).strip().upper()
            if not currency:
                continue
            try:
                balance = Decimal(str(row.get("balance", "0")))
                locked = Decimal(str(row.get("locked", "0")))
                avg_buy = Decimal(str(row.get("avg_buy_price", "0")))
            except InvalidOperation:
                continue
            qty = balance + locked
            if currency == "KRW":
                cash_krw = qty.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
                continue
            invested = (qty * avg_buy).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
            holdings.append(
                BrokerHoldingItem(
                    ticker=f"KRW-{currency}",
                    quantity=qty.quantize(Decimal("0.00000001"), rounding=ROUND_HALF_UP),
                    invested_amount_krw=invested,
                    avg_buy_price_krw=avg_buy.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP),
                    currency="KRW",
                )
            )

        return BrokerAccountSnapshot(
            cash_balance_krw=cash_krw,
            cash_balance_usd=None,
            holdings=holdings,
        )

    def place_order(
        self,
        order: BrokerOrderRequest,
        *,
        access_token: str | None = None,
    ) -> BrokerOrderResult:
        if order.market_type != "UPBIT_CRYPTO":
            return BrokerOrderResult(False, None, "REJECTED", Decimal("0"), None, f"업비트 미지원 시장: {order.market_type}")

        params: dict[str, str] = {"market": order.symbol}
        if order.price_type == "MARKET":
            if order.side == "BUY":
                params["side"] = "bid"
                params["ord_type"] = "price"
                params["price"] = str(int(order.amount_krw or Decimal("0")))
            else:
                params["side"] = "ask"
                params["ord_type"] = "market"
                params["volume"] = str(order.quantity)
        else:
            params["side"] = "bid" if order.side == "BUY" else "ask"
            params["ord_type"] = "limit"
            params["volume"] = str(order.quantity)
            params["price"] = str(order.limit_price_native or Decimal("0"))

        headers = {"Authorization": f"Bearer {self.build_jwt(params)}"}
        try:
            with httpx.Client(
                base_url=UPBIT_BASE_URL, timeout=self._timeout, transport=self._transport
            ) as c:
                r = c.post("/v1/orders", headers=headers, json=params)
        except httpx.HTTPError as exc:
            return BrokerOrderResult(False, None, "REJECTED", Decimal("0"), None, f"업비트 주문 실패: {type(exc).__name__}")

        if r.status_code not in (200, 201):
            try:
                err_msg = str(r.json().get("error", {}).get("message", f"HTTP {r.status_code}"))
            except Exception:  # noqa: BLE001
                err_msg = f"HTTP {r.status_code}"
            return BrokerOrderResult(False, None, "REJECTED", Decimal("0"), None, err_msg[:200])

        body = r.json()
        order_uuid = str(body.get("uuid", "")).strip() or None
        state = str(body.get("state", "wait"))
        status: str = "FILLED" if state == "done" else "SUBMITTED"
        exec_qty = Decimal(str(body.get("executed_volume", "0") or "0"))
        return BrokerOrderResult(
            success=True,
            broker_order_id=order_uuid,
            status=status,  # type: ignore[arg-type]
            executed_qty=exec_qty,
            executed_price_native=None,
            message="업비트 주문 접수 완료",
        )

    def get_order_status(
        self,
        broker_order_id: str,
        *,
        symbol: str = "",
        market_type: str = "UPBIT_CRYPTO",
        access_token: str | None = None,
    ) -> BrokerOrderStatus:
        params = {"uuid": broker_order_id}
        headers = {"Authorization": f"Bearer {self.build_jwt(params)}"}
        with httpx.Client(
            base_url=UPBIT_BASE_URL, timeout=self._timeout, transport=self._transport
        ) as c:
            r = c.get("/v1/order", headers=headers, params=params)
        if r.status_code != 200:
            raise RuntimeError(f"업비트 주문 조회 오류 (HTTP {r.status_code})")
        body = r.json()
        state = str(body.get("state", "wait"))
        status_map = {"done": "FILLED", "wait": "SUBMITTED", "watch": "SUBMITTED", "cancel": "CANCELLED"}
        status = status_map.get(state, "SUBMITTED")
        exec_qty = Decimal(str(body.get("executed_volume", "0") or "0"))
        rem_qty = Decimal(str(body.get("remaining_volume", "0") or "0"))
        avg_price = Decimal(str(body.get("price", "0") or "0")) if body.get("price") else None
        return BrokerOrderStatus(
            broker_order_id=broker_order_id,
            status=status,  # type: ignore[arg-type]
            executed_qty=exec_qty,
            executed_price_native=avg_price,
            remaining_qty=rem_qty,
        )

    def cancel_order(
        self,
        broker_order_id: str,
        *,
        symbol: str = "",
        market_type: str = "UPBIT_CRYPTO",
        quantity: Decimal = Decimal("0"),
        access_token: str | None = None,
    ) -> BrokerCancelResult:
        params = {"uuid": broker_order_id}
        headers = {"Authorization": f"Bearer {self.build_jwt(params)}"}
        try:
            with httpx.Client(
                base_url=UPBIT_BASE_URL, timeout=self._timeout, transport=self._transport
            ) as c:
                r = c.delete("/v1/order", headers=headers, params=params)
        except httpx.HTTPError as exc:
            return BrokerCancelResult(False, broker_order_id, f"업비트 취소 실패: {type(exc).__name__}")
        if r.status_code != 200:
            return BrokerCancelResult(False, broker_order_id, f"업비트 취소 오류 (HTTP {r.status_code})")
        return BrokerCancelResult(True, broker_order_id, "업비트 주문 취소 완료")
