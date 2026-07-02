"""FastAPI dependency injection factories.

All Depends() factories are defined here. Route handlers import these
and declare them as function parameters — never instantiate services inline.
"""
from __future__ import annotations

import uuid
from collections.abc import AsyncGenerator
from typing import Annotated

from fastapi import Cookie, Depends, Header
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthenticationError, ForbiddenError, NotFoundError
from app.core.security import decode_token
from app.infrastructure.cache.client import get_redis_pool
from app.infrastructure.database.session import AsyncSessionFactory


# ── Database ─────────────────────────────────────────────────────────────

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async SQLAlchemy session; close on exit.

    Transaction boundaries are the responsibility of the service layer.
    This dependency yields an open session — services must commit or rollback.
    """
    async with AsyncSessionFactory() as session:
        try:
            yield session
        finally:
            await session.close()


DBSession = Annotated[AsyncSession, Depends(get_db)]


# ── Cache ─────────────────────────────────────────────────────────────────

async def get_redis() -> AsyncGenerator[Redis, None]:
    """Yield a Redis connection from the connection pool."""
    pool = get_redis_pool()
    async with Redis(connection_pool=pool) as redis:
        yield redis


RedisClient = Annotated[Redis, Depends(get_redis)]


# ── Pagination ────────────────────────────────────────────────────────────

class PaginationParams:
    """Standard pagination parameters injected via query string."""

    def __init__(self, page: int = 1, page_size: int = 20) -> None:
        if page < 1:
            page = 1
        if page_size < 1:
            page_size = 1
        if page_size > 100:
            page_size = 100
        self.page = page
        self.page_size = page_size

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size

    @property
    def limit(self) -> int:
        return self.page_size


Pagination = Annotated[PaginationParams, Depends(PaginationParams)]


# ── Authentication ────────────────────────────────────────────────────────

class UserInToken:
    """Authenticated user identity extracted from JWT claims."""

    def __init__(self, user_id: uuid.UUID, email: str) -> None:
        self.id = user_id
        self.email = email


async def get_current_user(
    authorization: Annotated[str | None, Header()] = None,
) -> UserInToken:
    """Extract and validate the JWT access token from the Authorization header.

    Returns:
        UserInToken with the authenticated user's ID and email.

    Raises:
        AuthenticationError: If the header is missing, malformed, or the token is invalid.
    """
    if not authorization:
        raise AuthenticationError("Authorization header is required.")

    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":  # noqa: S105
        raise AuthenticationError("Invalid Authorization header format. Use: Bearer <token>")

    token = parts[1]
    payload = decode_token(token, expected_type="access")

    sub = payload.get("sub")
    email = payload.get("email", "")

    if not sub:
        raise AuthenticationError("Token is missing required 'sub' claim.")

    try:
        user_id = uuid.UUID(sub)
    except ValueError as e:
        raise AuthenticationError("Token 'sub' claim is not a valid UUID.") from e

    return UserInToken(user_id=user_id, email=email)


CurrentUser = Annotated[UserInToken, Depends(get_current_user)]


async def get_current_user_from_cookie(
    refresh_token: Annotated[str | None, Cookie()] = None,
) -> UserInToken:
    """Extract user identity from the refresh_token HttpOnly cookie.

    Used exclusively by the token refresh endpoint.
    """
    if not refresh_token:
        raise AuthenticationError("Refresh token cookie is missing.")

    payload = decode_token(refresh_token, expected_type="refresh")
    sub = payload.get("sub")
    if not sub:
        raise AuthenticationError("Refresh token is missing required 'sub' claim.")

    return UserInToken(user_id=uuid.UUID(sub), email=payload.get("email", ""))


RefreshTokenUser = Annotated[UserInToken, Depends(get_current_user_from_cookie)]
