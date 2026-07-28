"""OptimizerService — orchestrates the full portfolio optimization pipeline.

Responsibilities:
1. Load portfolio positions and price history from the database
2. Fetch the risk-free rate from MarketDataService
3. Run feasibility pre-check against ConstraintSet
4. Create an OptimizationRun record (status=running)
5. Dispatch to MVO or Black-Litterman engine via ConstraintResolver
6. Persist the OptimizationResult and DecisionLog entries
7. Update OptimizationRun status to completed/failed

All financial arithmetic uses Decimal. Float is only used inside the
MVO/BL engines where numpy/scipy require it. Results are converted back
to Decimal before leaving the engine layer.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import numpy as np
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.domain.constraints.entities import ConstraintSet
from app.domain.optimizer.entities import (
    InvestorView,
    OptimizationAlgorithm,
    OptimizationFailure,
    OptimizationObjective,
    OptimizationRequest,
    OptimizationResult,
    OptimizationStatus,
    ViewType,
)
from app.infrastructure.database.models.optimization import (
    InvestorViewORM,
    OptimizationResultORM,
    OptimizationRunORM,
)
from app.services.optimizer.black_litterman import BlackLittermanEngine
from app.services.optimizer.constraint_resolver import ConstraintResolver, ResolverContext
from app.services.optimizer.mvo_engine import MVOEngine, _mean_historical_return, _ledoit_wolf_cov
from app.services.optimizer.user_view_provider import UserViewProvider


class OptimizerService:
    """Portfolio optimizer orchestrator.

    One service instance per request. All state is held in local variables
    or the DB session — never on `self` beyond __init__.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._mvo = MVOEngine()

    # ══════════════════════════════════════════════════════════════════════
    # PUBLIC INTERFACE
    # ══════════════════════════════════════════════════════════════════════

    async def optimize(
        self,
        request: OptimizationRequest,
    ) -> OptimizationResult | OptimizationFailure:
        """Run the full optimization pipeline for a portfolio.

        Args:
            request: validated OptimizationRequest domain object.

        Returns:
            OptimizationResult on success or OptimizationFailure if infeasible.
        """
        # ── 1. Load price history ─────────────────────────────────────────
        price_matrix, asset_ids, tickers = await self._load_price_matrix(
            request.asset_ids, request.lookback_days
        )
        if price_matrix.shape[0] < 30:
            return OptimizationFailure(
                run_id=uuid.uuid4(),
                portfolio_id=request.portfolio_id,
                status=OptimizationStatus.INFEASIBLE,
                reason="Insufficient price history. Need at least 30 trading days.",
                conflicts=[{"constraint": "price_history", "description": "< 30 days of price data"}],
                suggestions=[{"description": "Add assets with longer available price history."}],
                iterations_attempted=0,
                decision_log=[],
            )

        n = len(asset_ids)
        if n < 2:
            return OptimizationFailure(
                run_id=uuid.uuid4(),
                portfolio_id=request.portfolio_id,
                status=OptimizationStatus.INFEASIBLE,
                reason="Need at least 2 assets in the universe to optimize.",
                conflicts=[{"constraint": "universe_size", "description": f"Only {n} asset(s) available."}],
                suggestions=[{"description": "Add more assets to the portfolio."}],
                iterations_attempted=0,
                decision_log=[],
            )

        # ── 2. Compute current portfolio weights ──────────────────────────
        current_weights = await self._load_current_weights(request.portfolio_id, asset_ids)

        # ── 3. Risk-free rate ─────────────────────────────────────────────
        risk_free_rate = float(request.risk_free_rate)

        # ── 4. Create OptimizationRun DB record ───────────────────────────
        run_orm = OptimizationRunORM(
            id=uuid.uuid4(),
            portfolio_id=request.portfolio_id,
            goal_id=request.goal_id,
            algorithm=request.algorithm.value,
            objective=request.objective.value,
            status=OptimizationStatus.RUNNING.value,
            iterations_used=0,
            components_requested=["optimizer"],
            components_completed=[],
            constraint_overrides=request.constraint_overrides,
        )
        self._session.add(run_orm)
        await self._session.flush()   # get the generated PK without committing

        # ── 5. Persist investor views if BL ──────────────────────────────
        if request.algorithm == OptimizationAlgorithm.BLACK_LITTERMAN:
            await self._persist_views(run_orm.id, request.investor_views)

        # ── 6. Compute BL returns if requested ───────────────────────────
        bl_returns = None
        if request.algorithm == OptimizationAlgorithm.BLACK_LITTERMAN:
            view_provider = UserViewProvider(self._session, run_orm.id)
            bl_engine = BlackLittermanEngine(view_provider)
            bl_returns = await bl_engine.compute_bl_returns(
                portfolio_id=request.portfolio_id,
                user_id=request.user_id,
                price_matrix=price_matrix,
                asset_ids=asset_ids,
                risk_free_rate=risk_free_rate,
                tau=float(request.tau),
            )

        # ── 7. Build resolver context ─────────────────────────────────────
        ctx = ResolverContext(
            run_id=run_orm.id,
            portfolio_id=request.portfolio_id,
            algorithm=request.algorithm,
            objective=request.objective,
            asset_ids=asset_ids,
            asset_tickers=tickers,
            price_matrix=price_matrix,
            current_weights=current_weights,
            risk_free_rate=risk_free_rate,
            min_weight=float(request.min_weight),
            max_weight=float(request.max_weight),
            max_volatility=float(request.max_volatility) if request.max_volatility else None,
            min_return=float(request.min_return) if request.min_return else None,
            bl_returns=bl_returns,
        )

        # ── 8. Run 3-iteration constraint resolver ────────────────────────
        resolver = ConstraintResolver(self._mvo)
        outcome = await resolver.resolve(ctx)

        # ── 9. Persist result ─────────────────────────────────────────────
        if isinstance(outcome, OptimizationResult):
            await self._persist_result(run_orm, outcome)
            await self._session.commit()
        else:
            run_orm.status = OptimizationStatus.FAILED.value
            run_orm.iterations_used = outcome.iterations_attempted
            run_orm.error_code = "OPTIMIZATION_FAILED"
            run_orm.error_message = outcome.reason
            run_orm.completed_at = datetime.now(UTC)
            await self._session.commit()

        return outcome

    async def get_constraint_set(
        self,
        portfolio_id: uuid.UUID,
        user_id: uuid.UUID,
    ):
        """Load the ConstraintSet for a portfolio (returns None if not set).

        Tenant-isolation: verifies portfolio belongs to user_id before loading.
        """
        from app.infrastructure.database.models.portfolio import PortfolioORM
        from app.infrastructure.database.models.optimization import ConstraintSetORM
        from app.domain.constraints.entities import ConstraintSet

        # Verify portfolio ownership
        portfolio_result = await self._session.execute(
            select(PortfolioORM).where(
                PortfolioORM.id == portfolio_id,
                PortfolioORM.user_id == user_id,
                PortfolioORM.is_active.is_(True),
            )
        )
        portfolio = portfolio_result.scalar_one_or_none()
        if portfolio is None:
            raise NotFoundError("Portfolio", portfolio_id)

        cs_result = await self._session.execute(
            select(ConstraintSetORM).where(
                ConstraintSetORM.portfolio_id == portfolio_id
            )
        )
        cs_orm = cs_result.scalar_one_or_none()
        if cs_orm is None:
            return None

        from datetime import UTC, datetime
        from decimal import Decimal
        return ConstraintSet(
            id=cs_orm.id,
            portfolio_id=cs_orm.portfolio_id,
            name=cs_orm.name,
            risk_profile=cs_orm.risk_profile,
            max_single_asset_weight=Decimal(cs_orm.max_single_asset_weight),
            min_single_asset_weight=Decimal(cs_orm.min_single_asset_weight),
            max_portfolio_volatility=Decimal(cs_orm.max_portfolio_volatility) if cs_orm.max_portfolio_volatility else None,
            min_expected_return=Decimal(cs_orm.min_expected_return) if cs_orm.min_expected_return else None,
            max_cvar_95=Decimal(cs_orm.max_cvar_95) if cs_orm.max_cvar_95 else None,
            sector_limits=cs_orm.sector_limits,
            excluded_asset_ids=cs_orm.excluded_asset_ids,
            esg_filter_enabled=cs_orm.esg_filter_enabled,
            created_at=cs_orm.created_at,
            updated_at=cs_orm.updated_at,
        )

    async def get_run(
        self, run_id: uuid.UUID, portfolio_id: uuid.UUID, user_id: uuid.UUID
    ) -> OptimizationRunORM:
        """Fetch a specific optimization run, enforcing tenant isolation."""
        from app.infrastructure.database.models.portfolio import PortfolioORM
        result = await self._session.execute(
            select(OptimizationRunORM)
            .join(PortfolioORM, OptimizationRunORM.portfolio_id == PortfolioORM.id)
            .where(
                OptimizationRunORM.id == run_id,
                OptimizationRunORM.portfolio_id == portfolio_id,
                PortfolioORM.user_id == user_id,
            )
        )
        run = result.scalar_one_or_none()
        if run is None:
            raise NotFoundError("OptimizationRun", run_id)
        return run

    async def list_runs(
        self, portfolio_id: uuid.UUID, user_id: uuid.UUID, limit: int = 20
    ) -> list[OptimizationRunORM]:
        """List optimization runs for a portfolio, newest first."""
        from app.infrastructure.database.models.portfolio import PortfolioORM
        result = await self._session.execute(
            select(OptimizationRunORM)
            .join(PortfolioORM, OptimizationRunORM.portfolio_id == PortfolioORM.id)
            .where(
                OptimizationRunORM.portfolio_id == portfolio_id,
                PortfolioORM.user_id == user_id,
            )
            .order_by(OptimizationRunORM.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    # ══════════════════════════════════════════════════════════════════════
    # PRIVATE HELPERS
    # ══════════════════════════════════════════════════════════════════════

    async def _load_price_matrix(
        self,
        asset_ids: list[uuid.UUID],
        lookback_days: int,
    ) -> tuple[np.ndarray, list[uuid.UUID], list[str]]:
        """Load closing prices from price_history for all requested assets.

        Returns only assets that have >= 30 days of price data.
        Aligns data on common trading dates (inner join on date).
        """
        from app.infrastructure.database.models.assets import AssetORM
        from app.infrastructure.database.models.market_data import PriceHistoryORM

        # Fetch closing prices for the requested assets
        result = await self._session.execute(
            select(
                PriceHistoryORM.asset_id,
                PriceHistoryORM.date,
                PriceHistoryORM.close_price,
                AssetORM.ticker,
            )
            .join(AssetORM, PriceHistoryORM.asset_id == AssetORM.id)
            .where(
                PriceHistoryORM.asset_id.in_(asset_ids),
            )
            .order_by(PriceHistoryORM.asset_id, PriceHistoryORM.date)
            .limit(lookback_days * len(asset_ids) + 100)
        )
        rows = result.all()

        if not rows:
            return np.empty((0, 0)), [], []

        # Organize into {asset_id: {date: close}}
        from collections import defaultdict
        prices: dict[uuid.UUID, dict] = defaultdict(dict)
        tickers: dict[uuid.UUID, str] = {}
        for row in rows:
            prices[row.asset_id][row.date] = float(row.close_price)
            tickers[row.asset_id] = row.ticker

        # Find common dates (inner join) with enough history
        if not prices:
            return np.empty((0, 0)), [], []

        common_dates = sorted(
            set.intersection(*[set(d.keys()) for d in prices.values()])
        )[-lookback_days:]

        if len(common_dates) < 2:
            return np.empty((0, 0)), [], []

        # Filter assets that have data on all common dates
        valid_asset_ids = [
            aid for aid in asset_ids
            if aid in prices and all(d in prices[aid] for d in common_dates)
        ]

        if not valid_asset_ids:
            return np.empty((0, 0)), [], []

        price_matrix = np.array([
            [prices[aid][date] for aid in valid_asset_ids]
            for date in common_dates
        ])  # shape: (T, N)

        valid_tickers = [tickers[aid] for aid in valid_asset_ids]
        return price_matrix, valid_asset_ids, valid_tickers

    async def _load_current_weights(
        self,
        portfolio_id: uuid.UUID,
        asset_ids: list[uuid.UUID],
    ) -> np.ndarray:
        """Load current target weights for the given assets.

        Returns shape (N,) array matching order of asset_ids.
        Assets with no position get weight 0.0.
        """
        from app.infrastructure.database.models.portfolio import PositionORM
        result = await self._session.execute(
            select(PositionORM.asset_id, PositionORM.target_weight)
            .where(
                PositionORM.portfolio_id == portfolio_id,
                PositionORM.asset_id.in_(asset_ids),
            )
        )
        rows = result.all()
        weight_map = {
            row.asset_id: float(row.target_weight) if row.target_weight else 0.0
            for row in rows
        }
        return np.array([weight_map.get(aid, 0.0) for aid in asset_ids])

    async def _persist_views(
        self,
        run_id: uuid.UUID,
        views: list[InvestorView],
    ) -> None:
        for view in views:
            self._session.add(InvestorViewORM(
                id=uuid.uuid4(),
                optimization_run_id=run_id,
                asset_id=view.asset_id,
                view_type=view.view_type.value,
                expected_return=str(view.expected_return),
                confidence_level=str(view.confidence_level),
                reference_asset_id=view.reference_asset_id,
            ))

    async def _persist_result(
        self,
        run_orm: OptimizationRunORM,
        result: OptimizationResult,
    ) -> None:
        """Persist OptimizationResult and DecisionLog entries to the database."""
        # Update run status
        run_orm.status = OptimizationStatus.COMPLETED.value
        run_orm.iterations_used = result.iterations_used
        run_orm.fallback_strategy_used = result.fallback_strategy_used
        run_orm.completed_at = result.completed_at
        run_orm.components_completed = ["optimizer"]

        # Optimal weights JSONB: {ticker: weight_fraction_str}
        optimal_weights = {a.ticker: str(a.optimal_weight) for a in result.allocations}
        current_weights = {a.ticker: str(a.current_weight) for a in result.allocations}

        # Efficient frontier serialization
        frontier_data = None
        if result.efficient_frontier:
            frontier_data = [
                {
                    "target_return": str(p.target_return),
                    "min_volatility": str(p.min_volatility),
                    "sharpe_ratio": str(p.sharpe_ratio),
                }
                for p in result.efficient_frontier
            ]

        result_orm = OptimizationResultORM(
            id=uuid.uuid4(),
            optimization_run_id=run_orm.id,
            optimal_weights=optimal_weights,
            expected_return=str(result.optimal_metrics.expected_return),
            expected_volatility=str(result.optimal_metrics.expected_volatility),
            sharpe_ratio=str(result.optimal_metrics.sharpe_ratio),
            current_weights=current_weights,
            current_expected_return=(
                str(result.current_metrics.expected_return) if result.current_metrics else None
            ),
            current_expected_volatility=(
                str(result.current_metrics.expected_volatility) if result.current_metrics else None
            ),
            current_sharpe_ratio=(
                str(result.current_metrics.sharpe_ratio) if result.current_metrics else None
            ),
            efficient_frontier=frontier_data,
            risk_free_rate=str(result.risk_free_rate),
            return_estimator_used=result.return_estimator_used,
            covariance_estimator_used=result.covariance_estimator_used,
        )
        self._session.add(result_orm)

        # Persist decision log entries
        from app.infrastructure.database.models.decision_log import DecisionLogEntryORM
        for entry in result.decision_log:
            self._session.add(DecisionLogEntryORM(
                id=uuid.uuid4(),
                optimization_run_id=run_orm.id,
                rule_id=entry.rule_id,
                rule_name=entry.rule_name,
                status=entry.status,
                triggered_by=entry.triggered_by,
                original_state=entry.original_weights,
                adjusted_state=entry.adjusted_weights,
                adjustment_reason=entry.adjustment_reason,
                mathematical_impact=entry.mathematical_impact,
                timestamp=entry.timestamp,
            ))
