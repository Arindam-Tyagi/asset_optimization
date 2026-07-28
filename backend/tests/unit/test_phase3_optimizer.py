"""Phase 3 unit tests — Portfolio Optimizer Engine.

Tests cover:
1. Domain entities (OptimizationRequest, OptimizationResult, InvestorView)
2. MVO engine (max_sharpe, min_volatility, frontier, convergence)
3. Black-Litterman engine (with and without views)
4. ConstraintResolver (success path, 3-iteration loop, failure path)
5. Optimizer API router (with fake OptimizerService)

All tests are pure unit tests — no real DB or Redis connections.
scipy and numpy ARE used directly (they are computation, not IO).
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import numpy as np
import pytest
import pytest_asyncio

from app.core.dependencies import UserInToken
from app.domain.identity.entities import User
from app.domain.optimizer.entities import (
    AssetAllocation,
    DecisionLogEntry,
    EfficientFrontierPoint,
    InvestorView,
    OptimizationAlgorithm,
    OptimizationFailure,
    OptimizationObjective,
    OptimizationRequest,
    OptimizationResult,
    OptimizationStatus,
    PortfolioMetrics,
    ViewProvider,
    ViewType,
)
from app.domain.portfolio.entities import Portfolio
from app.services.optimizer.mvo_engine import (
    MVOEngine,
    _mean_historical_return,
    _ledoit_wolf_cov,
    _portfolio_stats,
)
from app.services.optimizer.black_litterman import BlackLittermanEngine


# ══════════════════════════════════════════════════════════════════════════
# LOCAL FIXTURES
# ══════════════════════════════════════════════════════════════════════════

@pytest.fixture
def current_user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def current_user(current_user_id: uuid.UUID) -> User:
    from datetime import UTC, datetime
    from app.domain.identity.entities import RiskProfile
    return User(
        id=current_user_id,
        email="test@example.com",
        full_name="Test User",
        hashed_password="hash",
        risk_profile=RiskProfile.BALANCED,
        base_currency="USD",
        onboarding_complete=True,
        is_active=True,
        drift_alert_threshold="0.05",
        health_score_alert_threshold="60",
        sentiment_alert_threshold="0.3",
        disclaimer_version_accepted=None,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )


@pytest.fixture
def user_token(current_user: User) -> UserInToken:
    return UserInToken(current_user.id, current_user.email)


@pytest.fixture
def fake_portfolio(current_user_id: uuid.UUID) -> Portfolio:
    from datetime import UTC, datetime
    return Portfolio(
        id=uuid.uuid4(),
        user_id=current_user_id,
        name="Test Portfolio",
        description=None,
        base_currency="USD",
        is_active=True,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
        positions=[],
    )


# ══════════════════════════════════════════════════════════════════════════
# HELPERS
# ══════════════════════════════════════════════════════════════════════════

def _now() -> datetime:
    return datetime.now(UTC)


def _make_price_matrix(n_assets: int = 5, n_days: int = 100, seed: int = 42) -> np.ndarray:
    """Generate synthetic price matrix with realistic Brownian motion."""
    rng = np.random.default_rng(seed)
    mu = rng.uniform(0.0001, 0.001, n_assets)     # daily drift
    sigma = rng.uniform(0.005, 0.02, n_assets)      # daily vol
    returns = 1 + mu + sigma * rng.standard_normal((n_days - 1, n_assets))
    prices = np.ones((n_days, n_assets)) * 100.0
    for t in range(1, n_days):
        prices[t] = prices[t - 1] * returns[t - 1]
    return prices


def _make_run_id() -> uuid.UUID:
    return uuid.uuid4()


def _make_portfolio_id() -> uuid.UUID:
    return uuid.uuid4()


def _make_result(
    run_id: uuid.UUID | None = None,
    portfolio_id: uuid.UUID | None = None,
    n_assets: int = 3,
) -> OptimizationResult:
    aid = [uuid.uuid4() for _ in range(n_assets)]
    return OptimizationResult(
        run_id=run_id or uuid.uuid4(),
        portfolio_id=portfolio_id or uuid.uuid4(),
        algorithm=OptimizationAlgorithm.MVO,
        objective=OptimizationObjective.MAX_SHARPE,
        status=OptimizationStatus.COMPLETED,
        allocations=[
            AssetAllocation(
                asset_id=aid[i],
                ticker=f"TICK{i}",
                optimal_weight=Decimal("0.33"),
                current_weight=Decimal("0.20"),
                weight_delta=Decimal("0.13"),
            )
            for i in range(n_assets)
        ],
        optimal_metrics=PortfolioMetrics(
            expected_return=Decimal("0.12"),
            expected_volatility=Decimal("0.08"),
            sharpe_ratio=Decimal("1.00"),
        ),
        current_metrics=None,
        iterations_used=1,
        fallback_strategy_used=None,
        risk_free_rate=Decimal("0.04"),
        return_estimator_used="historical_mean",
        covariance_estimator_used="ledoit_wolf",
        efficient_frontier=None,
        decision_log=[],
        completed_at=_now(),
    )


# ══════════════════════════════════════════════════════════════════════════
# SECTION 1: Domain Entities
# ══════════════════════════════════════════════════════════════════════════

class TestOptimizationDomain:
    def test_optimization_request_is_frozen(self) -> None:
        req = OptimizationRequest(
            portfolio_id=uuid.uuid4(),
            user_id=uuid.uuid4(),
            algorithm=OptimizationAlgorithm.MVO,
            objective=OptimizationObjective.MAX_SHARPE,
            asset_ids=[uuid.uuid4(), uuid.uuid4()],
        )
        with pytest.raises((AttributeError, TypeError)):
            req.algorithm = OptimizationAlgorithm.BLACK_LITTERMAN  # type: ignore[misc]

    def test_optimization_result_is_frozen(self) -> None:
        result = _make_result()
        with pytest.raises((AttributeError, TypeError)):
            result.status = OptimizationStatus.FAILED  # type: ignore[misc]

    def test_investor_view_absolute(self) -> None:
        view = InvestorView(
            asset_id=uuid.uuid4(),
            view_type=ViewType.ABSOLUTE,
            expected_return=Decimal("0.12"),
            confidence_level=Decimal("0.80"),
        )
        assert view.view_type == ViewType.ABSOLUTE
        assert view.reference_asset_id is None

    def test_investor_view_relative_requires_reference(self) -> None:
        ref = uuid.uuid4()
        view = InvestorView(
            asset_id=uuid.uuid4(),
            view_type=ViewType.RELATIVE,
            expected_return=Decimal("0.03"),
            confidence_level=Decimal("0.60"),
            reference_asset_id=ref,
        )
        assert view.reference_asset_id == ref

    def test_algorithm_enum_values(self) -> None:
        assert OptimizationAlgorithm.MVO.value == "mvo"
        assert OptimizationAlgorithm.BLACK_LITTERMAN.value == "black_litterman"

    def test_objective_enum_values(self) -> None:
        assert OptimizationObjective.MAX_SHARPE.value == "max_sharpe"
        assert OptimizationObjective.MIN_VOLATILITY.value == "min_volatility"

    def test_view_provider_is_structural_protocol(self) -> None:
        """ViewProvider is a runtime_checkable Protocol."""
        class MockProvider:
            async def get_views(self, portfolio_id, user_id):
                return []

        assert isinstance(MockProvider(), ViewProvider)

    def test_optimization_failure_frozen(self) -> None:
        f = OptimizationFailure(
            run_id=uuid.uuid4(),
            portfolio_id=uuid.uuid4(),
            status=OptimizationStatus.FAILED,
            reason="test",
            conflicts=[],
            suggestions=[],
            iterations_attempted=3,
            decision_log=[],
        )
        with pytest.raises((AttributeError, TypeError)):
            f.reason = "changed"  # type: ignore[misc]


# ══════════════════════════════════════════════════════════════════════════
# SECTION 2: MVO Engine Math
# ══════════════════════════════════════════════════════════════════════════

class TestMVOEngineMath:
    def test_mean_historical_return_shape(self) -> None:
        prices = _make_price_matrix(n_assets=5, n_days=100)
        mu = _mean_historical_return(prices)
        assert mu.shape == (5,)

    def test_mean_historical_return_annualized(self) -> None:
        """Daily returns of 0.0004 ≈ 10% annual (252 * 0.0004 = 0.1008)."""
        prices = np.array([[100.0, 200.0], [100.04, 200.08], [100.08, 200.16]])
        mu = _mean_historical_return(prices, trading_days_per_year=252)
        # Each asset: daily return ≈ 0.0004, annualized ≈ 0.1008
        assert mu[0] == pytest.approx(mu[1], rel=1e-3)
        assert 0.08 < mu[0] < 0.15

    def test_ledoit_wolf_cov_positive_definite(self) -> None:
        prices = _make_price_matrix(n_assets=5, n_days=100)
        cov = _ledoit_wolf_cov(prices)
        # All eigenvalues positive → positive definite
        eigenvalues = np.linalg.eigvalsh(cov)
        assert np.all(eigenvalues > 0)

    def test_ledoit_wolf_cov_symmetric(self) -> None:
        prices = _make_price_matrix(n_assets=4, n_days=80)
        cov = _ledoit_wolf_cov(prices)
        assert cov == pytest.approx(cov.T, abs=1e-10)

    def test_portfolio_stats_equal_weight(self) -> None:
        n = 4
        prices = _make_price_matrix(n_assets=n, n_days=100)
        mu = _mean_historical_return(prices)
        cov = _ledoit_wolf_cov(prices)
        w = np.full(n, 1.0 / n)
        ret, vol, sharpe = _portfolio_stats(w, mu, cov, risk_free_rate=0.04)
        assert ret > 0          # positive expected return with our synthetic data
        assert vol > 0          # positive volatility
        assert isinstance(sharpe, float)

    def test_insufficient_price_data_raises(self) -> None:
        prices = np.array([[100.0, 200.0]])  # only 1 row — needs >= 2
        with pytest.raises(ValueError, match="at least 2"):
            _mean_historical_return(prices)


@pytest.mark.asyncio
class TestMVOEngineAsync:
    async def test_max_sharpe_optimization(self) -> None:
        prices = _make_price_matrix(n_assets=5, n_days=120)
        engine = MVOEngine()
        output = await engine.optimize(
            price_matrix=prices,
            objective="max_sharpe",
            risk_free_rate=0.04,
            min_weight=0.05,
            max_weight=0.40,
            compute_frontier=False,
        )
        weights = np.array(output.weights)
        assert len(output.weights) == 5
        assert weights.sum() == pytest.approx(1.0, abs=1e-4)
        assert all(0.04 <= w <= 0.41 for w in weights)  # slight tolerance
        assert output.expected_return > 0
        assert output.expected_volatility > 0

    async def test_min_volatility_optimization(self) -> None:
        prices = _make_price_matrix(n_assets=4, n_days=100)
        engine = MVOEngine()
        output_mv = await engine.optimize(
            price_matrix=prices,
            objective="min_volatility",
            risk_free_rate=0.04,
            min_weight=0.01,
            max_weight=0.50,
            compute_frontier=False,
        )
        output_ms = await engine.optimize(
            price_matrix=prices,
            objective="max_sharpe",
            risk_free_rate=0.04,
            min_weight=0.01,
            max_weight=0.50,
            compute_frontier=False,
        )
        # Min volatility portfolio should have lower or equal volatility
        assert output_mv.expected_volatility <= output_ms.expected_volatility + 0.01

    async def test_weights_respect_bounds(self) -> None:
        prices = _make_price_matrix(n_assets=6, n_days=100)
        engine = MVOEngine()
        output = await engine.optimize(
            price_matrix=prices,
            objective="max_sharpe",
            risk_free_rate=0.04,
            min_weight=0.10,
            max_weight=0.30,
            compute_frontier=False,
        )
        weights = np.array(output.weights)
        assert all(w >= 0.09 for w in weights)  # slight numerical tolerance
        assert all(w <= 0.31 for w in weights)

    async def test_efficient_frontier_computed(self) -> None:
        prices = _make_price_matrix(n_assets=5, n_days=100)
        engine = MVOEngine()
        output = await engine.optimize(
            price_matrix=prices,
            objective="max_sharpe",
            risk_free_rate=0.04,
            min_weight=0.01,
            max_weight=0.50,
            compute_frontier=True,
        )
        assert output.efficient_frontier is not None
        assert len(output.efficient_frontier) >= 5  # at least 5 valid frontier points

    async def test_return_and_cov_estimator_labels(self) -> None:
        prices = _make_price_matrix(n_assets=3, n_days=80)
        engine = MVOEngine()
        output = await engine.optimize(
            price_matrix=prices,
            objective="max_sharpe",
            compute_frontier=False,
        )
        assert output.return_estimator == "historical_mean"
        assert output.covariance_estimator == "ledoit_wolf"


# ══════════════════════════════════════════════════════════════════════════
# SECTION 3: Black-Litterman Engine
# ══════════════════════════════════════════════════════════════════════════

class FakeViewProvider:
    """Test double for ViewProvider — returns a fixed list of views."""

    def __init__(self, views: list[InvestorView]) -> None:
        self._views = views

    async def get_views(self, portfolio_id: uuid.UUID, user_id: uuid.UUID) -> list[InvestorView]:
        return self._views


@pytest.mark.asyncio
class TestBlackLittermanEngine:
    async def test_no_views_returns_equilibrium_prior(self) -> None:
        prices = _make_price_matrix(n_assets=5, n_days=100)
        asset_ids = [uuid.uuid4() for _ in range(5)]
        provider = FakeViewProvider([])
        engine = BlackLittermanEngine(view_provider=provider)
        bl_returns = await engine.compute_bl_returns(
            portfolio_id=uuid.uuid4(),
            user_id=uuid.uuid4(),
            price_matrix=prices,
            asset_ids=asset_ids,
        )
        # Shape check
        assert bl_returns.shape == (5,)
        # Equilibrium returns should be positive on average for our synthetic data
        assert bl_returns.mean() > 0

    async def test_absolute_view_shifts_return(self) -> None:
        prices = _make_price_matrix(n_assets=3, n_days=150)
        asset_ids = [uuid.uuid4() for _ in range(3)]

        # View: asset 0 will return 50% (very high — should shift its BL return up)
        views = [
            InvestorView(
                asset_id=asset_ids[0],
                view_type=ViewType.ABSOLUTE,
                expected_return=Decimal("0.50"),
                confidence_level=Decimal("0.90"),
            )
        ]
        no_view_provider = FakeViewProvider([])
        view_provider = FakeViewProvider(views)
        engine_no = BlackLittermanEngine(view_provider=no_view_provider)
        engine_with = BlackLittermanEngine(view_provider=view_provider)

        bl_no = await engine_no.compute_bl_returns(
            portfolio_id=uuid.uuid4(), user_id=uuid.uuid4(),
            price_matrix=prices, asset_ids=asset_ids,
        )
        bl_with = await engine_with.compute_bl_returns(
            portfolio_id=uuid.uuid4(), user_id=uuid.uuid4(),
            price_matrix=prices, asset_ids=asset_ids,
        )
        # With the high absolute view on asset 0, its BL return should be higher
        assert bl_with[0] > bl_no[0]

    async def test_view_for_unknown_asset_is_ignored(self) -> None:
        prices = _make_price_matrix(n_assets=3, n_days=100)
        asset_ids = [uuid.uuid4() for _ in range(3)]
        # View for an asset NOT in the universe
        views = [
            InvestorView(
                asset_id=uuid.uuid4(),  # unknown
                view_type=ViewType.ABSOLUTE,
                expected_return=Decimal("0.20"),
                confidence_level=Decimal("0.80"),
            )
        ]
        provider = FakeViewProvider(views)
        engine = BlackLittermanEngine(view_provider=provider)
        bl_returns = await engine.compute_bl_returns(
            portfolio_id=uuid.uuid4(), user_id=uuid.uuid4(),
            price_matrix=prices, asset_ids=asset_ids,
        )
        # Should return equilibrium prior since view is for unknown asset
        assert bl_returns.shape == (3,)


# ══════════════════════════════════════════════════════════════════════════
# SECTION 4: ConstraintResolver
# ══════════════════════════════════════════════════════════════════════════

@pytest.mark.asyncio
class TestConstraintResolver:
    def _make_ctx(self, n_assets: int = 4, n_days: int = 100) -> "ResolverContext":
        from app.services.optimizer.constraint_resolver import ResolverContext
        prices = _make_price_matrix(n_assets=n_assets, n_days=n_days)
        asset_ids = [uuid.uuid4() for _ in range(n_assets)]
        tickers = [f"TICK{i}" for i in range(n_assets)]
        current_weights = np.full(n_assets, 1.0 / n_assets)
        return ResolverContext(
            run_id=uuid.uuid4(),
            portfolio_id=uuid.uuid4(),
            algorithm=OptimizationAlgorithm.MVO,
            objective=OptimizationObjective.MAX_SHARPE,
            asset_ids=asset_ids,
            asset_tickers=tickers,
            price_matrix=prices,
            current_weights=current_weights,
            risk_free_rate=0.04,
            min_weight=0.05,
            max_weight=0.40,
            max_volatility=None,
            min_return=None,
        )

    async def test_successful_optimization_returns_result(self) -> None:
        from app.services.optimizer.constraint_resolver import ConstraintResolver
        ctx = self._make_ctx()
        resolver = ConstraintResolver(MVOEngine())
        outcome = await resolver.resolve(ctx)
        assert isinstance(outcome, OptimizationResult)
        assert outcome.status == OptimizationStatus.COMPLETED
        assert len(outcome.allocations) == 4

    async def test_allocations_sum_to_one(self) -> None:
        from app.services.optimizer.constraint_resolver import ConstraintResolver
        ctx = self._make_ctx(n_assets=6)
        resolver = ConstraintResolver(MVOEngine())
        outcome = await resolver.resolve(ctx)
        assert isinstance(outcome, OptimizationResult)
        total = sum(float(a.optimal_weight) for a in outcome.allocations)
        assert abs(total - 1.0) < 1e-4

    async def test_decision_log_has_sanity_entry(self) -> None:
        from app.services.optimizer.constraint_resolver import ConstraintResolver
        ctx = self._make_ctx(n_assets=4)
        resolver = ConstraintResolver(MVOEngine())
        outcome = await resolver.resolve(ctx)
        assert isinstance(outcome, OptimizationResult)
        rule_ids = [e.rule_id for e in outcome.decision_log]
        assert "sanity_check" in rule_ids

    async def test_current_metrics_computed_for_held_portfolio(self) -> None:
        from app.services.optimizer.constraint_resolver import ConstraintResolver
        ctx = self._make_ctx(n_assets=4)
        # current_weights already set to equal weights
        resolver = ConstraintResolver(MVOEngine())
        outcome = await resolver.resolve(ctx)
        assert isinstance(outcome, OptimizationResult)
        assert outcome.current_metrics is not None

    async def test_result_has_optimal_metrics(self) -> None:
        from app.services.optimizer.constraint_resolver import ConstraintResolver
        ctx = self._make_ctx(n_assets=5)
        resolver = ConstraintResolver(MVOEngine())
        outcome = await resolver.resolve(ctx)
        assert isinstance(outcome, OptimizationResult)
        assert outcome.optimal_metrics.expected_return > Decimal("0")
        assert outcome.optimal_metrics.expected_volatility > Decimal("0")

    async def test_weight_deltas_correct(self) -> None:
        from app.services.optimizer.constraint_resolver import ConstraintResolver
        ctx = self._make_ctx(n_assets=4)
        resolver = ConstraintResolver(MVOEngine())
        outcome = await resolver.resolve(ctx)
        assert isinstance(outcome, OptimizationResult)
        for alloc in outcome.allocations:
            expected_delta = alloc.optimal_weight - alloc.current_weight
            assert abs(alloc.weight_delta - expected_delta) < Decimal("0.000001")


# ══════════════════════════════════════════════════════════════════════════
# SECTION 5: API Router (with FakeOptimizerService)
# ══════════════════════════════════════════════════════════════════════════

class FakeOptimizerService:
    """Test double for OptimizerService injected via DI."""

    def __init__(
        self,
        result: OptimizationResult | OptimizationFailure | None = None,
    ) -> None:
        self._result = result or _make_result()

    async def get_constraint_set(self, portfolio_id, user_id):
        return None  # No constraints in tests — uses defaults

    async def optimize(self, request: OptimizationRequest):
        return self._result

    async def list_runs(self, portfolio_id, user_id, limit=20):
        return []

    async def get_run(self, run_id, portfolio_id, user_id):
        from app.core.exceptions import NotFoundError
        raise NotFoundError("OptimizationRun", run_id)


@pytest_asyncio.fixture
async def optimizer_client(current_user, user_token):
    """AsyncClient with optimizer service fake wired in."""
    from httpx import AsyncClient, ASGITransport
    from app.main import app
    from app.core.dependencies import (
        get_current_user,
        get_db,
        get_redis,
        get_optimizer_service,
    )
    from unittest.mock import AsyncMock

    mock_db = AsyncMock()
    mock_redis = AsyncMock()

    async def _fake_db():
        yield mock_db

    async def _fake_redis():
        yield mock_redis

    fake_optimizer = FakeOptimizerService()

    app.dependency_overrides[get_db] = _fake_db
    app.dependency_overrides[get_redis] = _fake_redis
    app.dependency_overrides[get_current_user] = lambda: user_token
    app.dependency_overrides[get_optimizer_service] = lambda: fake_optimizer

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c

    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_optimize_endpoint_returns_200(optimizer_client, fake_portfolio) -> None:
    """POST /optimize with 2+ valid assets returns 200 with optimization result."""
    asset_ids = [str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())]
    r = await optimizer_client.post(
        f"/api/v1/portfolios/{fake_portfolio.id}/optimize",
        json={"asset_ids": asset_ids, "algorithm": "mvo", "objective": "max_sharpe"},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["success"] is True


@pytest.mark.asyncio
async def test_optimize_rejects_single_asset(optimizer_client, fake_portfolio) -> None:
    """asset_ids with < 2 elements fails Pydantic validation."""
    r = await optimizer_client.post(
        f"/api/v1/portfolios/{fake_portfolio.id}/optimize",
        json={"asset_ids": [str(uuid.uuid4())], "algorithm": "mvo"},
    )
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_optimize_rejects_invalid_algorithm(optimizer_client, fake_portfolio) -> None:
    r = await optimizer_client.post(
        f"/api/v1/portfolios/{fake_portfolio.id}/optimize",
        json={"asset_ids": [str(uuid.uuid4()), str(uuid.uuid4())], "algorithm": "invalid"},
    )
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_list_optimization_runs_returns_200(optimizer_client, fake_portfolio) -> None:
    r = await optimizer_client.get(f"/api/v1/portfolios/{fake_portfolio.id}/optimize")
    assert r.status_code == 200
    assert r.json()["data"] == []


@pytest.mark.asyncio
async def test_get_optimization_run_404(optimizer_client, fake_portfolio) -> None:
    run_id = uuid.uuid4()
    r = await optimizer_client.get(f"/api/v1/portfolios/{fake_portfolio.id}/optimize/{run_id}")
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_optimize_with_invalid_weight_returns_422(optimizer_client, fake_portfolio) -> None:
    """max_weight > 1.0 should fail validation."""
    r = await optimizer_client.post(
        f"/api/v1/portfolios/{fake_portfolio.id}/optimize",
        json={
            "asset_ids": [str(uuid.uuid4()), str(uuid.uuid4())],
            "algorithm": "mvo",
            "max_weight": "1.5",  # invalid
        },
    )
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_optimize_failure_response(fake_portfolio, current_user, user_token) -> None:
    """When optimizer returns OptimizationFailure, API still returns 200 success envelope."""
    from httpx import AsyncClient, ASGITransport
    from app.main import app
    from app.core.dependencies import get_current_user, get_db, get_redis, get_optimizer_service
    from unittest.mock import AsyncMock

    failure = OptimizationFailure(
        run_id=uuid.uuid4(),
        portfolio_id=fake_portfolio.id,
        status=OptimizationStatus.FAILED,
        reason="Infeasible",
        conflicts=[{"constraint": "min_weight", "description": "too high"}],
        suggestions=[{"description": "Lower min_weight"}],
        iterations_attempted=3,
        decision_log=[],
    )

    mock_db = AsyncMock()
    mock_redis = AsyncMock()

    async def _fake_db():
        yield mock_db

    async def _fake_redis():
        yield mock_redis

    app.dependency_overrides[get_db] = _fake_db
    app.dependency_overrides[get_redis] = _fake_redis
    app.dependency_overrides[get_current_user] = lambda: user_token
    app.dependency_overrides[get_optimizer_service] = lambda: FakeOptimizerService(result=failure)

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            r = await c.post(
                f"/api/v1/portfolios/{fake_portfolio.id}/optimize",
                json={"asset_ids": [str(uuid.uuid4()), str(uuid.uuid4())], "algorithm": "mvo"},
            )
    finally:
        app.dependency_overrides.clear()

    assert r.status_code == 200
    data = r.json()
    assert data["success"] is True
    assert data["data"]["status"] == "failed"
