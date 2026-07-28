"""Constraint repository, service, schemas, and router."""
from __future__ import annotations

# ══════════════════════════════════════════════════════════════════════════
# REPOSITORY
# ══════════════════════════════════════════════════════════════════════════
import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.constraints.entities import AbstractConstraintRepository, ConstraintSet
from app.infrastructure.database.models.optimization import ConstraintSetORM


def _orm_to_entity(orm: ConstraintSetORM) -> ConstraintSet:
    return ConstraintSet(
        id=orm.id,
        portfolio_id=orm.portfolio_id,
        name=orm.name,
        risk_profile=orm.risk_profile,
        max_single_asset_weight=Decimal(str(orm.max_single_asset_weight)),
        min_single_asset_weight=Decimal(str(orm.min_single_asset_weight)),
        max_portfolio_volatility=Decimal(str(orm.max_portfolio_volatility)) if orm.max_portfolio_volatility else None,
        min_expected_return=Decimal(str(orm.min_expected_return)) if orm.min_expected_return else None,
        max_cvar_95=Decimal(str(orm.max_cvar_95)) if orm.max_cvar_95 else None,
        sector_limits=orm.sector_limits,
        excluded_asset_ids=orm.excluded_asset_ids,
        esg_filter_enabled=orm.esg_filter_enabled,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


class ConstraintRepository(AbstractConstraintRepository):

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_for_portfolio(self, portfolio_id: uuid.UUID) -> ConstraintSet | None:
        result = await self._session.execute(
            select(ConstraintSetORM)
            .where(ConstraintSetORM.portfolio_id == portfolio_id)
            .order_by(ConstraintSetORM.created_at.desc())
            .limit(1)
        )
        orm = result.scalar_one_or_none()
        return _orm_to_entity(orm) if orm else None

    async def upsert(self, portfolio_id: uuid.UUID, **kwargs) -> ConstraintSet:
        # Fetch existing or create new
        existing = await self.get_for_portfolio(portfolio_id)
        if existing is not None:
            from sqlalchemy import update
            values = {k: v for k, v in kwargs.items() if v is not None}
            if values:
                await self._session.execute(
                    update(ConstraintSetORM)
                    .where(ConstraintSetORM.id == existing.id)
                    .values(**values)
                )
                await self._session.flush()
            return await self.get_for_portfolio(portfolio_id)  # type: ignore[return-value]
        else:
            orm = ConstraintSetORM(portfolio_id=portfolio_id, **kwargs)
            self._session.add(orm)
            await self._session.flush()
            await self._session.refresh(orm)
            return _orm_to_entity(orm)


# ══════════════════════════════════════════════════════════════════════════
# SERVICE
# ══════════════════════════════════════════════════════════════════════════
from app.core.exceptions import ConstraintInfeasibleError, NotFoundError
from app.core.logging import get_logger
from app.infrastructure.database.repositories.portfolio_repository import PortfolioRepository

logger = get_logger(__name__)


class ConstraintService:

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._repo = ConstraintRepository(session)
        self._portfolio_repo = PortfolioRepository(session)

    async def get(self, portfolio_id: uuid.UUID, user_id: uuid.UUID) -> ConstraintSet | None:
        p = await self._portfolio_repo.get_by_id(portfolio_id, user_id)
        if p is None:
            raise NotFoundError("Portfolio", portfolio_id)
        return await self._repo.get_for_portfolio(portfolio_id)

    async def upsert(
        self,
        portfolio_id: uuid.UUID,
        user_id: uuid.UUID,
        **kwargs,
    ) -> ConstraintSet:
        p = await self._portfolio_repo.get_by_id(portfolio_id, user_id)
        if p is None:
            raise NotFoundError("Portfolio", portfolio_id)

        cs = await self._repo.upsert(portfolio_id, **kwargs)

        # Validate and raise if infeasible (ADR: no silent relaxation)
        errors = cs.validate_internal_consistency()
        if errors:
            raise ConstraintInfeasibleError(
                conflicts=[{"description": e} for e in errors],
                suggestions=[
                    {"description": "Adjust min/max weight bounds so min_single_asset_weight <= max_single_asset_weight"},
                    {"description": "Ensure sector cap totals allow full portfolio allocation (sum >= 1.0)"},
                ],
            )

        await self._session.commit()
        return cs


# ══════════════════════════════════════════════════════════════════════════
# SCHEMAS + ROUTER
# ══════════════════════════════════════════════════════════════════════════
from datetime import datetime
from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, field_validator
from app.core.dependencies import ConstraintServiceDep, CurrentUser, DBSession
from app.schemas.common import SuccessResponse


class UpsertConstraintRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, max_length=255)
    risk_profile: str | None = None
    max_single_asset_weight: str | None = None   # Decimal string e.g. "0.30"
    min_single_asset_weight: str | None = None
    max_portfolio_volatility: str | None = None
    min_expected_return: str | None = None
    max_cvar_95: str | None = None
    sector_limits: dict | None = None
    excluded_asset_ids: list[str] | None = None
    esg_filter_enabled: bool | None = None


class ConstraintResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    portfolio_id: uuid.UUID
    name: str | None
    risk_profile: str
    max_single_asset_weight: str
    min_single_asset_weight: str
    max_portfolio_volatility: str | None
    min_expected_return: str | None
    max_cvar_95: str | None
    sector_limits: dict | None
    excluded_asset_ids: list[str] | None
    esg_filter_enabled: bool
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_domain(cls, cs: ConstraintSet) -> "ConstraintResponse":
        return cls(
            id=cs.id,
            portfolio_id=cs.portfolio_id,
            name=cs.name,
            risk_profile=cs.risk_profile,
            max_single_asset_weight=str(cs.max_single_asset_weight),
            min_single_asset_weight=str(cs.min_single_asset_weight),
            max_portfolio_volatility=str(cs.max_portfolio_volatility) if cs.max_portfolio_volatility else None,
            min_expected_return=str(cs.min_expected_return) if cs.min_expected_return else None,
            max_cvar_95=str(cs.max_cvar_95) if cs.max_cvar_95 else None,
            sector_limits=cs.sector_limits,
            excluded_asset_ids=cs.excluded_asset_ids,
            esg_filter_enabled=cs.esg_filter_enabled,
            created_at=cs.created_at,
            updated_at=cs.updated_at,
        )


router = APIRouter(prefix="/portfolios/{portfolio_id}/constraints", tags=["Constraints"])


@router.get("", response_model=SuccessResponse[ConstraintResponse | None])
async def get_constraints(
    portfolio_id: uuid.UUID,
    current_user: CurrentUser,
    service: ConstraintServiceDep,
) -> SuccessResponse[ConstraintResponse | None]:
    cs = await service.get(portfolio_id, current_user.id)
    return SuccessResponse(data=ConstraintResponse.from_domain(cs) if cs else None)


@router.put("", response_model=SuccessResponse[ConstraintResponse])
async def upsert_constraints(
    portfolio_id: uuid.UUID,
    body: UpsertConstraintRequest,
    current_user: CurrentUser,
    service: ConstraintServiceDep,
) -> SuccessResponse[ConstraintResponse]:
    cs = await service.upsert(
        portfolio_id, current_user.id,
        **body.model_dump(exclude_none=True),
    )
    return SuccessResponse(data=ConstraintResponse.from_domain(cs))
