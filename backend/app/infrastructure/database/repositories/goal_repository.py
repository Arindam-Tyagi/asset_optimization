"""SQLAlchemy goal repository + GoalService + Goal schemas + Goal router.

Consolidated into one file for compactness — each section is clearly demarcated.
"""
from __future__ import annotations

# ══════════════════════════════════════════════════════════════════════════
# REPOSITORY
# ══════════════════════════════════════════════════════════════════════════
import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import select, update, delete as sa_delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.goals.entities import Goal, GoalPriority, GoalType, AbstractGoalRepository
from app.infrastructure.database.models.goals import GoalORM


def _orm_to_entity(orm: GoalORM) -> Goal:
    return Goal(
        id=orm.id,
        portfolio_id=orm.portfolio_id,
        goal_type=GoalType(orm.goal_type),
        name=orm.name,
        target_amount=Decimal(str(orm.target_amount)),
        target_date=orm.target_date,
        target_age=orm.target_age,
        priority=GoalPriority(orm.priority),
        current_progress_amount=Decimal(str(orm.current_progress_amount)),
        monthly_contribution=Decimal(str(orm.monthly_contribution)),
        risk_preference=orm.risk_preference,
        is_active=orm.is_active,
        latest_goal_probability=Decimal(str(orm.latest_goal_probability)) if orm.latest_goal_probability else None,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


class GoalRepository(AbstractGoalRepository):

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, goal_id: uuid.UUID, portfolio_id: uuid.UUID) -> Goal | None:
        result = await self._session.execute(
            select(GoalORM).where(GoalORM.id == goal_id, GoalORM.portfolio_id == portfolio_id)
        )
        orm = result.scalar_one_or_none()
        return _orm_to_entity(orm) if orm else None

    async def list_for_portfolio(self, portfolio_id: uuid.UUID) -> list[Goal]:
        result = await self._session.execute(
            select(GoalORM).where(GoalORM.portfolio_id == portfolio_id).order_by(GoalORM.created_at)
        )
        return [_orm_to_entity(o) for o in result.scalars().all()]

    async def create(
        self,
        portfolio_id: uuid.UUID,
        goal_type: str,
        name: str,
        target_amount: Decimal,
        target_date: date | None,
        target_age: int | None,
        priority: str,
        monthly_contribution: Decimal,
        risk_preference: str | None,
    ) -> Goal:
        orm = GoalORM(
            portfolio_id=portfolio_id,
            goal_type=goal_type,
            name=name,
            target_amount=str(target_amount),
            target_date=target_date,
            target_age=target_age,
            priority=priority,
            monthly_contribution=str(monthly_contribution),
            risk_preference=risk_preference,
        )
        self._session.add(orm)
        await self._session.flush()
        await self._session.refresh(orm)
        return _orm_to_entity(orm)

    async def update(self, goal_id: uuid.UUID, portfolio_id: uuid.UUID, **kwargs) -> Goal:
        allowed = {
            "name", "target_amount", "target_date", "target_age",
            "priority", "monthly_contribution", "risk_preference",
            "current_progress_amount", "latest_goal_probability",
        }
        values = {k: v for k, v in kwargs.items() if k in allowed and v is not None}
        if values:
            await self._session.execute(
                update(GoalORM).where(GoalORM.id == goal_id, GoalORM.portfolio_id == portfolio_id).values(**values)
            )
            await self._session.flush()
        goal = await self.get_by_id(goal_id, portfolio_id)
        assert goal is not None  # noqa: S101
        return goal

    async def delete(self, goal_id: uuid.UUID, portfolio_id: uuid.UUID) -> None:
        await self._session.execute(
            sa_delete(GoalORM).where(GoalORM.id == goal_id, GoalORM.portfolio_id == portfolio_id)
        )
        await self._session.flush()

    async def set_active(self, goal_id: uuid.UUID, portfolio_id: uuid.UUID) -> None:
        # Deactivate all goals in portfolio, then activate the target
        await self._session.execute(
            update(GoalORM).where(GoalORM.portfolio_id == portfolio_id).values(is_active=False)
        )
        await self._session.execute(
            update(GoalORM).where(GoalORM.id == goal_id, GoalORM.portfolio_id == portfolio_id).values(is_active=True)
        )
        await self._session.flush()
