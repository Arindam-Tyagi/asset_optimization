"""yfinance market data provider.

yfinance is synchronous — all calls are wrapped in asyncio.to_thread()
to avoid blocking the event loop (per CODING_STANDARDS.md § Concurrency).
"""
from __future__ import annotations

import asyncio
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

import pandas as pd

from app.core.config import settings
from app.core.exceptions import DataUnavailableError
from app.core.logging import get_logger
from app.infrastructure.market_data.base import PriceBar

logger = get_logger(__name__)

PROVIDER_NAME = "yfinance"


def _fetch_history_sync(ticker: str, start: date, end: date) -> list[PriceBar]:
    """Synchronous yfinance call — run inside asyncio.to_thread()."""
    import yfinance as yf

    # yfinance end date is exclusive, add 1 day
    end_exclusive = end + timedelta(days=1)

    yf_ticker = yf.Ticker(ticker)
    df: pd.DataFrame = yf_ticker.history(
        start=start.isoformat(),
        end=end_exclusive.isoformat(),
        auto_adjust=True,
        actions=False,
    )

    if df.empty:
        return []

    bars: list[PriceBar] = []
    for idx, row in df.iterrows():
        try:
            bar_date = idx.date() if hasattr(idx, "date") else date.fromisoformat(str(idx)[:10])
            bars.append(
                PriceBar(
                    date=bar_date,
                    open=Decimal(str(round(float(row["Open"]), 4))),
                    high=Decimal(str(round(float(row["High"]), 4))),
                    low=Decimal(str(round(float(row["Low"]), 4))),
                    close=Decimal(str(round(float(row["Close"]), 4))),
                    adj_close=Decimal(str(round(float(row["Close"]), 4))),  # auto_adjust=True
                    volume=int(row["Volume"]) if pd.notna(row.get("Volume")) else None,
                )
            )
        except (InvalidOperation, KeyError, ValueError) as e:
            logger.warning("Skipping malformed bar", extra={"ticker": ticker, "idx": str(idx), "error": str(e)})
    return bars


def _fetch_current_price_sync(ticker: str) -> Decimal:
    """Synchronous price fetch — run inside asyncio.to_thread()."""
    import yfinance as yf

    yf_ticker = yf.Ticker(ticker)
    info = yf_ticker.fast_info
    price = getattr(info, "last_price", None) or getattr(info, "regular_market_price", None)
    if price is None:
        # Fallback: last close from 5-day history
        df = yf_ticker.history(period="5d", auto_adjust=True, actions=False)
        if df.empty:
            raise DataUnavailableError(PROVIDER_NAME, ticker)
        price = float(df["Close"].iloc[-1])
    return Decimal(str(round(float(price), 4)))


def _validate_ticker_sync(ticker: str) -> bool:
    """Check if ticker is valid by attempting a 5-day download."""
    import yfinance as yf

    try:
        df = yf.Ticker(ticker).history(period="5d", auto_adjust=True, actions=False)
        return not df.empty
    except Exception:
        return False


class YFinanceProvider:
    """yfinance-backed market data provider."""

    provider_name: str = PROVIDER_NAME

    async def get_price_history(self, ticker: str, start: date, end: date) -> list[PriceBar]:
        logger.debug("Fetching price history", extra={"provider": PROVIDER_NAME, "ticker": ticker})
        try:
            bars = await asyncio.to_thread(_fetch_history_sync, ticker, start, end)
        except Exception as e:
            logger.error("yfinance fetch failed", extra={"ticker": ticker, "error": str(e)})
            raise DataUnavailableError(PROVIDER_NAME, ticker) from e

        if not bars:
            logger.warning("Empty price history", extra={"ticker": ticker, "start": str(start), "end": str(end)})
        return bars

    async def get_current_price(self, ticker: str) -> Decimal:
        try:
            return await asyncio.to_thread(_fetch_current_price_sync, ticker)
        except DataUnavailableError:
            raise
        except Exception as e:
            raise DataUnavailableError(PROVIDER_NAME, ticker) from e

    async def validate_ticker(self, ticker: str) -> bool:
        return await asyncio.to_thread(_validate_ticker_sync, ticker)

    async def get_risk_free_rate(self) -> Decimal:
        """yfinance fallback: fetch 13-week T-bill yield (^IRX)."""
        try:
            bars = await self.get_price_history("^IRX", date.today() - timedelta(days=7), date.today())
            if bars:
                # ^IRX is quoted as percentage (e.g. 5.25 means 5.25%)
                return Decimal(str(bars[-1].close / 100))
        except Exception:
            pass
        # Final fallback: settings constant
        return Decimal(str(settings.risk_free_rate_fallback))
