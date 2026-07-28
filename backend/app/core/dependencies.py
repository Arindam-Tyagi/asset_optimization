"""FastAPI dependency injection factories.

All Depends() factories are defined here. Route handlers import these
and declare them as function parameters; never instantiate services inline.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncGenerator
from typing import Annotated, Any

from fastapi import Cookie, Depends, Header
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthenticationError
from app.core.security import decode_token
from app.infrastructure.cache.client import get_redis_pool
from app.infrastructure.database.repositories.user_repository import (
    RefreshTokenRepository,
    UserRepository,
)
from app.infrastructure.database.session import AsyncSessionFactory
from app.services.auth_service import AuthService, UserService


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async SQLAlchemy session; close on exit.

    Transaction boundaries are the responsibility of the service layer.
    This dependency yields an open session; services must commit or rollback.
    """
    async with AsyncSessionFactory() as session:
        try:
            yield session
        finally:
            await session.close()


DBSession = Annotated[AsyncSession, Depends(get_db)]


async def get_redis() -> AsyncGenerator[Redis, None]:
    """Yield a Redis connection from the connection pool."""
    pool = get_redis_pool()
    async with Redis(connection_pool=pool) as redis:
        yield redis


RedisClient = Annotated[Redis, Depends(get_redis)]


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


class UserInToken:
    """Authenticated user identity extracted from JWT claims."""

    def __init__(self, user_id: uuid.UUID, email: str) -> None:
        self.id = user_id
        self.email = email


async def get_current_user(
    authorization: Annotated[str | None, Header()] = None,
) -> UserInToken:
    """Extract and validate the JWT access token from the Authorization header."""
    if not authorization:
        raise AuthenticationError("Authorization header is required.")

    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":  # noqa: S105
        raise AuthenticationError("Invalid Authorization header format. Use: Bearer <token>")

    payload = decode_token(parts[1], expected_type="access")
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
    """Extract user identity from the refresh_token HttpOnly cookie."""
    if not refresh_token:
        raise AuthenticationError("Refresh token cookie is missing.")

    payload = decode_token(refresh_token, expected_type="refresh")
    sub = payload.get("sub")
    if not sub:
        raise AuthenticationError("Refresh token is missing required 'sub' claim.")

    try:
        user_id = uuid.UUID(sub)
    except ValueError as e:
        raise AuthenticationError("Refresh token 'sub' claim is not a valid UUID.") from e

    return UserInToken(user_id=user_id, email=payload.get("email", ""))


RefreshTokenUser = Annotated[UserInToken, Depends(get_current_user_from_cookie)]


def get_auth_service(db: DBSession) -> AuthService:
    """Build the authentication service with SQLAlchemy repositories."""
    user_repo = UserRepository(db)
    token_repo = RefreshTokenRepository(db)
    return AuthService(session=db, user_repo=user_repo, token_repo=token_repo)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


def get_user_service(db: DBSession) -> UserService:
    """Build the user profile service with SQLAlchemy repositories."""
    user_repo = UserRepository(db)
    return UserService(session=db, user_repo=user_repo)


UserServiceDep = Annotated[UserService, Depends(get_user_service)]


def get_asset_service(db: DBSession) -> "AssetService":
    """Build the asset service."""
    from app.services.asset_service import AssetService
    return AssetService(db)


AssetServiceDep = Annotated[Any, Depends(get_asset_service)]


def get_market_data_service(db: DBSession) -> "MarketDataService":
    """Build the market data service."""
    from app.services.market_data_service import MarketDataService
    return MarketDataService(db)


MarketDataServiceDep = Annotated[Any, Depends(get_market_data_service)]


def get_portfolio_service(db: DBSession) -> "PortfolioService":
    """Build the portfolio management service."""
    from app.services.portfolio_service import PortfolioService
    return PortfolioService(db)


PortfolioServiceDep = Annotated[Any, Depends(get_portfolio_service)]


def get_goal_service(db: DBSession) -> "GoalService":
    """Build the goal service."""
    from app.services.goal_service import GoalService
    return GoalService(db)


GoalServiceDep = Annotated[Any, Depends(get_goal_service)]


def get_constraint_service(db: DBSession) -> "ConstraintService":
    """Build the constraint service."""
    from app.api.routers.constraints import ConstraintService
    return ConstraintService(db)


ConstraintServiceDep = Annotated[Any, Depends(get_constraint_service)]


def get_optimizer_service(db: DBSession) -> "OptimizerService":
    """Build the portfolio optimizer service."""
    from app.services.optimizer_service import OptimizerService
    return OptimizerService(db)


OptimizerServiceDep = Annotated[Any, Depends(get_optimizer_service)]


def get_risk_service(db: DBSession) -> "RiskService":
    """Build the risk analytics service."""
    from app.services.risk_service import RiskService
    return RiskService(db)


RiskServiceDep = Annotated[Any, Depends(get_risk_service)]
