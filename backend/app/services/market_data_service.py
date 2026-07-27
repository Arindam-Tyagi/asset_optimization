"""Market data orchestration service.

Coordinates price history fetching, DB persistence, and risk-free rate retrieval.
Owns the transaction boundary for price data writes.
"""
from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import DataUnavailableError, NotFoundError
from app.core.logging import get_logger
from app.infrastructure.database.models.market_data import PriceHistoryORM
from app.infrastructure.database.repositories.asset_repository import AssetRepository
from app.infrastructure.market_data.base import PriceBar
from app.infrastructure.market_data.fred_provider import FREDProvider
from app.infrastructure.market_data.yfinance_provider import YFinanceProvider

logger = get_logger(__name__)


class MarketDataService:
    """Fetches, validates, and persists price history and risk-free rate."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._asset_repo = AssetRepository(session)
        self._yfinance = YFinanceProvider()
        self._fred = FREDProvider()

    async def refresh_price_history(
        self,
        asset_id: uuid.UUID,
        lookback_days: int = 1825,  # 5 years default
    ) -> int:
        """Fetch and upsert price history for one asset.

        Returns the number of rows inserted/updated.
        """
        asset = await self._asset_repo.get_by_id(asset_id)
        if asset is None:
            raise NotFoundError("Asset", asset_id)

        end = date.today()
        start = end - timedelta(days=lookback_days)

        logger.info(
            "Refreshing price history",
            extra={"ticker": asset.ticker, "start": str(start), "end": str(end)},
        )

        bars = await self._yfinance.get_price_history(asset.ticker, start, end)
        if not bars:
            logger.warning("No price data returned", extra={"ticker": asset.ticker})
            return 0

        count = await self._upsert_bars(asset_id, bars)
        await self._session.commit()
        return count

    async def _upsert_bars(self, asset_id: uuid.UUID, bars: list[PriceBar]) -> int:
        """Upsert price bars. Skip any bar with non-positive prices."""
        from sqlalchemy.dialects.postgresql import insert as pg_insert

        valid_bars = [
            b for b in bars
            if b.close > 0 and b.open > 0 and b.high >= b.low
        ]
        if not valid_bars:
            return 0

        rows = [
            {
                "asset_id": asset_id,
                "date": bar.date,
                "open": str(bar.open),
                "high": str(bar.high),
                "low": str(bar.low),
                "close": str(bar.close),
                "adj_close": str(bar.adj_close),
                "volume": bar.volume,
            }
            for bar in valid_bars
        ]

        stmt = pg_insert(PriceHistoryORM).values(rows)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_price_history_asset_date",
            set_={
                "open": stmt.excluded.open,
                "high": stmt.excluded.high,
                "low": stmt.excluded.low,
                "close": stmt.excluded.close,
                "adj_close": stmt.excluded.adj_close,
                "volume": stmt.excluded.volume,
            },
        )
        await self._session.execute(stmt)
        return len(valid_bars)

    async def get_price_history(
        self,
        asset_id: uuid.UUID,
        start: date,
        end: date,
    ) -> list[dict]:
        """Return stored price history from DB (not live fetch).

        Returns list of dicts with keys: date, open, high, low, close, adj_close, volume.
        """
        result = await self._session.execute(
            select(PriceHistoryORM)
            .where(
                PriceHistoryORM.asset_id == asset_id,
                PriceHistoryORM.date >= start,
                PriceHistoryORM.date <= end,
            )
            .order_by(PriceHistoryORM.date.asc())
        )
        rows = result.scalars().all()
        return [
            {
                "date": str(row.date),
                "open": str(row.open),
                "high": str(row.high),
                "low": str(row.low),
                "close": str(row.close),
                "adj_close": str(row.adj_close),
                "volume": row.volume,
            }
            for row in rows
        ]

    async def get_risk_free_rate(self) -> Decimal:
        """Return risk-free rate from FRED, with yfinance fallback, then config fallback."""
        try:
            rate = await self._fred.get_risk_free_rate()
            if rate > 0:
                return rate
        except Exception as e:
            logger.warning("FRED rate fetch failed", extra={"error": str(e)})

        try:
            rate = await self._yfinance.get_risk_free_rate()
            if rate > 0:
                return rate
        except Exception as e:
            logger.warning("yfinance rate fetch failed", extra={"error": str(e)})

        return Decimal(str(settings.risk_free_rate_fallback))

    async def refresh_all_active_assets(self, lookback_days: int = 5) -> dict[str, int]:
        """Refresh recent price history for all active assets. Used by ARQ nightly task."""
        from sqlalchemy import select as sa_select
        from app.infrastructure.database.models.assets import AssetORM

        result = await self._session.execute(
            sa_select(AssetORM.id, AssetORM.ticker).where(AssetORM.is_active.is_(True))
        )
        assets = result.all()

        summary: dict[str, int] = {}
        for asset_id, ticker in assets:
            try:
                count = await self.refresh_price_history(asset_id, lookback_days)
                summary[ticker] = count
            except Exception as e:
                logger.error("Price refresh failed", extra={"ticker": ticker, "error": str(e)})
                summary[ticker] = -1

        return summary
