"""provider -> BrokerAdapter 생성 레지스트리 (테스트에서 HTTP transport 주입 가능)."""
from __future__ import annotations

import httpx

from app.adapters.broker_base import BrokerAdapter
from app.adapters.kis_adapter import KIS_BASE_URLS, KisBrokerAdapter
from app.adapters.upbit_adapter import UpbitBrokerAdapter

_transport_override: httpx.BaseTransport | None = None


def set_transport_override(transport: httpx.BaseTransport | None) -> None:
    global _transport_override
    _transport_override = transport


def build_adapter(
    provider: str, app_key: str, app_secret: str, account_number: str | None = None
) -> BrokerAdapter:
    if provider in KIS_BASE_URLS:
        return KisBrokerAdapter(provider, app_key, app_secret, account_number, _transport_override)
    if provider == "UPBIT":
        return UpbitBrokerAdapter(app_key, app_secret, _transport_override)
    raise ValueError(f"unsupported provider: {provider}")
