"""Pydantic schemas for Phase 4 Risk Analytics API.

Response models for:
  GET /api/v1/portfolios/{id}/optimize/{run_id}/risk
  GET /api/v1/portfolios/{id}/optimize/{run_id}/stress-tests
  GET /api/v1/portfolios/{id}/optimize/{run_id}/monte-carlo
  GET /api/v1/portfolios/{id}/optimize/{run_id}/forecasts
  POST /api/v1/portfolios/{id}/optimize/{run_id}/analysis  (triggers all engines)
"""
from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


# ══════════════════════════════════════════════════════════════════════════
# REQUEST
# ══════════════════════════════════════════════════════════════════════════

class RunAnalysisRequest(BaseModel):
    """Request body for POST .../analysis — triggers Phase 4 engines."""

    model_config = ConfigDict(extra="forbid")

    horizon_years: int = Field(10, ge=1, le=30, description="Monte Carlo simulation horizon.")
    initial_value: str = Field("100000", description="Starting portfolio value (e.g., '100000').")
    target_value: str | None = Field(None, description="Goal target value for probability computation.")
    run_arima: bool = Field(True, description="Whether to run ARIMA forecasting (slow).")


# ══════════════════════════════════════════════════════════════════════════
# RISK ANALYTICS RESPONSE
# ══════════════════════════════════════════════════════════════════════════

class ReturnDistributionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mean: str
    std_dev: str
    skewness: str
    kurtosis: str
    min_return: str
    max_return: str


class RiskAnalyticsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    var_95_1d: str
    var_99_1d: str
    var_95_1m: str
    var_99_1m: str
    parametric_var_95_1d: str
    parametric_var_99_1d: str
    cvar_95: str
    cvar_99: str
    sharpe_ratio: str
    sortino_ratio: str
    calmar_ratio: str
    max_drawdown: str
    max_drawdown_duration_days: str | None
    annualized_return: str
    annualized_volatility: str
    beta_vs_benchmark: str | None
    benchmark_ticker: str | None
    return_distribution: ReturnDistributionResponse
    lookback_days: int


# ══════════════════════════════════════════════════════════════════════════
# STRESS TEST RESPONSE
# ══════════════════════════════════════════════════════════════════════════

class StressTestResultResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenario: str
    scenario_name: str
    scenario_start: str
    scenario_end: str
    portfolio_return: str
    benchmark_return: str | None
    max_drawdown: str
    recovery_days: int | None
    asset_returns: dict[str, str]


# ══════════════════════════════════════════════════════════════════════════
# MONTE CARLO RESPONSE
# ══════════════════════════════════════════════════════════════════════════

class PercentileBandResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    year: int
    p10: str
    p25: str
    p50: str
    p75: str
    p90: str


class MonteCarloResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    simulation_count: int
    horizon_years: int
    initial_value: str
    target_value: str | None
    goal_probability: str | None
    percentile_bands: list[PercentileBandResponse]
    terminal_wealth_mean: str
    terminal_wealth_median: str
    terminal_wealth_p10: str
    terminal_wealth_p90: str


# ══════════════════════════════════════════════════════════════════════════
# ARIMA FORECAST RESPONSE
# ══════════════════════════════════════════════════════════════════════════

class ForecastPointResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    forecast_date: date
    predicted_price: str
    lower_80: str
    upper_80: str
    lower_95: str
    upper_95: str


class ForecastResultResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    asset_id: uuid.UUID
    ticker: str
    arima_order: str   # e.g., "ARIMA(1,1,1)"
    is_stationary: bool
    adf_pvalue: str
    aic: str
    horizon_days: int
    points: list[ForecastPointResponse]


# ══════════════════════════════════════════════════════════════════════════
# COMBINED ANALYSIS RESPONSE
# ══════════════════════════════════════════════════════════════════════════

class RunAnalysisResponse(BaseModel):
    """Response envelope for POST .../analysis (triggers all 4 engines)."""
    model_config = ConfigDict(extra="forbid")
    run_id: uuid.UUID
    components_completed: list[str]
    risk: RiskAnalyticsResponse
    stress_tests: list[StressTestResultResponse]
    monte_carlo: MonteCarloResponse
    forecasts: list[ForecastResultResponse]


# ══════════════════════════════════════════════════════════════════════════
# DOMAIN → RESPONSE CONVERTERS
# ══════════════════════════════════════════════════════════════════════════

