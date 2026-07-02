"""SQLAlchemy implementation of AbstractUserRepository and AbstractRefreshTokenRepository."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.identity.entities import RiskProfile, User
from app.domain.identity.repository import AbstractRefreshTokenRepository, AbstractUserRepository
from app.infrastructure.database.models.identity import (
    DisclaimerAcceptanceORM,
    RefreshTokenORM,
    UserORM,
)


def _orm_to_entity(orm: UserORM, disclaimer_version: str | None = None) -> User:
    """Map ORM model → domain entity. Never expose ORM objects beyond this module."""
    return User(
        id=orm.id,
        email=orm.email,
        hashed_password=orm.hashed_password,
        full_name=orm.full_name,
        risk_profile=RiskProfile(orm.risk_profile),
        base_currency=orm.base_currency,
        onboarding_complete=orm.onboarding_complete,
        is_active=orm.is_active,
        drift_alert_threshold=str(orm.drift_alert_threshold),
        health_score_alert_threshold=str(orm.health_score_alert_threshold),
        sentiment_alert_threshold=str(orm.sentiment_alert_threshold),
        disclaimer_version_accepted=disclaimer_version,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
        deleted_at=orm.deleted_at,
    )


class UserRepository(AbstractUserRepository):
    """SQLAlchemy-backed user repository."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        result = await self._session.execute(
            select(UserORM).where(UserORM.id == user_id, UserORM.deleted_at.is_(None))
        )
        orm = result.scalar_one_or_none()
        if orm is None:
            return None
        disclaimer = await self.get_latest_disclaimer_version(user_id)
        return _orm_to_entity(orm, disclaimer)

    async def get_by_email(self, email: str) -> User | None:
        result = await self._session.execute(
            select(UserORM).where(
                func.lower(UserORM.email) == email.lower(),
                UserORM.deleted_at.is_(None),
            )
        )
        orm = result.scalar_one_or_none()
        if orm is None:
            return None
        disclaimer = await self.get_latest_disclaimer_version(orm.id)
        return _orm_to_entity(orm, disclaimer)

    async def create(
        self,
        email: str,
        hashed_password: str,
        full_name: str | None,
        risk_profile: str,
        base_currency: str,
    ) -> User:
        orm = UserORM(
            email=email.lower().strip(),
            hashed_password=hashed_password,
            full_name=full_name,
            risk_profile=risk_profile,
            base_currency=base_currency.upper(),
            onboarding_complete=False,
            is_active=True,
        )
        self._session.add(orm)
        await self._session.flush()
        await self._session.refresh(orm)
        return _orm_to_entity(orm, disclaimer_version=None)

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
        values: dict = {}
        if full_name is not None:
            values["full_name"] = full_name
        if risk_profile is not None:
            values["risk_profile"] = risk_profile
        if base_currency is not None:
            values["base_currency"] = base_currency.upper()
        if drift_alert_threshold is not None:
            values["drift_alert_threshold"] = drift_alert_threshold
        if health_score_alert_threshold is not None:
            values["health_score_alert_threshold"] = health_score_alert_threshold
        if sentiment_alert_threshold is not None:
            values["sentiment_alert_threshold"] = sentiment_alert_threshold

        if values:
            await self._session.execute(
                update(UserORM).where(UserORM.id == user_id).values(**values)
            )
            await self._session.flush()

        user = await self.get_by_id(user_id)
        assert user is not None  # noqa: S101 — caller guarantees user exists
        return user

    async def complete_onboarding(self, user_id: uuid.UUID) -> User:
        await self._session.execute(
            update(UserORM)
            .where(UserORM.id == user_id)
            .values(onboarding_complete=True)
        )
        await self._session.flush()
        user = await self.get_by_id(user_id)
        assert user is not None  # noqa: S101
        return user

    async def accept_disclaimer(self, user_id: uuid.UUID, version: str) -> None:
        record = DisclaimerAcceptanceORM(user_id=user_id, disclaimer_version=version)
        self._session.add(record)
        await self._session.flush()

    async def get_latest_disclaimer_version(self, user_id: uuid.UUID) -> str | None:
        result = await self._session.execute(
            select(DisclaimerAcceptanceORM.disclaimer_version)
            .where(DisclaimerAcceptanceORM.user_id == user_id)
            .order_by(DisclaimerAcceptanceORM.accepted_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def deactivate(self, user_id: uuid.UUID) -> None:
        await self._session.execute(
            update(UserORM).where(UserORM.id == user_id).values(is_active=False)
        )
        await self._session.flush()


class RefreshTokenRepository(AbstractRefreshTokenRepository):
    """SQLAlchemy-backed refresh token repository."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        user_id: uuid.UUID,
        jti: str,
        expires_at: datetime,
        user_agent: str | None,
    ) -> None:
        record = RefreshTokenORM(
            user_id=user_id,
            jti=jti,
            expires_at=expires_at,
            user_agent=user_agent,
        )
        self._session.add(record)
        await self._session.flush()

    async def get_by_jti(self, jti: str) -> dict | None:
        result = await self._session.execute(
            select(RefreshTokenORM).where(RefreshTokenORM.jti == jti)
        )
        orm = result.scalar_one_or_none()
        if orm is None:
            return None
        return {
            "jti": orm.jti,
            "user_id": orm.user_id,
            "expires_at": orm.expires_at,
            "revoked_at": orm.revoked_at,
        }

    async def revoke(self, jti: str) -> None:
        await self._session.execute(
            update(RefreshTokenORM)
            .where(RefreshTokenORM.jti == jti, RefreshTokenORM.revoked_at.is_(None))
            .values(revoked_at=datetime.now(UTC))
        )
        await self._session.flush()

    async def revoke_all_for_user(self, user_id: uuid.UUID) -> None:
        await self._session.execute(
            update(RefreshTokenORM)
            .where(
                RefreshTokenORM.user_id == user_id,
                RefreshTokenORM.revoked_at.is_(None),
            )
            .values(revoked_at=datetime.now(UTC))
        )
        await self._session.flush()
