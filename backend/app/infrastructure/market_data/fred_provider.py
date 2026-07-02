"""FRED API provider — used exclusively for risk-free rate.

FRED (Federal Reserve Economic Data) provides the 3-month T-bill yield (DTB3).
All other market data comes from yfinance.
"""
from __future__ import annotations

import asyncio
from datetime import date, timedelta
from decimal import Decimal

import httpx

from app.core.config import settings
from app.core.logging import get_logger
from app.infrastructure.market_data.base import PriceBar

logger = get_logger(__name__)

FRED_BASE_URL = "https://api.stlouisfed.org/fred"
SERIES_ID = "DTB3"  # 3-Month Treasury Bill: Secondary Market Rate (percent)


class FREDProvider:
    """FRED API provider — only implements get_risk_free_rate()."""

    provider_name: str = "fred"

    async def get_risk_free_rate(self) -> Decimal:
        """Return the most recent 3-month T-bill yield as a decimal fraction.

        Example: 5.25% → Decimal("0.0525")
        Falls back to settings.risk_free_rate_fallback if FRED is unavailable.
        """
        if not settings.fred_api_key:
            logger.debug("FRED API key not configured — using fallback rate")
            return Decimal(str(settings.risk_free_rate_fallback))

        end = date.today()
        start = end - timedelta(days=10)  # Fetch last 10 days to get latest non-null

        url = f"{FRED_BASE_URL}/series/observations"
        params = {
            "series_id": SERIES_ID,
            "api_key": settings.fred_api_key,
            "file_type": "json",
            "observation_start": start.isoformat(),
            "observation_end": end.isoformat(),
            "sort_order": "desc",
            "limit": "5",
        }

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(url, params=params)
                response.raise_for_status()
                data = response.json()

            observations = data.get("observations", [])
            for obs in observations:
                value = obs.get("value", ".")
                if value != ".":  # FRED uses "." for missing values
                    rate_pct = Decimal(value)
                    rate_decimal = rate_pct / 100
                    logger.debug("FRED risk-free rate", extra={"rate_pct": str(rate_pct), "rate_decimal": str(rate_decimal)})
                    return rate_decimal
        except Exception as e:
            logger.warning("FRED API unavailable, using fallback", extra={"error": str(e)})

        return Decimal(str(settings.risk_free_rate_fallback))

    # These methods are not supported by FRED and raise NotImplementedError
    async def get_price_history(self, ticker: str, start: date, end: date) -> list[PriceBar]:
        raise NotImplementedError("FRED provider does not support price history")

    async def get_current_price(self, ticker: str) -> Decimal:
        raise NotImplementedError("FRED provider does not support current price")

    async def validate_ticker(self, ticker: str) -> bool:
        raise NotImplementedError("FRED provider does not support ticker validation")
