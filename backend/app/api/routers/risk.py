"""Risk Analytics API Router — Phase 4.

Endpoints:
  POST /api/v1/portfolios/{portfolio_id}/optimize/{run_id}/analysis
       → Trigger all 4 Phase 4 engines (synchronous in Phase 4; async in Phase 6)

  GET  /api/v1/portfolios/{portfolio_id}/optimize/{run_id}/risk
       → Risk metrics (VaR, CVaR, Sharpe, Sortino, drawdown, etc.)

  GET  /api/v1/portfolios/{portfolio_id}/optimize/{run_id}/stress-tests
       → 4 historical stress scenario results

  GET  /api/v1/portfolios/{portfolio_id}/optimize/{run_id}/monte-carlo
       → Monte Carlo simulation results with fan chart data

  GET  /api/v1/portfolios/{portfolio_id}/optimize/{run_id}/forecasts
       → ARIMA price forecasts per asset
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, status

from app.core.dependencies import CurrentUser, RiskServiceDep
from app.schemas.common import SuccessResponse
from app.schemas.risk import (
    ForecastResultResponse,
    MonteCarloResponse,
    RiskAnalyticsResponse,
    RunAnalysisRequest,
    RunAnalysisResponse,
    StressTestResultResponse,
    forecast_to_response,
    mc_to_response,
    risk_to_response,
)

router = APIRouter(
    prefix="/portfolios/{portfolio_id}/optimize/{run_id}",
    tags=["Risk Analytics"],
)


# ══════════════════════════════════════════════════════════════════════════
# POST — Trigger full Phase 4 analysis
# ══════════════════════════════════════════════════════════════════════════

@router.post(
    "/analysis",
    status_code=status.HTTP_200_OK,
    response_model=SuccessResponse[RunAnalysisResponse],
)
async def run_analysis(
    portfolio_id: uuid.UUID,
    run_id: uuid.UUID,
    body: RunAnalysisRequest,
    current_user: CurrentUser,
    service: RiskServiceDep,
) -> SuccessResponse:
    """Trigger all Phase 4 analytical engines for an optimization run.

    Runs synchronously in Phase 4. Phase 6 will migrate this to a
    background ARQ worker with SSE progress streaming.

    Engines run in sequence:
    1. RiskAnalyticsEngine (VaR, CVaR, ratios, drawdown)
    2. StressTestEngine (4 historical scenarios)
    3. GBMMonteCarloEngine (10,000 simulations)
    4. ARIMAForecaster (90-day per-asset price forecasts)
    """
    result = await service.run_full_analysis(
        run_id=run_id,
        portfolio_id=portfolio_id,
        user_id=current_user.id,
        horizon_years=body.horizon_years,
        initial_value=float(body.initial_value),
        target_value=float(body.target_value) if body.target_value else None,
        run_arima=body.run_arima,
    )

    risk_resp = risk_to_response(result["risk"])

    stress_resp = [
        StressTestResultResponse(
            scenario=r.scenario.value,
            scenario_name=r.scenario_name,
            scenario_start=str(r.scenario_start),
            scenario_end=str(r.scenario_end),
            portfolio_return=str(r.portfolio_return),
            benchmark_return=str(r.benchmark_return) if r.benchmark_return else None,
            max_drawdown=str(r.max_drawdown),
            recovery_days=r.recovery_days,
            asset_returns={k: str(v) for k, v in r.asset_returns.items()},
        )
        for r in result["stress_tests"]
    ]

    mc_resp = mc_to_response(result["monte_carlo"])

    forecast_resp = [forecast_to_response(fc) for fc in result["forecasts"]]

    return SuccessResponse(
        data=RunAnalysisResponse(
            run_id=run_id,
            components_completed=["risk_analytics", "stress_test", "monte_carlo"] + (
                ["arima_forecasting"] if body.run_arima else []
            ),
            risk=risk_resp,
            stress_tests=stress_resp,
            monte_carlo=mc_resp,
            forecasts=forecast_resp,
        )
    )


# ══════════════════════════════════════════════════════════════════════════
# GET — Individual result endpoints
# ══════════════════════════════════════════════════════════════════════════

@router.get(
    "/risk",
    response_model=SuccessResponse[RiskAnalyticsResponse],
)
async def get_risk_result(
    portfolio_id: uuid.UUID,
    run_id: uuid.UUID,
    current_user: CurrentUser,
    service: RiskServiceDep,
) -> SuccessResponse:
    """Get risk analytics results for an optimization run."""
    orm = await service.get_risk_result(run_id, current_user.id)
    return SuccessResponse(data=risk_to_response(orm))


@router.get(
    "/stress-tests",
    response_model=SuccessResponse[list[StressTestResultResponse]],
)
async def get_stress_tests(
    portfolio_id: uuid.UUID,
    run_id: uuid.UUID,
    current_user: CurrentUser,
    service: RiskServiceDep,
) -> SuccessResponse:
    """Get stress test results for an optimization run."""
    from sqlalchemy import select
    from app.infrastructure.database.models.risk import StressTestResultORM
    result = await service._session.execute(
        select(StressTestResultORM).where(
            StressTestResultORM.optimization_run_id == run_id
        )
    )
    orms = result.scalars().all()
    return SuccessResponse(
        data=[
            StressTestResultResponse(
                scenario=orm.scenario_name.split(" ")[0].lower().replace("-", "_"),
                scenario_name=orm.scenario_name,
                scenario_start=orm.scenario_start,
                scenario_end=orm.scenario_end,
                portfolio_return=orm.portfolio_return,
                benchmark_return=orm.benchmark_return,
                max_drawdown=orm.max_drawdown,
                recovery_days=orm.recovery_days,
                asset_returns=orm.asset_returns or {},
            )
            for orm in orms
        ]
    )


@router.get(
    "/monte-carlo",
    response_model=SuccessResponse[MonteCarloResponse],
)
async def get_monte_carlo(
    portfolio_id: uuid.UUID,
    run_id: uuid.UUID,
    current_user: CurrentUser,
    service: RiskServiceDep,
) -> SuccessResponse:
    """Get Monte Carlo simulation results for an optimization run."""
    orm = await service.get_monte_carlo_result(run_id, current_user.id)
    return SuccessResponse(data=mc_to_response(orm))


@router.get(
    "/forecasts",
    response_model=SuccessResponse[list[ForecastResultResponse]],
)
async def get_forecasts(
    portfolio_id: uuid.UUID,
    run_id: uuid.UUID,
    current_user: CurrentUser,
    service: RiskServiceDep,
) -> SuccessResponse:
    """Get ARIMA price forecasts for all assets in an optimization run."""
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload
    from app.infrastructure.database.models.forecasting import ForecastResultORM, ForecastPointORM
    from app.domain.risk.entities import ARIMAForecastResult, ForecastPoint
    from decimal import Decimal
    result = await service._session.execute(
        select(ForecastResultORM)
        .options(selectinload(ForecastResultORM.points))
        .where(ForecastResultORM.optimization_run_id == run_id)
    )
    orms = result.scalars().all()
    responses = []
    for orm in orms:
        from app.infrastructure.database.models.assets import AssetORM
        asset_res = await service._session.execute(
            select(AssetORM.ticker).where(AssetORM.id == orm.asset_id)
        )
        ticker = asset_res.scalar_one_or_none() or "UNKNOWN"
        responses.append(ForecastResultResponse(
            asset_id=orm.asset_id,
            ticker=ticker,
            arima_order=f"ARIMA({orm.arima_order_p},{orm.arima_order_d},{orm.arima_order_q})",
            is_stationary=orm.is_stationary,
            adf_pvalue=orm.adf_pvalue,
            aic=orm.aic,
            horizon_days=orm.horizon_days,
            points=[
                ForecastPointResponse(
                    forecast_date=pt.forecast_date,
                    predicted_price=pt.predicted_price,
                    lower_80=pt.lower_80,
                    upper_80=pt.upper_80,
                    lower_95=pt.lower_95,
                    upper_95=pt.upper_95,
                )
                for pt in orm.points
            ],
        ))
    return SuccessResponse(data=responses)
