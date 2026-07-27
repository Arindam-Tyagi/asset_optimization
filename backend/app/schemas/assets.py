"""Asset API schemas."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.domain.assets.entities import Asset, AssetClass


class AssetResponse(BaseModel):
    """Public asset representation."""

    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    ticker: str
    name: str
    exchange: str
    asset_class: str
    sector: str | None
    industry: str | None
    country: str
    currency: str
    isin: str | None
    expense_ratio: str | None
    description: str | None

    @classmethod
    def from_domain(cls, asset: Asset) -> "AssetResponse":
        return cls(
            id=asset.id,
            ticker=asset.ticker,
            name=asset.name,
            exchange=asset.exchange,
            asset_class=asset.asset_class.value,
            sector=asset.sector,
            industry=asset.industry,
            country=asset.country,
            currency=asset.currency,
            isin=asset.isin,
            expense_ratio=asset.expense_ratio,
            description=asset.description,
        )


class AssetSearchParams(BaseModel):
    """Query parameters for asset search."""

    model_config = ConfigDict(extra="forbid")

    q: str = Field(min_length=1, max_length=100, description="Ticker or name search term")
    asset_class: str | None = Field(default=None, description="stock | etf | mutual_fund")
    exchange: str | None = Field(default=None, description="NASDAQ | NYSE | NSE | BSE")
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class ValidateTickerResponse(BaseModel):
    """Ticker validation result."""

    model_config = ConfigDict(extra="forbid")

    ticker: str
    valid: bool
