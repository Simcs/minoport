"""국내·미국 정규장 운영 시간(서머타임 자동 반영) 및 Polling 스코프 판별 순수 함수."""
from __future__ import annotations

import calendar
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

SEOUL_TZ = ZoneInfo("Asia/Seoul")
NEW_YORK_TZ = ZoneInfo("America/New_York")

KRX_OPEN_TIME = time(9, 0, 0)
KRX_CLOSE_TIME = time(15, 30, 0)

US_OPEN_TIME = time(9, 30, 0)
US_CLOSE_TIME = time(16, 0, 0)

ALL_MARKET_SCOPES: frozenset[str] = frozenset(
    {"KRX_EQUITY", "US_EQUITY", "UPBIT_CRYPTO", "KRX_GOLD", "FX"}
)


def _ensure_utc(now_utc: datetime) -> datetime:
    if now_utc.tzinfo is None:
        return now_utc.replace(tzinfo=timezone.utc)
    return now_utc.astimezone(timezone.utc)


def is_krx_regular_open(now_utc: datetime) -> bool:
    """KRX 정규장(Asia/Seoul 평일 09:00:00 ~ 15:30:00) 운영 여부를 반환한다."""
    local_dt = _ensure_utc(now_utc).astimezone(SEOUL_TZ)
    if local_dt.weekday() >= 5:
        return False
    local_time = local_dt.time().replace(tzinfo=None)
    return KRX_OPEN_TIME <= local_time <= KRX_CLOSE_TIME


def is_us_regular_open(now_utc: datetime) -> bool:
    """미국 정규장(America/New_York 평일 09:30:00 ~ 16:00:00, DST 자동 반영) 운영 여부를 반환한다."""
    local_dt = _ensure_utc(now_utc).astimezone(NEW_YORK_TZ)
    if local_dt.weekday() >= 5:
        return False
    local_time = local_dt.time().replace(tzinfo=None)
    return US_OPEN_TIME <= local_time <= US_CLOSE_TIME


def determine_polling_scopes(now_utc: datetime, is_hourly_tick: bool) -> set[str]:
    """현재 시각과 틱 종류(5분 장중/60분 완화)에 따라 동기화할 시장 스코프를 반환한다."""
    if is_hourly_tick:
        return set(ALL_MARKET_SCOPES)

    scopes: set[str] = {"UPBIT_CRYPTO"}
    if is_krx_regular_open(now_utc):
        scopes.add("KRX_EQUITY")
        scopes.add("KRX_GOLD")
    if is_us_regular_open(now_utc):
        scopes.add("US_EQUITY")
        scopes.add("FX")
    return scopes


def is_month_end_kst(now_utc: datetime) -> bool:
    """KST 기준 내일이 다음 달 1일(즉 오늘이 해당 월의 말일)인지 판별한다."""
    local_date = _ensure_utc(now_utc).astimezone(SEOUL_TZ).date()
    return (local_date + timedelta(days=1)).day == 1


def _clamp_day(year: int, month: int, day: int) -> date:
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(max(day, 1), last_day))


def is_rebalance_due(
    rebalance_month: int | None,
    rebalance_day: int | None,
    now_utc: datetime,
) -> tuple[bool, str | None]:
    """KST 기준 리밸런싱 기준일 전후 7일 또는 기준 월 이내인지 판별한다."""
    if rebalance_month is None or not (1 <= rebalance_month <= 12):
        return False, None

    local_date = _ensure_utc(now_utc).astimezone(SEOUL_TZ).date()
    day = rebalance_day if rebalance_day is not None else 1
    label = f"{rebalance_month}월 {day}일 리밸런싱"

    if local_date.month == rebalance_month:
        return True, label

    for year in (local_date.year - 1, local_date.year, local_date.year + 1):
        target_date = _clamp_day(year, rebalance_month, day)
        if abs((local_date - target_date).days) <= 7:
            return True, label

    return False, None
