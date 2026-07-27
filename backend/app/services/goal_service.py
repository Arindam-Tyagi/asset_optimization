"""Goal service, schemas, and router."""
from __future__ import annotations

# ══════════════════════════════════════════════════════════════════════════
# SERVICE
# ══════════════════════════════════════════════════════════════════════════
import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ActiveGoalRequiredError, ForbiddenError, NotFoundError
from app.core.logging import get_logger
from app.domain.goals.entities import Goal
from app.infrastructure.database.repositories.goal_repository import GoalRepository
from app.infrastructure.database.repositories.portfolio_repository import PortfolioRepository

logger = get_logger(__name__)


class GoalService:

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._repo = GoalRepository(session)
        self._portfolio_repo = PortfolioRepository(session)

    async def _assert_portfolio_owned(self, portfolio_id: uuid.UUID, user_id: uuid.UUID) -> None:
        p = await self._portfolio_repo.get_by_id(portfolio_id, user_id)
        if p is None:
            raise NotFoundError("Portfolio", portfolio_id)

    async def list(self, portfolio_id: uuid.UUID, user_id: uuid.UUID) -> list[Goal]:
        await self._assert_portfolio_owned(portfolio_id, user_id)
        return await self._repo.list_for_portfolio(portfolio_id)

    async def create(
        self,
        portfolio_id: uuid.UUID,
        user_id: uuid.UUID,
        goal_type: str,
        name: str,
        target_amount: Decimal,
        target_date: date | None = None,
        target_age: int | None = None,
        priority: str = "high",
        monthly_contribution: Decimal = Decimal("0"),
        risk_preference: str | None = None,
    ) -> Goal:
        await self._assert_portfolio_owned(portfolio_id, user_id)
        goal = await self._repo.create(
            portfolio_id=portfolio_id,
            goal_type=goal_type,
            name=name,
            target_amount=target_amount,
            target_date=target_date,
            target_age=target_age,
            priority=priority,
            monthly_contribution=monthly_contribution,
            risk_preference=risk_preference,
        )
        await self._session.commit()
        return goal

    async def get(self, goal_id: uuid.UUID, portfolio_id: uuid.UUID, user_id: uuid.UUID) -> Goal:
        await self._assert_portfolio_owned(portfolio_id, user_id)
        goal = await self._repo.get_by_id(goal_id, portfolio_id)
        if goal is None:
            raise NotFoundError("Goal", goal_id)
        return goal

    async def update(
        self,
        goal_id: uuid.UUID,
        portfolio_id: uuid.UUID,
        user_id: uuid.UUID,
        **kwargs,
    ) -> Goal:
        await self._assert_portfolio_owned(portfolio_id, user_id)
        goal = await self._repo.get_by_id(goal_id, portfolio_id)
        if goal is None:
            raise NotFoundError("Goal", goal_id)
        updated = await self._repo.update(goal_id, portfolio_id, **kwargs)
        await self._session.commit()
        return updated

    async def delete(self, goal_id: uuid.UUID, portfolio_id: uuid.UUID, user_id: uuid.UUID) -> None:
        await self._assert_portfolio_owned(portfolio_id, user_id)
        goal = await self._repo.get_by_id(goal_id, portfolio_id)
        if goal is None:
            raise NotFoundError("Goal", goal_id)
        await self._repo.delete(goal_id, portfolio_id)
        await self._session.commit()

    async def set_active(self, goal_id: uuid.UUID, portfolio_id: uuid.UUID, user_id: uuid.UUID) -> Goal:
        await self._assert_portfolio_owned(portfolio_id, user_id)
        goal = await self._repo.get_by_id(goal_id, portfolio_id)
        if goal is None:
            raise NotFoundError("Goal", goal_id)
        await self._repo.set_active(goal_id, portfolio_id)
        await self._session.commit()
        updated = await self._repo.get_by_id(goal_id, portfolio_id)
        assert updated is not None  # noqa: S101
        return updated
