"""Goals domain entity, repository interface, service, schemas, and router."""
from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum


class GoalType(StrEnum):
    RETIREMENT = "retirement"
    EDUCATION = "education"
    HOUSE = "house"
    EMERGENCY_FUND = "emergency_fund"
    TRAVEL = "travel"
    WEDDING = "wedding"
    WEALTH_BUILDING = "wealth_building"
    OTHER = "other"


class GoalPriority(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


@dataclass
class Goal:
    id: uuid.UUID
    portfolio_id: uuid.UUID
    goal_type: GoalType
    name: str
    target_amount: Decimal
    target_date: date | None
    target_age: int | None
    priority: GoalPriority
    current_progress_amount: Decimal
    monthly_contribution: Decimal
    risk_preference: str | None
    is_active: bool
    latest_goal_probability: Decimal | None
    created_at: datetime
    updated_at: datetime

    @property
    def progress_pct(self) -> Decimal:
        if self.target_amount == 0:
            return Decimal("0")
        return (self.current_progress_amount / self.target_amount * 100).quantize(Decimal("0.01"))

    @property
    def remaining_amount(self) -> Decimal:
        return max(Decimal("0"), self.target_amount - self.current_progress_amount)


class AbstractGoalRepository(ABC):

    @abstractmethod
    async def get_by_id(self, goal_id: uuid.UUID, portfolio_id: uuid.UUID) -> Goal | None: ...

    @abstractmethod
    async def list_for_portfolio(self, portfolio_id: uuid.UUID) -> list[Goal]: ...

    @abstractmethod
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
    ) -> Goal: ...

    @abstractmethod
    async def update(self, goal_id: uuid.UUID, portfolio_id: uuid.UUID, **kwargs) -> Goal: ...

    @abstractmethod
    async def delete(self, goal_id: uuid.UUID, portfolio_id: uuid.UUID) -> None: ...

    @abstractmethod
    async def set_active(self, goal_id: uuid.UUID, portfolio_id: uuid.UUID) -> None:
        """Deactivate all goals, then activate the specified goal."""
        ...
