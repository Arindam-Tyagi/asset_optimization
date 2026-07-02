"""Optimization domain ORM models: constraint_sets, optimization_runs, investor_views, optimization_results."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.infrastructure.database.models.base import Base, TimestampMixin
from app.infrastructure.database.models.portfolio import PortfolioORM
from app.infrastructure.database.models.goals import GoalORM


class ConstraintSetORM(Base, TimestampMixin):
    __tablename__ = "constraint_sets"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    portfolio_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    risk_profile: Mapped[str] = mapped_column(String(20), nullable=False, server_default="balanced")
    max_single_asset_weight: Mapped[str] = mapped_column(String(10), nullable=False, server_default="0.3000")
    min_single_asset_weight: Mapped[str] = mapped_column(String(10), nullable=False, server_default="0.0100")
    max_portfolio_volatility: Mapped[str | None] = mapped_column(String(10), nullable=True)
    min_expected_return: Mapped[str | None] = mapped_column(String(10), nullable=True)
    max_cvar_95: Mapped[str | None] = mapped_column(String(10), nullable=True)
    sector_limits: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    excluded_asset_ids: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    esg_filter_enabled: Mapped[bool] = mapped_column(nullable=False, server_default="false")

    portfolio: Mapped[PortfolioORM] = relationship("PortfolioORM", back_populates="constraint_sets", lazy="raise")


class OptimizationRunORM(Base, TimestampMixin):
    __tablename__ = "optimization_runs"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    portfolio_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    goal_id: Mapped[uuid.UUID | None] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("goals.id", ondelete="SET NULL"), nullable=True
    )
    algorithm: Mapped[str] = mapped_column(String(20), nullable=False)
    objective: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="pending")
    iterations_used: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    fallback_strategy_used: Mapped[str | None] = mapped_column(String(50), nullable=True)
    components_requested: Mapped[list] = mapped_column(JSONB, nullable=False, server_default="[]")
    components_completed: Mapped[list] = mapped_column(JSONB, nullable=False, server_default="[]")
    error_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    user_accepted: Mapped[bool | None] = mapped_column(nullable=True)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    constraint_overrides: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    portfolio: Mapped[PortfolioORM] = relationship("PortfolioORM", back_populates="optimization_runs", lazy="raise")
    goal: Mapped[GoalORM | None] = relationship("GoalORM", back_populates="optimization_runs", lazy="raise")
    investor_views: Mapped[list["InvestorViewORM"]] = relationship(
        "InvestorViewORM", back_populates="optimization_run", cascade="all, delete-orphan", lazy="raise"
    )
    result: Mapped["OptimizationResultORM | None"] = relationship(
        "OptimizationResultORM", back_populates="optimization_run", uselist=False, lazy="raise"
    )
    decision_log_entries: Mapped[list["DecisionLogEntryORM"]] = relationship(  # type: ignore[name-defined]
        "DecisionLogEntryORM", back_populates="optimization_run", cascade="all, delete-orphan", lazy="raise"
    )
    risk_result: Mapped["RiskAnalyticsResultORM | None"] = relationship(  # type: ignore[name-defined]
        "RiskAnalyticsResultORM", back_populates="optimization_run", uselist=False, lazy="raise"
    )
    monte_carlo_result: Mapped["MonteCarloResultORM | None"] = relationship(  # type: ignore[name-defined]
        "MonteCarloResultORM", back_populates="optimization_run", uselist=False, lazy="raise"
    )
    health_score_snapshot: Mapped["HealthScoreSnapshotORM | None"] = relationship(  # type: ignore[name-defined]
        "HealthScoreSnapshotORM", back_populates="optimization_run", uselist=False, lazy="raise"
    )
    forecast_results: Mapped[list["ForecastResultORM"]] = relationship(  # type: ignore[name-defined]
        "ForecastResultORM", back_populates="optimization_run", lazy="raise"
    )
    sentiment_snapshot: Mapped["PortfolioSentimentSnapshotORM | None"] = relationship(  # type: ignore[name-defined]
        "PortfolioSentimentSnapshotORM", back_populates="optimization_run", uselist=False, lazy="raise"
    )


class InvestorViewORM(Base, TimestampMixin):
    __tablename__ = "investor_views"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    optimization_run_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("optimization_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    asset_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("assets.id", ondelete="RESTRICT"), nullable=False
    )
    view_type: Mapped[str] = mapped_column(String(10), nullable=False)
    expected_return: Mapped[str] = mapped_column(String(10), nullable=False)
    confidence_level: Mapped[str] = mapped_column(String(10), nullable=False)
    reference_asset_id: Mapped[uuid.UUID | None] = mapped_column(PgUUID(as_uuid=True), nullable=True)

    optimization_run: Mapped[OptimizationRunORM] = relationship(
        "OptimizationRunORM", back_populates="investor_views", lazy="raise"
    )


class OptimizationResultORM(Base):
    __tablename__ = "optimization_results"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    optimization_run_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("optimization_runs.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    optimal_weights: Mapped[dict] = mapped_column(JSONB, nullable=False)
    expected_return: Mapped[str] = mapped_column(String(12), nullable=False)
    expected_volatility: Mapped[str] = mapped_column(String(12), nullable=False)
    sharpe_ratio: Mapped[str] = mapped_column(String(12), nullable=False)
    current_weights: Mapped[dict] = mapped_column(JSONB, nullable=False)
    current_expected_return: Mapped[str | None] = mapped_column(String(12), nullable=True)
    current_expected_volatility: Mapped[str | None] = mapped_column(String(12), nullable=True)
    current_sharpe_ratio: Mapped[str | None] = mapped_column(String(12), nullable=True)
    efficient_frontier: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    risk_free_rate: Mapped[str] = mapped_column(String(10), nullable=False)
    return_estimator_used: Mapped[str] = mapped_column(String(30), nullable=False)
    covariance_estimator_used: Mapped[str] = mapped_column(String(30), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    optimization_run: Mapped[OptimizationRunORM] = relationship(
        "OptimizationRunORM", back_populates="result", lazy="raise"
    )
