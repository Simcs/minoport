"""MarketHours 국내/미국 정규장 및 DST/Polling 스코프 단위 테스트."""
from datetime import datetime, timezone

from app.core.market_hours import (
    ALL_MARKET_SCOPES,
    determine_polling_scopes,
    is_krx_regular_open,
    is_us_regular_open,
)


def test_krx_regular_hours_boundary():
    # KST 09:00 == UTC 00:00 (2026-12-04 금요일)
    assert is_krx_regular_open(datetime(2026, 12, 4, 0, 0, 0, tzinfo=timezone.utc)) is True
    # KST 15:30 == UTC 06:30
    assert is_krx_regular_open(datetime(2026, 12, 4, 6, 30, 0, tzinfo=timezone.utc)) is True
    # KST 15:30:01 == UTC 06:30:01
    assert is_krx_regular_open(datetime(2026, 12, 4, 6, 30, 1, tzinfo=timezone.utc)) is False
    # KST 08:59:59 == UTC 전일 23:59:59
    assert is_krx_regular_open(datetime(2026, 12, 3, 23, 59, 59, tzinfo=timezone.utc)) is False


def test_krx_weekend_closed():
    # 2026-12-05 토요일 KST 10:00 == UTC 01:00
    assert is_krx_regular_open(datetime(2026, 12, 5, 1, 0, 0, tzinfo=timezone.utc)) is False


def test_us_regular_hours_est_and_edt():
    # 겨울(EST, UTC-5): 2026-12-04 금요일 09:30 EST == UTC 14:30
    assert is_us_regular_open(datetime(2026, 12, 4, 14, 30, 0, tzinfo=timezone.utc)) is True
    assert is_us_regular_open(datetime(2026, 12, 4, 14, 29, 59, tzinfo=timezone.utc)) is False
    assert is_us_regular_open(datetime(2026, 12, 4, 21, 0, 0, tzinfo=timezone.utc)) is True
    assert is_us_regular_open(datetime(2026, 12, 4, 21, 0, 1, tzinfo=timezone.utc)) is False

    # 여름(EDT, UTC-4): 2026-07-10 금요일 09:30 EDT == UTC 13:30
    assert is_us_regular_open(datetime(2026, 7, 10, 13, 30, 0, tzinfo=timezone.utc)) is True
    assert is_us_regular_open(datetime(2026, 7, 10, 20, 0, 0, tzinfo=timezone.utc)) is True
    assert is_us_regular_open(datetime(2026, 7, 10, 20, 0, 1, tzinfo=timezone.utc)) is False


def test_determine_polling_scopes():
    # 토요일 5분 틱 -> 암호화폐만
    sat = datetime(2026, 12, 5, 12, 0, 0, tzinfo=timezone.utc)
    assert determine_polling_scopes(sat, is_hourly_tick=False) == {"UPBIT_CRYPTO"}
    # 토요일 60분 틱 -> 전 시장
    assert determine_polling_scopes(sat, is_hourly_tick=True) == set(ALL_MARKET_SCOPES)
    # KRX 장중 5분 틱
    krx_open = datetime(2026, 12, 4, 2, 0, 0, tzinfo=timezone.utc)
    assert determine_polling_scopes(krx_open, is_hourly_tick=False) == {
        "UPBIT_CRYPTO",
        "KRX_EQUITY",
        "KRX_GOLD",
    }
    # US 장중 5분 틱
    us_open = datetime(2026, 12, 4, 16, 0, 0, tzinfo=timezone.utc)
    assert determine_polling_scopes(us_open, is_hourly_tick=False) == {
        "UPBIT_CRYPTO",
        "US_EQUITY",
        "FX",
    }
