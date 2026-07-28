"""Risk analytics domain entities.

All financial values use Decimal. Floats are only used internally in numpy/scipy.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, UTC
from decimal import Decimal
from enum import Enum
from typing import Protocol, runtime_checkable


# ══════════════════════════════════════════════════════════════════════════
# ENUMS
# ══════════════════════════════════════════════════════════════════════════

class StressScenario(str, Enum):
    """Named historical stress scenarios for portfolio analysis."""
    GFC = "gfc"                     # Global Financial Crisis  Sep-2008 → Mar-2009
    DOT_COM = "dot_com"             # Dot-com Crash            Mar-2000 → Oct-2002
    COVID = "covid"                 # COVID Crash              Feb-2020 → Mar-2020
    BEAR_2022 = "bear_2022"         # 2022 Bear Market         Jan-2022 → Dec-2022


# ══════════════════════════════════════════════════════════════════════════
# RISK ANALYTICS RESULT
# ══════════════════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class ReturnDistribution:
    """Summary statistics of the portfolio's historical return distribution."""
    mean: Decimal
    std_dev: Decimal
    skewness: Decimal
    kurtosis: Decimal
    min_return: Decimal
    max_return: Decimal


@dataclass(frozen=True)
class RiskAnalyticsResult:
    """Complete risk metrics for a portfolio.

    All VaR and CVaR values are expressed as positive loss fractions.
    e.g., var_95_1d = 0.018 means a 1.8% 1-day loss at the 95th percentile.
    """
    # Historical VaR
    var_95_1d: Decimal
    var_99_1d: Decimal
    var_95_1m: Decimal
    var_99_1m: Decimal
    # Parametric (Gaussian) VaR
    parametric_var_95_1d: Decimal
    parametric_var_99_1d: Decimal
    # CVaR / Expected Shortfall
    cvar_95: Decimal
    cvar_99: Decimal
    # Performance ratios
    sharpe_ratio: Decimal
    sortino_ratio: Decimal
    calmar_ratio: Decimal
    max_drawdown: Decimal           # positive fraction (e.g., 0.35 = 35% drawdown)
    max_drawdown_duration_days: int | None
    # Annualised metrics
    annualized_return: Decimal
    annualized_volatility: Decimal
    # Beta vs benchmark
    beta_vs_benchmark: Decimal | None
    benchmark_ticker: str | None
    # Return distribution
    return_distribution: ReturnDistribution
    lookback_days: int


@dataclass(frozen=True)
class StressTestResult:
    """Result of one historical stress scenario applied to the portfolio."""
    scenario: StressScenario
    scenario_name: str
    scenario_start: date
    scenario_end: date
    portfolio_return: Decimal        # signed fraction; negative = loss
    benchmark_return: Decimal | None
    max_drawdown: Decimal
    recovery_days: int | None
    asset_returns: dict[str, Decimal]  # ticker → scenario return


# ══════════════════════════════════════════════════════════════════════════
# MONTE CARLO RESULT
# ══════════════════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class PercentileBand:
    """Annual wealth percentile snapshot for fan chart visualization."""
    year: int
    p10: Decimal    # 10th percentile portfolio value
    p25: Decimal
    p50: Decimal    # median
    p75: Decimal
    p90: Decimal    # 90th percentile portfolio value


@dataclass(frozen=True)
class MonteCarloResult:
    """Full Monte Carlo simulation output."""
    simulation_count: int
    horizon_years: int
    initial_value: Decimal
    target_value: Decimal | None
    goal_probability: Decimal | None   # fraction 0–1; None if no target_value
    percentile_bands: list[PercentileBand]
    terminal_wealth_mean: Decimal
    terminal_wealth_median: Decimal
    terminal_wealth_p10: Decimal
    terminal_wealth_p90: Decimal


# ══════════════════════════════════════════════════════════════════════════
# ARIMA FORECAST RESULT
# ══════════════════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class ForecastPoint:
    """Predicted price for a single future date with confidence intervals."""
    forecast_date: date
    predicted_price: Decimal
    lower_80: Decimal   # 80% CI lower bound
    upper_80: Decimal   # 80% CI upper bound
    lower_95: Decimal   # 95% CI lower bound
    upper_95: Decimal   # 95% CI upper bound


@dataclass(frozen=True)
class ARIMAForecastResult:
    """ARIMA forecast for a single asset."""
    asset_id: uuid.UUID
    ticker: str
    arima_order: tuple[int, int, int]   # (p, d, q)
    is_stationary: bool
    adf_pvalue: Decimal
    aic: Decimal
    horizon_days: int
    points: list[ForecastPoint]
