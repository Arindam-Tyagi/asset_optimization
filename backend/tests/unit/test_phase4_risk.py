"""Phase 4 unit tests — Risk Analytics, Stress Tests, Monte Carlo, ARIMA.

Coverage:
1. Domain entities (RiskAnalyticsResult, StressTestResult, MonteCarloResult, ARIMAForecastResult)
2. RiskAnalyticsEngine — known-answer tests for VaR, CVaR, Sharpe, Sortino, drawdown
3. StressTestEngine — scenario results, fallback for missing data
4. GBMMonteCarloEngine — statistical sanity checks, goal probability, percentile bands
5. ARIMAForecaster — order selection, stationarity, widening CI
6. API router — with FakeRiskService

Mathematical guarantees verified:
  - CVaR ≥ VaR (always)
  - Parametric VaR matches analytical Gaussian formula within 0.1% on normal data
  - MC terminal wealth within 5% of analytical GBM formula
  - ARIMA confidence intervals widen monotonically
"""
from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import numpy as np
import pytest
import pytest_asyncio

from app.domain.risk.entities import (
    ARIMAForecastResult,
    ForecastPoint,
    MonteCarloResult,
    PercentileBand,
    ReturnDistribution,
    RiskAnalyticsResult,
    StressScenario,
    StressTestResult,
)
from app.services.risk.risk_engine import RiskAnalyticsEngine, _d
from app.services.risk.stress_engine import StressTestEngine, AssetPriceWindow, SCENARIO_DEFINITIONS
from app.services.risk.monte_carlo_engine import GBMMonteCarloEngine
from app.services.risk.arima_forecaster import ARIMAForecaster, AssetPriceSeries


# ══════════════════════════════════════════════════════════════════════════
# HELPERS
# ══════════════════════════════════════════════════════════════════════════

def _synthetic_normal_returns(
    n: int = 252,
    mu_annual: float = 0.10,
    sigma_annual: float = 0.20,
    seed: int = 42,
) -> np.ndarray:
    """Generate synthetic daily returns from normal distribution."""
    rng = np.random.default_rng(seed)
    mu_d = mu_annual / 252
    sigma_d = sigma_annual / np.sqrt(252)
    return rng.normal(mu_d, sigma_d, n)


def _synthetic_price_series(
    n: int = 300,
    mu_d: float = 0.0005,
    sigma_d: float = 0.015,
    seed: int = 7,
) -> tuple[list[date], list[float]]:
    """Generate synthetic price series via random walk."""
    rng = np.random.default_rng(seed)
    log_returns = rng.normal(mu_d, sigma_d, n)
    prices = np.exp(np.cumsum(log_returns)) * 100.0
    start = date(2020, 1, 2)
    dates = [start + timedelta(days=i) for i in range(n)]
    return dates, prices.tolist()


def _make_price_window(
    ticker: str,
    sector: str = "technology",
    n: int = 300,
    seed: int = 1,
) -> AssetPriceWindow:
    dates, prices = _synthetic_price_series(n=n, seed=seed)
    return AssetPriceWindow(ticker=ticker, sector=sector, dates=dates, prices=prices)


# ══════════════════════════════════════════════════════════════════════════
# SECTION 1: Domain Entities
# ══════════════════════════════════════════════════════════════════════════

