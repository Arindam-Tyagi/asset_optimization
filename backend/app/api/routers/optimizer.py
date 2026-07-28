"""Portfolio Optimizer API router.

Endpoints:
  POST   /api/v1/portfolios/{portfolio_id}/optimize
         → Synchronous optimize (Phase 3, V1)
            Note: Phase 6 will add async background dispatch + SSE streaming.

  GET    /api/v1/portfolios/{portfolio_id}/optimize
         → List past optimization runs for this portfolio.

  GET    /api/v1/portfolios/{portfolio_id}/optimize/{run_id}
         → Get a specific optimization run by ID.
"""
from __future__ import annotations

import uuid
from decimal import Decimal

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from app.core.dependencies import CurrentUser, OptimizerServiceDep
from app.core.exceptions import (
    ConstraintInfeasibleError,
    NotFoundError,
)
from app.domain.optimizer.entities import (
    InvestorView,
    OptimizationAlgorithm,
    OptimizationFailure,
    OptimizationObjective,
    OptimizationRequest,
    OptimizationResult,
    ViewType,
)
from app.schemas.common import SuccessResponse
from app.schemas.optimizer import (
    OptimizationFailureResponse,
    OptimizationResultResponse,
    OptimizationRunSummaryResponse,
    OptimizeRequest,
)

router = APIRouter(prefix="/portfolios/{portfolio_id}/optimize", tags=["Optimizer"])


# ══════════════════════════════════════════════════════════════════════════
# POST — Run optimization
# ══════════════════════════════════════════════════════════════════════════

@router.post(
    "",
    status_code=status.HTTP_200_OK,
    response_model=SuccessResponse[OptimizationResultResponse | OptimizationFailureResponse],
)
async def run_optimization(
    portfolio_id: uuid.UUID,
    body: OptimizeRequest,
    current_user: CurrentUser,
    service: OptimizerServiceDep,
) -> SuccessResponse:
    """Run a portfolio optimization.

    Builds the OptimizationRequest, dispatches to OptimizerService, and
    returns either a complete OptimizationResultResponse (success) or an
    OptimizationFailureResponse (infeasible or solver failure).

    V1 Note: This endpoint is synchronous. Phase 6 will move compute to
    background workers with SSE progress streaming.
    """
    # ── Fetch constraint set for this portfolio ──────────────────────────
    constraint_set = await service.get_constraint_set(portfolio_id, current_user.id)

    # ── Build OptimizationRequest from body + portfolio constraints ──────
    request = _build_request(portfolio_id, current_user.id, body, constraint_set)

    # ── Dispatch to optimizer ────────────────────────────────────────────
    outcome = await service.optimize(request)

    # ── Map result to response ───────────────────────────────────────────
    if isinstance(outcome, OptimizationResult):
        return SuccessResponse(data=OptimizationResultResponse.from_domain(outcome))

    # OptimizationFailure — still returns HTTP 200 with failure envelope
    # (422 would be wrong here — the request was valid, the math failed)
    return SuccessResponse(
        data=OptimizationFailureResponse(
            run_id=outcome.run_id,
            portfolio_id=outcome.portfolio_id,
            status=outcome.status.value,
            reason=outcome.reason,
            conflicts=outcome.conflicts,
            suggestions=outcome.suggestions,
            iterations_attempted=outcome.iterations_attempted,
        )
    )


# ══════════════════════════════════════════════════════════════════════════
# GET — List past runs
# ══════════════════════════════════════════════════════════════════════════

@router.get(
    "",
    response_model=SuccessResponse[list[OptimizationRunSummaryResponse]],
)
async def list_optimization_runs(
    portfolio_id: uuid.UUID,
    current_user: CurrentUser,
    service: OptimizerServiceDep,
) -> SuccessResponse:
    """List the most recent 20 optimization runs for a portfolio."""
    runs = await service.list_runs(portfolio_id, current_user.id)
    return SuccessResponse(
        data=[
            OptimizationRunSummaryResponse(
                run_id=run.id,
                algorithm=run.algorithm,
                objective=run.objective,
                status=run.status,
                iterations_used=run.iterations_used,
                fallback_strategy_used=run.fallback_strategy_used,
                created_at=run.created_at,
                completed_at=run.completed_at,
            )
            for run in runs
        ]
    )


# ══════════════════════════════════════════════════════════════════════════
# GET — Single run detail
# ══════════════════════════════════════════════════════════════════════════

@router.get(
    "/{run_id}",
    response_model=SuccessResponse[OptimizationRunSummaryResponse],
)
async def get_optimization_run(
    portfolio_id: uuid.UUID,
    run_id: uuid.UUID,
    current_user: CurrentUser,
    service: OptimizerServiceDep,
) -> SuccessResponse:
    """Get a specific optimization run by ID."""
    run = await service.get_run(run_id, portfolio_id, current_user.id)
    return SuccessResponse(
        data=OptimizationRunSummaryResponse(
            run_id=run.id,
            algorithm=run.algorithm,
            objective=run.objective,
            status=run.status,
            iterations_used=run.iterations_used,
            fallback_strategy_used=run.fallback_strategy_used,
            created_at=run.created_at,
            completed_at=run.completed_at,
        )
    )


# ══════════════════════════════════════════════════════════════════════════
# PRIVATE HELPERS
# ══════════════════════════════════════════════════════════════════════════

def _build_request(
    portfolio_id: uuid.UUID,
    user_id: uuid.UUID,
    body: OptimizeRequest,
    constraint_set,  # ConstraintSet | None
) -> OptimizationRequest:
    """Merge request body with portfolio ConstraintSet into an OptimizationRequest.

    Request body fields take precedence over portfolio-level constraints,
    allowing per-run overrides.
    """
    # Default constraint values from ConstraintSet, overridden by body
    max_weight = Decimal(body.max_weight) if body.max_weight else (
        constraint_set.max_single_asset_weight if constraint_set else Decimal("0.30")
    )
    min_weight = Decimal(body.min_weight) if body.min_weight else (
        constraint_set.min_single_asset_weight if constraint_set else Decimal("0.01")
    )
    max_volatility = Decimal(body.max_volatility) if body.max_volatility else (
        constraint_set.max_portfolio_volatility if constraint_set else None
    )
    min_return = Decimal(body.min_return) if body.min_return else (
        constraint_set.min_expected_return if constraint_set else None
    )

    # Convert investor views
    investor_views = [
        InvestorView(
            asset_id=v.asset_id,
            view_type=ViewType(v.view_type),
            expected_return=Decimal(v.expected_return),
            confidence_level=Decimal(v.confidence_level),
            reference_asset_id=v.reference_asset_id,
        )
        for v in body.investor_views
    ]

    return OptimizationRequest(
        portfolio_id=portfolio_id,
        user_id=user_id,
        algorithm=OptimizationAlgorithm(body.algorithm),
        objective=OptimizationObjective(body.objective),
        asset_ids=body.asset_ids,
        lookback_days=body.lookback_days,
        max_weight=max_weight,
        min_weight=min_weight,
        max_volatility=max_volatility,
        min_return=min_return,
        investor_views=investor_views,
        tau=Decimal(body.tau) if body.tau else Decimal("0.05"),
        goal_id=body.goal_id,
    )
