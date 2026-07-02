"""Health Score ORM model."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Numeric, String, func, text
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.infrastructure.database.models.base import Base
from app.infrastructure.database.models.portfolio import PortfolioORM
from app.infrastructure.database.models.optimization import OptimizationRunORM


class HealthScoreSnapshotORM(Base):
    """One health score snapshot per portfolio per trigger event.

    Trigger events: optimization_complete, position_change, daily_cron.
    """

    __tablename__ = "health_score_snapshots"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    portfolio_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    optimization_run_id: Mapped[uuid.UUID | None] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("optimization_runs.id", ondelete="SET NULL"), nullable=True
    )
    trigger: Mapped[str] = mapped_column(String(30), nullable=False)

    # Overall score (0–100)
    overall_score: Mapped[str] = mapped_column(String(8), nullable=False)
    grade: Mapped[str] = mapped_column(String(2), nullable=False)
    benchmark_delta: Mapped[str | None] = mapped_column(String(8), nullable=True)

    # Sub-scores (0–100 or null if NOT_COMPUTED)
    diversification_score: Mapped[str | None] = mapped_column(String(8), nullable=True)
    risk_score: Mapped[str | None] = mapped_column(String(8), nullable=True)
    liquidity_score: Mapped[str | None] = mapped_column(String(8), nullable=True)
    concentration_score: Mapped[str | None] = mapped_column(String(8), nullable=True)
    cost_efficiency_score: Mapped[str | None] = mapped_column(String(8), nullable=True)
    stability_score: Mapped[str | None] = mapped_column(String(8), nullable=True)
    historical_performance_score: Mapped[str | None] = mapped_column(String(8), nullable=True)
    expected_performance_score: Mapped[str | None] = mapped_column(String(8), nullable=True)
    goal_alignment_score: Mapped[str | None] = mapped_column(String(8), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    portfolio: Mapped[PortfolioORM] = relationship(
        "PortfolioORM", back_populates="health_score_snapshots", lazy="raise"
    )
    optimization_run: Mapped[OptimizationRunORM | None] = relationship(
        "OptimizationRunORM", back_populates="health_score_snapshot", lazy="raise"
    )