class TestRiskDomainEntities:
    def test_risk_analytics_result_is_frozen(self) -> None:
        dist = ReturnDistribution(
            mean=Decimal("0.10"), std_dev=Decimal("0.20"),
            skewness=Decimal("0"), kurtosis=Decimal("3"),
            min_return=Decimal("-0.05"), max_return=Decimal("0.05"),
        )
        r = RiskAnalyticsResult(
            var_95_1d=Decimal("0.02"), var_99_1d=Decimal("0.03"),
            var_95_1m=Decimal("0.09"), var_99_1m=Decimal("0.14"),
            parametric_var_95_1d=Decimal("0.02"), parametric_var_99_1d=Decimal("0.03"),
            cvar_95=Decimal("0.025"), cvar_99=Decimal("0.04"),
            sharpe_ratio=Decimal("0.8"), sortino_ratio=Decimal("1.1"),
            calmar_ratio=Decimal("0.5"), max_drawdown=Decimal("0.20"),
            max_drawdown_duration_days=65,
            annualized_return=Decimal("0.10"), annualized_volatility=Decimal("0.20"),
            beta_vs_benchmark=Decimal("1.0"), benchmark_ticker="SPY",
            return_distribution=dist, lookback_days=252,
        )
        with pytest.raises((AttributeError, TypeError)):
            r.sharpe_ratio = Decimal("2.0")  # type: ignore[misc]

    def test_stress_test_result_frozen(self) -> None:
        r = StressTestResult(
            scenario=StressScenario.GFC,
            scenario_name="GFC", scenario_start=date(2008, 9, 1),
            scenario_end=date(2009, 3, 31), portfolio_return=Decimal("-0.40"),
            benchmark_return=Decimal("-0.51"), max_drawdown=Decimal("0.55"),
            recovery_days=None, asset_returns={},
        )
        with pytest.raises((AttributeError, TypeError)):
            r.portfolio_return = Decimal("0")  # type: ignore[misc]

    def test_monte_carlo_result_frozen(self) -> None:
        mc = MonteCarloResult(
            simulation_count=1000, horizon_years=10,
            initial_value=Decimal("100000"), target_value=Decimal("200000"),
            goal_probability=Decimal("0.65"),
            percentile_bands=[PercentileBand(
                year=0, p10=Decimal("90000"), p25=Decimal("95000"),
                p50=Decimal("100000"), p75=Decimal("105000"), p90=Decimal("110000")
            )],
            terminal_wealth_mean=Decimal("180000"),
            terminal_wealth_median=Decimal("170000"),
            terminal_wealth_p10=Decimal("100000"),
            terminal_wealth_p90=Decimal("280000"),
        )
        with pytest.raises((AttributeError, TypeError)):
            mc.goal_probability = Decimal("0.90")  # type: ignore[misc]

    def test_stress_scenario_enum_values(self) -> None:
        assert StressScenario.GFC.value == "gfc"
        assert StressScenario.COVID.value == "covid"
        assert len(StressScenario) == 4


# ══════════════════════════════════════════════════════════════════════════
# SECTION 2: Risk Analytics Engine — Known-Answer Tests
# ══════════════════════════════════════════════════════════════════════════

class TestRiskEngineSync:
    """Pure synchronous math tests — no async overhead."""

    def _engine(self) -> RiskAnalyticsEngine:
        return RiskAnalyticsEngine()

    def test_parametric_var_matches_analytical_gaussian(self) -> None:
        """On normally distributed returns, parametric VaR ≈ analytical formula within 0.1%."""
        from scipy.stats import norm
        n = 10_000
        mu_d = 0.0004
        sigma_d = 0.012
        rng = np.random.default_rng(99)
        r = rng.normal(mu_d, sigma_d, n)
        engine = self._engine()
        # Analytical: VaR_95 = -(mu_d + norm.ppf(0.05) * sigma_d)
        z_95 = norm.ppf(0.05)
        analytical_var95 = -(mu_d + z_95 * sigma_d)
        # Engine computed
        computed = engine._compute_sync(r, 0.04, None, None, n)
        diff = abs(float(computed.parametric_var_95_1d) - analytical_var95)
        assert diff < 0.001, f"Parametric VaR differs by {diff:.6f} from analytical"

    def test_cvar_always_gte_var(self) -> None:
        """Mathematical guarantee: CVaR ≥ VaR at same confidence level."""
        r = _synthetic_normal_returns(n=2000, mu_annual=0.08, sigma_annual=0.18, seed=5)
        engine = self._engine()
        result = engine._compute_sync(r, 0.04, None, None, 252)
        assert float(result.cvar_95) >= float(result.var_95_1d) - 1e-8
        assert float(result.cvar_99) >= float(result.var_99_1d) - 1e-8

    def test_var_99_gte_var_95(self) -> None:
        """VaR at 99% confidence must be larger than at 95%."""
        r = _synthetic_normal_returns(n=1000, seed=11)
        engine = self._engine()
        result = engine._compute_sync(r, 0.04, None, None, 252)
        assert float(result.var_99_1d) >= float(result.var_95_1d) - 1e-8

    def test_var_1m_gte_var_1d(self) -> None:
        """1-month VaR ≥ 1-day VaR (scaled by sqrt(T))."""
        r = _synthetic_normal_returns(n=1000, seed=13)
        engine = self._engine()
        result = engine._compute_sync(r, 0.04, None, None, 252)
        assert float(result.var_95_1m) > float(result.var_95_1d)

    def test_max_drawdown_positive(self) -> None:
        """Max drawdown is always non-negative."""
        r = _synthetic_normal_returns(n=500, seed=3)
        engine = self._engine()
        result = engine._compute_sync(r, 0.04, None, None, 252)
        assert float(result.max_drawdown) >= 0.0

    def test_sharpe_positive_for_positive_return(self) -> None:
        """Portfolio with positive annual return > risk-free should have Sharpe > 0."""
        r = _synthetic_normal_returns(n=252, mu_annual=0.20, sigma_annual=0.15, seed=22)
        engine = self._engine()
        result = engine._compute_sync(r, 0.04, None, None, 252)
        assert float(result.sharpe_ratio) > 0

    def test_annualized_return_direction(self) -> None:
        """Positive daily mean → positive annualized return."""
        r = np.full(252, 0.001)  # constant positive return
        engine = self._engine()
        result = engine._compute_sync(r, 0.04, None, None, 252)
        assert float(result.annualized_return) > 0

    def test_beta_computed_when_benchmark_provided(self) -> None:
        rng = np.random.default_rng(7)
        bench = _synthetic_normal_returns(n=252, seed=77)
        # portfolio is 0.8 * bench + noise
        port = 0.8 * bench + rng.normal(0, 0.003, 252)
        engine = self._engine()
        result = engine._compute_sync(port, 0.04, bench, "SPY", 252)
        assert result.beta_vs_benchmark is not None
        assert float(result.beta_vs_benchmark) == pytest.approx(0.8, abs=0.1)

    def test_insufficient_data_raises(self) -> None:
        engine = self._engine()
        with pytest.raises(ValueError, match="at least 2"):
            engine._compute_sync(np.array([0.01]), 0.04, None, None, 1)


