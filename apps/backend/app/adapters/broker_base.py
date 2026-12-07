"""BrokerAdapter 추상 인터페이스."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal


@dataclass
class VerifyResult:
    success: bool
    message: str


@dataclass(frozen=True)
class BrokerHoldingItem:
    ticker: str
    quantity: Decimal
    invested_amount_krw: Decimal
    avg_buy_price_krw: Decimal
    currency: str = "KRW"


@dataclass(frozen=True)
class BrokerAccountSnapshot:
    cash_balance_krw: Decimal | None
    cash_balance_usd: Decimal | None
    holdings: list[BrokerHoldingItem]


@dataclass(frozen=True)
class BrokerOrderRequest:
    symbol: str
    market_type: str
    side: Literal["BUY", "SELL"]
    price_type: Literal["MARKET", "LIMIT"]
    quantity: Decimal
    limit_price_native: Decimal | None = None
    amount_krw: Decimal | None = None
    sub_exchange: str | None = None


@dataclass(frozen=True)
class BrokerOrderResult:
    success: bool
    broker_order_id: str | None
    status: Literal["SUBMITTED", "FILLED", "REJECTED"]
    executed_qty: Decimal
    executed_price_native: Decimal | None
    message: str


@dataclass(frozen=True)
class BrokerOrderStatus:
    broker_order_id: str
    status: Literal["SUBMITTED", "FILLED", "CANCELLED", "REJECTED"]
    executed_qty: Decimal
    executed_price_native: Decimal | None
    remaining_qty: Decimal


@dataclass(frozen=True)
class BrokerCancelResult:
    success: bool
    broker_order_id: str
    message: str


class BrokerAdapter(ABC):
    provider: str

    @abstractmethod
    def verify_connection(self) -> VerifyResult:
        """경량 API 호출로 자격증명 유효성을 검증한다 (비밀키를 메시지에 포함하지 않는다)."""

    def fetch_account_snapshot(
        self,
        *,
        access_token: str | None = None,
        market_scopes: set[str] | None = None,
        usd_krw_rate: Decimal | None = None,
    ) -> BrokerAccountSnapshot:
        """계좌 예수금 및 보유 종목 잔고 스냅샷을 조회한다."""
        raise NotImplementedError("fetch_account_snapshot is not implemented")

    def place_order(
        self,
        order: BrokerOrderRequest,
        *,
        access_token: str | None = None,
    ) -> BrokerOrderResult:
        """주문을 브로커에 전송한다."""
        raise NotImplementedError("place_order is not implemented")

    def get_order_status(
        self,
        broker_order_id: str,
        *,
        symbol: str = "",
        market_type: str = "",
        access_token: str | None = None,
    ) -> BrokerOrderStatus:
        """접수된 주문의 체결 상태를 조회한다."""
        raise NotImplementedError("get_order_status is not implemented")

    def cancel_order(
        self,
        broker_order_id: str,
        *,
        symbol: str = "",
        market_type: str = "",
        quantity: Decimal = Decimal("0"),
        access_token: str | None = None,
    ) -> BrokerCancelResult:
        """미체결 주문을 취소한다."""
        raise NotImplementedError("cancel_order is not implemented")
