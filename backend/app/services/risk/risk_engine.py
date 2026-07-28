"""Risk Analytics Engine.

Computes:
  - Historical VaR (95%, 99%) at 1-day and 1-month horizons
  - Parametric (Gaussian) VaR (95%, 99%) at 1-day horizon
  - CVaR / Expected Shortfall (95%, 99%)
  - Max Drawdown + duration in days
  - Sharpe, Sortino, Calmar ratios
  - Annualized return and volatility
  - Beta vs benchmark (SPY or NIFTY)
  - Return distribution statistics

All scipy/numpy operations run in asyncio.to_thread (CPU-bound).
Results are converted to Decimal before returning.
"""
from __future__ import annotations

import asyncio
from decimal import Decimal, ROUND_HALF_UP

import numpy as np
import numpy.typing as npt
from scipy import stats  # type: ignore[import-untyped]

from app.domain.risk.entities import ReturnDistribution, RiskAnalyticsResult


FloatArray = npt.NDArray[np.float64]
TRADING_DAYS = 252
MONTHLY_DAYS = 21      # approximate trading days per month


def _d(f: float, places: int = 8) -> Decimal:
    """float → Decimal with ROUND_HALF_UP."""
    q = Decimal(10) ** -places
    return Decimal(str(f)).quantize(q, rounding=ROUND_HALF_UP)


