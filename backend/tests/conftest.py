"""Pytest configuration and shared fixtures for all test suites."""
from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from typing import Any
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.infrastructure.database.models import Base
from app.infrastructure.database.models.identity import UserORM
from app.core.security import hash_password


# ── Event Loop ────────────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def event_loop_policy():
    return asyncio.DefaultEventLoopPolicy()


# ── In-Memory SQLite Database (unit tests) ────────────────────────────────

@pytest.fixture(scope="function")
async def sqlite_engine():
    """In-memory SQLite engine for fast unit tests that need a real DB.

    NOTE: Use this ONLY for unit tests that don't require PostgreSQL-specific
    features (e.g., JSONB, partitioning). Integration tests use PostgreSQL.
    """
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        echo=False,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture(scope="function")
async def db_session(sqlite_engine) -> AsyncGenerator[AsyncSession, None]:
    """Async SQLite session for unit tests."""
    factory = async_sessionmaker(
        bind=sqlite_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    async with factory() as session:
        yield session
        await session.rollback()


# ── PostgreSQL Database (integration tests) ───────────────────────────────

@pytest.fixture(scope="session")
async def pg_engine():
    """Real PostgreSQL engine for integration tests.

    Requires a running PostgreSQL instance at TEST_DATABASE_URL.
    Falls back to settings.database_url with a test prefix.
    """
    import os
    url = os.environ.get(
        "TEST_DATABASE_URL",
        settings.database_url.replace("/wealthdb", "/wealthdb_test"),
    )
    engine = create_async_engine(url, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture(scope="function")
async def pg_session(pg_engine) -> AsyncGenerator[AsyncSession, None]:
    """PostgreSQL session that rolls back after each test."""
    factory = async_sessionmaker(
        bind=pg_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    async with factory() as session:
        yield session
        await session.rollback()


# ── Test User Factory ─────────────────────────────────────────────────────

@pytest.fixture
def user_password() -> str:
    return "TestPassword123!"


@pytest.fixture
async def test_user(db_session: AsyncSession, user_password: str) -> UserORM:
    """Create and persist a test user in the unit test DB."""
    user = UserORM(
        email="test@example.com",
        hashed_password=hash_password(user_password),
        full_name="Test User",
        risk_profile="balanced",
        base_currency="USD",
        onboarding_complete=True,
        is_active=True,
    )
    db_session.add(user)
    await db_session.flush()
    await db_session.refresh(user)
    return user


# ── FastAPI Test Client ───────────────────────────────────────────────────

@pytest.fixture
async def client() -> AsyncGenerator[AsyncClient, None]:
    """Async test client for the FastAPI app."""
    from app.main import app
    from app.core.dependencies import get_db
    from app.infrastructure.cache.client import get_redis_pool

    # Override Redis with a mock for unit tests
    mock_redis = AsyncMock()
    mock_redis.ping.return_value = True

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as ac:
        yield ac


# ── Auth Token Factory ────────────────────────────────────────────────────

@pytest.fixture
def auth_headers(test_user: UserORM) -> dict[str, str]:
    """Return Authorization headers for the test user."""
    from app.core.security import create_access_token
    token, _ = create_access_token(
        subject=str(test_user.id),
        additional_claims={"email": test_user.email},
    )
    return {"Authorization": f"Bearer {token}"}