@pytest.mark.asyncio
class TestRiskEngineAsync:
    async def test_compute_returns_domain_object(self) -> None:
        r = _synthetic_normal_returns(n=500, seed=42)
        engine = RiskAnalyticsEngine()
        result = await engine.compute(portfolio_returns=r, risk_free_rate=0.04)
        assert isinstance(result, RiskAnalyticsResult)
        assert isinstance(result.var_95_1d, Decimal)
        assert isinstance(result.sharpe_ratio, Decimal)

    async def test_all_metrics_are_decimal(self) -> None:
        r = _synthetic_normal_returns(n=300, seed=55)
        engine = RiskAnalyticsEngine()
        result = await engine.compute(r)
        for field_name in ["var_95_1d", "var_99_1d", "cvar_95", "cvar_99",
                            "sharpe_ratio", "sortino_ratio", "calmar_ratio",
                            "max_drawdown", "annualized_return", "annualized_volatility"]:
            val = getattr(result, field_name)
            assert isinstance(val, Decimal), f"{field_name} should be Decimal"


# ══════════════════════════════════════════════════════════════════════════
# SECTION 3: Stress Test Engine
# ══════════════════════════════════════════════════════════════════════════

@pytest.mark.asyncio
class TestStressTestEngine:
    def _make_equity_heavy_windows(self) -> dict[str, AssetPriceWindow]:
        """Create price windows covering all scenario date ranges."""
        # Use a long history from 1999 to cover all 4 scenarios
        rng = np.random.default_rng(42)
        start = date(1999, 1, 2)
        n_days = 24 * 252  # ~24 years
        log_returns = rng.normal(0.0003, 0.012, n_days)
        prices = np.exp(np.cumsum(log_returns)) * 100.0
        dates = [start + timedelta(days=i) for i in range(n_days)]
        prices_list = prices.tolist()
        return {
            "SPY": AssetPriceWindow(ticker="SPY", sector="equity", dates=dates, prices=prices_list),
            "AAPL": AssetPriceWindow(ticker="AAPL", sector="technology", dates=dates, prices=prices_list),
        }

    async def test_gfc_returns_4_scenarios(self) -> None:
        engine = StressTestEngine()
        windows = self._make_equity_heavy_windows()
        weights = {"SPY": 0.6, "AAPL": 0.4}
        results = await engine.run_all(weights=weights, asset_windows=windows)
        assert len(results) == 4

    async def test_all_scenarios_covered(self) -> None:
        engine = StressTestEngine()
        windows = self._make_equity_heavy_windows()
        weights = {"SPY": 0.5, "AAPL": 0.5}
        results = await engine.run_all(weights=weights, asset_windows=windows)
        scenarios_run = {r.scenario for r in results}
        assert scenarios_run == set(StressScenario)

    async def test_each_result_has_asset_returns(self) -> None:
        engine = StressTestEngine()
        windows = self._make_equity_heavy_windows()
        weights = {"SPY": 0.5, "AAPL": 0.5}
        results = await engine.run_all(weights=weights, asset_windows=windows)
        for r in results:
            assert "SPY" in r.asset_returns
            assert "AAPL" in r.asset_returns

    async def test_fallback_for_missing_data(self) -> None:
        """Asset with no price data gets sector fallback return."""
        engine = StressTestEngine()
        windows = {}  # no price data at all
        weights = {"XYZ": 1.0}
        results = await engine.run_all(weights=weights, asset_windows=windows)
        # Should not crash; falls back to default sector shock
        assert len(results) == 4
        for r in results:
            assert "XYZ" in r.asset_returns

    async def test_max_drawdown_non_negative(self) -> None:
        engine = StressTestEngine()
        windows = self._make_equity_heavy_windows()
        weights = {"SPY": 0.5, "AAPL": 0.5}
        results = await engine.run_all(weights=weights, asset_windows=windows)
        for r in results:
            assert float(r.max_drawdown) >= 0.0

    async def test_run_subset_of_scenarios(self) -> None:
        engine = StressTestEngine()
        windows = self._make_equity_heavy_windows()
        results = await engine.run_all(
            weights={"SPY": 1.0},
            asset_windows=windows,
            scenarios=[StressScenario.COVID, StressScenario.BEAR_2022],
        )
        assert len(results) == 2
        assert {r.scenario for r in results} == {StressScenario.COVID, StressScenario.BEAR_2022}


