"""API tests for authentication and current-user routers."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.dependencies import UserInToken, get_auth_service, get_current_user, get_user_service
from app.domain.identity.entities import RiskProfile, User


def _user() -> User:
    now = datetime.now(UTC)
    return User(
        id=uuid.uuid4(),
        email="api@example.com",
        hashed_password="not-returned",  # noqa: S106
        full_name="API User",
        risk_profile=RiskProfile.BALANCED,
        base_currency="USD",
        onboarding_complete=False,
        is_active=True,
        drift_alert_threshold="0.0500",
        health_score_alert_threshold="5.00",
        sentiment_alert_threshold="-0.3000",
        disclaimer_version_accepted=None,
        created_at=now,
        updated_at=now,
    )


class FakeAuthService:
    def __init__(self, user: User) -> None:
        self.user = user
        self.logged_out = False

    async def register(self, **kwargs):
        return self.user, "access-token", "refresh-token"

    async def login(self, **kwargs):
        return self.user, "access-token", "refresh-token"

    async def refresh_tokens(self, **kwargs):
        return "new-access-token", "new-refresh-token"

    async def logout(self, **kwargs) -> None:
        self.logged_out = True


class FakeUserService:
    def __init__(self, user: User) -> None:
        self.user = user
        self.accepted_version: str | None = None

    async def get_by_id(self, user_id: uuid.UUID) -> User:
        return self.user

    async def update_profile(self, user_id: uuid.UUID, **kwargs) -> User:
        if kwargs.get("full_name") is not None:
            self.user.full_name = kwargs["full_name"]
        if kwargs.get("base_currency") is not None:
            self.user.base_currency = kwargs["base_currency"]
        return self.user

    async def complete_onboarding(self, user_id: uuid.UUID) -> User:
        self.user.onboarding_complete = True
        return self.user

    async def accept_disclaimer(self, user_id: uuid.UUID, version: str) -> None:
        self.accepted_version = version


@pytest.fixture
def fake_user() -> User:
    return _user()


@pytest.fixture
def fake_services(fake_user: User):
    return FakeAuthService(fake_user), FakeUserService(fake_user)


@pytest.fixture(autouse=True)
def dependency_overrides(fake_user: User, fake_services):
    from app.main import app

    auth_service, user_service = fake_services
    app.dependency_overrides[get_auth_service] = lambda: auth_service
    app.dependency_overrides[get_user_service] = lambda: user_service
    app.dependency_overrides[get_current_user] = lambda: UserInToken(fake_user.id, fake_user.email)
    yield
    app.dependency_overrides.clear()


@pytest.fixture
async def api_client():
    from app.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


@pytest.mark.asyncio
async def test_register_returns_access_token_and_refresh_cookie(api_client: AsyncClient) -> None:
    response = await api_client.post(
        "/api/v1/auth/register",
        json={
            "email": "API@Example.com",
            "password": "Password123",
            "full_name": "API User",
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["success"] is True
    assert body["data"]["access_token"] == "access-token"  # noqa: S105
    assert body["data"]["user"]["email"] == "api@example.com"
    assert "httponly" in response.headers["set-cookie"].lower()


@pytest.mark.asyncio
async def test_login_rejects_invalid_email_shape(api_client: AsyncClient) -> None:
    response = await api_client.post(
        "/api/v1/auth/login",
        json={"email": "not-an-email", "password": "Password123"},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.asyncio
async def test_refresh_rotates_cookie(api_client: AsyncClient) -> None:
    response = await api_client.post(
        "/api/v1/auth/refresh",
        cookies={"refresh_token": "old-refresh"},
    )

    assert response.status_code == 200
    assert response.json()["data"]["access_token"] == "new-access-token"  # noqa: S105
    assert "new-refresh-token" in response.headers["set-cookie"]


@pytest.mark.asyncio
async def test_logout_clears_cookie(api_client: AsyncClient, fake_services) -> None:
    auth_service, _ = fake_services

    response = await api_client.post(
        "/api/v1/auth/logout",
        cookies={"refresh_token": "refresh-token"},
    )

    assert response.status_code == 200
    assert response.json()["data"] == {"logged_out": True}
    assert auth_service.logged_out is True
    assert "Max-Age=0" in response.headers["set-cookie"]


@pytest.mark.asyncio
async def test_current_user_profile_flow(api_client: AsyncClient, fake_services) -> None:
    _, user_service = fake_services

    profile = await api_client.get("/api/v1/users/me")
    assert profile.status_code == 200
    assert profile.json()["data"]["full_name"] == "API User"

    updated = await api_client.patch(
        "/api/v1/users/me",
        json={"full_name": "Updated User", "base_currency": "eur"},
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["full_name"] == "Updated User"
    assert updated.json()["data"]["base_currency"] == "EUR"

    onboarding = await api_client.post("/api/v1/users/me/onboarding/complete")
    assert onboarding.status_code == 200
    assert onboarding.json()["data"]["onboarding_complete"] is True

    disclaimer = await api_client.post("/api/v1/users/me/disclaimer", json={"version": "1.0"})
    assert disclaimer.status_code == 200
    assert disclaimer.json()["data"] == {"accepted": True}
    assert user_service.accepted_version == "1.0"
