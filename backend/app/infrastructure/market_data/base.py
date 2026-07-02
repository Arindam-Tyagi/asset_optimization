"""Abstract market data provider protocol.

All market data providers must implement this interface.
The service layer depends only on this abstraction.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class PriceBar:
    """One day of OHLCV price data."""
    date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    adj_close: Decimal
    volume: int | None


@runtime_checkable
class MarketDataProvider(Protocol):
    """Contract that every market data provider must satisfy."""

    provider_name: str

    async def get_price_history(
        self,
        ticker: str,
        start: date,
        end: date,
    ) -> list[PriceBar]:
        """Fetch daily OHLCV history for a ticker between start and end (inclusive)."""
        ...

    async def get_current_price(self, ticker: str) -> Decimal:
        """Return the most recent closing price for a ticker."""
        ...

    async def validate_ticker(self, ticker: str) -> bool:
        """Return True if the ticker is recognised by this provider."""
        ...

    async def get_risk_free_rate(self) -> Decimal:
        """Return the current annualised risk-free rate (e.g. 3-month T-bill yield)."""
        ...
