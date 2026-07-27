"""Portfolio domain repository interfaces."""
from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from decimal import Decimal

from app.domain.portfolio.entities import Portfolio, Position


class AbstractPortfolioRepository(ABC):

    @abstractmethod
    async def get_by_id(self, portfolio_id: uuid.UUID, user_id: uuid.UUID) -> Portfolio | None: ...

    @abstractmethod
    async def list_for_user(self, user_id: uuid.UUID) -> list[Portfolio]: ...

    @abstractmethod
    async def create(
        self,
        user_id: uuid.UUID,
        name: str,
        description: str | None,
        base_currency: str,
    ) -> Portfolio: ...

    @abstractmethod
    async def update(
        self,
        portfolio_id: uuid.UUID,
        user_id: uuid.UUID,
        *,
        name: str | None = None,
        description: str | None = None,
    ) -> Portfolio: ...

    @abstractmethod
    async def delete(self, portfolio_id: uuid.UUID, user_id: uuid.UUID) -> None: ...

    @abstractmethod
    async def get_with_positions(
        self, portfolio_id: uuid.UUID, user_id: uuid.UUID
    ) -> Portfolio | None: ...


class AbstractPositionRepository(ABC):

    @abstractmethod
    async def list_for_portfolio(self, portfolio_id: uuid.UUID) -> list[Position]: ...

    @abstractmethod
    async def get_by_id(self, position_id: uuid.UUID, portfolio_id: uuid.UUID) -> Position | None: ...

    @abstractmethod
    async def upsert(
        self,
        portfolio_id: uuid.UUID,
        asset_id: uuid.UUID,
        *,
        quantity: Decimal | None = None,
        target_weight: Decimal | None = None,
    ) -> Position: ...

    @abstractmethod
    async def delete(self, position_id: uuid.UUID, portfolio_id: uuid.UUID) -> None: ...

    @abstractmethod
    async def delete_all(self, portfolio_id: uuid.UUID) -> None: ...
