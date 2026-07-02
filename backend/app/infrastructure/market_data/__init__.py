"""Market data infrastructure package.

Provider registry — swap the active provider here without touching business logic.
"""
from app.infrastructure.market_data.base import MarketDataProvider, PriceBar
from app.infrastructure.market_data.yfinance_provider import YFinanceProvider
from app.infrastructure.market_data.fred_provider import FREDProvider

__all__ = ["MarketDataProvider", "PriceBar", "YFinanceProvider", "FREDProvider"]
