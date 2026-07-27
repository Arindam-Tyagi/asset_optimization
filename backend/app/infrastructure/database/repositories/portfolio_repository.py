"""SQLAlchemy portfolio and position repositories."""
from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.domain.portfolio.entities import Portfolio, Position
from app.domain.portfolio.repository import AbstractPortfolioRepository, AbstractPositionRepository
from app.infrastructure.database.models.portfolio import PortfolioORM, PositionORM


def _position_orm_to_entity(orm: PositionORM, ticker: str = "") -> Position:
    return Position(
        id=orm.id,
        portfolio_id=orm.portfolio_id,
        asset_id=orm.asset_id,
        ticker=ticker,
        quantity=Decimal(str(orm.quantity)) if orm.quantity is not None else None,
        target_weight=Decimal(str(orm.target_weight)) if orm.target_weight is not None else None,
    )


def _portfolio_orm_to_entity(orm: PortfolioORM, positions: list[Position] | None = None) -> Portfolio:
    return Portfolio(
        id=orm.id,
        user_id=orm.user_id,
        name=orm.name,
        description=orm.description,
        base_currency=orm.base_currency,
        is_active=orm.is_active,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
        positions=positions or [],
    )


class PortfolioRepository(AbstractPortfolioRepository):

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, portfolio_id: uuid.UUID, user_id: uuid.UUID) -> Portfolio | None:
        result = await self._session.execute(
            select(PortfolioORM).where(
                PortfolioORM.id == portfolio_id,
                PortfolioORM.user_id == user_id,
                PortfolioORM.is_active.is_(True),
            )
        )
        orm = result.scalar_one_or_none()
        return _portfolio_orm_to_entity(orm) if orm else None

    async def list_for_user(self, user_id: uuid.UUID) -> list[Portfolio]:
        result = await self._session.execute(
            select(PortfolioORM)
            .where(PortfolioORM.user_id == user_id, PortfolioORM.is_active.is_(True))
            .order_by(PortfolioORM.created_at.asc())
        )
        return [_portfolio_orm_to_entity(o) for o in result.scalars().all()]

    async def create(
        self,
        user_id: uuid.UUID,
        name: str,
        description: str | None,
        base_currency: str,
    ) -> Portfolio:
        orm = PortfolioORM(
            user_id=user_id,
            name=name,
            description=description,
            base_currency=base_currency.upper(),
            is_active=True,
        )
        self._session.add(orm)
        await self._session.flush()
        await self._session.refresh(orm)
        return _portfolio_orm_to_entity(orm)

    async def update(
        self,
        portfolio_id: uuid.UUID,
        user_id: uuid.UUID,
        *,
        name: str | None = None,
        description: str | None = None,
    ) -> Portfolio:
        values: dict = {}
        if name is not None:
            values["name"] = name
        if description is not None:
            values["description"] = description
        if values:
            await self._session.execute(
                update(PortfolioORM)
                .where(PortfolioORM.id == portfolio_id, PortfolioORM.user_id == user_id)
                .values(**values)
            )
            await self._session.flush()
        portfolio = await self.get_by_id(portfolio_id, user_id)
        assert portfolio is not None  # noqa: S101
        return portfolio

    async def delete(self, portfolio_id: uuid.UUID, user_id: uuid.UUID) -> None:
        # Soft delete — set is_active = False
        await self._session.execute(
            update(PortfolioORM)
            .where(PortfolioORM.id == portfolio_id, PortfolioORM.user_id == user_id)
            .values(is_active=False)
        )
        await self._session.flush()

    async def get_with_positions(
        self, portfolio_id: uuid.UUID, user_id: uuid.UUID
    ) -> Portfolio | None:
        result = await self._session.execute(
            select(PortfolioORM)
            .options(joinedload(PortfolioORM.positions))
            .where(
                PortfolioORM.id == portfolio_id,
                PortfolioORM.user_id == user_id,
                PortfolioORM.is_active.is_(True),
            )
        )
        orm = result.unique().scalar_one_or_none()
        if orm is None:
            return None

        # Enrich positions with asset ticker
        from app.infrastructure.database.models.assets import AssetORM
        asset_ids = [p.asset_id for p in orm.positions]
        tickers: dict[uuid.UUID, str] = {}
        if asset_ids:
            ar = await self._session.execute(
                select(AssetORM.id, AssetORM.ticker).where(AssetORM.id.in_(asset_ids))
            )
            tickers = {row.id: row.ticker for row in ar}

        positions = [_position_orm_to_entity(p, tickers.get(p.asset_id, "")) for p in orm.positions]
        return _portfolio_orm_to_entity(orm, positions)


class PositionRepository(AbstractPositionRepository):

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_for_portfolio(self, portfolio_id: uuid.UUID) -> list[Position]:
        from app.infrastructure.database.models.assets import AssetORM
        result = await self._session.execute(
            select(PositionORM, AssetORM.ticker)
            .join(AssetORM, PositionORM.asset_id == AssetORM.id)
            .where(PositionORM.portfolio_id == portfolio_id)
        )
        return [_position_orm_to_entity(row[0], row[1]) for row in result.all()]

    async def get_by_id(self, position_id: uuid.UUID, portfolio_id: uuid.UUID) -> Position | None:
        result = await self._session.execute(
            select(PositionORM).where(
                PositionORM.id == position_id,
                PositionORM.portfolio_id == portfolio_id,
            )
        )
        orm = result.scalar_one_or_none()
        return _position_orm_to_entity(orm) if orm else None

    async def upsert(
        self,
        portfolio_id: uuid.UUID,
        asset_id: uuid.UUID,
        *,
        quantity: Decimal | None = None,
        target_weight: Decimal | None = None,
    ) -> Position:
        from sqlalchemy.dialects.postgresql import insert as pg_insert

        stmt = pg_insert(PositionORM).values(
            portfolio_id=portfolio_id,
            asset_id=asset_id,
            quantity=str(quantity) if quantity is not None else None,
            target_weight=str(target_weight) if target_weight is not None else None,
        )
        stmt = stmt.on_conflict_do_update(
            constraint="uq_positions_portfolio_asset",
            set_={
                "quantity": stmt.excluded.quantity,
                "target_weight": stmt.excluded.target_weight,
            },
        ).returning(PositionORM)
        result = await self._session.execute(stmt)
        await self._session.flush()
        orm = result.scalar_one()
        return _position_orm_to_entity(orm)

    async def delete(self, position_id: uuid.UUID, portfolio_id: uuid.UUID) -> None:
        await self._session.execute(
            delete(PositionORM).where(
                PositionORM.id == position_id,
                PositionORM.portfolio_id == portfolio_id,
            )
        )
        await self._session.flush()

    async def delete_all(self, portfolio_id: uuid.UUID) -> None:
        await self._session.execute(
            delete(PositionORM).where(PositionORM.portfolio_id == portfolio_id)
        )
        await self._session.flush()
