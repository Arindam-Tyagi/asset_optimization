"""Stress Test Engine.

Applies 4 historical crisis scenarios to a portfolio's optimal weights.

Scenarios:
  GFC:       Sep-2008 → Mar-2009   (Global Financial Crisis)
  DOT_COM:   Mar-2000 → Oct-2002   (Dot-com Crash)
  COVID:     Feb-2020 → Mar-2020   (COVID Crash — rapid drawdown)
  BEAR_2022: Jan-2022 → Dec-2022   (2022 Rate-Hike Bear Market)

For each scenario:
  1. Filter the price matrix to the scenario date range.
  2. Compute per-asset log return over the scenario period.
  3. Compute portfolio-weighted return.
  4. Compute max drawdown within the scenario.
  5. For assets with no price data in a scenario (e.g., asset listed after 2009),
     substitute the median return of assets in the same sector.

All CPU-bound work runs in asyncio.to_thread.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

import numpy as np
import numpy.typing as npt

from app.domain.risk.entities import StressScenario, StressTestResult

FloatArray = npt.NDArray[np.float64]

# Scenario definitions: (start_date, end_date, human_name)
SCENARIO_DEFINITIONS: dict[StressScenario, tuple[date, date, str]] = {
    StressScenario.GFC: (
        date(2008, 9, 1), date(2009, 3, 31), "Global Financial Crisis (Sep 2008 – Mar 2009)"
    ),
    StressScenario.DOT_COM: (
        date(2000, 3, 1), date(2002, 10, 31), "Dot-com Crash (Mar 2000 – Oct 2002)"
    ),
    StressScenario.COVID: (
        date(2020, 2, 1), date(2020, 3, 31), "COVID-19 Crash (Feb – Mar 2020)"
    ),
    StressScenario.BEAR_2022: (
        date(2022, 1, 1), date(2022, 12, 31), "2022 Bear Market (Jan – Dec 2022)"
    ),
}

# Sector-average shocks applied when an asset has no data in a scenario period.
# Values are approximate sector returns for each scenario (fractions).
SECTOR_FALLBACK: dict[str, dict[StressScenario, float]] = {
    "technology":    {StressScenario.GFC: -0.52, StressScenario.DOT_COM: -0.82, StressScenario.COVID: -0.18, StressScenario.BEAR_2022: -0.38},
    "financials":    {StressScenario.GFC: -0.65, StressScenario.DOT_COM: -0.25, StressScenario.COVID: -0.30, StressScenario.BEAR_2022: -0.15},
    "healthcare":    {StressScenario.GFC: -0.20, StressScenario.DOT_COM: -0.20, StressScenario.COVID: -0.05, StressScenario.BEAR_2022: -0.05},
    "energy":        {StressScenario.GFC: -0.50, StressScenario.DOT_COM: -0.15, StressScenario.COVID: -0.42, StressScenario.BEAR_2022:  0.58},
    "consumer":      {StressScenario.GFC: -0.35, StressScenario.DOT_COM: -0.25, StressScenario.COVID: -0.15, StressScenario.BEAR_2022: -0.20},
    "utilities":     {StressScenario.GFC: -0.30, StressScenario.DOT_COM: -0.15, StressScenario.COVID: -0.08, StressScenario.BEAR_2022: -0.05},
    "materials":     {StressScenario.GFC: -0.45, StressScenario.DOT_COM: -0.20, StressScenario.COVID: -0.20, StressScenario.BEAR_2022: -0.12},
    "real_estate":   {StressScenario.GFC: -0.68, StressScenario.DOT_COM: -0.10, StressScenario.COVID: -0.25, StressScenario.BEAR_2022: -0.28},
    "bond":          {StressScenario.GFC:  0.08, StressScenario.DOT_COM:  0.15, StressScenario.COVID:  0.03, StressScenario.BEAR_2022: -0.18},
    "equity":        {StressScenario.GFC: -0.48, StressScenario.DOT_COM: -0.45, StressScenario.COVID: -0.20, StressScenario.BEAR_2022: -0.20},
    "default":       {StressScenario.GFC: -0.40, StressScenario.DOT_COM: -0.35, StressScenario.COVID: -0.18, StressScenario.BEAR_2022: -0.18},
}

# SPY approximate scenario returns (for benchmark comparison)
SPY_SCENARIO_RETURNS: dict[StressScenario, float] = {
    StressScenario.GFC: -0.51,
    StressScenario.DOT_COM: -0.49,
    StressScenario.COVID: -0.34,
    StressScenario.BEAR_2022: -0.19,
}


@dataclass
class AssetPriceWindow:
    """Price data for a single asset over the scenario window."""
    ticker: str
    sector: str | None
    dates: list[date]
    prices: list[float]


class StressTestEngine:
    """Applies historical stress scenarios to a portfolio.

    Each scenario produces a StressTestResult containing the
    portfolio return, benchmark return, max drawdown, and
    per-asset returns for the scenario period.
    """

    async def run_all(
        self,
        weights: dict[str, float],          # ticker → weight fraction
        asset_windows: dict[str, AssetPriceWindow],  # ticker → price window
        scenarios: list[StressScenario] | None = None,
    ) -> list[StressTestResult]:
        """Run all 4 scenarios (or a subset) in a thread pool.

        Args:
            weights: optimal portfolio weights (fractions, sum ≈ 1.0).
            asset_windows: per-asset OHLCV data covering scenario periods.
            scenarios: subset of scenarios to run; None = all 4.

        Returns:
            List of StressTestResult, one per scenario.
        """
        target_scenarios = scenarios or list(SCENARIO_DEFINITIONS.keys())
        return await asyncio.to_thread(
            self._run_all_sync, weights, asset_windows, target_scenarios
        )

    def _run_all_sync(
        self,
        weights: dict[str, float],
        asset_windows: dict[str, AssetPriceWindow],
        scenarios: list[StressScenario],
    ) -> list[StressTestResult]:
        return [
            self._run_scenario(scenario, weights, asset_windows)
            for scenario in scenarios
        ]

    def _run_scenario(
        self,
        scenario: StressScenario,
        weights: dict[str, float],
        asset_windows: dict[str, AssetPriceWindow],
    ) -> StressTestResult:
        start_dt, end_dt, scenario_name = SCENARIO_DEFINITIONS[scenario]

        asset_returns: dict[str, Decimal] = {}
        portfolio_return: float = 0.0

        for ticker, weight in weights.items():
            window = asset_windows.get(ticker)
            if window and len(window.dates) >= 2:
                # Filter to scenario window
                scenario_prices = [
                    p for d, p in zip(window.dates, window.prices)
                    if start_dt <= d <= end_dt
                ]
                if len(scenario_prices) >= 2:
                    asset_ret = (scenario_prices[-1] - scenario_prices[0]) / scenario_prices[0]
                else:
                    # Fallback: sector average
                    sector = (window.sector or "default").lower()
                    fallback_map = SECTOR_FALLBACK.get(sector, SECTOR_FALLBACK["default"])
                    asset_ret = fallback_map.get(scenario, -0.20)
            else:
                # No data at all — use default sector shock
                fallback_map = SECTOR_FALLBACK["default"]
                asset_ret = fallback_map.get(scenario, -0.20)

            asset_returns[ticker] = Decimal(str(round(asset_ret, 8)))
            portfolio_return += weight * asset_ret

        # Max drawdown within the scenario using portfolio time series
        scenario_dd = self._scenario_max_drawdown(weights, asset_windows, start_dt, end_dt)

        return StressTestResult(
            scenario=scenario,
            scenario_name=scenario_name,
            scenario_start=start_dt,
            scenario_end=end_dt,
            portfolio_return=Decimal(str(round(portfolio_return, 8))),
            benchmark_return=Decimal(str(SPY_SCENARIO_RETURNS.get(scenario, 0.0))),
            max_drawdown=Decimal(str(round(scenario_dd, 8))),
            recovery_days=None,     # Phase 6 will add full recovery computation
            asset_returns=asset_returns,
        )

    def _scenario_max_drawdown(
        self,
        weights: dict[str, float],
        asset_windows: dict[str, AssetPriceWindow],
        start_dt: date,
        end_dt: date,
    ) -> float:
        """Compute portfolio max drawdown within the scenario date range."""
        # Build a daily portfolio value series
        all_dates: set[date] = set()
        for ticker, window in asset_windows.items():
            if ticker in weights:
                for d in window.dates:
                    if start_dt <= d <= end_dt:
                        all_dates.add(d)
        sorted_dates = sorted(all_dates)
        if len(sorted_dates) < 2:
            return 0.0

        portfolio_values = []
        for d in sorted_dates:
            pv = 0.0
            for ticker, weight in weights.items():
                window = asset_windows.get(ticker)
                if window:
                    price_map = dict(zip(window.dates, window.prices))
                    if d in price_map:
                        pv += weight * price_map[d]
            portfolio_values.append(pv)

        if not portfolio_values or portfolio_values[0] == 0:
            return 0.0

        arr = np.array(portfolio_values)
        running_max = np.maximum.accumulate(arr)
        drawdowns = (running_max - arr) / (running_max + 1e-10)
        return float(drawdowns.max())