class RiskAnalyticsEngine:
    """Computes the full suite of portfolio risk metrics.

    Usage:
        engine = RiskAnalyticsEngine()
        result = await engine.compute(
            portfolio_returns=...,          # shape (T,) daily returns
            risk_free_rate=0.04,
            benchmark_returns=...,          # shape (T,) or None
            benchmark_ticker="SPY",
        )
    """

    async def compute(
        self,
        portfolio_returns: FloatArray,
        risk_free_rate: float = 0.04,
        benchmark_returns: FloatArray | None = None,
        benchmark_ticker: str | None = None,
        lookback_days: int = TRADING_DAYS,
    ) -> RiskAnalyticsResult:
        """Run all risk computations in a thread pool.

        Args:
            portfolio_returns: shape (T,) array of daily portfolio returns (fractions).
            risk_free_rate: annual risk-free rate fraction.
            benchmark_returns: optional shape (T,) array of benchmark daily returns.
            benchmark_ticker: e.g., "SPY" or "^NSEI"
            lookback_days: number of days used (informational only).

        Returns:
            RiskAnalyticsResult domain object with all metrics as Decimal.
        """
        return await asyncio.to_thread(
            self._compute_sync,
            portfolio_returns,
            risk_free_rate,
            benchmark_returns,
            benchmark_ticker,
            lookback_days,
        )

    def _compute_sync(
        self,
        r: FloatArray,
        risk_free_rate: float,
        bench: FloatArray | None,
        bench_ticker: str | None,
        lookback_days: int,
    ) -> RiskAnalyticsResult:
        """CPU-bound risk computation (runs in thread)."""
        if len(r) < 2:
            raise ValueError("Need at least 2 return observations.")

        daily_rf = risk_free_rate / TRADING_DAYS
        excess = r - daily_rf

        # ── Historical VaR ────────────────────────────────────────────────
        var_95_1d = -float(np.percentile(r, 5))       # 5th pctile of returns
        var_99_1d = -float(np.percentile(r, 1))
        # Scale to 1-month: VaR_1m ≈ VaR_1d × √MONTHLY_DAYS (square-root-of-time)
        var_95_1m = var_95_1d * (MONTHLY_DAYS ** 0.5)
        var_99_1m = var_99_1d * (MONTHLY_DAYS ** 0.5)

        # ── Parametric (Gaussian) VaR ─────────────────────────────────────
        mu_d = float(r.mean())
        sigma_d = float(r.std(ddof=1))
        from scipy.stats import norm
        z_95 = norm.ppf(0.05)      # ≈ -1.645
        z_99 = norm.ppf(0.01)      # ≈ -2.326
        param_var_95 = -(mu_d + z_95 * sigma_d)
        param_var_99 = -(mu_d + z_99 * sigma_d)

        # ── CVaR (Expected Shortfall) ─────────────────────────────────────
        # Mean of losses beyond VaR threshold
        tail_95 = r[r <= np.percentile(r, 5)]
        tail_99 = r[r <= np.percentile(r, 1)]
        cvar_95 = -float(tail_95.mean()) if len(tail_95) > 0 else var_95_1d
        cvar_99 = -float(tail_99.mean()) if len(tail_99) > 0 else var_99_1d

        # ── Annualized metrics ────────────────────────────────────────────
        ann_return = float(r.mean()) * TRADING_DAYS
        ann_vol = float(r.std(ddof=1)) * (TRADING_DAYS ** 0.5)
        ann_rf = risk_free_rate

        # ── Max Drawdown ──────────────────────────────────────────────────
        cumulative = np.cumprod(1 + r)
        running_max = np.maximum.accumulate(cumulative)
        drawdowns = (running_max - cumulative) / running_max
        max_dd = float(drawdowns.max())
        dd_duration = self._max_drawdown_duration(drawdowns)

        # ── Sharpe ratio ──────────────────────────────────────────────────
        sharpe = (ann_return - ann_rf) / (ann_vol + 1e-12)

        # ── Sortino ratio (uses downside deviation) ───────────────────────
        downside = r[r < daily_rf]
        if len(downside) > 0:
            downside_std = float(np.sqrt(np.mean((downside - daily_rf) ** 2))) * (TRADING_DAYS ** 0.5)
        else:
            downside_std = 1e-12
        sortino = (ann_return - ann_rf) / (downside_std + 1e-12)

        # ── Calmar ratio ──────────────────────────────────────────────────
        calmar = ann_return / (max_dd + 1e-12)

        # ── Beta vs benchmark ─────────────────────────────────────────────
        beta = None
        if bench is not None and len(bench) == len(r):
            cov_matrix = np.cov(r, bench)
            beta = cov_matrix[0, 1] / (cov_matrix[1, 1] + 1e-12)

        # ── Return distribution ───────────────────────────────────────────
        skew = float(stats.skew(r))
        kurt = float(stats.kurtosis(r))  # excess kurtosis
        dist = ReturnDistribution(
            mean=_d(ann_return),
            std_dev=_d(ann_vol),
            skewness=_d(skew, places=6),
            kurtosis=_d(kurt, places=6),
            min_return=_d(float(r.min())),
            max_return=_d(float(r.max())),
        )

        return RiskAnalyticsResult(
            var_95_1d=_d(max(var_95_1d, 0.0)),
            var_99_1d=_d(max(var_99_1d, 0.0)),
            var_95_1m=_d(max(var_95_1m, 0.0)),
            var_99_1m=_d(max(var_99_1m, 0.0)),
            parametric_var_95_1d=_d(max(param_var_95, 0.0)),
            parametric_var_99_1d=_d(max(param_var_99, 0.0)),
            cvar_95=_d(max(cvar_95, 0.0)),
            cvar_99=_d(max(cvar_99, 0.0)),
            sharpe_ratio=_d(sharpe, places=6),
            sortino_ratio=_d(sortino, places=6),
            calmar_ratio=_d(calmar, places=6),
            max_drawdown=_d(max_dd),
            max_drawdown_duration_days=dd_duration,
            annualized_return=_d(ann_return),
            annualized_volatility=_d(ann_vol),
            beta_vs_benchmark=_d(beta) if beta is not None else None,
            benchmark_ticker=bench_ticker,
            return_distribution=dist,
            lookback_days=lookback_days,
        )

    @staticmethod
    def _max_drawdown_duration(drawdowns: FloatArray) -> int | None:
        """Find the longest consecutive drawdown period in trading days."""
        in_dd = drawdowns > 1e-6
        if not in_dd.any():
            return None
        max_duration = 0
        current = 0
        for flag in in_dd:
            if flag:
                current += 1
                max_duration = max(max_duration, current)
            else:
                current = 0
        return max_duration if max_duration > 0 else None
