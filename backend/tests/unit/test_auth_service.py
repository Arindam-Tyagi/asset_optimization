"""Unit tests for authentication and user services."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest

from app.core.exceptions import EmailAlreadyExistsError, InvalidCredentialsError
from app.core.security import create_refresh_token, hash_password
from app.domain.identity.entities import RiskProfile, User
from app.services.auth_service import AuthService


def _user(email: str = "test@example.com") -> User:
    now = datetime.now(UTC)
    return User(
        id=uuid.uuid4(),
        email=email,
        hashed_password=hash_password("Password123"),
        full_name="Test User",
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


class FakeUserRepository:
    def __init__(self, user: User | None = None) -> None:
        self.user = user
        self.created: User | None = None

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        if self.user is not None and self.user.id == user_id:
            return self.user
        return None

    async def get_by_email(self, email: str) -> User | None:
        if self.user is not None and self.user.email == email.lower():
            return self.user
        return None

    async def create(
        self,
        email: str,
        hashed_password: str,
        full_name: str | None,
        risk_profile: str,
        base_currency: str,
    ) -> User:
        now = datetime.now(UTC)
        self.created = User(
            id=uuid.uuid4(),
            email=email.lower(),
            hashed_password=hashed_password,
            full_name=full_name,
            risk_profile=RiskProfile(risk_profile),
            base_currency=base_currency.upper(),
            onboarding_complete=False,
            is_active=True,
            drift_alert_threshold="0.0500",
            health_score_alert_threshold="5.00",
            sentiment_alert_threshold="-0.3000",
            disclaimer_version_accepted=None,
            created_at=now,
            updated_at=now,
        )
        self.user = self.created
        return self.created


class FakeRefreshTokenRepository:
    def __init__(self) -> None:
        self.records: dict[str, dict[str, object]] = {}
        self.revoked: list[str] = []

    async def create(
        self,
        user_id: uuid.UUID,
        jti: str,
        expires_at: datetime,
        user_agent: str | None,
    ) -> None:
        self.records[jti] = {
            "jti": jti,
            "user_id": user_id,
            "expires_at": expires_at,
            "revoked_at": None,
            "user_agent": user_agent,
        }

    async def get_by_jti(self, jti: str) -> dict | None:
        return self.records.get(jti)

    async def revoke(self, jti: str) -> None:
        self.revoked.append(jti)
        if jti in self.records:
            self.records[jti]["revoked_at"] = datetime.now(UTC)

    async def revoke_all_for_user(self, user_id: uuid.UUID) -> None:
        for jti, record in self.records.items():
            if record["user_id"] == user_id:
                self.revoked.append(jti)
                record["revoked_at"] = datetime.now(UTC)


@pytest.mark.asyncio
async def test_register_creates_user_token_and_commits() -> None:
    session = AsyncMock()
    users = FakeUserRepository()
    tokens = FakeRefreshTokenRepository()
    service = AuthService(session=session, user_repo=users, token_repo=tokens)

    user, access_token, refresh_token = await service.register(
        email="new@example.com",
        password="Password123",  # noqa: S106
        full_name="New User",
        user_agent="pytest",
    )

    assert user.email == "new@example.com"
    assert access_token
    assert refresh_token
    assert len(tokens.records) == 1
    session.commit.assert_awaited_once()
    session.rollback.assert_not_awaited()


@pytest.mark.asyncio
async def test_register_duplicate_rolls_back() -> None:
    session = AsyncMock()
    users = FakeUserRepository(user=_user())
    service = AuthService(
        session=session,
        user_repo=users,
        token_repo=FakeRefreshTokenRepository(),
    )

    with pytest.raises(EmailAlreadyExistsError):
        await service.register(
            email="test@example.com",
            password="Password123",  # noqa: S106
            full_name=None,
        )

    session.commit.assert_not_awaited()
    session.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_login_rejects_bad_password() -> None:
    session = AsyncMock()
    service = AuthService(
        session=session,
        user_repo=FakeUserRepository(user=_user()),
        token_repo=FakeRefreshTokenRepository(),
    )

    with pytest.raises(InvalidCredentialsError):
        await service.login("test@example.com", "wrong")

    session.commit.assert_not_awaited()
    session.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_refresh_rotates_refresh_token() -> None:
    user = _user()
    session = AsyncMock()
    tokens = FakeRefreshTokenRepository()
    refresh_token, jti = create_refresh_token(str(user.id))
    tokens.records[jti] = {
        "jti": jti,
        "user_id": user.id,
        "expires_at": datetime.now(UTC) + timedelta(days=1),
        "revoked_at": None,
    }
    service = AuthService(
        session=session,
        user_repo=FakeUserRepository(user=user),
        token_repo=tokens,
    )

    access_token, new_refresh = await service.refresh_tokens(refresh_token)

    assert access_token
    assert new_refresh != refresh_token
    assert jti in tokens.revoked
    assert len(tokens.records) == 2
    session.commit.assert_awaited_once()