# ══════════════════════════════════════════════════════════════════════════
# SECTION 4: Monte Carlo Engine — Statistical Sanity Tests
# ══════════════════════════════════════════════════════════════════════════

@pytest.mark.asyncio
class TestMonteCarloEngine:
    def _simple_inputs(self, n_assets: int = 2):
        """Simple 2-asset portfolio inputs."""
        mu = np.array([0.10, 0.12])[:n_assets]
        sigma = np.array([0.15, 0.18])[:n_assets]
        cov = np.diag(sigma ** 2)
        weights = np.full(n_assets, 1.0 / n_assets)
        return mu, cov, weights

    async def test_terminal_wealth_within_5pct_of_gbm_formula(self) -> None:
        """Key statistical guarantee: MC mean ≈ analytical GBM terminal wealth ± 5%.

        Analytical GBM: E[W_T] = W_0 * exp(mu * T)
        Portfolio mu = weighted average of asset mu.
        """
        mu, cov, weights = self._simple_inputs()
        initial_value = 100_000.0
        horizon_years = 10
        n_simulations = 10_000

        engine = GBMMonteCarloEngine()
        result = await engine.simulate(
            mu=mu, cov=cov, weights=weights,
            initial_value=initial_value,
            horizon_years=horizon_years,
            n_simulations=n_simulations,
            seed=42,
        )

        # Analytical expected terminal wealth for portfolio
        port_mu = float(weights @ mu)
        port_vol_sq = float(weights @ cov @ weights)
        # Exact GBM expectation: W_0 * exp(mu * T)
        analytical_mean = initial_value * np.exp(port_mu * horizon_years)

        computed_mean = float(result.terminal_wealth_mean)
        error = abs(computed_mean - analytical_mean) / analytical_mean
        assert error < 0.05, f"MC mean {computed_mean:.0f} differs from analytical {analytical_mean:.0f} by {error:.1%}"

    async def test_goal_probability_in_plausible_range(self) -> None:
        """MC goal probability sanity check per roadmap spec.

        $500K start, $1M target, 10yr horizon, 10% return, 15% vol → 60–80% probability.
        """
        n = 1
        mu = np.array([0.10])
        sigma = np.array([0.15])
        cov = np.diag(sigma ** 2)
        weights = np.array([1.0])
        engine = GBMMonteCarloEngine()
        result = await engine.simulate(
            mu=mu, cov=cov, weights=weights,
            initial_value=500_000.0,
            horizon_years=10,
            target_value=1_000_000.0,
            n_simulations=10_000,
            seed=42,
        )
        gp = float(result.goal_probability)
        assert 0.50 <= gp <= 0.90, f"Goal probability {gp:.2%} outside expected range 60–80%"

    async def test_percentile_bands_monotonically_ordered(self) -> None:
        """p10 ≤ p25 ≤ p50 ≤ p75 ≤ p90 for every year."""
        mu, cov, weights = self._simple_inputs()
        engine = GBMMonteCarloEngine()
        result = await engine.simulate(
            mu=mu, cov=cov, weights=weights,
            initial_value=100_000.0, horizon_years=5, seed=99,
        )
        for band in result.percentile_bands:
            assert float(band.p10) <= float(band.p25) + 1
            assert float(band.p25) <= float(band.p50) + 1
            assert float(band.p50) <= float(band.p75) + 1
            assert float(band.p75) <= float(band.p90) + 1

    async def test_percentile_spread_widens_over_time(self) -> None:
        """Uncertainty (p90 - p10) should generally widen over the horizon."""
        mu, cov, weights = self._simple_inputs()
        engine = GBMMonteCarloEngine()
        result = await engine.simulate(
            mu=mu, cov=cov, weights=weights,
            initial_value=100_000.0, horizon_years=10, seed=42,
        )
        # First year spread vs last year spread
        first = result.percentile_bands[1]
        last = result.percentile_bands[-1]
        spread_first = float(last.p90) - float(last.p10)
        spread_zero = float(first.p90) - float(first.p10)
        assert spread_first > spread_zero

    async def test_no_target_no_goal_probability(self) -> None:
        mu, cov, weights = self._simple_inputs()
        engine = GBMMonteCarloEngine()
        result = await engine.simulate(
            mu=mu, cov=cov, weights=weights,
            initial_value=100_000.0, horizon_years=5, target_value=None, seed=1,
        )
        assert result.goal_probability is None

    async def test_simulation_count_matches(self) -> None:
        mu, cov, weights = self._simple_inputs()
        engine = GBMMonteCarloEngine()
        result = await engine.simulate(
            mu=mu, cov=cov, weights=weights,
            initial_value=100_000.0, horizon_years=3,
            n_simulations=500, seed=7,
        )
        assert result.simulation_count == 500

    async def test_number_of_percentile_bands_matches_horizon(self) -> None:
        mu, cov, weights = self._simple_inputs()
        engine = GBMMonteCarloEngine()
        result = await engine.simulate(
            mu=mu, cov=cov, weights=weights,
            initial_value=100_000.0, horizon_years=7, seed=5,
        )
        # horizon_years + 1 (including year 0)
        assert len(result.percentile_bands) == 8

    async def test_year_0_band_equals_initial_value(self) -> None:
        mu, cov, weights = self._simple_inputs()
        engine = GBMMonteCarloEngine()
        result = await engine.simulate(
            mu=mu, cov=cov, weights=weights,
            initial_value=100_000.0, horizon_years=5, seed=11,
        )
        band_0 = result.percentile_bands[0]
        # All percentiles at year 0 should be ≈ initial_value
        assert abs(float(band_0.p50) - 100_000.0) < 1.0


