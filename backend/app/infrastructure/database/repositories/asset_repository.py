"""SQLAlchemy implementation of AbstractAssetRepository."""
from __future__ import annotations

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.domain.assets.entities import Asset, AssetClass, AbstractAssetRepository
from app.infrastructure.database.models.assets import AssetMetadataORM, AssetORM


def _orm_to_entity(orm: AssetORM) -> Asset:
    meta = orm.metadata_ if hasattr(orm, "_metadata_loaded") else None
    return Asset(
        id=orm.id,
        ticker=orm.ticker,
        name=orm.name,
        exchange=orm.exchange,
        asset_class=AssetClass(orm.asset_class),
        sector=orm.sector,
        industry=orm.industry,
        country=orm.country,
        currency=orm.currency,
        isin=orm.isin,
        is_active=orm.is_active,
    )


def _orm_to_entity_with_meta(orm: AssetORM) -> Asset:
    """Map ORM + metadata join → domain entity."""
    expense_ratio = None
    description = None
    if hasattr(orm, "metadata_") and orm.metadata_ is not None:
        try:
            expense_ratio = str(orm.metadata_.expense_ratio) if orm.metadata_.expense_ratio else None
            description = orm.metadata_.description
        except Exception:
            pass
    return Asset(
        id=orm.id,
        ticker=orm.ticker,
        name=orm.name,
        exchange=orm.exchange,
        asset_class=AssetClass(orm.asset_class),
        sector=orm.sector,
        industry=orm.industry,
        country=orm.country,
        currency=orm.currency,
        isin=orm.isin,
        is_active=orm.is_active,
        expense_ratio=expense_ratio,
        description=description,
    )


class AssetRepository(AbstractAssetRepository):

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, asset_id: uuid.UUID) -> Asset | None:
        result = await self._session.execute(
            select(AssetORM)
            .options(joinedload(AssetORM.metadata_))
            .where(AssetORM.id == asset_id, AssetORM.is_active.is_(True))
        )
        orm = result.unique().scalar_one_or_none()
        return _orm_to_entity_with_meta(orm) if orm else None

    async def get_by_ticker(self, ticker: str, exchange: str | None = None) -> Asset | None:
        stmt = (
            select(AssetORM)
            .options(joinedload(AssetORM.metadata_))
            .where(
                func.upper(AssetORM.ticker) == ticker.upper(),
                AssetORM.is_active.is_(True),
            )
        )
        if exchange:
            stmt = stmt.where(func.upper(AssetORM.exchange) == exchange.upper())

        result = await self._session.execute(stmt)
        orm = result.unique().scalars().first()
        return _orm_to_entity_with_meta(orm) if orm else None

    async def search(
        self,
        query: str,
        asset_class: AssetClass | None,
        exchange: str | None,
        limit: int,
        offset: int,
    ) -> tuple[list[Asset], int]:
        like_pattern = f"%{query.upper()}%"

        base_filter = [
            AssetORM.is_active.is_(True),
            or_(
                func.upper(AssetORM.ticker).like(like_pattern),
                func.upper(AssetORM.name).like(like_pattern),
            ),
        ]
        if asset_class:
            base_filter.append(AssetORM.asset_class == asset_class.value)
        if exchange:
            base_filter.append(func.upper(AssetORM.exchange) == exchange.upper())

        # Count total
        count_result = await self._session.execute(
            select(func.count()).select_from(AssetORM).where(*base_filter)
        )
        total = count_result.scalar_one()

        # Fetch page
        result = await self._session.execute(
            select(AssetORM)
            .where(*base_filter)
            .order_by(AssetORM.ticker)
            .limit(limit)
            .offset(offset)
        )
        orms = result.scalars().all()
        return [_orm_to_entity(o) for o in orms], total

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
    ) -> Asset:
        """Insert or update an asset. Used by the seed script."""
        from sqlalchemy.dialects.postgresql import insert as pg_insert

        stmt = pg_insert(AssetORM).values(
            ticker=ticker.upper(),
            name=name,
            exchange=exchange.upper(),
            asset_class=asset_class,
            sector=sector,
            industry=industry,
            country=country,
            currency=currency.upper(),
            isin=isin,
            is_active=True,
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=["ticker", "exchange"],
            set_={
                "name": stmt.excluded.name,
                "sector": stmt.excluded.sector,
                "industry": stmt.excluded.industry,
                "currency": stmt.excluded.currency,
                "isin": stmt.excluded.isin,
                "is_active": True,
            },
        ).returning(AssetORM)

        result = await self._session.execute(stmt)
        await self._session.flush()
        orm = result.scalar_one()
        return _orm_to_entity(orm)

    async def get_by_ids(self, asset_ids: list[uuid.UUID]) -> list[Asset]:
        if not asset_ids:
            return []
        result = await self._session.execute(
            select(AssetORM).where(
                AssetORM.id.in_(asset_ids),
                AssetORM.is_active.is_(True),
            )
        )
        return [_orm_to_entity(o) for o in result.scalars().all()]
