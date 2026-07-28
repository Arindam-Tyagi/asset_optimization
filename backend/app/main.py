"""FastAPI application factory.

This module creates and configures the application instance.
All middleware, routers, and event handlers are registered here.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from collections.abc import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.logging import configure_logging, get_logger
from app.api.error_handlers import register_error_handlers
from app.api.middleware.logging import RequestLoggingMiddleware
from app.infrastructure.database.engine import dispose_engine
from app.infrastructure.cache.client import close_redis_pool

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan: startup and shutdown hooks."""
    # ── Startup ──────────────────────────────────────────────────────────
    configure_logging()
    logger.info(
        "Starting AI Wealth Management Platform",
        extra={"environment": settings.environment, "debug": settings.debug},
    )

    yield  # Application runs here

    # ── Shutdown ─────────────────────────────────────────────────────────
    logger.info("Shutting down — closing connections")
    await dispose_engine()
    await close_redis_pool()
    logger.info("Shutdown complete")


def create_app() -> FastAPI:
    """Create and fully configure the FastAPI application."""
    app = FastAPI(
        title="AI Wealth Management Platform",
        description=(
            "An AI-powered portfolio optimization and analysis platform. "
            "For educational and demonstration purposes only. "
            "Not financial advice."
        ),
        version="0.1.0",
        docs_url="/api/docs" if settings.debug else None,
        redoc_url="/api/redoc" if settings.debug else None,
        openapi_url="/api/openapi.json" if settings.debug else None,
        lifespan=lifespan,
    )

    # ── CORS ─────────────────────────────────────────────────────────────
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )

    # ── Custom Middleware (outermost → innermost) ──────────────────────
    app.add_middleware(RequestLoggingMiddleware)

    # ── Error Handlers ────────────────────────────────────────────────
    register_error_handlers(app)

    # ── Routers ───────────────────────────────────────────────────────
    _register_routers(app)

    return app


def _register_routers(app: FastAPI) -> None:
    """Register all API routers under /api/v1."""
    from app.api.routers.auth import router as auth_router
    from app.api.routers.health import router as health_router
    from app.api.routers.users import router as users_router
    from app.api.routers.assets import router as assets_router
    from app.api.routers.portfolios import portfolios_router, positions_router
    from app.api.routers.goals import router as goals_router
    from app.api.routers.constraints import router as constraints_router
    from app.api.routers.optimizer import router as optimizer_router
    from app.api.routers.risk import router as risk_router

    # Phase 0
    app.include_router(health_router, prefix=settings.api_prefix)
    # Phase 1
    app.include_router(auth_router, prefix=settings.api_prefix)
    app.include_router(users_router, prefix=settings.api_prefix)
    app.include_router(assets_router, prefix=settings.api_prefix)
    # Phase 2
    app.include_router(portfolios_router, prefix=settings.api_prefix)
    app.include_router(positions_router, prefix=settings.api_prefix)
    app.include_router(goals_router, prefix=settings.api_prefix)
    app.include_router(constraints_router, prefix=settings.api_prefix)
    # Phase 3
    app.include_router(optimizer_router, prefix=settings.api_prefix)
    # Phase 4
    app.include_router(risk_router, prefix=settings.api_prefix)

    # Phase 3+ routers registered here as implemented:
    # from app.api.routers.analysis import router as analysis_router
    # from app.api.routers.advisor import router as advisor_router
    # from app.api.routers.reports import router as reports_router
    # from app.api.routers.notifications import router as notifications_router


# Module-level app instance for uvicorn
app: FastAPI = create_app()