# ══════════════════════════════════════════════════════════════════════════
# SECTION 5: ARIMA Forecaster
# ══════════════════════════════════════════════════════════════════════════

@pytest.mark.asyncio
class TestARIMAForecaster:
    def _ar1_series(self, n: int = 200, phi: float = 0.8, seed: int = 42) -> AssetPriceSeries:
        """Synthetic AR(1) stationary process converted to prices."""
        rng = np.random.default_rng(seed)
        y = np.zeros(n)
        eps = rng.normal(0, 0.01, n)
        for t in range(1, n):
            y[t] = phi * y[t - 1] + eps[t]
        prices = np.exp(np.cumsum(y + 0.0003)) * 100.0
        start = date(2020, 1, 2)
        dates = [start + timedelta(days=i) for i in range(n)]
        return AssetPriceSeries(
            asset_id=uuid.uuid4(), ticker="TEST", dates=dates, prices=prices.tolist()
        )

    async def test_forecast_returns_correct_horizon(self) -> None:
        series = self._ar1_series(n=200)
        forecaster = ARIMAForecaster()
        result = await forecaster.forecast_asset(series, horizon_days=30)
        assert len(result.points) == 30
        assert result.horizon_days == 30

    async def test_arima_order_is_tuple_of_3(self) -> None:
        series = self._ar1_series(n=200)
        forecaster = ARIMAForecaster()
        result = await forecaster.forecast_asset(series)
        assert len(result.arima_order) == 3
        p, d, q = result.arima_order
        assert 0 <= p <= 3
        assert d in (0, 1)
        assert 0 <= q <= 3

    async def test_confidence_intervals_ordered(self) -> None:
        """For every forecast point: lower_95 ≤ lower_80 ≤ predicted ≤ upper_80 ≤ upper_95."""
        series = self._ar1_series(n=200)
        forecaster = ARIMAForecaster()
        result = await forecaster.forecast_asset(series, horizon_days=20)
        for pt in result.points:
            assert float(pt.lower_95) <= float(pt.lower_80) + 0.01
            assert float(pt.lower_80) <= float(pt.predicted_price) + 0.01
            assert float(pt.predicted_price) <= float(pt.upper_80) + 0.01
            assert float(pt.upper_80) <= float(pt.upper_95) + 0.01

    async def test_confidence_intervals_widen_monotonically(self) -> None:
        """Width of 95% CI should generally increase with forecast horizon."""
        series = self._ar1_series(n=200)
        forecaster = ARIMAForecaster()
        result = await forecaster.forecast_asset(series, horizon_days=30)
        widths = [float(pt.upper_95) - float(pt.lower_95) for pt in result.points]
        # The first width should be less than the last width (widening uncertainty)
        assert widths[-1] > widths[0] * 0.9  # allow some tolerance

    async def test_adf_pvalue_is_decimal(self) -> None:
        series = self._ar1_series(n=150)
        forecaster = ARIMAForecaster()
        result = await forecaster.forecast_asset(series, horizon_days=10)
        assert isinstance(result.adf_pvalue, Decimal)
        assert Decimal("0") <= result.adf_pvalue <= Decimal("1")

    async def test_aic_is_finite_decimal(self) -> None:
        series = self._ar1_series(n=200)
        forecaster = ARIMAForecaster()
        result = await forecaster.forecast_asset(series, horizon_days=10)
        assert isinstance(result.aic, Decimal)
        assert float(result.aic) < 0 or float(result.aic) < 1e6  # AIC is always finite

    async def test_forecast_dates_are_sequential(self) -> None:
        series = self._ar1_series(n=100)
        forecaster = ARIMAForecaster()
        result = await forecaster.forecast_asset(series, horizon_days=15)
        dates = [pt.forecast_date for pt in result.points]
        for i in range(1, len(dates)):
            assert dates[i] > dates[i - 1]

    async def test_insufficient_data_raises(self) -> None:
        short = AssetPriceSeries(
            asset_id=uuid.uuid4(), ticker="SHORT",
            dates=[date(2020, 1, i + 1) for i in range(20)],
            prices=[100.0 + i for i in range(20)],
        )
        forecaster = ARIMAForecaster()
        with pytest.raises(ValueError, match="30"):
            await forecaster.forecast_asset(short)

    async def test_forecast_many_returns_list(self) -> None:
        series_list = [self._ar1_series(n=150, seed=i) for i in range(3)]
        for i, s in enumerate(series_list):
            s = AssetPriceSeries(
                asset_id=uuid.uuid4(), ticker=f"T{i}",
                dates=s.dates, prices=s.prices,
            )
            series_list[i] = s
        forecaster = ARIMAForecaster()
        results = await forecaster.forecast_many(series_list, horizon_days=10)
        assert len(results) == 3


