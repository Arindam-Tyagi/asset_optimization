"""Portfolios and Positions routers."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, status
from starlette.responses import Response

from app.core.dependencies import CurrentUser, DBSession, Pagination, PortfolioServiceDep
from app.schemas.common import PaginatedResponse, SuccessResponse
from app.schemas.portfolios import (
    CreatePortfolioRequest,
    PortfolioDetailResponse,
    PortfolioResponse,
    UpsertPositionRequest,
    PositionResponse,
    UpdatePortfolioRequest,
)

portfolios_router = APIRouter(prefix="/portfolios", tags=["Portfolios"])
positions_router = APIRouter(prefix="/portfolios", tags=["Positions"])


# ── Portfolios ────────────────────────────────────────────────────────────

@portfolios_router.post(
    "",
    response_model=SuccessResponse[PortfolioResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create a new portfolio",
)
async def create_portfolio(
    body: CreatePortfolioRequest,
    current_user: CurrentUser,
    service: PortfolioServiceDep,
) -> SuccessResponse[PortfolioResponse]:
    portfolio = await service.create(
        user_id=current_user.id,
        name=body.name,
        description=body.description,
        base_currency=body.base_currency,
    )
    return SuccessResponse(data=PortfolioResponse.from_domain(portfolio))


@portfolios_router.get(
    "",
    response_model=SuccessResponse[list[PortfolioResponse]],
    summary="List all portfolios for the authenticated user",
)
async def list_portfolios(
    current_user: CurrentUser,
    service: PortfolioServiceDep,
) -> SuccessResponse[list[PortfolioResponse]]:
    portfolios = await service.list_for_user(current_user.id)
    return SuccessResponse(data=[PortfolioResponse.from_domain(p) for p in portfolios])


@portfolios_router.get(
    "/{portfolio_id}",
    response_model=SuccessResponse[PortfolioDetailResponse],
    summary="Get a portfolio with its positions",
)
async def get_portfolio(
    portfolio_id: uuid.UUID,
    current_user: CurrentUser,
    service: PortfolioServiceDep,
) -> SuccessResponse[PortfolioDetailResponse]:
    portfolio = await service.get_with_positions(portfolio_id, current_user.id)
    return SuccessResponse(data=PortfolioDetailResponse.from_domain(portfolio))


@portfolios_router.patch(
    "/{portfolio_id}",
    response_model=SuccessResponse[PortfolioResponse],
    summary="Update portfolio name or description",
)
async def update_portfolio(
    portfolio_id: uuid.UUID,
    body: UpdatePortfolioRequest,
    current_user: CurrentUser,
    service: PortfolioServiceDep,
) -> SuccessResponse[PortfolioResponse]:
    portfolio = await service.update(
        portfolio_id,
        current_user.id,
        name=body.name,
        description=body.description,
    )
    return SuccessResponse(data=PortfolioResponse.from_domain(portfolio))


@portfolios_router.delete(
    "/{portfolio_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Soft-delete a portfolio",
)
async def delete_portfolio(
    portfolio_id: uuid.UUID,
    current_user: CurrentUser,
    service: PortfolioServiceDep,
) -> Response:
    await service.delete(portfolio_id, current_user.id)
    return Response(status_code=204)


@portfolios_router.get(
    "/{portfolio_id}/drift",
    response_model=SuccessResponse[dict],
    summary="Calculate real-time portfolio drift from target weights",
)
async def get_drift(
    portfolio_id: uuid.UUID,
    current_user: CurrentUser,
    service: PortfolioServiceDep,
) -> SuccessResponse[dict]:
    drift = await service.calculate_drift(portfolio_id, current_user.id)
    return SuccessResponse(data=drift)


# ── Positions ─────────────────────────────────────────────────────────────

@positions_router.get(
    "/{portfolio_id}/positions",
    response_model=SuccessResponse[list[PositionResponse]],
    summary="List all positions in a portfolio",
)
async def list_positions(
    portfolio_id: uuid.UUID,
    current_user: CurrentUser,
    service: PortfolioServiceDep,
) -> SuccessResponse[list[PositionResponse]]:
    positions = await service.list_positions(portfolio_id, current_user.id)
    return SuccessResponse(data=[PositionResponse.from_domain(p) for p in positions])


@positions_router.put(
    "/{portfolio_id}/positions",
    response_model=SuccessResponse[PositionResponse],
    summary="Add or update a position in a portfolio",
)
async def upsert_position(
    portfolio_id: uuid.UUID,
    body: UpsertPositionRequest,
    current_user: CurrentUser,
    service: PortfolioServiceDep,
) -> SuccessResponse[PositionResponse]:
    from decimal import Decimal
    position = await service.upsert_position(
        portfolio_id=portfolio_id,
        user_id=current_user.id,
        asset_id=body.asset_id,
        quantity=Decimal(body.quantity) if body.quantity else None,
        target_weight=Decimal(body.target_weight) if body.target_weight else None,
    )
    return SuccessResponse(data=PositionResponse.from_domain(position))


@positions_router.delete(
    "/{portfolio_id}/positions/{position_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a position from a portfolio",
)
async def delete_position(
    portfolio_id: uuid.UUID,
    position_id: uuid.UUID,
    current_user: CurrentUser,
    service: PortfolioServiceDep,
) -> Response:
    await service.remove_position(position_id, portfolio_id, current_user.id)
    return Response(status_code=204)
