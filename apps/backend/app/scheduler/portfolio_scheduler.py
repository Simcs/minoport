"""장 운영 시간 기반 차등 백그라운드 Polling 스케줄러 (APScheduler AsyncIOScheduler)."""
from __future__ import annotations

import logging
from typing import Callable

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.market_hours import determine_polling_scopes, is_month_end_kst
from app.core.security import SecurityVault, utcnow
from app.services.daily_performance_service import DailyPerformanceService
from app.services.snapshot_service import SnapshotService
from app.services.sync_service import SyncService

logger = logging.getLogger(__name__)


class PortfolioScheduler:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        vault: SecurityVault,
        settings: Settings,
        *,
        sync_service_factory: Callable[[Session, SecurityVault], SyncService] | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._vault = vault
        self._settings = settings
        self._sync_service_factory = sync_service_factory or (
            lambda db, v: SyncService(db, v, settings=self._settings)
        )
        self._scheduler = AsyncIOScheduler(timezone="UTC")
        self._started = False

    async def run_tick(self, *, is_hourly_tick: bool) -> None:
        scopes = determine_polling_scopes(utcnow(), is_hourly_tick=is_hourly_tick)
        if not scopes:
            return
        db = self._session_factory()
        try:
            service = self._sync_service_factory(db, self._vault)
            await service.run_sync(scopes=scopes, manual=False)
            try:
                DailyPerformanceService(db, settings=self._settings).capture_daily_snapshot(
                    source="AUTO_SCHEDULER"
                )
            except Exception:  # noqa: BLE001
                logger.exception("동기화 후 일별 스냅샷 자동 갱신 중 예외 발생")
        except Exception:  # noqa: BLE001
            logger.exception("백그라운드 동기화 틱 실행 중 예외 발생")
        finally:
            db.close()

    async def run_daily_snapshot(self) -> None:
        db = self._session_factory()
        try:
            DailyPerformanceService(db, settings=self._settings).capture_daily_snapshot(
                source="AUTO_SCHEDULER"
            )
        except Exception:  # noqa: BLE001
            logger.exception("일별 자동 스냅샷 저장 중 예외 발생")
        finally:
            db.close()

    async def run_month_end_snapshot(self) -> None:
        now = utcnow()
        if not is_month_end_kst(now):
            return
        db = self._session_factory()
        try:
            SnapshotService(db, settings=self._settings).capture_monthly_snapshot(
                source="AUTO_SCHEDULER"
            )
        except Exception:  # noqa: BLE001
            logger.exception("월말 자동 스냅샷 저장 중 예외 발생")
        finally:
            db.close()

    def start(self) -> None:
        if self._started:
            return
        open_minutes = max(1, self._settings.poll_interval_open_minutes)
        off_minutes = max(5, self._settings.poll_interval_off_minutes)

        self._scheduler.add_job(
            self.run_tick,
            trigger="date",
            run_date=utcnow(),
            kwargs={"is_hourly_tick": True},
            id="initial_startup_sync",
            replace_existing=True,
        )
        self._scheduler.add_job(
            self.run_tick,
            trigger=IntervalTrigger(minutes=open_minutes),
            kwargs={"is_hourly_tick": False},
            id="poll_market_open_and_crypto",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        self._scheduler.add_job(
            self.run_tick,
            trigger=IntervalTrigger(minutes=off_minutes),
            kwargs={"is_hourly_tick": True},
            id="poll_off_hours_all_markets",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        self._scheduler.add_job(
            self.run_daily_snapshot,
            trigger=CronTrigger(hour=23, minute=45, timezone="Asia/Seoul"),
            id="daily_snapshot_capture",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        self._scheduler.add_job(
            self.run_month_end_snapshot,
            trigger=CronTrigger(hour=23, minute=30, timezone="Asia/Seoul"),
            id="month_end_snapshot_capture",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        self._scheduler.start()
        self._started = True

    def shutdown(self) -> None:
        if not self._started:
            return
        self._scheduler.shutdown(wait=False)
        self._started = False