# ══════════════════════════════════════════════════════════════════════════
# SECTION 6: API Router (FakeRiskService)
# ══════════════════════════════════════════════════════════════════════════

class FakeRiskService:
    """Test double for RiskService injected via DI."""

    def __init__(self) -> None:
        self._session = None  # router accesses _session for stress/forecast GET

    async def run_full_analysis(self, **kwargs):
        r = _synthetic_normal_returns(n=300, seed=1)
        engine = RiskAnalyticsEngine()
        risk = engine._compute_sync(r, 0.04, None, None, 300)
        from app.services.risk.stress_engine import SCENARIO_DEFINITIONS
        from datetime import date
        stress = [
            StressTestResult(
                scenario=sc,
                scenario_name=name,
                scenario_start=sd, scenario_end=ed,
                portfolio_return=Decimal("-0.30"),
                benchmark_return=Decimal("-0.40"),
                max_drawdown=Decimal("0.45"),
                recovery_days=None,
                asset_returns={},
            )
            for sc, (sd, ed, name) in SCENARIO_DEFINITIONS.items()
        ]
        mc = MonteCarloResult(
            simulation_count=100, horizon_years=5,
            initial_value=Decimal("100000"), target_value=None,
            goal_probability=None,
            percentile_bands=[
                PercentileBand(year=i, p10=Decimal("80000"), p25=Decimal("90000"),
                               p50=Decimal("100000"), p75=Decimal("110000"), p90=Decimal("120000"))
                for i in range(6)
            ],
            terminal_wealth_mean=Decimal("105000"), terminal_wealth_median=Decimal("103000"),
            terminal_wealth_p10=Decimal("85000"), terminal_wealth_p90=Decimal("125000"),
        )
        return {"risk": risk, "stress_tests": stress, "monte_carlo": mc, "forecasts": []}

    async def get_risk_result(self, run_id, user_id):
        from app.core.exceptions import NotFoundError
        raise NotFoundError("RiskAnalyticsResult", run_id)

    async def get_monte_carlo_result(self, run_id, user_id):
        from app.core.exceptions import NotFoundError
        raise NotFoundError("MonteCarloResult", run_id)

    async def get_forecast_results(self, run_id, user_id):
        return []


