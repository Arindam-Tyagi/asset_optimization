"""Monte Carlo Engine — Correlated GBM via Cholesky decomposition.

Simulates N correlated asset paths under Geometric Brownian Motion (GBM).
Portfolio value is computed using the optimal weights at each rebalancing point.

Mathematical model:
  dS_i = μ_i * S_i * dt + σ_i * S_i * dW_i
  Cholesky: L = chol(Σ)   → correlated Brownian increments: dW = L × Z, Z ~ N(0,I)

Annual rebalancing assumption: portfolio is rebalanced to target weights once per year.
Goal probability: fraction of simulations where terminal wealth ≥ target_value.

Default: 10,000 simulations, 252 trading days/year.
All CPU work runs in asyncio.to_thread.
"""
from __future__ import annotations

import asyncio
from decimal import Decimal

import numpy as np
import numpy.typing as npt

from app.domain.risk.entities import MonteCarloResult, PercentileBand

FloatArray = npt.NDArray[np.float64]
TRADING_DAYS = 252
DEFAULT_SIMULATIONS = 10_000


class GBMMonteCarloEngine:
    """Correlated Geometric Brownian Motion Monte Carlo simulator.

    Supports:
      - Correlated asset paths via Cholesky decomposition of the covariance matrix
      - Annual rebalancing to target weights
      - Goal probability computation (P(terminal wealth ≥ target))
      - Annual percentile fan-chart data (p10, p25, p50, p75, p90)
    """

    async def simulate(
        self,
        mu: FloatArray,                     # shape (N,) annual expected returns
        cov: FloatArray,                    # shape (N, N) annual covariance matrix
        weights: FloatArray,                # shape (N,) portfolio weights
        initial_value: float,               # e.g., 100_000.0
        horizon_years: int,                 # simulation horizon in years
        target_value: float | None = None,  # goal target; None = no probability computed
        n_simulations: int = DEFAULT_SIMULATIONS,
        seed: int | None = None,
    ) -> MonteCarloResult:
        """Run Monte Carlo simulation in a thread pool.

        Args:
            mu: annualized expected returns per asset (from MVO/BL).
            cov: annualized covariance matrix.
            weights: portfolio allocation fractions.
            initial_value: starting portfolio value in currency units.
            horizon_years: simulation horizon.
            target_value: optional goal target for probability computation.
            n_simulations: number of Monte Carlo paths (default 10,000).
            seed: optional RNG seed for reproducibility.

        Returns:
            MonteCarloResult with percentile bands and terminal wealth statistics.
        """
        return await asyncio.to_thread(
            self._simulate_sync,
            mu, cov, weights, initial_value, horizon_years,
            target_value, n_simulations, seed,
        )

    def _simulate_sync(
        self,
        mu: FloatArray,
        cov: FloatArray,
        weights: FloatArray,
        initial_value: float,
        horizon_years: int,
        target_value: float | None,
        n_simulations: int,
        seed: int | None,
    ) -> MonteCarloResult:
        rng = np.random.default_rng(seed)
        n_assets = len(weights)
        steps_per_year = TRADING_DAYS
        total_steps = horizon_years * steps_per_year

        # ── Daily GBM parameters ──────────────────────────────────────────
        mu_d = mu / steps_per_year
        cov_d = cov / steps_per_year

        # ── Cholesky decomposition of daily covariance ────────────────────
        try:
            L = np.linalg.cholesky(cov_d + np.eye(n_assets) * 1e-8)
        except np.linalg.LinAlgError:
            # Fallback: use diagonal covariance if not positive definite
            L = np.diag(np.sqrt(np.diag(cov_d) + 1e-8))

        # ── Simulate paths ────────────────────────────────────────────────
        # portfolio_values: shape (n_simulations, horizon_years + 1)
        # Store annual snapshots only (rebalanced each year)
        annual_values = np.zeros((n_simulations, horizon_years + 1))
        annual_values[:, 0] = initial_value

        # Current asset values: shape (n_simulations, n_assets)
        asset_values = np.outer(np.ones(n_simulations), weights * initial_value)

        for year in range(horizon_years):
            # Simulate steps_per_year daily steps
            for _ in range(steps_per_year):
                # Z: (n_assets, n_simulations) standard normals
                Z = rng.standard_normal((n_assets, n_simulations))
                # Correlated increments: (n_assets, n_simulations)
                dW = L @ Z
                # GBM step: S_{t+1} = S_t * exp((μ - σ²/2)dt + σ√dt * dW)
                # Using approximation: multiplicative = exp((mu_d - 0.5*diag(cov_d)) + dW)
                drift = (mu_d - 0.5 * np.diag(cov_d)).reshape(-1, 1)
                asset_values = asset_values * np.exp((drift + dW).T)

            # Annual portfolio value = sum of asset values
            portfolio_values_year = asset_values.sum(axis=1)
            annual_values[:, year + 1] = portfolio_values_year

            # Annual rebalancing: redistribute to target weights
            asset_values = np.outer(portfolio_values_year, weights)

        # ── Compute percentile bands ──────────────────────────────────────
        terminal = annual_values[:, -1]
        percentile_bands = []
        for year_idx in range(horizon_years + 1):
            col = annual_values[:, year_idx]
            percentile_bands.append(PercentileBand(
                year=year_idx,
                p10=Decimal(str(round(float(np.percentile(col, 10)), 4))),
                p25=Decimal(str(round(float(np.percentile(col, 25)), 4))),
                p50=Decimal(str(round(float(np.percentile(col, 50)), 4))),
                p75=Decimal(str(round(float(np.percentile(col, 75)), 4))),
                p90=Decimal(str(round(float(np.percentile(col, 90)), 4))),
            ))

        # ── Goal probability ──────────────────────────────────────────────
        goal_prob: Decimal | None = None
        if target_value is not None and target_value > 0:
            goal_prob = Decimal(str(round(float((terminal >= target_value).mean()), 6)))

        return MonteCarloResult(
            simulation_count=n_simulations,
            horizon_years=horizon_years,
            initial_value=Decimal(str(round(initial_value, 4))),
            target_value=Decimal(str(round(target_value, 4))) if target_value else None,
            goal_probability=goal_prob,
            percentile_bands=percentile_bands,
            terminal_wealth_mean=Decimal(str(round(float(terminal.mean()), 4))),
            terminal_wealth_median=Decimal(str(round(float(np.percentile(terminal, 50)), 4))),
            terminal_wealth_p10=Decimal(str(round(float(np.percentile(terminal, 10)), 4))),
            terminal_wealth_p90=Decimal(str(round(float(np.percentile(terminal, 90)), 4))),
        )
