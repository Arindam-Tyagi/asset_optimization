"""Pydantic schemas for the Portfolio Optimizer API.

Request and response models for:
  POST /api/v1/portfolios/{id}/optimize
  GET  /api/v1/portfolios/{id}/optimize/{run_id}
  GET  /api/v1/portfolios/{id}/optimize  (list runs)
"""
from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


# ══════════════════════════════════════════════════════════════════════════
# HELPERS
# ══════════════════════════════════════════════════════════════════════════

def _validate_fraction(v: str | None, field_name: str) -> str | None:
    """Validate that a string encodes a Decimal fraction in [0, 1]."""
    if v is None:
        return None
    try:
        d = Decimal(v)
    except InvalidOperation:
        raise ValueError(f"{field_name} must be a valid decimal string.")
    if not (Decimal("0") <= d <= Decimal("1")):
        raise ValueError(f"{field_name} must be between 0 and 1.")
    return str(d)


def _validate_return(v: str | None, field_name: str) -> str | None:
    """Validate expected return (fraction, -1 to 5)."""
    if v is None:
        return None
    try:
        d = Decimal(v)
    except InvalidOperation:
        raise ValueError(f"{field_name} must be a valid decimal string.")
    if not (Decimal("-1") <= d <= Decimal("5")):
        raise ValueError(f"{field_name} must be between -1 and 5 (i.e., -100% to 500%).")
    return str(d)


# ══════════════════════════════════════════════════════════════════════════
# REQUEST SCHEMAS
# ══════════════════════════════════════════════════════════════════════════

class InvestorViewRequest(BaseModel):
    """A single Black-Litterman investor view submitted by the user."""

    model_config = ConfigDict(extra="forbid")

    asset_id: uuid.UUID
    view_type: Literal["absolute", "relative"]
    expected_return: str = Field(
        ...,
        description="Annual expected return as decimal fraction (e.g., '0.12' = 12% p.a.)",
    )
    confidence_level: str = Field(
        ...,
        description="Confidence in this view, 0.0 (none) to 1.0 (certainty). E.g., '0.75'",
    )
    reference_asset_id: uuid.UUID | None = Field(
        None,
        description="For relative views: the asset to outperform.",
    )

    @field_validator("expected_return")
    @classmethod
    def validate_return(cls, v: str) -> str:
        return _validate_return(v, "expected_return")  # type: ignore[return-value]

    @field_validator("confidence_level")
    @classmethod
    def validate_confidence(cls, v: str) -> str:
        return _validate_fraction(v, "confidence_level")  # type: ignore[return-value]


class OptimizeRequest(BaseModel):
    """Request body for POST /portfolios/{id}/optimize."""

    model_config = ConfigDict(extra="forbid")

    algorithm: Literal["mvo", "black_litterman"] = Field(
        "mvo",
        description="Optimization algorithm to use.",
    )
    objective: Literal["max_sharpe", "min_volatility", "max_return"] = Field(
        "max_sharpe",
        description="Portfolio objective function.",
    )
    asset_ids: list[uuid.UUID] = Field(
        ...,
        min_length=2,
        max_length=50,
        description="Universe of assets to consider in optimization. Min 2.",
    )
    lookback_days: int = Field(
        252,
        ge=30,
        le=1260,
        description="Number of trading days of price history to use (30–1260).",
    )
    # Optional overrides — if not provided, uses the portfolio ConstraintSet
    max_weight: str | None = Field(
        None,
        description="Override: max weight per asset (0–1 fraction).",
    )
    min_weight: str | None = Field(
        None,
        description="Override: min weight per asset (0–1 fraction).",
    )
    max_volatility: str | None = Field(
        None,
        description="Override: max annualized portfolio volatility (fraction).",
    )
    min_return: str | None = Field(
        None,
        description="Override: minimum annualized expected return (fraction).",
    )
    # Black-Litterman specific
    investor_views: list[InvestorViewRequest] = Field(
        default_factory=list,
        description="Investor views for Black-Litterman (required if algorithm='black_litterman').",
    )
    tau: str | None = Field(
        None,
        description="BL tau scalar (default 0.05). Higher = more weight on views.",
    )
    # Optional: link this run to a specific goal
    goal_id: uuid.UUID | None = None

    @field_validator("max_weight", "min_weight", "max_volatility", mode="before")
    @classmethod
    def validate_fractions(cls, v: str | None, info) -> str | None:
        return _validate_fraction(v, info.field_name)

    @field_validator("min_return", mode="before")
    @classmethod
    def validate_min_return(cls, v: str | None) -> str | None:
        return _validate_return(v, "min_return")

    @field_validator("tau", mode="before")
    @classmethod
    def validate_tau(cls, v: str | None) -> str | None:
        if v is None:
            return None
        try:
            d = Decimal(v)
        except InvalidOperation:
            raise ValueError("tau must be a valid decimal string.")
        if not (Decimal("0.001") <= d <= Decimal("1.0")):
            raise ValueError("tau must be between 0.001 and 1.0.")
        return str(d)