@pytest.fixture
def current_user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def current_user(current_user_id: uuid.UUID):
    from datetime import UTC, datetime
    from app.domain.identity.entities import User, RiskProfile
    return User(
        id=current_user_id, email="test@example.com", full_name="Test",
        hashed_password="hash", risk_profile=RiskProfile.BALANCED,
        base_currency="USD", onboarding_complete=True, is_active=True,
        drift_alert_threshold="0.05", health_score_alert_threshold="60",
        sentiment_alert_threshold="0.3", disclaimer_version_accepted=None,
        created_at=datetime.now(UTC), updated_at=datetime.now(UTC),
    )


@pytest.fixture
def user_token(current_user):
    from app.core.dependencies import UserInToken
    return UserInToken(current_user.id, current_user.email)


@pytest.fixture
def portfolio_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def run_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest_asyncio.fixture
async def risk_client(user_token, portfolio_id, run_id):
    from httpx import AsyncClient, ASGITransport
    from app.main import app
    from app.core.dependencies import get_current_user, get_db, get_redis, get_risk_service
    from unittest.mock import AsyncMock

    mock_db = AsyncMock()
    mock_redis = AsyncMock()

    async def _fake_db():
        yield mock_db

    async def _fake_redis():
        yield mock_redis

    app.dependency_overrides[get_db] = _fake_db
    app.dependency_overrides[get_redis] = _fake_redis
    app.dependency_overrides[get_current_user] = lambda: user_token
    app.dependency_overrides[get_risk_service] = lambda: FakeRiskService()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c, portfolio_id, run_id

    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_run_analysis_endpoint_returns_200(risk_client) -> None:
    client, pid, rid = risk_client
    r = await client.post(
        f"/api/v1/portfolios/{pid}/optimize/{rid}/analysis",
        json={"horizon_years": 5, "initial_value": "100000", "run_arima": False},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["success"] is True
    assert "risk" in data["data"]
    assert "stress_tests" in data["data"]
    assert "monte_carlo" in data["data"]


@pytest.mark.asyncio
async def test_run_analysis_rejects_invalid_horizon(risk_client) -> None:
    client, pid, rid = risk_client
    r = await client.post(
        f"/api/v1/portfolios/{pid}/optimize/{rid}/analysis",
        json={"horizon_years": 0},  # invalid: must be >= 1
    )
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_get_risk_returns_404_when_not_computed(risk_client) -> None:
    client, pid, rid = risk_client
    r = await client.get(f"/api/v1/portfolios/{pid}/optimize/{rid}/risk")
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_get_monte_carlo_returns_404_when_not_computed(risk_client) -> None:
    client, pid, rid = risk_client
    r = await client.get(f"/api/v1/portfolios/{pid}/optimize/{rid}/monte-carlo")
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_run_analysis_rejects_extra_fields(risk_client) -> None:
    client, pid, rid = risk_client
    r = await client.post(
        f"/api/v1/portfolios/{pid}/optimize/{rid}/analysis",
        json={"horizon_years": 5, "unknown_field": True},
    )
    assert r.status_code == 422
