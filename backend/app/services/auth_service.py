"""Authentication and user management service.

Owns the transaction boundary: commits on success, rolls back on error.
Raises domain exceptions; never HTTPException.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import (
    AccountInactiveError,
    AuthenticationError,
    DisclaimerNotAcceptedError,
    EmailAlreadyExistsError,
    InvalidCredentialsError,
    NotFoundError,
    OnboardingIncompleteError,
    WealthPlatformError,
)
from app.core.logging import get_logger
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.domain.identity.entities import RiskProfile, User
from app.domain.identity.repository import AbstractRefreshTokenRepository, AbstractUserRepository

logger = get_logger(__name__)

CURRENT_DISCLAIMER_VERSION = "1.0"


class AuthService:
    """Handles registration, login, token refresh, and logout."""

    def __init__(
        self,
        session: AsyncSession,
        user_repo: AbstractUserRepository,
        token_repo: AbstractRefreshTokenRepository,
    ) -> None:
        self._session = session
        self._user_repo = user_repo
        self._token_repo = token_repo

    @asynccontextmanager
    async def _transaction(self) -> AsyncGenerator[None, None]:
        try:
            yield
            await self._session.commit()
        except Exception:
            await self._session.rollback()
            raise

    async def _issue_token_pair(self, user: User, user_agent: str | None) -> tuple[str, str]:
        access_token, _ = create_access_token(
            subject=str(user.id),
            additional_claims={"email": user.email},
        )
        refresh_token, jti = create_refresh_token(subject=str(user.id))
        expires_at = datetime.now(UTC) + timedelta(days=settings.jwt_refresh_token_expire_days)
        await self._token_repo.create(
            user_id=user.id,
            jti=jti,
            expires_at=expires_at,
            user_agent=user_agent,
        )
        return access_token, refresh_token

    async def register(
        self,
        email: str,
        password: str,
        full_name: str | None,
        risk_profile: str = "balanced",
        base_currency: str = "USD",
        user_agent: str | None = None,
    ) -> tuple[User, str, str]:
        """Register a new user and return (User, access_token, refresh_token)."""
        async with self._transaction():
            existing = await self._user_repo.get_by_email(email)
            if existing is not None:
                raise EmailAlreadyExistsError()

            try:
                RiskProfile(risk_profile)
            except ValueError as e:
                raise WealthPlatformError("Invalid risk profile.") from e

            user = await self._user_repo.create(
                email=email,
                hashed_password=hash_password(password),
                full_name=full_name,
                risk_profile=risk_profile,
                base_currency=base_currency,
            )
            access_token, refresh_token = await self._issue_token_pair(user, user_agent)

        logger.info("User registered", extra={"user_id": str(user.id)})
        return user, access_token, refresh_token

    async def login(
        self,
        email: str,
        password: str,
        user_agent: str | None = None,
    ) -> tuple[User, str, str]:
        """Authenticate a user and return (User, access_token, refresh_token)."""
        async with self._transaction():
            user = await self._user_repo.get_by_email(email)
            if user is None or not verify_password(password, user.hashed_password):
                raise InvalidCredentialsError()

            if not user.is_active:
                raise AccountInactiveError(
                    "Your account has been deactivated. Please contact support."
                )

            access_token, refresh_token = await self._issue_token_pair(user, user_agent)

        logger.info("User logged in", extra={"user_id": str(user.id)})
        return user, access_token, refresh_token

    async def refresh_tokens(
        self,
        refresh_token: str,
        user_agent: str | None = None,
    ) -> tuple[str, str]:
        """Rotate refresh token and issue a new access token."""
        async with self._transaction():
            payload = decode_token(refresh_token, expected_type="refresh")
            jti = payload.get("jti")
            sub = payload.get("sub")

            if not jti or not sub:
                raise AuthenticationError("Malformed refresh token.")

            record = await self._token_repo.get_by_jti(jti)
            if record is None:
                raise AuthenticationError("Refresh token not found.")
            if record["revoked_at"] is not None:
                raise AuthenticationError("Refresh token has been revoked.")

            now = datetime.now(UTC)
            expires_at = record["expires_at"]
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=UTC)
            if now > expires_at:
                raise AuthenticationError("Refresh token has expired.")

            await self._token_repo.revoke(jti)

            try:
                user_id = uuid.UUID(sub)
            except ValueError as e:
                raise AuthenticationError("Refresh token 'sub' claim is not a valid UUID.") from e

            user = await self._user_repo.get_by_id(user_id)
            if user is None or not user.is_active:
                raise AuthenticationError("User account is no longer active.")

            new_access, new_refresh = await self._issue_token_pair(user, user_agent)

        return new_access, new_refresh

    async def logout(self, refresh_token: str | None, user_id: uuid.UUID) -> None:
        """Revoke the provided refresh token, or all tokens if no usable token is supplied."""
        async with self._transaction():
            if refresh_token:
                try:
                    payload = decode_token(refresh_token, expected_type="refresh")
                    jti = payload.get("jti")
                    if jti:
                        await self._token_repo.revoke(jti)
                    else:
                        await self._token_repo.revoke_all_for_user(user_id)
                except AuthenticationError:
                    await self._token_repo.revoke_all_for_user(user_id)
            else:
                await self._token_repo.revoke_all_for_user(user_id)

        logger.info("User logged out", extra={"user_id": str(user_id)})


class UserService:
    """User profile management, onboarding, and disclaimer acceptance."""

    def __init__(
        self,
        session: AsyncSession,
        user_repo: AbstractUserRepository,
    ) -> None:
        self._session = session
        self._user_repo = user_repo

    @asynccontextmanager
    async def _transaction(self) -> AsyncGenerator[None, None]:
        try:
            yield
            await self._session.commit()
        except Exception:
            await self._session.rollback()
            raise

    async def get_by_id(self, user_id: uuid.UUID) -> User:
        user = await self._user_repo.get_by_id(user_id)
        if user is None:
            raise NotFoundError("User", user_id)
        return user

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
        if risk_profile is not None:
            try:
                RiskProfile(risk_profile)
            except ValueError as e:
                raise WealthPlatformError("Invalid risk profile.") from e

        async with self._transaction():
            user = await self._user_repo.update_profile(
                user_id,
                full_name=full_name,
                risk_profile=risk_profile,
                base_currency=base_currency,
                drift_alert_threshold=drift_alert_threshold,
                health_score_alert_threshold=health_score_alert_threshold,
                sentiment_alert_threshold=sentiment_alert_threshold,
            )
        return user

    async def complete_onboarding(self, user_id: uuid.UUID) -> User:
        async with self._transaction():
            user = await self._user_repo.complete_onboarding(user_id)
        logger.info("Onboarding complete", extra={"user_id": str(user_id)})
        return user

    async def accept_disclaimer(self, user_id: uuid.UUID, version: str) -> None:
        async with self._transaction():
            await self._user_repo.accept_disclaimer(user_id, version)
        logger.info("Disclaimer accepted", extra={"user_id": str(user_id), "version": version})

    def require_disclaimer(self, user: User) -> None:
        """Raise DisclaimerNotAcceptedError if disclaimer has not been accepted."""
        if not user.has_accepted_disclaimer(CURRENT_DISCLAIMER_VERSION):
            raise DisclaimerNotAcceptedError(required_version=CURRENT_DISCLAIMER_VERSION)

    def require_onboarding(self, user: User) -> None:
        """Raise OnboardingIncompleteError if onboarding has not been completed."""
        if not user.onboarding_complete:
            raise OnboardingIncompleteError()