def risk_to_response(r) -> RiskAnalyticsResponse:
    """Convert RiskAnalyticsResult domain object or ORM to response schema."""
    # Handles both domain object (Decimal attrs) and ORM (str attrs)
    def _s(v) -> str:
        return str(v) if v is not None else "0"

    dist = r.return_distribution if hasattr(r, "return_distribution") else {}

    if isinstance(dist, dict):
        dist_resp = ReturnDistributionResponse(
            mean=dist.get("mean", "0"),
            std_dev=dist.get("std_dev", "0"),
            skewness=dist.get("skewness", "0"),
            kurtosis=dist.get("kurtosis", "0"),
            min_return=dist.get("min_return", "0"),
            max_return=dist.get("max_return", "0"),
        )
    else:
        dist_resp = ReturnDistributionResponse(
            mean=_s(dist.mean),
            std_dev=_s(dist.std_dev),
            skewness=_s(dist.skewness),
            kurtosis=_s(dist.kurtosis),
            min_return=_s(dist.min_return),
            max_return=_s(dist.max_return),
        )

    return RiskAnalyticsResponse(
        var_95_1d=_s(r.var_95_1d),
        var_99_1d=_s(r.var_99_1d),
        var_95_1m=_s(r.var_95_1m),
        var_99_1m=_s(r.var_99_1m),
        parametric_var_95_1d=_s(r.parametric_var_95_1d),
        parametric_var_99_1d=_s(r.parametric_var_99_1d),
        cvar_95=_s(r.cvar_95),
        cvar_99=_s(r.cvar_99),
        sharpe_ratio=_s(r.sharpe_ratio),
        sortino_ratio=_s(r.sortino_ratio),
        calmar_ratio=_s(r.calmar_ratio),
        max_drawdown=_s(r.max_drawdown),
        max_drawdown_duration_days=_s(r.max_drawdown_duration_days) if r.max_drawdown_duration_days else None,
        annualized_return=_s(r.annualized_return),
        annualized_volatility=_s(r.annualized_volatility),
        beta_vs_benchmark=_s(r.beta_vs_benchmark) if r.beta_vs_benchmark else None,
        benchmark_ticker=r.benchmark_ticker,
        return_distribution=dist_resp,
        lookback_days=r.lookback_days,
    )


def mc_to_response(mc) -> MonteCarloResponse:
    """Convert MonteCarloResult domain object or ORM to response schema."""
    def _s(v) -> str:
        return str(v) if v is not None else "0"

    bands_raw = mc.percentile_bands
    if isinstance(bands_raw, list) and bands_raw and isinstance(bands_raw[0], dict):
        bands = [
            PercentileBandResponse(
                year=b["year"], p10=b["p10"], p25=b["p25"], p50=b["p50"], p75=b["p75"], p90=b["p90"]
            )
            for b in bands_raw
        ]
    else:
        bands = [
            PercentileBandResponse(
                year=b.year, p10=_s(b.p10), p25=_s(b.p25), p50=_s(b.p50), p75=_s(b.p75), p90=_s(b.p90)
            )
            for b in bands_raw
        ]

    return MonteCarloResponse(
        simulation_count=mc.simulation_count,
        horizon_years=mc.horizon_years,
        initial_value=_s(mc.initial_value),
        target_value=_s(mc.target_value) if mc.target_value else None,
        goal_probability=_s(mc.goal_probability) if mc.goal_probability else None,
        percentile_bands=bands,
        terminal_wealth_mean=_s(mc.terminal_wealth_mean),
        terminal_wealth_median=_s(mc.terminal_wealth_median),
        terminal_wealth_p10=_s(mc.terminal_wealth_p10),
        terminal_wealth_p90=_s(mc.terminal_wealth_p90),
    )


def forecast_to_response(fc) -> ForecastResultResponse:
    """Convert ARIMAForecastResult domain object to response schema."""
    order = fc.arima_order
    order_str = f"ARIMA({order[0]},{order[1]},{order[2]})"
    return ForecastResultResponse(
        asset_id=fc.asset_id,
        ticker=fc.ticker,
        arima_order=order_str,
        is_stationary=fc.is_stationary,
        adf_pvalue=str(fc.adf_pvalue),
        aic=str(fc.aic),
        horizon_days=fc.horizon_days,
        points=[
            ForecastPointResponse(
                forecast_date=pt.forecast_date,
                predicted_price=str(pt.predicted_price),
                lower_80=str(pt.lower_80),
                upper_80=str(pt.upper_80),
                lower_95=str(pt.lower_95),
                upper_95=str(pt.upper_95),
            )
            for pt in fc.points
        ],
    )
