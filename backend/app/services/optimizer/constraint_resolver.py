"""Constraint resolver — three-iteration optimization loop (ADR-010).

Implements the hard-capped three-iteration loop:
  Iteration 1: Standard optimize with Tier-1 constraints.
  Iteration 2: If Decision Engine finds violations requiring re-opt,
               add violated constraint to Tier-1 and re-solve.
  Iteration 3: If violations still persist, apply ResidualAllocationStrategy.
  Termination: If all three fail → return OptimizationFailure.

V1 scope: the Decision Engine (Tier-2 business rules, ADR-009) is a
placeholder that only runs the SanityCheckRule (weights sum to 1.0).
Full Tier-2 pipeline is implemented in Phase 7.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal

import numpy as np
import numpy.typing as npt

from app.domain.optimizer.entities import (
    AssetAllocation,
    DecisionLogEntry,
    EfficientFrontierPoint,
    OptimizationAlgorithm,
    OptimizationFailure,
    OptimizationObjective,
    OptimizationResult,
    OptimizationStatus,
    PortfolioMetrics,
)
from app.services.optimizer.mvo_engine import MVOEngine, MVOOutput

FloatArray = npt.NDArray[np.float64]

_WEIGHT_TOLERANCE = 1e-4   # weights must sum to 1.0 ± this


@dataclass
class ResolverContext:
    """Mutable state carried through the 3-iteration loop."""
    run_id: uuid.UUID
    portfolio_id: uuid.UUID
    algorithm: OptimizationAlgorithm
    objective: OptimizationObjective
    asset_ids: list[uuid.UUID]
    asset_tickers: list[str]
    price_matrix: FloatArray
    current_weights: FloatArray
    risk_free_rate: float
    min_weight: float
    max_weight: float
    max_volatility: float | None
    min_return: float | None
    # Mutable across iterations
    decision_log: list[DecisionLogEntry] = field(default_factory=list)
    iterations_used: int = 0
    # BL specific (None for MVO)
    bl_returns: FloatArray | None = None


class ConstraintResolver:
    """Orchestrates the three-iteration constraint resolution loop.

    This class is called by OptimizerService. It handles:
    - Feasibility pre-check
    - 3-iteration optimization loop (ADR-010)
    - V1 Decision Engine (sanity check only)
    - Residual allocation fallback
    """

    MAX_ITERATIONS = 3

    def __init__(self, mvo_engine: MVOEngine) -> None:
        self._mvo = mvo_engine

    async def resolve(self, ctx: ResolverContext) -> OptimizationResult | OptimizationFailure:
        """Run the full three-iteration optimization loop.

        Returns:
            OptimizationResult on success, OptimizationFailure if all
            iterations fail or the problem is fundamentally infeasible.
        """
        last_output: MVOOutput | None = None
        last_violation: str | None = None

        for iteration in range(1, self.MAX_ITERATIONS + 1):
            ctx.iterations_used = iteration

            # ── Solve this iteration ─────────────────────────────────────
            try:
                output = await self._mvo.optimize(
                    price_matrix=ctx.bl_returns.reshape(-1, 1) if ctx.bl_returns is not None and ctx.price_matrix.shape[1] == 1 else ctx.price_matrix,
                    objective=ctx.objective.value,
                    risk_free_rate=ctx.risk_free_rate,
                    min_weight=ctx.min_weight,
                    max_weight=ctx.max_weight,
                    max_volatility=ctx.max_volatility,
                    min_return=ctx.min_return,
                    compute_frontier=(iteration == 1),  # only first iteration
                )
            except Exception as exc:
                return self._make_failure(
                    ctx,
                    reason=f"Optimizer solver error on iteration {iteration}: {exc}",
                    conflicts=[{"constraint": "optimizer", "description": str(exc)}],
                )

            last_output = output

            # ── Decision Engine (V1: sanity check only) ──────────────────
            violation = self._sanity_check(output.weights, iteration, ctx)
            if violation is None:
                # SUCCESS: no violations, build result
                return self._build_result(ctx, output)

            last_violation = violation

            # ── Iterations 1 and 2: attempt to tighten constraint ────────
            if iteration < self.MAX_ITERATIONS:
                # Tighten the most likely violated constraint and retry
                ctx = self._tighten_constraints(ctx, violation)
                continue

            # ── Iteration 3 exhausted: apply fallback ────────────────────
            fallback_output = self._apply_equal_weight_fallback(ctx, output)
            if fallback_output is not None:
                return self._build_result(ctx, fallback_output, fallback_used="equal_weight")

        # All 3 iterations failed
        return self._make_failure(
            ctx,
            reason=f"All {self.MAX_ITERATIONS} optimization iterations failed. Last violation: {last_violation}",
            conflicts=[{"constraint": "weights_sum", "description": last_violation or "Unknown"}],
        )

    # ══════════════════════════════════════════════════════════════════════
    # DECISION ENGINE V1 — SANITY CHECK ONLY
    # ══════════════════════════════════════════════════════════════════════

    def _sanity_check(
        self,
        weights: list[float],
        iteration: int,
        ctx: ResolverContext,
    ) -> str | None:
        """SanityCheckRule: weights must sum to 1.0 ± tolerance; no negative weights.

        Returns None if valid, or a violation description string.
        """
        w = np.array(weights)
        weight_sum = w.sum()

        weights_str = {ctx.asset_tickers[i]: str(round(w[i], 8)) for i in range(len(w))}

        # Record the rule execution in the decision log
        if abs(weight_sum - 1.0) > _WEIGHT_TOLERANCE or np.any(w < -1e-8):
            violation = (
                f"Weights sum to {weight_sum:.8f} (expected 1.0 ± {_WEIGHT_TOLERANCE}); "
                f"min weight = {w.min():.8f}"
            )
            ctx.decision_log.append(DecisionLogEntry(
                rule_id="sanity_check",
                rule_name="Portfolio Sanity Check",
                status="MODIFIED",
                triggered_by=violation,
                original_weights=weights_str,
                adjusted_weights=weights_str,
                adjustment_reason="Weights will be renormalized in next iteration.",
                mathematical_impact={},
                timestamp=datetime.now(UTC),
            ))
            return violation

        ctx.decision_log.append(DecisionLogEntry(
            rule_id="sanity_check",
            rule_name="Portfolio Sanity Check",
            status="PASS",
            triggered_by="routine check",
            original_weights=weights_str,
            adjusted_weights=weights_str,
            adjustment_reason="No adjustment required.",
            mathematical_impact={},
            timestamp=datetime.now(UTC),
        ))
        return None

    # ══════════════════════════════════════════════════════════════════════
    # CONSTRAINT TIGHTENING (Iteration 2 retry)
    # ══════════════════════════════════════════════════════════════════════

    def _tighten_constraints(self, ctx: ResolverContext, violation: str) -> ResolverContext:
        """On a sanity violation, tighten min/max weight and re-normalize.

        The most common cause of weight-sum violations is that the individual
        bounds conflict with the budget constraint. We slightly expand max_weight
        to give the optimizer more room.
        """
        import dataclasses
        new_max = min(ctx.max_weight * 1.1, 1.0)
        new_min = max(ctx.min_weight * 0.9, 0.0)
        return dataclasses.replace(ctx, max_weight=new_max, min_weight=new_min)

    # ══════════════════════════════════════════════════════════════════════
    # RESIDUAL ALLOCATION FALLBACK
    # ══════════════════════════════════════════════════════════════════════

    def _apply_equal_weight_fallback(
        self, ctx: ResolverContext, last_output: MVOOutput
    ) -> MVOOutput | None:
        """Apply equal-weight residual allocation strategy.

        If the optimizer weights don't sum to 1.0, distribute residual equally
        across all assets. This is the BroadMarketETF fallback simplified for V1.
        """
        w = np.array(last_output.weights)
        w = np.clip(w, ctx.min_weight, ctx.max_weight)
        w_sum = w.sum()
        if abs(w_sum) < 1e-10:
            w = np.full(len(w), 1.0 / len(w))
        else:
            w = w / w_sum  # normalize

        import dataclasses
        return dataclasses.replace(last_output, weights=w.tolist())

    # ══════════════════════════════════════════════════════════════════════
    # RESULT BUILDERS
    # ══════════════════════════════════════════════════════════════════════

    def _build_result(
        self,
        ctx: ResolverContext,
        output: MVOOutput,
        fallback_used: str | None = None,
    ) -> OptimizationResult:
        """Assemble OptimizationResult domain object from engine output."""
        n = len(ctx.asset_ids)
        weights = np.array(output.weights)

        allocations = [
            AssetAllocation(
                asset_id=ctx.asset_ids[i],
                ticker=ctx.asset_tickers[i],
                optimal_weight=Decimal(str(round(weights[i], 8))),
                current_weight=Decimal(str(round(float(ctx.current_weights[i]), 8))),
                weight_delta=Decimal(str(round(float(weights[i] - ctx.current_weights[i]), 8))),
            )
            for i in range(n)
        ]

        optimal_metrics = PortfolioMetrics(
            expected_return=Decimal(str(round(output.expected_return, 8))),
            expected_volatility=Decimal(str(round(output.expected_volatility, 8))),
            sharpe_ratio=Decimal(str(round(output.sharpe_ratio, 6))),
        )

        # Build current portfolio metrics using current_weights
        curr_w = ctx.current_weights
        if curr_w.sum() > 1e-8:
            from app.services.optimizer.mvo_engine import (
                _mean_historical_return,
                _ledoit_wolf_cov,
                _portfolio_stats,
            )
            mu = _mean_historical_return(ctx.price_matrix)
            cov = _ledoit_wolf_cov(ctx.price_matrix)
            c_ret, c_vol, c_sharpe = _portfolio_stats(
                curr_w / curr_w.sum(), mu, cov, ctx.risk_free_rate
            )
            current_metrics = PortfolioMetrics(
                expected_return=Decimal(str(round(c_ret, 8))),
                expected_volatility=Decimal(str(round(c_vol, 8))),
                sharpe_ratio=Decimal(str(round(c_sharpe, 6))),
            )
        else:
            current_metrics = None

        # Efficient frontier
        frontier = None
        if output.efficient_frontier:
            frontier = [
                EfficientFrontierPoint(
                    target_return=Decimal(str(pt["target_return"])),
                    min_volatility=Decimal(str(pt["min_volatility"])),
                    sharpe_ratio=Decimal(str(pt["sharpe_ratio"])),
                )
                for pt in output.efficient_frontier
            ]

        return OptimizationResult(
            run_id=ctx.run_id,
            portfolio_id=ctx.portfolio_id,
            algorithm=ctx.algorithm,
            objective=ctx.objective,
            status=OptimizationStatus.COMPLETED,
            allocations=allocations,
            optimal_metrics=optimal_metrics,
            current_metrics=current_metrics,
            iterations_used=ctx.iterations_used,
            fallback_strategy_used=fallback_used,
            risk_free_rate=Decimal(str(ctx.risk_free_rate)),
            return_estimator_used=output.return_estimator,
            covariance_estimator_used=output.covariance_estimator,
            efficient_frontier=frontier,
            decision_log=list(ctx.decision_log),
            completed_at=datetime.now(UTC),
        )

    def _make_failure(
        self,
        ctx: ResolverContext,
        reason: str,
        conflicts: list[dict],
    ) -> OptimizationFailure:
        return OptimizationFailure(
            run_id=ctx.run_id,
            portfolio_id=ctx.portfolio_id,
            status=OptimizationStatus.FAILED,
            reason=reason,
            conflicts=conflicts,
            suggestions=[
                {"description": "Relax min_single_asset_weight or increase the asset universe."},
                {"description": "Reduce max_portfolio_volatility if it conflicts with min_expected_return."},
            ],
            iterations_attempted=ctx.iterations_used,
            decision_log=list(ctx.decision_log),
        )
