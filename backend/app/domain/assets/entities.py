"""Assets domain — Asset entity and repository interface."""
from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import StrEnum


class AssetClass(StrEnum):
    STOCK = "stock"
    ETF = "etf"
    MUTUAL_FUND = "mutual_fund"


@dataclass(frozen=True)
class Asset:
    """Asset domain entity — read-only after creation."""

    id: uuid.UUID
    ticker: str
    name: str
    exchange: str
    asset_class: AssetClass
    sector: str | None
    industry: str | None
    country: str
    currency: str
    isin: str | None
    is_active: bool
    # Optional metadata (populated when joined)
    expense_ratio: str | None = None
    description: str | None = None


class AbstractAssetRepository(ABC):

    @abstractmethod
    async def get_by_id(self, asset_id: uuid.UUID) -> Asset | None: ...

    @abstractmethod
    async def get_by_ticker(self, ticker: str, exchange: str | None = None) -> Asset | None: ...

    @abstractmethod
    async def search(
        self,
        query: str,
        asset_class: AssetClass | None,
        exchange: str | None,
        limit: int,
        offset: int,
    ) -> tuple[list[Asset], int]:
        """Return (results, total_count) for pagination."""
        ...

    @abstractmethod
    async def upsert(
        self,
        ticker: str,
        name: str,
        exchange: str,
        asset_class: str,
        sector: str | None,
        industry: str | None,
        country: str,
        currency: str,
        isin: str | None,
    ) -> Asset: ...

    @abstractmethod
    async def get_by_ids(self, asset_ids: list[uuid.UUID]) -> list[Asset]: ...
