"""SQLAlchemy 2.0 엔진/세션 팩토리 (SQLite FK 강제 + 동시성 안정화)."""
from __future__ import annotations

import os
import sqlite3
import threading
from functools import lru_cache

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings

_ALLOWED_JOURNAL_MODES = {"WAL", "DELETE", "TRUNCATE", "PERSIST", "MEMORY"}


class Base(DeclarativeBase):
    pass


def make_engine(url: str) -> Engine:
    is_sqlite = url.startswith("sqlite")
    kwargs: dict = {}
    if is_sqlite:
        kwargs["connect_args"] = {"check_same_thread": False, "timeout": 30}
        path = url.split("sqlite:///", 1)[-1]
        if path and path != ":memory:" and not path.startswith("file:"):
            parent = os.path.dirname(os.path.abspath(path))
            os.makedirs(parent, exist_ok=True)
    engine = create_engine(url, **kwargs)
    if is_sqlite:
        desired_mode = os.environ.get("SQLITE_JOURNAL_MODE", "WAL").strip().upper()
        if desired_mode not in _ALLOWED_JOURNAL_MODES:
            desired_mode = "WAL"
        mode_lock = threading.Lock()
        mode_initialized = False

        @event.listens_for(engine, "connect")
        def _set_pragmas(dbapi_conn, _record):  # noqa: ANN001
            nonlocal mode_initialized
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA busy_timeout=10000")
            cur.execute("PRAGMA foreign_keys=ON")
            if not mode_initialized:
                with mode_lock:
                    if not mode_initialized:
                        try:
                            cur.execute(f"PRAGMA journal_mode={desired_mode}")
                        except sqlite3.OperationalError:
                            # Docker Windows bind-mount 등에서 WAL -shm 생성 실패 시 DELETE 로 안전 폴백
                            cur.execute("PRAGMA journal_mode=DELETE")
                        mode_initialized = True
            cur.close()

    return engine


@lru_cache
def get_engine() -> Engine:
    return make_engine(get_settings().database_url)


@lru_cache
def get_sessionmaker() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)
