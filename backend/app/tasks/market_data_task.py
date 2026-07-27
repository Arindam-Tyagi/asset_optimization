"""ARQ task: nightly market data price refresh.

Registered in app/tasks/worker.py and scheduled via cron.
"""
from __future__ import annotations

import uuid
from datetime import date

from app.core.logging import get_logger

logger = get_logger(__name__)


async def refresh_price_history(ctx: dict, asset_id_str: str | None = None) -> dict:
    """Refresh price history for one asset or all active assets.

    Args:
        ctx: ARQ worker context (contains 'engine').
        asset_id_str: UUID string of asset to refresh. If None, refreshes all.

    Returns:
        Summary dict with ticker → rows_upserted mapping.
    """
    from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

    engine = ctx["engine"]
    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    from app.services.market_data_service import MarketDataService

    async with factory() as session:
        svc = MarketDataService(session)

        if asset_id_str:
            asset_id = uuid.UUID(asset_id_str)
            count = await svc.refresh_price_history(asset_id, lookback_days=5)
            logger.info("Price refresh complete", extra={"asset_id": asset_id_str, "rows": count})
            return {"asset_id": asset_id_str, "rows_upserted": count}
        else:
            # Nightly full refresh: last 5 trading days for all active assets
            summary = await svc.refresh_all_active_assets(lookback_days=5)
            total = sum(v for v in summary.values() if v > 0)
            failed = [t for t, v in summary.items() if v < 0]
            logger.info(
                "Nightly price refresh complete",
                extra={"total_rows": total, "failed_tickers": failed},
            )
            return {"total_rows_upserted": total, "failed": failed}


async def backfill_price_history(ctx: dict, asset_id_str: str, years: int = 5) -> dict:
    """Backfill full price history for a single asset (on-demand task).

    Used when a new asset is added to the universe.
    """
    from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

    engine = ctx["engine"]
    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    from app.services.market_data_service import MarketDataService

    async with factory() as session:
        svc = MarketDataService(session)
        asset_id = uuid.UUID(asset_id_str)
        lookback_days = years * 365
        count = await svc.refresh_price_history(asset_id, lookback_days=lookback_days)
        logger.info(
            "Price backfill complete",
            extra={"asset_id": asset_id_str, "rows": count, "years": years},
        )
        return {"asset_id": asset_id_str, "rows_upserted": count}
