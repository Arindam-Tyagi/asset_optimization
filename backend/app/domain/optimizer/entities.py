"""Optimizer domain entities.

All financial values use Decimal. Weights are stored as Decimal fractions (0–1).
The ViewProvider protocol is the Black-Litterman extensibility point (ADR-015).
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from enum import Enum
from typing import Protocol, runtime_checkable


# ══════════════════════════════════════════════════════════════════════════
# ENUMS
# ══════════════════════════════════════════════════════════════════════════

class OptimizationAlgorithm(str, Enum):
    """Supported portfolio construction algorithms."""
    MVO = "mvo"                        # Mean-Variance Optimization (Markowitz)
    BLACK_LITTERMAN = "black_litterman"  # BL with investor views


class OptimizationObjective(str, Enum):
    """Objective function for the optimizer."""
    MAX_SHARPE = "max_sharpe"       # Maximize Sharpe ratio (default)
    MIN_VOLATILITY = "min_volatility"  # Minimize portfolio variance
    MAX_RETURN = "max_return"       # Maximize expected return (bounded by risk constraint)
    RISK_PARITY = "risk_parity"     # Equal risk contribution across assets


class OptimizationStatus(str, Enum):
    """Lifecycle status of an optimization run."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    INFEASIBLE = "infeasible"


class ViewType(str, Enum):
    """Black-Litterman view type (absolute or relative)."""
    ABSOLUTE = "absolute"   # Asset A will return X%
    RELATIVE = "relative"   # Asset A will outperform Asset B by X%


# ══════════════════════════════════════════════════════════════════════════
# VIEW PROVIDER PROTOCOL (Strategy Pattern — ADR-015)
# ══════════════════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class InvestorView:
    """A single Black-Litterman investor view.

    For ABSOLUTE views: asset_id has expected return of ``expected_return``.
    For RELATIVE views: asset_id will outperform ``reference_asset_id`` by ``expected_return``.
    """
    asset_id: uuid.UUID
    view_type: ViewType
    expected_return: Decimal          # expressed as fraction (0.08 = 8% p.a.)
    confidence_level: Decimal         # 0.0 (no confidence) → 1.0 (certainty)
    reference_asset_id: uuid.UUID | None = None  # only for RELATIVE views


@runtime_checkable
class ViewProvider(Protocol):
    """Strategy interface for Black-Litterman investor view generation.

    V1 Implementation: UserViewProvider (reads views from UI input).

    Future implementations may include:
    - NewsSentimentViewProvider  (derives views from news scores)
    - ForecastModelViewProvider  (derives views from ARIMA forecasts)
    - AnalystConsensusViewProvider
    - MacroIndicatorViewProvider
    - EnterpriseIntegrationViewProvider

    Depends on this protocol ONLY — never on a concrete implementation.
    """

    async def get_views(self, portfolio_id: uuid.UUID, user_id: uuid.UUID) -> list[InvestorView]:
        """Return the list of investor views for the given portfolio and user."""
        ...


# ══════════════════════════════════════════════════════════════════════════
# OPTIMIZATION REQUEST
# ══════════════════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class OptimizationRequest:
    """Immutable specification of a single optimization problem.

    This is the contract between the API layer and the optimizer engine.
    All constraint values are Decimal fractions.
    """
    portfolio_id: uuid.UUID
    user_id: uuid.UUID
    algorithm: OptimizationAlgorithm
    objective: OptimizationObjective
    asset_ids: list[uuid.UUID]                    # Universe for this run
    lookback_days: int = 252                       # ~1 trading year of history
    risk_free_rate: Decimal = Decimal("0.04")      # annual fraction
    # Tier-1 mathematical constraints (from ConstraintSet)
    max_weight: Decimal = Decimal("0.30")
    min_weight: Decimal = Decimal("0.01")
    max_volatility: Decimal | None = None
    min_return: Decimal | None = None
    max_cvar_95: Decimal | None = None
    sector_limits: dict[str, Decimal] | None = None
    excluded_asset_ids: list[uuid.UUID] | None = None
    # Black-Litterman specific
    investor_views: list[InvestorView] = field(default_factory=list)
    tau: Decimal = Decimal("0.05")                  # BL scaling parameter
    # Optional: link to goal and any ad-hoc constraint overrides
    goal_id: uuid.UUID | None = None
    constraint_overrides: dict | None = None


# ══════════════════════════════════════════════════════════════════════════
# OPTIMIZATION RESULT
# ══════════════════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class AssetAllocation:
    """Target weight for a single asset in the optimal portfolio."""
    asset_id: uuid.UUID
    ticker: str
    optimal_weight: Decimal     # fraction 0–1
    current_weight: Decimal     # fraction 0–1 (may be zero if not held)
    weight_delta: Decimal       # optimal - current (positive = buy, negative = sell)


@dataclass(frozen=True)
class PortfolioMetrics:
    """Computed performance metrics for a portfolio configuration."""
    expected_return: Decimal    # annual fraction
    expected_volatility: Decimal  # annual fraction (std dev)
    sharpe_ratio: Decimal
    # Optional — populated by Risk Phase (Phase 4)
    cvar_95: Decimal | None = None
    max_drawdown: Decimal | None = None


@dataclass(frozen=True)
class EfficientFrontierPoint:
    """A single point on the efficient frontier (target_return, min_volatility)."""
    target_return: Decimal
    min_volatility: Decimal
    sharpe_ratio: Decimal


@dataclass(frozen=True)
class OptimizationResult:
    """Complete result of a successful portfolio optimization run.

    Stored in the database as an immutable audit record.
    """
    run_id: uuid.UUID
    portfolio_id: uuid.UUID
    algorithm: OptimizationAlgorithm
    objective: OptimizationObjective
    status: OptimizationStatus
    allocations: list[AssetAllocation]
    optimal_metrics: PortfolioMetrics
    current_metrics: PortfolioMetrics | None
    iterations_used: int
    fallback_strategy_used: str | None
    risk_free_rate: Decimal
    return_estimator_used: str
    covariance_estimator_used: str
    efficient_frontier: list[EfficientFrontierPoint] | None
    decision_log: list[DecisionLogEntry]
    completed_at: datetime
    # Set to None if feasibility check blocked optimization
    infeasibility_reasons: list[str] | None = None


@dataclass(frozen=True)
class DecisionLogEntry:
    """Immutable record of a single business-rule evaluation (ADR-009)."""
    rule_id: str
    rule_name: str
    status: str                    # "PASS" | "MODIFIED" | "REJECTED"
    triggered_by: str
    original_weights: dict[str, str]   # ticker → weight fraction string
    adjusted_weights: dict[str, str]   # ticker → weight fraction string (same if PASS)
    adjustment_reason: str
    mathematical_impact: dict          # {"expected_return_delta": ..., "volatility_delta": ...}
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))


# ══════════════════════════════════════════════════════════════════════════
# OPTIMIZATION FAILURE
# ══════════════════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class OptimizationFailure:
    """Returned when all 3 iterations fail or constraints are infeasible."""
    run_id: uuid.UUID
    portfolio_id: uuid.UUID
    status: OptimizationStatus
    reason: str
    conflicts: list[dict]     # [{constraint: str, description: str}]
    suggestions: list[dict]   # [{description: str, suggested_value: ...}]
    iterations_attempted: int
    decision_log: list[DecisionLogEntry]
