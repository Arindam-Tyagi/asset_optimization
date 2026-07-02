"""Abstract user repository interface.

The service layer depends on this interface — never on the concrete SQLAlchemy
implementation. This enforces the Dependency Inversion Principle and makes the
service layer independently testable with mock repositories.
"""
from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from datetime import datetime

from app.domain.identity.entities import User


class AbstractUserRepository(ABC):
    """Contract for all user persistence operations."""

    @abstractmethod
    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        """Return a User by primary key, or None if not found."""
        ...

    @abstractmethod
    async def get_by_email(self, email: str) -> User | None:
        """Return a User by email (case-insensitive), or None if not found."""
        ...

    @abstractmethod
    async def create(
        self,
        email: str,
        hashed_password: str,
        full_name: str | None,
        risk_profile: str,
        base_currency: str,
    ) -> User:
        """Persist a new user and return the created User entity."""
        ...

    @abstractmethod
    async def update_profile(
        self,
        user_id: uuid.UUID,
        *,
        full_name: str | None = None,
        risk_profile: str | None = None,
        base_currency: str | None = None,
        drift_alert_threshold: str | None = None,
        health_score_alert_threshold: str | None = None,
        sentiment_alert_threshold: str | None = None,
    ) -> User:
        """Partially update user profile fields and return the updated entity."""
        ...

    @abstractmethod
    async def complete_onboarding(self, user_id: uuid.UUID) -> User:
        """Mark onboarding complete for the user."""
        ...

    @abstractmethod
    async def accept_disclaimer(self, user_id: uuid.UUID, version: str) -> None:
        """Record disclaimer acceptance and create a DisclaimerAcceptance record."""
        ...

    @abstractmethod
    async def get_latest_disclaimer_version(self, user_id: uuid.UUID) -> str | None:
        """Return the most recently accepted disclaimer version, or None."""
        ...

    @abstractmethod
    async def deactivate(self, user_id: uuid.UUID) -> None:
        """Soft-deactivate the user (is_active = False)."""
        ...


class AbstractRefreshTokenRepository(ABC):
    """Contract for refresh token persistence (for revocation tracking)."""

    @abstractmethod
    async def create(
        self,
        user_id: uuid.UUID,
        jti: str,
        expires_at: datetime,
        user_agent: str | None,
    ) -> None:
        """Persist a new refresh token record."""
        ...

    @abstractmethod
    async def get_by_jti(self, jti: str) -> dict | None:
        """Return the token record by JTI, or None if not found."""
        ...

    @abstractmethod
    async def revoke(self, jti: str) -> None:
        """Mark a refresh token as revoked by setting revoked_at."""
        ...

    @abstractmethod
    async def revoke_all_for_user(self, user_id: uuid.UUID) -> None:
        """Revoke all active refresh tokens for a user (full logout)."""
        ...
