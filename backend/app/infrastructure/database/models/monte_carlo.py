"""Monte Carlo ORM model."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.infrastructure.database.models.base import Base
from app.infrastructure.database.models.optimization import OptimizationRunORM
from app.infrastructure.database.models.goals import GoalORM


class MonteCarloResultORM(Base):
    __tablename__ = "monte_carlo_results"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    optimization_run_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("optimization_runs.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    goal_id: Mapped[uuid.UUID | None] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("goals.id", ondelete="SET NULL"), nullable=True
    )
    simulation_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="10000")
    horizon_years: Mapped[int] = mapped_column(Integer, nullable=False)
    initial_value: Mapped[str] = mapped_column(String(20), nullable=False)
    target_value: Mapped[str | None] = mapped_column(String(20), nullable=True)
    goal_probability: Mapped[str | None] = mapped_column(String(8), nullable=True)
    # Percentile bands — stored as JSONB list of {year, p10, p25, p50, p75, p90}
    percentile_bands: Mapped[list] = mapped_column(JSONB, nullable=False)
    # Terminal wealth statistics
    terminal_wealth_mean: Mapped[str] = mapped_column(String(20), nullable=False)
    terminal_wealth_median: Mapped[str] = mapped_column(String(20), nullable=False)
    terminal_wealth_p10: Mapped[str] = mapped_column(String(20), nullable=False)
    terminal_wealth_p90: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    optimization_run: Mapped[OptimizationRunORM] = relationship(
        "OptimizationRunORM", back_populates="monte_carlo_result", lazy="raise"
    )
    goal: Mapped[GoalORM | None] = relationship("GoalORM", back_populates="monte_carlo_results", lazy="raise")
