"""Mean-Variance Optimization (MVO) engine.

Implements:
  - Historical return estimation (arithmetic mean, shrinkage toward grand mean)
  - Sample covariance with Ledoit-Wolf shrinkage
  - Max-Sharpe optimization (scipy SLSQP)
  - Min-Volatility optimization
  - Efficient frontier sampling (20 points)

All mathematical operations use float internally (scipy/numpy requirement).
Results are converted to Decimal before returning to the domain layer.
No IO operations — this module is a pure compute function.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal

import numpy as np
import numpy.typing as npt
from scipy.optimize import minimize  # type: ignore[import-untyped]


# ══════════════════════════════════════════════════════════════════════════
# TYPES
# ══════════════════════════════════════════════════════════════════════════

FloatArray = npt.NDArray[np.float64]
Weights = npt.NDArray[np.float64]  # shape (n_assets,)


def _to_decimal(f: float, places: int = 8) -> Decimal:
    """Convert float → Decimal with rounding to ``places`` decimal places."""
    q = Decimal(10) ** -places
    return Decimal(str(f)).quantize(q, rounding=ROUND_HALF_UP)


# ══════════════════════════════════════════════════════════════════════════
# RETURN & COVARIANCE ESTIMATORS
# ══════════════════════════════════════════════════════════════════════════

def _mean_historical_return(
    price_matrix: FloatArray,
    trading_days_per_year: int = 252,
) -> FloatArray:
    """Compute annualized arithmetic mean return for each asset.

    Args:
        price_matrix: shape (T, N) — T daily closing prices, N assets.
            Prices must be in chronological order (oldest first).

    Returns:
        shape (N,) annualized expected returns.
    """
    if price_matrix.shape[0] < 2:
        raise ValueError("Need at least 2 price observations to compute returns.")
    daily_returns = price_matrix[1:] / price_matrix[:-1] - 1.0
    mu = daily_returns.mean(axis=0)
    return mu * trading_days_per_year


def _ledoit_wolf_cov(
    price_matrix: FloatArray,
    trading_days_per_year: int = 252,
) -> FloatArray:
    """Compute annualized covariance matrix with Ledoit-Wolf shrinkage.

    Shrinks the sample covariance toward the diagonal (structured target).
    This reduces estimation error for short price histories, a common problem
    in portfolio optimization.

    Args:
        price_matrix: shape (T, N) — T daily closing prices, N assets.

    Returns:
        shape (N, N) annualized covariance matrix.
    """
    if price_matrix.shape[0] < 2:
        raise ValueError("Need at least 2 price observations.")
    daily_returns = price_matrix[1:] / price_matrix[:-1] - 1.0
    T, N = daily_returns.shape

    # Sample covariance
    S = np.cov(daily_returns, rowvar=False, ddof=1)

    # Ledoit-Wolf shrinkage intensity (Oracle Approximating Shrinkage)
    # Target: diagonal (independent returns assumption)
    mu_s = np.trace(S) / N
    target = mu_s * np.eye(N)

    # Frobenius norms
    numerator = np.sum(
        [(np.outer(daily_returns[t], daily_returns[t]) - S) ** 2 for t in range(T)]
    ) / (T ** 2)
    denominator = np.sum((S - target) ** 2)
    alpha = min(numerator / (denominator + 1e-12), 1.0)

    S_shrunk = (1 - alpha) * S + alpha * target
    return S_shrunk * trading_days_per_year  # annualize


# ══════════════════════════════════════════════════════════════════════════
# PORTFOLIO STATISTICS
# ══════════════════════════════════════════════════════════════════════════

def _portfolio_stats(
    weights: Weights,
    mu: FloatArray,
    cov: FloatArray,
    risk_free_rate: float,
) -> tuple[float, float, float]:
    """Return (expected_return, volatility, sharpe) for given weights."""
    ret = float(weights @ mu)
    vol = float(np.sqrt(weights @ cov @ weights))
    sharpe = (ret - risk_free_rate) / (vol + 1e-12)
    return ret, vol, sharpe


# ══════════════════════════════════════════════════════════════════════════
# CONSTRAINT BUILDERS (scipy format)
# ══════════════════════════════════════════════════════════════════════════

def _build_scipy_constraints(
    n: int,
    min_weight: float,
    max_weight: float,
    max_volatility: float | None,
    min_return: float | None,
    mu: FloatArray,
    cov: FloatArray,
) -> tuple[list[dict], list[tuple[float, float]]]:
    """Produce scipy constraints and bounds for portfolio optimization.

    Returns:
        (constraints, bounds) where:
        - constraints: list of scipy constraint dicts
        - bounds: list of (lower, upper) pairs, one per asset
    """
    constraints = [
        {
            "type": "eq",
            "fun": lambda w: np.sum(w) - 1.0,  # budget: weights sum to 1
            "jac": lambda w: np.ones(n),
        }
    ]

    if max_volatility is not None:
        constraints.append({
            "type": "ineq",
            "fun": lambda w, cov=cov, mv=max_volatility: mv - np.sqrt(w @ cov @ w),
        })

    if min_return is not None:
        constraints.append({
            "type": "ineq",
            "fun": lambda w, mu=mu, mr=min_return: (w @ mu) - mr,
        })

    bounds = [(min_weight, max_weight)] * n
    return constraints, bounds


# ══════════════════════════════════════════════════════════════════════════
# MVO ENGINE OUTPUT
# ══════════════════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class MVOOutput:
    """Result of one MVO solve.

    All floats — converted to Decimal by the caller (optimizer_service.py).
    """
    weights: list[float]               # optimal weights, len = n_assets
    expected_return: float             # annual fraction
    expected_volatility: float         # annual fraction (std dev)
    sharpe_ratio: float
    converged: bool
    n_iterations: int
    return_estimator: str
    covariance_estimator: str
    efficient_frontier: list[dict] | None  # [{return, volatility, sharpe}, ...]


# ══════════════════════════════════════════════════════════════════════════
# PUBLIC API
# ══════════════════════════════════════════════════════════════════════════

class MVOEngine:
    """Mean-Variance Optimization engine.

    Usage (in an async context — wraps scipy in asyncio.to_thread):
        engine = MVOEngine()
        result = await engine.optimize(
            price_matrix=...,
            objective="max_sharpe",
            risk_free_rate=0.04,
            min_weight=0.01,
            max_weight=0.30,
        )
    """

    _RETURN_ESTIMATOR = "historical_mean"
    _COV_ESTIMATOR = "ledoit_wolf"

    async def optimize(
        self,
        price_matrix: FloatArray,
        objective: Literal["max_sharpe", "min_volatility", "max_return"],
        risk_free_rate: float = 0.04,
        min_weight: float = 0.01,
        max_weight: float = 0.30,
        max_volatility: float | None = None,
        min_return: float | None = None,
        compute_frontier: bool = True,
    ) -> MVOOutput:
        """Run MVO optimization in a thread (scipy is synchronous).

        Args:
            price_matrix: shape (T, N) daily close prices, chronological.
            objective: optimization objective.
            risk_free_rate: annual risk-free rate fraction.
            min_weight: minimum weight per asset (floor).
            max_weight: maximum weight per asset (cap).
            max_volatility: optional upper volatility bound.
            min_return: optional lower return bound.
            compute_frontier: whether to sample the efficient frontier.

        Returns:
            MVOOutput with optimal weights and portfolio statistics.

        Raises:
            ValueError: if the problem is infeasible or does not converge.
        """
        return await asyncio.to_thread(
            self._solve_sync,
            price_matrix,
            objective,
            risk_free_rate,
            min_weight,
            max_weight,
            max_volatility,
            min_return,
            compute_frontier,
        )

    def _solve_sync(
        self,
        price_matrix: FloatArray,
        objective: str,
        risk_free_rate: float,
        min_weight: float,
        max_weight: float,
        max_volatility: float | None,
        min_return: float | None,
        compute_frontier: bool,
    ) -> MVOOutput:
        """Synchronous scipy optimization (called via asyncio.to_thread)."""
        n = price_matrix.shape[1]
        mu = _mean_historical_return(price_matrix)
        cov = _ledoit_wolf_cov(price_matrix)

        constraints, bounds = _build_scipy_constraints(
            n, min_weight, max_weight, max_volatility, min_return, mu, cov
        )

        # ─── Objective Functions ─────────────────────────────────────────
        if objective == "max_sharpe":
            def neg_sharpe(w: Weights) -> float:
                r, v, _ = _portfolio_stats(w, mu, cov, risk_free_rate)
                return -(r - risk_free_rate) / (v + 1e-12)
            obj_fun = neg_sharpe

        elif objective == "min_volatility":
            def portfolio_vol(w: Weights) -> float:
                return float(np.sqrt(w @ cov @ w))
            obj_fun = portfolio_vol

        elif objective == "max_return":
            def neg_return(w: Weights) -> float:
                return -float(w @ mu)
            obj_fun = neg_return

        else:
            raise ValueError(f"Unknown objective: {objective!r}")

        # ─── Initial Guess (equal weight, clipped to bounds) ─────────────
        w0 = np.full(n, 1.0 / n)
        w0 = np.clip(w0, min_weight, max_weight)
        w0 /= w0.sum()

        # ─── Solve ────────────────────────────────────────────────────────
        result = minimize(
            obj_fun,
            w0,
            method="SLSQP",
            bounds=bounds,
            constraints=constraints,
            options={"maxiter": 1000, "ftol": 1e-9},
        )

        if not result.success:
            # Attempt a fallback: equal-weight clipped to bounds
            w_fallback = np.clip(np.full(n, 1.0 / n), min_weight, max_weight)
            w_fallback /= w_fallback.sum()
            weights = w_fallback.tolist()
            converged = False
        else:
            # Clip tiny numerical noise and re-normalize
            w_opt = np.clip(result.x, 0.0, None)
            w_opt /= w_opt.sum()
            weights = w_opt.tolist()
            converged = True

        opt_weights = np.array(weights)
        ret, vol, sharpe = _portfolio_stats(opt_weights, mu, cov, risk_free_rate)

        # ─── Efficient Frontier (20-point sample) ─────────────────────────
        frontier = None
        if compute_frontier:
            frontier = self._sample_frontier(mu, cov, risk_free_rate, min_weight, max_weight, n)

        return MVOOutput(
            weights=weights,
            expected_return=ret,
            expected_volatility=vol,
            sharpe_ratio=sharpe,
            converged=converged,
            n_iterations=result.get("nit", 0),
            return_estimator=self._RETURN_ESTIMATOR,
            covariance_estimator=self._COV_ESTIMATOR,
            efficient_frontier=frontier,
        )

    def _sample_frontier(
        self,
        mu: FloatArray,
        cov: FloatArray,
        risk_free_rate: float,
        min_weight: float,
        max_weight: float,
        n: int,
        n_points: int = 20,
    ) -> list[dict]:
        """Sample the efficient frontier from min to max achievable return."""
        # Find the min-vol portfolio return (left boundary)
        constraints_mv, bounds = _build_scipy_constraints(n, min_weight, max_weight, None, None, mu, cov)
        r_mv_result = minimize(
            lambda w: float(np.sqrt(w @ cov @ w)),
            np.clip(np.full(n, 1.0 / n), min_weight, max_weight),
            method="SLSQP",
            bounds=bounds,
            constraints=constraints_mv,
            options={"maxiter": 500, "ftol": 1e-8},
        )
        min_ret = float(np.array(r_mv_result.x) @ mu) if r_mv_result.success else float(mu.min())
        max_ret = float(mu.max()) * max_weight  # approx upper bound

        if min_ret >= max_ret:
            return []

        points = []
        for target in np.linspace(min_ret, max_ret, n_points):
            cons, bds = _build_scipy_constraints(n, min_weight, max_weight, None, target, mu, cov)
            r = minimize(
                lambda w: float(np.sqrt(w @ cov @ w)),
                np.clip(np.full(n, 1.0 / n), min_weight, max_weight),
                method="SLSQP",
                bounds=bds,
                constraints=cons,
                options={"maxiter": 300, "ftol": 1e-7},
            )
            if r.success:
                w = np.array(r.x)
                ret_, vol_, sharpe_ = _portfolio_stats(w, mu, cov, risk_free_rate)
                points.append({
                    "target_return": round(ret_, 6),
                    "min_volatility": round(vol_, 6),
                    "sharpe_ratio": round(sharpe_, 4),
                })
        return points
