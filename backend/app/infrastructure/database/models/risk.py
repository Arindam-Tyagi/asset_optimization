"""Risk analytics and stress test ORM models."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Numeric, String, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.infrastructure.database.models.base import Base
from app.infrastructure.database.models.optimization import OptimizationRunORM


class RiskAnalyticsResultORM(Base):
    __tablename__ = "risk_analytics_results"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    optimization_run_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("optimization_runs.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    # Historical VaR
    var_95_1d: Mapped[str] = mapped_column(String(12), nullable=False)
    var_99_1d: Mapped[str] = mapped_column(String(12), nullable=False)
    var_95_1m: Mapped[str] = mapped_column(String(12), nullable=False)
    var_99_1m: Mapped[str] = mapped_column(String(12), nullable=False)
    # Parametric VaR
    parametric_var_95_1d: Mapped[str] = mapped_column(String(12), nullable=False)
    parametric_var_99_1d: Mapped[str] = mapped_column(String(12), nullable=False)
    # CVaR / Expected Shortfall
    cvar_95: Mapped[str] = mapped_column(String(12), nullable=False)
    cvar_99: Mapped[str] = mapped_column(String(12), nullable=False)
    # Performance metrics
    sharpe_ratio: Mapped[str] = mapped_column(String(12), nullable=False)
    sortino_ratio: Mapped[str] = mapped_column(String(12), nullable=False)
    calmar_ratio: Mapped[str] = mapped_column(String(12), nullable=False)
    max_drawdown: Mapped[str] = mapped_column(String(12), nullable=False)
    max_drawdown_duration_days: Mapped[str | None] = mapped_column(String(6), nullable=True)
    # Market beta
    beta_vs_benchmark: Mapped[str | None] = mapped_column(String(12), nullable=True)
    benchmark_ticker: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # Annualized return (historical)
    annualized_return: Mapped[str] = mapped_column(String(12), nullable=False)
    annualized_volatility: Mapped[str] = mapped_column(String(12), nullable=False)
    # Return distribution
    return_distribution: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    lookback_days: Mapped[int] = mapped_column(nullable=False, server_default="252")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    optimization_run: Mapped[OptimizationRunORM] = relationship(
        "OptimizationRunORM", back_populates="risk_result", lazy="raise"
    )


class StressTestResultORM(Base):
    __tablename__ = "stress_test_results"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    optimization_run_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("optimization_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    scenario_name: Mapped[str] = mapped_column(String(50), nullable=False)
    scenario_start: Mapped[str] = mapped_column(String(10), nullable=False)
    scenario_end: Mapped[str] = mapped_column(String(10), nullable=False)
    portfolio_return: Mapped[str] = mapped_column(String(12), nullable=False)
    benchmark_return: Mapped[str | None] = mapped_column(String(12), nullable=True)
    max_drawdown: Mapped[str] = mapped_column(String(12), nullable=False)
    recovery_days: Mapped[int | None] = mapped_column(nullable=True)
    asset_returns: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
