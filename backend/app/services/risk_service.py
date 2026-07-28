"""RiskService — orchestrates risk analytics, stress testing, Monte Carlo, and ARIMA.

Responsibilities:
1. Load portfolio positions + price history for the given optimization run.
2. Compute portfolio daily return series from weights and price matrix.
3. Run RiskAnalyticsEngine → RiskAnalyticsResult.
4. Run StressTestEngine (4 scenarios) → list[StressTestResult].
5. Run GBMMonteCarloEngine → MonteCarloResult.
6. Run ARIMAForecaster per asset → list[ARIMAForecastResult].
7. Persist all results to database and update OptimizationRun.components_completed.

This service is called directly by the router (synchronous Phase 4 mode).
Phase 6 will move this into a background ARQ task with SSE streaming.
"""
from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

import numpy as np
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.domain.risk.entities import (
    ARIMAForecastResult,
    MonteCarloResult,
    RiskAnalyticsResult,
    StressScenario,
    StressTestResult,
)
from app.infrastructure.database.models.forecasting import ForecastPointORM, ForecastResultORM
from app.infrastructure.database.models.monte_carlo import MonteCarloResultORM
from app.infrastructure.database.models.optimization import OptimizationResultORM, OptimizationRunORM
from app.infrastructure.database.models.risk import RiskAnalyticsResultORM, StressTestResultORM
from app.services.optimizer.mvo_engine import _ledoit_wolf_cov, _mean_historical_return
from app.services.risk.arima_forecaster import ARIMAForecaster, AssetPriceSeries
from app.services.risk.monte_carlo_engine import GBMMonteCarloEngine
from app.services.risk.risk_engine import RiskAnalyticsEngine
from app.services.risk.stress_engine import AssetPriceWindow, StressTestEngine


