#!/usr/bin/env python3
"""Seed the asset universe with S&P 500, Nifty 50, and common ETFs.

Usage:
    cd backend
    python ../scripts/seed_assets.py

Requires a running PostgreSQL instance (DATABASE_URL in .env).
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

# Ensure backend/ is on the path when run from project root
sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))


ASSETS: list[dict] = [
    # ── U.S. Mega-Cap Stocks ─────────────────────────────────────────────
    {"ticker": "AAPL",  "name": "Apple Inc.",                      "exchange": "NASDAQ", "asset_class": "stock", "sector": "Technology",             "industry": "Consumer Electronics",          "country": "US", "currency": "USD"},
    {"ticker": "MSFT",  "name": "Microsoft Corporation",           "exchange": "NASDAQ", "asset_class": "stock", "sector": "Technology",             "industry": "Software—Infrastructure",       "country": "US", "currency": "USD"},
    {"ticker": "NVDA",  "name": "NVIDIA Corporation",              "exchange": "NASDAQ", "asset_class": "stock", "sector": "Technology",             "industry": "Semiconductors",                "country": "US", "currency": "USD"},
    {"ticker": "AMZN",  "name": "Amazon.com Inc.",                 "exchange": "NASDAQ", "asset_class": "stock", "sector": "Consumer Cyclical",      "industry": "Internet Retail",               "country": "US", "currency": "USD"},
    {"ticker": "GOOGL", "name": "Alphabet Inc. Class A",           "exchange": "NASDAQ", "asset_class": "stock", "sector": "Communication Services", "industry": "Internet Content & Information","country": "US", "currency": "USD"},
    {"ticker": "META",  "name": "Meta Platforms Inc.",             "exchange": "NASDAQ", "asset_class": "stock", "sector": "Communication Services", "industry": "Internet Content & Information","country": "US", "currency": "USD"},
    {"ticker": "TSLA",  "name": "Tesla Inc.",                      "exchange": "NASDAQ", "asset_class": "stock", "sector": "Consumer Cyclical",      "industry": "Auto Manufacturers",            "country": "US", "currency": "USD"},
    {"ticker": "BRK-B", "name": "Berkshire Hathaway Inc. Class B", "exchange": "NYSE",   "asset_class": "stock", "sector": "Financial Services",     "industry": "Insurance—Diversified",         "country": "US", "currency": "USD"},
    {"ticker": "UNH",   "name": "UnitedHealth Group Inc.",         "exchange": "NYSE",   "asset_class": "stock", "sector": "Healthcare",             "industry": "Healthcare Plans",              "country": "US", "currency": "USD"},
    {"ticker": "LLY",   "name": "Eli Lilly and Company",           "exchange": "NYSE",   "asset_class": "stock", "sector": "Healthcare",             "industry": "Drug Manufacturers—General",    "country": "US", "currency": "USD"},
    {"ticker": "JPM",   "name": "JPMorgan Chase & Co.",            "exchange": "NYSE",   "asset_class": "stock", "sector": "Financial Services",     "industry": "Banks—Diversified",             "country": "US", "currency": "USD"},
    {"ticker": "V",     "name": "Visa Inc. Class A",               "exchange": "NYSE",   "asset_class": "stock", "sector": "Financial Services",     "industry": "Credit Services",               "country": "US", "currency": "USD"},
    {"ticker": "MA",    "name": "Mastercard Incorporated Class A", "exchange": "NYSE",   "asset_class": "stock", "sector": "Financial Services",     "industry": "Credit Services",               "country": "US", "currency": "USD"},
    {"ticker": "XOM",   "name": "Exxon Mobil Corporation",         "exchange": "NYSE",   "asset_class": "stock", "sector": "Energy",                 "industry": "Oil & Gas Integrated",          "country": "US", "currency": "USD"},
    {"ticker": "PG",    "name": "Procter & Gamble Company",        "exchange": "NYSE",   "asset_class": "stock", "sector": "Consumer Defensive",     "industry": "Household & Personal Products", "country": "US", "currency": "USD"},
    {"ticker": "JNJ",   "name": "Johnson & Johnson",               "exchange": "NYSE",   "asset_class": "stock", "sector": "Healthcare",             "industry": "Drug Manufacturers—General",    "country": "US", "currency": "USD"},
    {"ticker": "AVGO",  "name": "Broadcom Inc.",                   "exchange": "NASDAQ", "asset_class": "stock", "sector": "Technology",             "industry": "Semiconductors",                "country": "US", "currency": "USD"},
    {"ticker": "HD",    "name": "The Home Depot Inc.",             "exchange": "NYSE",   "asset_class": "stock", "sector": "Consumer Cyclical",      "industry": "Home Improvement Retail",       "country": "US", "currency": "USD"},
    {"ticker": "ABBV",  "name": "AbbVie Inc.",                     "exchange": "NYSE",   "asset_class": "stock", "sector": "Healthcare",             "industry": "Drug Manufacturers—General",    "country": "US", "currency": "USD"},
    {"ticker": "COST",  "name": "Costco Wholesale Corporation",    "exchange": "NASDAQ", "asset_class": "stock", "sector": "Consumer Defensive",     "industry": "Discount Stores",               "country": "US", "currency": "USD"},
    {"ticker": "MRK",   "name": "Merck & Co. Inc.",                "exchange": "NYSE",   "asset_class": "stock", "sector": "Healthcare",             "industry": "Drug Manufacturers—General",    "country": "US", "currency": "USD"},
    {"ticker": "BAC",   "name": "Bank of America Corporation",     "exchange": "NYSE",   "asset_class": "stock", "sector": "Financial Services",     "industry": "Banks—Diversified",             "country": "US", "currency": "USD"},
    {"ticker": "KO",    "name": "The Coca-Cola Company",           "exchange": "NYSE",   "asset_class": "stock", "sector": "Consumer Defensive",     "industry": "Beverages—Non-Alcoholic",       "country": "US", "currency": "USD"},
    {"ticker": "PEP",   "name": "PepsiCo Inc.",                    "exchange": "NASDAQ", "asset_class": "stock", "sector": "Consumer Defensive",     "industry": "Beverages—Non-Alcoholic",       "country": "US", "currency": "USD"},
    {"ticker": "WMT",   "name": "Walmart Inc.",                    "exchange": "NYSE",   "asset_class": "stock", "sector": "Consumer Defensive",     "industry": "Discount Stores",               "country": "US", "currency": "USD"},
    {"ticker": "DIS",   "name": "The Walt Disney Company",         "exchange": "NYSE",   "asset_class": "stock", "sector": "Communication Services", "industry": "Entertainment",                 "country": "US", "currency": "USD"},
    {"ticker": "NFLX",  "name": "Netflix Inc.",                    "exchange": "NASDAQ", "asset_class": "stock", "sector": "Communication Services", "industry": "Entertainment",                 "country": "US", "currency": "USD"},
    {"ticker": "AMD",   "name": "Advanced Micro Devices Inc.",     "exchange": "NASDAQ", "asset_class": "stock", "sector": "Technology",             "industry": "Semiconductors",                "country": "US", "currency": "USD"},
    {"ticker": "INTC",  "name": "Intel Corporation",               "exchange": "NASDAQ", "asset_class": "stock", "sector": "Technology",             "industry": "Semiconductors",                "country": "US", "currency": "USD"},
    {"ticker": "CRM",   "name": "Salesforce Inc.",                 "exchange": "NYSE",   "asset_class": "stock", "sector": "Technology",             "industry": "Software—Application",          "country": "US", "currency": "USD"},

    # ── Indian Large-Cap Stocks (Nifty 50) ───────────────────────────────
    {"ticker": "RELIANCE.NS",  "name": "Reliance Industries Limited",    "exchange": "NSE", "asset_class": "stock", "sector": "Energy",             "industry": "Oil & Gas Integrated",           "country": "IN", "currency": "INR"},
    {"ticker": "TCS.NS",       "name": "Tata Consultancy Services",      "exchange": "NSE", "asset_class": "stock", "sector": "Technology",         "industry": "Information Technology Services", "country": "IN", "currency": "INR"},
    {"ticker": "HDFCBANK.NS",  "name": "HDFC Bank Limited",              "exchange": "NSE", "asset_class": "stock", "sector": "Financial Services", "industry": "Banks—Regional",                 "country": "IN", "currency": "INR"},
    {"ticker": "INFY.NS",      "name": "Infosys Limited",                "exchange": "NSE", "asset_class": "stock", "sector": "Technology",         "industry": "Information Technology Services", "country": "IN", "currency": "INR"},
    {"ticker": "ICICIBANK.NS", "name": "ICICI Bank Limited",             "exchange": "NSE", "asset_class": "stock", "sector": "Financial Services", "industry": "Banks—Regional",                 "country": "IN", "currency": "INR"},
    {"ticker": "HINDUNILVR.NS","name": "Hindustan Unilever Limited",     "exchange": "NSE", "asset_class": "stock", "sector": "Consumer Defensive", "industry": "Household & Personal Products",  "country": "IN", "currency": "INR"},
    {"ticker": "BHARTIARTL.NS","name": "Bharti Airtel Limited",          "exchange": "NSE", "asset_class": "stock", "sector": "Communication Services", "industry": "Telecom Services",           "country": "IN", "currency": "INR"},
    {"ticker": "KOTAKBANK.NS", "name": "Kotak Mahindra Bank Limited",   "exchange": "NSE", "asset_class": "stock", "sector": "Financial Services", "industry": "Banks—Regional",                 "country": "IN", "currency": "INR"},
    {"ticker": "LT.NS",        "name": "Larsen & Toubro Limited",        "exchange": "NSE", "asset_class": "stock", "sector": "Industrials",        "industry": "Engineering & Construction",      "country": "IN", "currency": "INR"},
    {"ticker": "ASIANPAINT.NS","name": "Asian Paints Limited",           "exchange": "NSE", "asset_class": "stock", "sector": "Basic Materials",    "industry": "Specialty Chemicals",            "country": "IN", "currency": "INR"},
    {"ticker": "AXISBANK.NS",  "name": "Axis Bank Limited",              "exchange": "NSE", "asset_class": "stock", "sector": "Financial Services", "industry": "Banks—Regional",                 "country": "IN", "currency": "INR"},
    {"ticker": "MARUTI.NS",    "name": "Maruti Suzuki India Limited",    "exchange": "NSE", "asset_class": "stock", "sector": "Consumer Cyclical",  "industry": "Auto Manufacturers",             "country": "IN", "currency": "INR"},
    {"ticker": "WIPRO.NS",     "name": "Wipro Limited",                  "exchange": "NSE", "asset_class": "stock", "sector": "Technology",         "industry": "Information Technology Services", "country": "IN", "currency": "INR"},
    {"ticker": "SBIN.NS",      "name": "State Bank of India",            "exchange": "NSE", "asset_class": "stock", "sector": "Financial Services", "industry": "Banks—Diversified",              "country": "IN", "currency": "INR"},
    {"ticker": "BAJFINANCE.NS","name": "Bajaj Finance Limited",          "exchange": "NSE", "asset_class": "stock", "sector": "Financial Services", "industry": "Credit Services",                "country": "IN", "currency": "INR"},

    # ── U.S. ETFs ─────────────────────────────────────────────────────────
    {"ticker": "SPY",  "name": "SPDR S&P 500 ETF Trust",           "exchange": "NYSE", "asset_class": "etf", "sector": None, "industry": None, "country": "US", "currency": "USD"},
    {"ticker": "QQQ",  "name": "Invesco QQQ Trust",                "exchange": "NASDAQ", "asset_class": "etf", "sector": None, "industry": None, "country": "US", "currency": "USD"},
    {"ticker": "VTI",  "name": "Vanguard Total Stock Market ETF",  "exchange": "NYSE", "asset_class": "etf", "sector": None, "industry": None, "country": "US", "currency": "USD"},
    {"ticker": "IWM",  "name": "iShares Russell 2000 ETF",         "exchange": "NYSE", "asset_class": "etf", "sector": None, "industry": None, "country": "US", "currency": "USD"},
    {"ticker": "GLD",  "name": "SPDR Gold Shares",                 "exchange": "NYSE", "asset_class": "etf", "sector": None, "industry": None, "country": "US", "currency": "USD"},
    {"ticker": "BND",  "name": "Vanguard Total Bond Market ETF",   "exchange": "NYSE", "asset_class": "etf", "sector": None, "industry": None, "country": "US", "currency": "USD"},
    {"ticker": "VXUS", "name": "Vanguard Total International Stock ETF", "exchange": "NASDAQ", "asset_class": "etf", "sector": None, "industry": None, "country": "US", "currency": "USD"},
    {"ticker": "VNQ",  "name": "Vanguard Real Estate ETF",         "exchange": "NYSE", "asset_class": "etf", "sector": None, "industry": None, "country": "US", "currency": "USD"},
    {"ticker": "XLK",  "name": "Technology Select Sector SPDR Fund","exchange": "NYSE", "asset_class": "etf", "sector": None, "industry": None, "country": "US", "currency": "USD"},
    {"ticker": "XLF",  "name": "Financial Select Sector SPDR Fund", "exchange": "NYSE", "asset_class": "etf", "sector": None, "industry": None, "country": "US", "currency": "USD"},
    {"ticker": "XLE",  "name": "Energy Select Sector SPDR Fund",   "exchange": "NYSE", "asset_class": "etf", "sector": None, "industry": None, "country": "US", "currency": "USD"},
    {"ticker": "ARKK", "name": "ARK Innovation ETF",               "exchange": "NYSE", "asset_class": "etf", "sector": None, "industry": None, "country": "US", "currency": "USD"},
    {"ticker": "VEA",  "name": "Vanguard FTSE Developed Markets ETF","exchange": "NYSE", "asset_class": "etf", "sector": None, "industry": None, "country": "US", "currency": "USD"},
    {"ticker": "EEM",  "name": "iShares MSCI Emerging Markets ETF","exchange": "NYSE", "asset_class": "etf", "sector": None, "industry": None, "country": "US", "currency": "USD"},
    {"ticker": "TLT",  "name": "iShares 20+ Year Treasury Bond ETF","exchange": "NASDAQ","asset_class": "etf", "sector": None, "industry": None, "country": "US", "currency": "USD"},

    # ── Indian ETFs ───────────────────────────────────────────────────────
    {"ticker": "NIFTYBEES.NS","name": "Nippon India ETF Nifty 50 BeES",   "exchange": "NSE", "asset_class": "etf", "sector": None, "industry": None, "country": "IN", "currency": "INR"},
    {"ticker": "JUNIORBEES.NS","name": "Nippon India ETF Junior BeES",     "exchange": "NSE", "asset_class": "etf", "sector": None, "industry": None, "country": "IN", "currency": "INR"},
    {"ticker": "GOLDBEES.NS",  "name": "Nippon India ETF Gold BeES",       "exchange": "NSE", "asset_class": "etf", "sector": None, "industry": None, "country": "IN", "currency": "INR"},
    {"ticker": "BANKBEES.NS",  "name": "Nippon India ETF Bank BeES",       "exchange": "NSE", "asset_class": "etf", "sector": None, "industry": None, "country": "IN", "currency": "INR"},
]


async def seed() -> None:
    """Run the seed with an async SQLAlchemy session."""
    import os
    from dotenv import load_dotenv

    # Load .env from project root
    env_path = Path(__file__).parent.parent / ".env"
    load_dotenv(env_path)

    from app.infrastructure.database.engine import get_engine
    from app.infrastructure.database.repositories.asset_repository import AssetRepository
    from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

    engine = get_engine()
    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    print(f"Seeding {len(ASSETS)} assets...")
    inserted = 0

    async with factory() as session:
        repo = AssetRepository(session)
        for a in ASSETS:
            try:
                await repo.upsert(
                    ticker=a["ticker"],
                    name=a["name"],
                    exchange=a["exchange"],
                    asset_class=a["asset_class"],
                    sector=a.get("sector"),
                    industry=a.get("industry"),
                    country=a["country"],
                    currency=a["currency"],
                    isin=a.get("isin"),
                )
                inserted += 1
                print(f"  ✓  {a['ticker']:20s} {a['name']}")
            except Exception as e:
                print(f"  ✗  {a['ticker']:20s} ERROR: {e}")
        await session.commit()

    await engine.dispose()
    print(f"\nDone. {inserted}/{len(ASSETS)} assets upserted.")


if __name__ == "__main__":
    asyncio.run(seed())
