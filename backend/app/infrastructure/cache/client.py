"""Redis async connection pool factory."""
from __future__ import annotations

from redis.asyncio import ConnectionPool

from app.core.config import settings

_pool: ConnectionPool | None = None


def get_redis_pool() -> ConnectionPool:
    """Return the shared Redis connection pool (singleton)."""
    global _pool
    if _pool is None:
        _pool = ConnectionPool.from_url(
            settings.redis_url,
            max_connections=20,
            decode_responses=True,
        )
    return _pool


async def close_redis_pool() -> None:
    """Close the Redis connection pool. Called on application shutdown."""
    global _pool
    if _pool is not None:
        await _pool.disconnect()
        _pool = None