# ══════════════════════════════════════════════════════════════════════════
# RESPONSE SCHEMAS
# ══════════════════════════════════════════════════════════════════════════

class AssetAllocationResponse(BaseModel):
    """Optimal weight assignment for a single asset."""

    model_config = ConfigDict(extra="forbid")

    asset_id: uuid.UUID
    ticker: str
    optimal_weight: str    # Decimal fraction as string
    current_weight: str
    weight_delta: str      # positive = buy, negative = sell


class PortfolioMetricsResponse(BaseModel):
    """Risk/return metrics for a portfolio configuration."""

    model_config = ConfigDict(extra="forbid")

    expected_return: str      # annual fraction
    expected_volatility: str  # annual fraction
    sharpe_ratio: str
    cvar_95: str | None = None
    max_drawdown: str | None = None


class EfficientFrontierPointResponse(BaseModel):
    """One point on the efficient frontier."""

    model_config = ConfigDict(extra="forbid")

    target_return: str
    min_volatility: str
    sharpe_ratio: str


class DecisionLogEntryResponse(BaseModel):
    """One Decision Engine rule execution (for audit trail display)."""

    model_config = ConfigDict(extra="forbid")

    rule_id: str
    rule_name: str
    status: str
    triggered_by: str
    adjustment_reason: str
    timestamp: datetime


class OptimizationResultResponse(BaseModel):
    """Full response for a completed optimization run."""

    model_config = ConfigDict(extra="forbid")

    run_id: uuid.UUID
    portfolio_id: uuid.UUID
    algorithm: str
    objective: str
    status: str
    allocations: list[AssetAllocationResponse]
    optimal_metrics: PortfolioMetricsResponse
    current_metrics: PortfolioMetricsResponse | None
    iterations_used: int
    fallback_strategy_used: str | None
    risk_free_rate: str
    return_estimator_used: str
    covariance_estimator_used: str
    efficient_frontier: list[EfficientFrontierPointResponse] | None
    decision_log: list[DecisionLogEntryResponse]
    completed_at: datetime

    @classmethod
    def from_domain(cls, result: "OptimizationResult") -> "OptimizationResultResponse":  # noqa: F821
        from app.domain.optimizer.entities import OptimizationResult
        return cls(
            run_id=result.run_id,
            portfolio_id=result.portfolio_id,
            algorithm=result.algorithm.value,
            objective=result.objective.value,
            status=result.status.value,
            allocations=[
                AssetAllocationResponse(
                    asset_id=a.asset_id,
                    ticker=a.ticker,
                    optimal_weight=str(a.optimal_weight),
                    current_weight=str(a.current_weight),
                    weight_delta=str(a.weight_delta),
                )
                for a in result.allocations
            ],
            optimal_metrics=PortfolioMetricsResponse(
                expected_return=str(result.optimal_metrics.expected_return),
                expected_volatility=str(result.optimal_metrics.expected_volatility),
                sharpe_ratio=str(result.optimal_metrics.sharpe_ratio),
            ),
            current_metrics=PortfolioMetricsResponse(
                expected_return=str(result.current_metrics.expected_return),
                expected_volatility=str(result.current_metrics.expected_volatility),
                sharpe_ratio=str(result.current_metrics.sharpe_ratio),
            ) if result.current_metrics else None,
            iterations_used=result.iterations_used,
            fallback_strategy_used=result.fallback_strategy_used,
            risk_free_rate=str(result.risk_free_rate),
            return_estimator_used=result.return_estimator_used,
            covariance_estimator_used=result.covariance_estimator_used,
            efficient_frontier=[
                EfficientFrontierPointResponse(
                    target_return=str(p.target_return),
                    min_volatility=str(p.min_volatility),
                    sharpe_ratio=str(p.sharpe_ratio),
                )
                for p in result.efficient_frontier
            ] if result.efficient_frontier else None,
            decision_log=[
                DecisionLogEntryResponse(
                    rule_id=e.rule_id,
                    rule_name=e.rule_name,
                    status=e.status,
                    triggered_by=e.triggered_by,
                    adjustment_reason=e.adjustment_reason,
                    timestamp=e.timestamp,
                )
                for e in result.decision_log
            ],
            completed_at=result.completed_at,
        )


class OptimizationFailureResponse(BaseModel):
    """Response when optimization fails or is infeasible."""

    model_config = ConfigDict(extra="forbid")

    run_id: uuid.UUID
    portfolio_id: uuid.UUID
    status: str
    reason: str
    conflicts: list[dict]
    suggestions: list[dict]
    iterations_attempted: int


class OptimizationRunSummaryResponse(BaseModel):
    """Summary of a past optimization run (for list endpoint)."""

    model_config = ConfigDict(extra="forbid")

    run_id: uuid.UUID
    algorithm: str
    objective: str
    status: str
    iterations_used: int
    fallback_strategy_used: str | None
    created_at: datetime
    completed_at: datetime | None
