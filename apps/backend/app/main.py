"""FastAPI 애플리케이션 엔트리포인트."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.database import get_sessionmaker
from app.core.deps import get_vault
from app.core.errors import register_error_handlers
from app.routers import (
    accounts,
    auth,
    cash_flows,
    credentials,
    dashboard,
    data_import,
    health,
    holdings,
    performance,
    portfolios,
    share,
    snapshots,
    sync,
    trading,
)
from app.scheduler.portfolio_scheduler import PortfolioScheduler
from app.services.auth_service import AuthService


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    vault = get_vault()
    session_factory = get_sessionmaker()
    db = session_factory()
    try:
        AuthService(db, vault).seed_initial_admin(
            settings.admin_initial_username, settings.admin_initial_password
        )
    finally:
        db.close()

    scheduler: PortfolioScheduler | None = None
    if settings.scheduler_enabled:
        scheduler = PortfolioScheduler(session_factory, vault, settings)
        scheduler.start()
    try:
        yield
    finally:
        if scheduler is not None:
            scheduler.shutdown()


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(title="minoport API", version="0.1.0", lifespan=lifespan)

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_error_handlers(application)

    application.include_router(health.router)
    application.include_router(auth.router)
    application.include_router(credentials.router)
    application.include_router(accounts.router)
    application.include_router(portfolios.router)
    application.include_router(data_import.router)
    application.include_router(data_import.export_router)
    application.include_router(sync.router)
    application.include_router(dashboard.router)
    application.include_router(holdings.router)
    application.include_router(trading.router)
    application.include_router(snapshots.router)
    application.include_router(cash_flows.router)
    application.include_router(performance.router)
    application.include_router(share.admin_router)
    application.include_router(share.public_router)
    return application


app = create_app()
