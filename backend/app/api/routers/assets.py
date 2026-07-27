"""Assets router.

GET  /assets/search           — full-text search across ticker + name
GET  /assets/{asset_id}       — get asset by UUID
GET  /assets/ticker/{ticker}  — get asset by ticker symbol
GET  /assets/{asset_id}/validate — check if ticker is valid
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Query

from app.core.dependencies import AssetServiceDep, CurrentUser, Pagination
from app.schemas.assets import AssetResponse, ValidateTickerResponse
from app.schemas.common import PaginatedResponse, PaginationMeta, SuccessResponse

router = APIRouter(prefix="/assets", tags=["Assets"])


@router.get(
    "/search",
    response_model=SuccessResponse[PaginatedResponse[AssetResponse]],
    summary="Search assets by ticker or name",
)
async def search_assets(
    _: CurrentUser,               # Auth required — reject unauthenticated requests
    service: AssetServiceDep,
    pagination: Pagination,
    q: str = Query(min_length=1, max_length=100, description="Ticker or company name"),
    asset_class: str | None = Query(default=None, description="stock | etf | mutual_fund"),
    exchange: str | None = Query(default=None, description="NASDAQ | NYSE | NSE | BSE"),
) -> SuccessResponse[PaginatedResponse[AssetResponse]]:
    """Search the asset universe by ticker symbol or company name."""
    assets, total = await service.search(
        query=q,
        asset_class=asset_class,
        exchange=exchange,
        page=pagination.page,
        page_size=pagination.page_size,
    )
    return SuccessResponse(
        data=PaginatedResponse(
            data=[AssetResponse.from_domain(a) for a in assets],
            meta=PaginationMeta.create(
                page=pagination.page,
                page_size=pagination.page_size,
                total=total,
            ),
        )
    )


@router.get(
    "/ticker/{ticker}",
    response_model=SuccessResponse[AssetResponse],
    summary="Look up asset by ticker symbol",
)
async def get_by_ticker(
    ticker: str,
    _: CurrentUser,
    service: AssetServiceDep,
    exchange: str | None = Query(default=None),
) -> SuccessResponse[AssetResponse]:
    asset = await service.get_by_ticker(ticker.upper(), exchange)
    return SuccessResponse(data=AssetResponse.from_domain(asset))


@router.get(
    "/validate/{ticker}",
    response_model=SuccessResponse[ValidateTickerResponse],
    summary="Check whether a ticker symbol is valid",
)
async def validate_ticker(
    ticker: str,
    _: CurrentUser,
    service: AssetServiceDep,
) -> SuccessResponse[ValidateTickerResponse]:
    valid = await service.validate_ticker(ticker.upper())
    return SuccessResponse(data=ValidateTickerResponse(ticker=ticker.upper(), valid=valid))


@router.get(
    "/{asset_id}",
    response_model=SuccessResponse[AssetResponse],
    summary="Get asset by UUID",
)
async def get_asset(
    asset_id: uuid.UUID,
    _: CurrentUser,
    service: AssetServiceDep,
) -> SuccessResponse[AssetResponse]:
    asset = await service.get_by_id(asset_id)
    return SuccessResponse(data=AssetResponse.from_domain(asset))