class RiskService:
    """Orchestrates the Phase 4 analytical engine suite.

    One instance per request. All state in local variables.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._risk_engine = RiskAnalyticsEngine()
        self._stress_engine = StressTestEngine()
        self._mc_engine = GBMMonteCarloEngine()
        self._arima = ARIMAForecaster()

    # ══════════════════════════════════════════════════════════════════════
    # PUBLIC: Run full Phase 4 analysis for an optimization run
    # ══════════════════════════════════════════════════════════════════════

    async def run_full_analysis(
        self,
        run_id: uuid.UUID,
        portfolio_id: uuid.UUID,
        user_id: uuid.UUID,
        horizon_years: int = 10,
        initial_value: float = 100_000.0,
        target_value: float | None = None,
        run_arima: bool = True,
    ) -> dict:
        """Run all Phase 4 engines for an optimization run.

        Args:
            run_id: the OptimizationRun to analyse.
            portfolio_id: portfolio ownership check.
            user_id: tenant isolation.
            horizon_years: Monte Carlo simulation horizon.
            initial_value: starting portfolio value for Monte Carlo.
            target_value: goal target for goal probability computation.
            run_arima: whether to run ARIMA (slow — set False for fast mode).

        Returns:
            dict with keys: risk, stress_tests, monte_carlo, forecasts.
        """
        # ── Load run and optimal weights ───────────────────────────────────
        run, opt_result = await self._load_run_and_result(run_id, portfolio_id, user_id)

        # ── Load price history for all assets in the result ───────────────
        asset_ids, tickers, weights_arr, price_matrix, dates, asset_price_windows = \
            await self._load_price_data(opt_result)

        # ── Build portfolio daily returns ─────────────────────────────────
        prices_pct = price_matrix.pct_change().dropna() if hasattr(price_matrix, "pct_change") else \
            np.diff(price_matrix, axis=0) / (price_matrix[:-1] + 1e-10)
        portfolio_returns = prices_pct @ weights_arr

        # ── 1. Risk Analytics ─────────────────────────────────────────────
        risk_result = await self._risk_engine.compute(
            portfolio_returns=portfolio_returns,
            risk_free_rate=float(opt_result.risk_free_rate or "0.04"),
            lookback_days=len(portfolio_returns),
        )
        await self._persist_risk(run_id, risk_result)

        # ── 2. Stress Tests ───────────────────────────────────────────────
        weights_dict = {t: float(w) for t, w in zip(tickers, weights_arr)}
        stress_results = await self._stress_engine.run_all(
            weights=weights_dict,
            asset_windows=asset_price_windows,
        )
        await self._persist_stress(run_id, stress_results)

        # ── 3. Monte Carlo ────────────────────────────────────────────────
        mu = _mean_historical_return(price_matrix)
        cov = _ledoit_wolf_cov(price_matrix)
        mc_result = await self._mc_engine.simulate(
            mu=mu,
            cov=cov,
            weights=weights_arr,
            initial_value=initial_value,
            horizon_years=horizon_years,
            target_value=target_value,
            n_simulations=10_000,
        )
        await self._persist_monte_carlo(run_id, mc_result, run.goal_id)

        # ── 4. ARIMA Forecasting ──────────────────────────────────────────
        forecasts: list[ARIMAForecastResult] = []
        if run_arima and asset_ids:
            series_list = [
                AssetPriceSeries(
                    asset_id=asset_ids[i],
                    ticker=tickers[i],
                    dates=dates,
                    prices=[float(price_matrix[t, i]) for t in range(len(dates))],
                )
                for i in range(len(asset_ids))
            ]
            forecasts = await self._arima.forecast_many(series_list)
            await self._persist_forecasts(run_id, forecasts)

        # ── Mark components complete ──────────────────────────────────────
        new_components = list(run.components_completed or [])
        for c in ["risk_analytics", "stress_test", "monte_carlo"]:
            if c not in new_components:
                new_components.append(c)
        if run_arima and "arima_forecasting" not in new_components:
            new_components.append("arima_forecasting")
        run.components_completed = new_components
        await self._session.commit()

        return {
            "risk": risk_result,
            "stress_tests": stress_results,
            "monte_carlo": mc_result,
            "forecasts": forecasts,
        }

    # ══════════════════════════════════════════════════════════════════════
    # GET methods for individual result types
    # ══════════════════════════════════════════════════════════════════════

    async def get_risk_result(self, run_id: uuid.UUID, user_id: uuid.UUID):
        """Fetch persisted RiskAnalyticsResultORM for a run."""
        result = await self._session.execute(
            select(RiskAnalyticsResultORM).where(
                RiskAnalyticsResultORM.optimization_run_id == run_id
            )
        )
        orm = result.scalar_one_or_none()
        if orm is None:
            raise NotFoundError("RiskAnalyticsResult", run_id)
        return orm

    async def get_monte_carlo_result(self, run_id: uuid.UUID, user_id: uuid.UUID):
        """Fetch persisted MonteCarloResultORM for a run."""
        result = await self._session.execute(
            select(MonteCarloResultORM).where(
                MonteCarloResultORM.optimization_run_id == run_id
            )
        )
        orm = result.scalar_one_or_none()
        if orm is None:
            raise NotFoundError("MonteCarloResult", run_id)
        return orm

    async def get_forecast_results(self, run_id: uuid.UUID, user_id: uuid.UUID):
        """Fetch persisted ForecastResultORM list for a run."""
        result = await self._session.execute(
            select(ForecastResultORM).where(
                ForecastResultORM.optimization_run_id == run_id
            )
        )
        return list(result.scalars().all())

    # ══════════════════════════════════════════════════════════════════════
    # PRIVATE: DB loaders
    # ══════════════════════════════════════════════════════════════════════

    async def _load_run_and_result(
        self, run_id: uuid.UUID, portfolio_id: uuid.UUID, user_id: uuid.UUID
    ) -> tuple[OptimizationRunORM, OptimizationResultORM]:
        from app.infrastructure.database.models.portfolio import PortfolioORM
        run_res = await self._session.execute(
            select(OptimizationRunORM)
            .join(PortfolioORM, OptimizationRunORM.portfolio_id == PortfolioORM.id)
            .where(
                OptimizationRunORM.id == run_id,
                OptimizationRunORM.portfolio_id == portfolio_id,
                PortfolioORM.user_id == user_id,
            )
        )
        run = run_res.scalar_one_or_none()
        if run is None:
            raise NotFoundError("OptimizationRun", run_id)

        opt_res = await self._session.execute(
            select(OptimizationResultORM).where(
                OptimizationResultORM.optimization_run_id == run_id
            )
        )
        opt_result = opt_res.scalar_one_or_none()
        if opt_result is None:
            raise NotFoundError("OptimizationResult", run_id)

        return run, opt_result

    async def _load_price_data(self, opt_result: OptimizationResultORM):
        """Load price matrix and build asset windows for the result's assets."""
        from app.infrastructure.database.models.assets import AssetORM
        from app.infrastructure.database.models.market_data import PriceHistoryORM
        from collections import defaultdict

        tickers = list(opt_result.optimal_weights.keys())

        price_rows = await self._session.execute(
            select(
                PriceHistoryORM.asset_id,
                PriceHistoryORM.date,
                PriceHistoryORM.close_price,
                AssetORM.ticker,
                AssetORM.sector,
            )
            .join(AssetORM, PriceHistoryORM.asset_id == AssetORM.id)
            .where(AssetORM.ticker.in_(tickers))
            .order_by(PriceHistoryORM.asset_id, PriceHistoryORM.date)
        )
        rows = price_rows.all()

        prices_by_ticker: dict[str, dict] = defaultdict(dict)
        sector_by_ticker: dict[str, str | None] = {}
        id_by_ticker: dict[str, uuid.UUID] = {}

        for row in rows:
            prices_by_ticker[row.ticker][row.date] = float(row.close_price)
            sector_by_ticker[row.ticker] = row.sector
            id_by_ticker[row.ticker] = row.asset_id

        if not prices_by_ticker:
            raise NotFoundError("PriceHistory", "no prices found")

        all_dates = sorted(
            set.intersection(*[set(d.keys()) for d in prices_by_ticker.values()])
        )[-252:]

        valid_tickers = [t for t in tickers if t in prices_by_ticker]
        weights_vec = np.array([float(opt_result.optimal_weights.get(t, "0")) for t in valid_tickers])
        w_sum = weights_vec.sum()
        if w_sum > 1e-6:
            weights_vec /= w_sum

        price_matrix = np.array([
            [prices_by_ticker[t][d] for t in valid_tickers]
            for d in all_dates
        ])

        asset_windows = {
            t: AssetPriceWindow(
                ticker=t,
                sector=sector_by_ticker.get(t),
                dates=all_dates,
                prices=[prices_by_ticker[t][d] for d in all_dates],
            )
            for t in valid_tickers
        }

        asset_ids = [id_by_ticker[t] for t in valid_tickers]
        return asset_ids, valid_tickers, weights_vec, price_matrix, all_dates, asset_windows

    # ══════════════════════════════════════════════════════════════════════
    # PRIVATE: Persistence helpers
    # ══════════════════════════════════════════════════════════════════════

    async def _persist_risk(self, run_id: uuid.UUID, r: RiskAnalyticsResult) -> None:
        self._session.add(RiskAnalyticsResultORM(
            id=uuid.uuid4(),
            optimization_run_id=run_id,
            var_95_1d=str(r.var_95_1d),
            var_99_1d=str(r.var_99_1d),
            var_95_1m=str(r.var_95_1m),
            var_99_1m=str(r.var_99_1m),
            parametric_var_95_1d=str(r.parametric_var_95_1d),
            parametric_var_99_1d=str(r.parametric_var_99_1d),
            cvar_95=str(r.cvar_95),
            cvar_99=str(r.cvar_99),
            sharpe_ratio=str(r.sharpe_ratio),
            sortino_ratio=str(r.sortino_ratio),
            calmar_ratio=str(r.calmar_ratio),
            max_drawdown=str(r.max_drawdown),
            max_drawdown_duration_days=str(r.max_drawdown_duration_days) if r.max_drawdown_duration_days else None,
            beta_vs_benchmark=str(r.beta_vs_benchmark) if r.beta_vs_benchmark else None,
            benchmark_ticker=r.benchmark_ticker,
            annualized_return=str(r.annualized_return),
            annualized_volatility=str(r.annualized_volatility),
            return_distribution={
                "mean": str(r.return_distribution.mean),
                "std_dev": str(r.return_distribution.std_dev),
                "skewness": str(r.return_distribution.skewness),
                "kurtosis": str(r.return_distribution.kurtosis),
                "min_return": str(r.return_distribution.min_return),
                "max_return": str(r.return_distribution.max_return),
            },
            lookback_days=r.lookback_days,
        ))

    async def _persist_stress(self, run_id: uuid.UUID, results: list[StressTestResult]) -> None:
        for r in results:
            self._session.add(StressTestResultORM(
                id=uuid.uuid4(),
                optimization_run_id=run_id,
                scenario_name=r.scenario_name,
                scenario_start=str(r.scenario_start),
                scenario_end=str(r.scenario_end),
                portfolio_return=str(r.portfolio_return),
                benchmark_return=str(r.benchmark_return) if r.benchmark_return else None,
                max_drawdown=str(r.max_drawdown),
                recovery_days=r.recovery_days,
                asset_returns={k: str(v) for k, v in r.asset_returns.items()},
            ))

    async def _persist_monte_carlo(
        self, run_id: uuid.UUID, mc: MonteCarloResult, goal_id: uuid.UUID | None
    ) -> None:
        self._session.add(MonteCarloResultORM(
            id=uuid.uuid4(),
            optimization_run_id=run_id,
            goal_id=goal_id,
            simulation_count=mc.simulation_count,
            horizon_years=mc.horizon_years,
            initial_value=str(mc.initial_value),
            target_value=str(mc.target_value) if mc.target_value else None,
            goal_probability=str(mc.goal_probability) if mc.goal_probability else None,
            percentile_bands=[
                {
                    "year": b.year,
                    "p10": str(b.p10), "p25": str(b.p25), "p50": str(b.p50),
                    "p75": str(b.p75), "p90": str(b.p90),
                }
                for b in mc.percentile_bands
            ],
            terminal_wealth_mean=str(mc.terminal_wealth_mean),
            terminal_wealth_median=str(mc.terminal_wealth_median),
            terminal_wealth_p10=str(mc.terminal_wealth_p10),
            terminal_wealth_p90=str(mc.terminal_wealth_p90),
        ))

    async def _persist_forecasts(
        self, run_id: uuid.UUID, forecasts: list[ARIMAForecastResult]
    ) -> None:
        for fc in forecasts:
            forecast_orm = ForecastResultORM(
                id=uuid.uuid4(),
                optimization_run_id=run_id,
                asset_id=fc.asset_id,
                arima_order_p=fc.arima_order[0],
                arima_order_d=fc.arima_order[1],
                arima_order_q=fc.arima_order[2],
                is_stationary=fc.is_stationary,
                adf_pvalue=str(fc.adf_pvalue),
                aic=str(fc.aic),
                horizon_days=fc.horizon_days,
            )
            self._session.add(forecast_orm)
            await self._session.flush()  # get forecast_orm.id
            for pt in fc.points:
                self._session.add(ForecastPointORM(
                    id=uuid.uuid4(),
                    forecast_result_id=forecast_orm.id,
                    forecast_date=pt.forecast_date,
                    predicted_price=str(pt.predicted_price),
                    lower_80=str(pt.lower_80),
                    upper_80=str(pt.upper_80),
                    lower_95=str(pt.lower_95),
                    upper_95=str(pt.upper_95),
                ))
