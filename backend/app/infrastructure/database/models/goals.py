"""Goals domain ORM model."""
from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, text
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.infrastructure.database.models.base import Base, TimestampMixin
from app.infrastructure.database.models.portfolio import PortfolioORM


class GoalORM(Base, TimestampMixin):
    __tablename__ = "goals"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    portfolio_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    goal_type: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    target_amount: Mapped[str] = mapped_column(Numeric(18, 2).with_variant(String, "sqlite"), nullable=False)
    target_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    target_age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    priority: Mapped[str] = mapped_column(String(10), nullable=False, server_default="high")
    current_progress_amount: Mapped[str] = mapped_column(
        Numeric(18, 2).with_variant(String, "sqlite"), nullable=False, server_default="0.00"
    )
    monthly_contribution: Mapped[str] = mapped_column(
        Numeric(18, 2).with_variant(String, "sqlite"), nullable=False, server_default="0.00"
    )
    risk_preference: Mapped[str | None] = mapped_column(String(20), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    latest_goal_probability: Mapped[str | None] = mapped_column(
        Numeric(6, 4).with_variant(String, "sqlite"), nullable=True
    )

    portfolio: Mapped[PortfolioORM] = relationship("PortfolioORM", back_populates="goals", lazy="raise")
    optimization_runs: Mapped[list["OptimizationRunORM"]] = relationship(  # type: ignore[name-defined]
        "OptimizationRunORM", back_populates="goal", lazy="raise"
    )
    monte_carlo_results: Mapped[list["MonteCarloResultORM"]] = relationship(  # type: ignore[name-defined]
        "MonteCarloResultORM", back_populates="goal", lazy="raise"
    )
