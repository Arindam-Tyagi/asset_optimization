"""Portfolio management service.

Owns:
- Portfolio CRUD (create, list, get, update, soft-delete)
- Position management (add, update, remove)
- Portfolio drift calculation
- Portfolio snapshot recording
"""
from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ForbiddenError, NotFoundError, WealthPlatformError
from app.core.logging import get_logger
from app.domain.portfolio.entities import Portfolio, Position
from app.infrastructure.database.repositories.portfolio_repository import (
    PortfolioRepository,
    PositionRepository,
)
from app.infrastructure.database.repositories.asset_repository import AssetRepository

logger = get_logger(__name__)


class PortfolioService:

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._portfolio_repo = PortfolioRepository(session)
        self._position_repo = PositionRepository(session)
        self._asset_repo = AssetRepository(session)

    # ── Portfolio CRUD ────────────────────────────────────────────────────

    async def create(
        self,
        user_id: uuid.UUID,
        name: str,
        description: str | None = None,
        base_currency: str = "USD",
    ) -> Portfolio:
        portfolio = await self._portfolio_repo.create(
            user_id=user_id,
            name=name,
            description=description,
            base_currency=base_currency,
        )
        await self._session.commit()
        logger.info("Portfolio created", extra={"portfolio_id": str(portfolio.id), "user_id": str(user_id)})
        return portfolio

    async def list_for_user(self, user_id: uuid.UUID) -> list[Portfolio]:
        return await self._portfolio_repo.list_for_user(user_id)

    async def get(self, portfolio_id: uuid.UUID, user_id: uuid.UUID) -> Portfolio:
        portfolio = await self._portfolio_repo.get_by_id(portfolio_id, user_id)
        if portfolio is None:
            raise NotFoundError("Portfolio", portfolio_id)
        return portfolio

    async def get_with_positions(self, portfolio_id: uuid.UUID, user_id: uuid.UUID) -> Portfolio:
        portfolio = await self._portfolio_repo.get_with_positions(portfolio_id, user_id)
        if portfolio is None:
            raise NotFoundError("Portfolio", portfolio_id)
        return portfolio

    async def update(
        self,
        portfolio_id: uuid.UUID,
        user_id: uuid.UUID,
        *,
        name: str | None = None,
        description: str | None = None,
    ) -> Portfolio:
        await self._assert_portfolio_owned(portfolio_id, user_id)
        portfolio = await self._portfolio_repo.update(
            portfolio_id, user_id, name=name, description=description
        )
        await self._session.commit()
        return portfolio

    async def delete(self, portfolio_id: uuid.UUID, user_id: uuid.UUID) -> None:
        await self._assert_portfolio_owned(portfolio_id, user_id)
        await self._portfolio_repo.delete(portfolio_id, user_id)
        await self._session.commit()
        logger.info("Portfolio deleted", extra={"portfolio_id": str(portfolio_id)})

    # ── Position Management ───────────────────────────────────────────────

    async def list_positions(self, portfolio_id: uuid.UUID, user_id: uuid.UUID) -> list[Position]:
        await self._assert_portfolio_owned(portfolio_id, user_id)
        return await self._position_repo.list_for_portfolio(portfolio_id)

    async def upsert_position(
        self,
        portfolio_id: uuid.UUID,
        user_id: uuid.UUID,
        asset_id: uuid.UUID,
        *,
        quantity: Decimal | None = None,
        target_weight: Decimal | None = None,
    ) -> Position:
        await self._assert_portfolio_owned(portfolio_id, user_id)

        # Validate asset exists
        asset = await self._asset_repo.get_by_id(asset_id)
        if asset is None:
            raise NotFoundError("Asset", asset_id)

        # Validate target_weight is a sane number (0–1 range)
        if target_weight is not None and not (Decimal("0") <= target_weight <= Decimal("1")):
            class _InvalidWeightError(WealthPlatformError):
                error_code = "INVALID_WEIGHT"
                http_status = 422
            raise _InvalidWeightError("target_weight must be between 0 and 1.")


        position = await self._position_repo.upsert(
            portfolio_id=portfolio_id,
            asset_id=asset_id,
            quantity=quantity,
            target_weight=target_weight,
        )
        await self._session.commit()
        return position

    async def remove_position(
        self,
        position_id: uuid.UUID,
        portfolio_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> None:
        await self._assert_portfolio_owned(portfolio_id, user_id)
        pos = await self._position_repo.get_by_id(position_id, portfolio_id)
        if pos is None:
            raise NotFoundError("Position", position_id)
        await self._position_repo.delete(position_id, portfolio_id)
        await self._session.commit()

    # ── Portfolio Drift ───────────────────────────────────────────────────

    async def calculate_drift(
        self,
        portfolio_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> dict:
        """Compare current market values to target weights and return drift metrics.

        Returns a dict keyed by asset_id with {target_weight, current_weight, drift_abs, drift_pct}.
        """
        from app.infrastructure.market_data.yfinance_provider import YFinanceProvider
        from app.infrastructure.database.models.assets import AssetORM
        from sqlalchemy import select

        portfolio = await self.get_with_positions(portfolio_id, user_id)
        if not portfolio.positions:
            return {"positions": [], "total_drift": "0"}

        market = YFinanceProvider()
        position_values: dict[uuid.UUID, Decimal] = {}

        for pos in portfolio.positions:
            if pos.quantity is not None and pos.ticker:
                try:
                    price = await market.get_current_price(pos.ticker)
                    position_values[pos.asset_id] = pos.quantity * price
                except Exception:
                    position_values[pos.asset_id] = Decimal("0")

        total_value = sum(position_values.values(), Decimal("0"))
        if total_value == 0:
            return {"positions": [], "total_drift": "0", "note": "No market value available"}

        drift_items = []
        max_drift = Decimal("0")
        for pos in portfolio.positions:
            target = pos.target_weight or Decimal("0")
            current = (
                position_values.get(pos.asset_id, Decimal("0")) / total_value
                if total_value > 0 else Decimal("0")
            )
            drift_abs = abs(current - target)
            max_drift = max(max_drift, drift_abs)
            drift_items.append({
                "asset_id": str(pos.asset_id),
                "ticker": pos.ticker,
                "target_weight": str(target),
                "current_weight": str(current.quantize(Decimal("0.0001"))),
                "drift_abs": str(drift_abs.quantize(Decimal("0.0001"))),
                "current_value": str(position_values.get(pos.asset_id, Decimal("0")).quantize(Decimal("0.01"))),
            })

        return {
            "portfolio_id": str(portfolio_id),
            "total_value": str(total_value.quantize(Decimal("0.01"))),
            "max_drift": str(max_drift.quantize(Decimal("0.0001"))),
            "positions": drift_items,
        }

    # ── Helpers ───────────────────────────────────────────────────────────

    async def _assert_portfolio_owned(
        self, portfolio_id: uuid.UUID, user_id: uuid.UUID
    ) -> None:
        portfolio = await self._portfolio_repo.get_by_id(portfolio_id, user_id)
        if portfolio is None:
            raise NotFoundError("Portfolio", portfolio_id)
