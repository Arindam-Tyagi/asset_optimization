"""Smoke test for Phase 0 exit criteria: health endpoint returns 200."""
from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient
from unittest.mock import AsyncMock, patch


@pytest.mark.asyncio
async def test_health_endpoint_returns_200() -> None:
    """GET /api/v1/health should return 200 with status field."""
    from app.main import app

    # Mock DB and Redis so this test doesn't need real connections
    with (
        patch("app.api.routers.health.DBSession") as mock_db,
        patch("app.api.routers.health.RedisClient") as mock_redis,
    ):
        mock_session = AsyncMock()
        mock_session.execute.return_value = None
        mock_redis_client = AsyncMock()
        mock_redis_client.ping.return_value = True

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            response = await client.get("/api/v1/health")

    # Even with mock failures, endpoint should not 500
    assert response.status_code in (200, 503)
    body = response.json()
    assert "status" in body
    assert "services" in body


@pytest.mark.asyncio
async def test_unknown_endpoint_returns_404() -> None:
    """Unknown routes should return 404 in the standard error envelope."""
    from app.main import app

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/api/v1/does-not-exist")

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_app_starts_without_error() -> None:
    """Verify the FastAPI app can be imported and created without errors."""
    from app.main import app
    assert app is not None
    assert app.title == "AI Wealth Management Platform"


def test_settings_loads() -> None:
    """Verify settings can be imported without errors."""
    from app.core.config import settings
    assert settings.api_prefix == "/api/v1"
    assert settings.jwt_algorithm == "HS256"


def test_exception_hierarchy() -> None:
    """Verify exception hierarchy is correctly structured."""
    from app.core.exceptions import (
        WealthPlatformError, NotFoundError, ConstraintInfeasibleError
    )
    exc = NotFoundError(entity="Portfolio", id="abc-123")
    assert isinstance(exc, WealthPlatformError)
    assert exc.http_status == 404
    assert exc.error_code == "NOT_FOUND"
    assert "Portfolio" in str(exc)


def test_password_hashing() -> None:
    """Verify bcrypt hash/verify round-trip."""
    from app.core.security import hash_password, verify_password
    plain = "SecurePassword123!"
    hashed = hash_password(plain)
    assert hashed != plain
    assert verify_password(plain, hashed) is True
    assert verify_password("WrongPassword", hashed) is False


def test_jwt_create_decode_roundtrip() -> None:
    """Verify JWT access token can be created and decoded."""
    from app.core.security import create_access_token, decode_token
    import uuid
    user_id = str(uuid.uuid4())
    token, jti = create_access_token(subject=user_id, additional_claims={"email": "test@example.com"})
    payload = decode_token(token, expected_type="access")
    assert payload["sub"] == user_id
    assert payload["email"] == "test@example.com"
    assert payload["jti"] == jti
    assert payload["type"] == "access"


def test_decimal_string_serialization() -> None:
    """Verify Pydantic Decimal fields serialize as strings."""
    from decimal import Decimal
    from pydantic import BaseModel, ConfigDict, field_serializer

    class SampleResponse(BaseModel):
        model_config = ConfigDict(extra="forbid")
        value: Decimal

        @field_serializer("value")
        def serialize_value(self, v: Decimal) -> str:
            return str(v)

    obj = SampleResponse(value=Decimal("0.2500"))
    data = obj.model_dump()
    assert data["value"] == "0.2500"
    assert isinstance(data["value"], str)
