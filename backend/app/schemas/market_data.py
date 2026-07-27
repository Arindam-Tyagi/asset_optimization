"""Market data API schemas."""
from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class PriceBarResponse(BaseModel):
    """Single OHLCV bar."""

    model_config = ConfigDict(extra="forbid")

    date: str
    open: str
    high: str
    low: str
    close: str
    adj_close: str
    volume: int | None


class RiskFreeRateResponse(BaseModel):
    """Current risk-free rate."""

    model_config = ConfigDict(extra="forbid")

    rate: str          # Decimal string e.g. "0.0525"
    rate_pct: str      # Human-readable e.g. "5.25"
    source: str        # "fred" | "yfinance" | "config"
