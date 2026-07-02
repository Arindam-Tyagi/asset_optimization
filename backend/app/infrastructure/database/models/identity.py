"""Identity domain ORM models: users, refresh_tokens, disclaimer_acceptances."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, func, text
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.infrastructure.database.models.base import Base, TimestampMixin


class UserORM(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    risk_profile: Mapped[str] = mapped_column(String(20), nullable=False, server_default="balanced")
    base_currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="USD")
    onboarding_complete: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    drift_alert_threshold: Mapped[str] = mapped_column(String(10), nullable=False, server_default="0.0500")
    health_score_alert_threshold: Mapped[str] = mapped_column(String(10), nullable=False, server_default="5.00")
    sentiment_alert_threshold: Mapped[str] = mapped_column(String(10), nullable=False, server_default="-0.3000")
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")

    # Relationships
    portfolios: Mapped[list["PortfolioORM"]] = relationship(  # type: ignore[name-defined]
        "PortfolioORM", back_populates="user", cascade="all, delete-orphan", lazy="raise"
    )
    refresh_tokens: Mapped[list["RefreshTokenORM"]] = relationship(
        "RefreshTokenORM", back_populates="user", cascade="all, delete-orphan", lazy="raise"
    )
    disclaimer_acceptances: Mapped[list["DisclaimerAcceptanceORM"]] = relationship(
        "DisclaimerAcceptanceORM", back_populates="user", cascade="all, delete-orphan", lazy="raise"
    )
    conversations: Mapped[list["ConversationORM"]] = relationship(  # type: ignore[name-defined]
        "ConversationORM", back_populates="user", cascade="all, delete-orphan", lazy="raise"
    )
    notifications: Mapped[list["NotificationORM"]] = relationship(  # type: ignore[name-defined]
        "NotificationORM", back_populates="user", cascade="all, delete-orphan", lazy="raise"
    )
    reports: Mapped[list["ReportORM"]] = relationship(  # type: ignore[name-defined]
        "ReportORM", back_populates="user", cascade="all, delete-orphan", lazy="raise"
    )


class RefreshTokenORM(Base, TimestampMixin):
    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    jti: Mapped[str] = mapped_column(String(36), unique=True, nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)

    user: Mapped[UserORM] = relationship("UserORM", back_populates="refresh_tokens", lazy="raise")


class DisclaimerAcceptanceORM(Base, TimestampMixin):
    __tablename__ = "disclaimer_acceptances"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    disclaimer_version: Mapped[str] = mapped_column(String(20), nullable=False)
    accepted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    user: Mapped[UserORM] = relationship(
        "UserORM", back_populates="disclaimer_acceptances", lazy="raise"
    )
