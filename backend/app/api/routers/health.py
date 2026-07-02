"""Health check router."""
from __future__ import annotations

import time

from fastapi import APIRouter
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import DBSession, RedisClient

router = APIRouter(tags=["Health"])

_start_time = time.time()


@router.get(
    "/health",
    summary="System health check",
    description="Returns the health status of the API, database, and Redis cache.",
)
async def health_check(
    db: DBSession,
    redis: RedisClient,
) -> dict:
    """Check connectivity to all downstream services."""
    db_status = "healthy"
    redis_status = "healthy"
    db_latency_ms: float | None = None
    redis_latency_ms: float | None = None

    # Check database
    try:
        t0 = time.perf_counter()
        await db.execute(text("SELECT 1"))
        db_latency_ms = round((time.perf_counter() - t0) * 1000, 2)
    except Exception:
        db_status = "unhealthy"

    # Check Redis
    try:
        t0 = time.perf_counter()
        await redis.ping()
        redis_latency_ms = round((time.perf_counter() - t0) * 1000, 2)
    except Exception:
        redis_status = "unhealthy"

    overall = "healthy" if db_status == "healthy" and redis_status == "healthy" else "degraded"
    uptime_seconds = round(time.time() - _start_time)

    return {
        "status": overall,
        "uptime_seconds": uptime_seconds,
        "services": {
            "database": {"status": db_status, "latency_ms": db_latency_ms},
            "cache": {"status": redis_status, "latency_ms": redis_latency_ms},
        },
    }
