"""Portfolio domain ORM models: portfolios, positions, portfolio_snapshots."""
from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Numeric, String, Text, func, text
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.infrastructure.database.models.base import Base, TimestampMixin
from app.infrastructure.database.models.identity import UserORM


class PortfolioORM(Base, TimestampMixin):
    __tablename__ = "portfolios"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    base_currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="USD")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")

    user: Mapped[UserORM] = relationship("UserORM", back_populates="portfolios", lazy="raise")
    positions: Mapped[list["PositionORM"]] = relationship(
        "PositionORM", back_populates="portfolio", cascade="all, delete-orphan", lazy="raise"
    )
    goals: Mapped[list["GoalORM"]] = relationship(  # type: ignore[name-defined]
        "GoalORM", back_populates="portfolio", cascade="all, delete-orphan", lazy="raise"
    )
    constraint_sets: Mapped[list["ConstraintSetORM"]] = relationship(  # type: ignore[name-defined]
        "ConstraintSetORM", back_populates="portfolio", cascade="all, delete-orphan", lazy="raise"
    )
    optimization_runs: Mapped[list["OptimizationRunORM"]] = relationship(  # type: ignore[name-defined]
        "OptimizationRunORM", back_populates="portfolio", cascade="all, delete-orphan", lazy="raise"
    )
    health_score_snapshots: Mapped[list["HealthScoreSnapshotORM"]] = relationship(  # type: ignore[name-defined]
        "HealthScoreSnapshotORM", back_populates="portfolio", cascade="all, delete-orphan", lazy="raise"
    )
    snapshots: Mapped[list["PortfolioSnapshotORM"]] = relationship(
        "PortfolioSnapshotORM", back_populates="portfolio", cascade="all, delete-orphan", lazy="raise"
    )
    conversations: Mapped[list["ConversationORM"]] = relationship(  # type: ignore[name-defined]
        "ConversationORM", back_populates="portfolio", lazy="raise"
    )
    reports: Mapped[list["ReportORM"]] = relationship(  # type: ignore[name-defined]
        "ReportORM", back_populates="portfolio", lazy="raise"
    )


class PositionORM(Base, TimestampMixin):
    __tablename__ = "positions"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    portfolio_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    asset_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("assets.id", ondelete="RESTRICT"), nullable=False
    )
    quantity: Mapped[str | None] = mapped_column(Numeric(18, 6).with_variant(String, "sqlite"), nullable=True)
    target_weight: Mapped[str | None] = mapped_column(Numeric(8, 4).with_variant(String, "sqlite"), nullable=True)

    portfolio: Mapped[PortfolioORM] = relationship("PortfolioORM", back_populates="positions", lazy="raise")
    asset: Mapped["AssetORM"] = relationship("AssetORM", back_populates="positions", lazy="raise")  # type: ignore[name-defined]


class PortfolioSnapshotORM(Base):
    __tablename__ = "portfolio_snapshots"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    portfolio_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    snapshot_date: Mapped[date] = mapped_column(Date, nullable=False)
    total_value: Mapped[str] = mapped_column(Numeric(18, 2).with_variant(String, "sqlite"), nullable=False)
    benchmark_value: Mapped[str | None] = mapped_column(Numeric(18, 2).with_variant(String, "sqlite"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    portfolio: Mapped[PortfolioORM] = relationship("PortfolioORM", back_populates="snapshots", lazy="raise")
