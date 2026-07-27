"""Asset search and retrieval service."""
from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.core.logging import get_logger
from app.domain.assets.entities import Asset, AssetClass, AbstractAssetRepository
from app.infrastructure.database.repositories.asset_repository import AssetRepository
from app.infrastructure.market_data.yfinance_provider import YFinanceProvider

logger = get_logger(__name__)


class AssetService:
    """Asset search, validation, and ticker lookup."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._repo: AbstractAssetRepository = AssetRepository(session)
        self._market_data = YFinanceProvider()

    async def search(
        self,
        query: str,
        asset_class: str | None = None,
        exchange: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Asset], int]:
        """Full-text search across ticker + name. Returns (results, total)."""
        ac = AssetClass(asset_class) if asset_class else None
        offset = (page - 1) * page_size
        return await self._repo.search(
            query=query,
            asset_class=ac,
            exchange=exchange,
            limit=page_size,
            offset=offset,
        )

    async def get_by_id(self, asset_id: uuid.UUID) -> Asset:
        asset = await self._repo.get_by_id(asset_id)
        if asset is None:
            raise NotFoundError("Asset", asset_id)
        return asset

    async def get_by_ticker(self, ticker: str, exchange: str | None = None) -> Asset:
        asset = await self._repo.get_by_ticker(ticker, exchange)
        if asset is None:
            raise NotFoundError("Asset", ticker)
        return asset

    async def validate_ticker(self, ticker: str) -> bool:
        """Check if ticker exists in DB or with the market data provider."""
        asset = await self._repo.get_by_ticker(ticker)
        if asset is not None:
            return True
        return await self._market_data.validate_ticker(ticker)

    async def get_by_ids(self, asset_ids: list[uuid.UUID]) -> list[Asset]:
        return await self._repo.get_by_ids(asset_ids)
