"""Goal schemas and router."""
from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Literal
from fastapi import APIRouter, status
from starlette.responses import Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.dependencies import CurrentUser, DBSession, GoalServiceDep
from app.domain.goals.entities import Goal, GoalPriority, GoalType
from app.schemas.common import SuccessResponse
from app.services.goal_service import GoalService


# ── Schemas ───────────────────────────────────────────────────────────────

GoalTypeValue = Literal[
    "retirement", "education", "house", "emergency_fund",
    "travel", "wedding", "wealth_building", "other"
]
GoalPriorityValue = Literal["high", "medium", "low"]


def _parse_decimal(v: str) -> str:
    try:
        d = Decimal(v)
        if d < 0:
            raise ValueError("Must be non-negative.")
        return str(d)
    except InvalidOperation as e:
        raise ValueError("Must be a valid decimal string.") from e


class CreateGoalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    goal_type: GoalTypeValue
    name: str = Field(min_length=1, max_length=255)
    target_amount: str           # Decimal string
    target_date: date | None = None
    target_age: int | None = Field(default=None, ge=1, le=120)
    priority: GoalPriorityValue = "high"
    monthly_contribution: str = "0"
    risk_preference: str | None = None

    @field_validator("target_amount", "monthly_contribution")
    @classmethod
    def validate_decimal(cls, v: str) -> str:
        return _parse_decimal(v)


class UpdateGoalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=255)
    target_amount: str | None = None
    target_date: date | None = None
    target_age: int | None = Field(default=None, ge=1, le=120)
    priority: GoalPriorityValue | None = None
    monthly_contribution: str | None = None
    risk_preference: str | None = None
    current_progress_amount: str | None = None

    @field_validator("target_amount", "monthly_contribution", "current_progress_amount")
    @classmethod
    def validate_decimal(cls, v: str | None) -> str | None:
        return _parse_decimal(v) if v is not None else None


class GoalResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    portfolio_id: uuid.UUID
    goal_type: str
    name: str
    target_amount: str
    target_date: date | None
    target_age: int | None
    priority: str
    current_progress_amount: str
    monthly_contribution: str
    risk_preference: str | None
    is_active: bool
    latest_goal_probability: str | None
    progress_pct: str
    remaining_amount: str
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_domain(cls, g: Goal) -> "GoalResponse":
        return cls(
            id=g.id,
            portfolio_id=g.portfolio_id,
            goal_type=g.goal_type.value,
            name=g.name,
            target_amount=str(g.target_amount),
            target_date=g.target_date,
            target_age=g.target_age,
            priority=g.priority.value,
            current_progress_amount=str(g.current_progress_amount),
            monthly_contribution=str(g.monthly_contribution),
            risk_preference=g.risk_preference,
            is_active=g.is_active,
            latest_goal_probability=str(g.latest_goal_probability) if g.latest_goal_probability else None,
            progress_pct=str(g.progress_pct),
            remaining_amount=str(g.remaining_amount),
            created_at=g.created_at,
            updated_at=g.updated_at,
        )


# ── Router ────────────────────────────────────────────────────────────────

router = APIRouter(prefix="/portfolios/{portfolio_id}/goals", tags=["Goals"])


@router.get("", response_model=SuccessResponse[list[GoalResponse]])
async def list_goals(
    portfolio_id: uuid.UUID,
    current_user: CurrentUser,
    service: GoalServiceDep,
) -> SuccessResponse[list[GoalResponse]]:
    goals = await service.list(portfolio_id, current_user.id)
    return SuccessResponse(data=[GoalResponse.from_domain(g) for g in goals])


@router.post("", response_model=SuccessResponse[GoalResponse], status_code=status.HTTP_201_CREATED)
async def create_goal(
    portfolio_id: uuid.UUID,
    body: CreateGoalRequest,
    current_user: CurrentUser,
    service: GoalServiceDep,
) -> SuccessResponse[GoalResponse]:
    goal = await service.create(
        portfolio_id=portfolio_id,
        user_id=current_user.id,
        goal_type=body.goal_type,
        name=body.name,
        target_amount=Decimal(body.target_amount),
        target_date=body.target_date,
        target_age=body.target_age,
        priority=body.priority,
        monthly_contribution=Decimal(body.monthly_contribution),
        risk_preference=body.risk_preference,
    )
    return SuccessResponse(data=GoalResponse.from_domain(goal))


@router.get("/{goal_id}", response_model=SuccessResponse[GoalResponse])
async def get_goal(
    portfolio_id: uuid.UUID,
    goal_id: uuid.UUID,
    current_user: CurrentUser,
    service: GoalServiceDep,
) -> SuccessResponse[GoalResponse]:
    goal = await service.get(goal_id, portfolio_id, current_user.id)
    return SuccessResponse(data=GoalResponse.from_domain(goal))


@router.patch("/{goal_id}", response_model=SuccessResponse[GoalResponse])
async def update_goal(
    portfolio_id: uuid.UUID,
    goal_id: uuid.UUID,
    body: UpdateGoalRequest,
    current_user: CurrentUser,
    service: GoalServiceDep,
) -> SuccessResponse[GoalResponse]:
    goal = await service.update(
        goal_id, portfolio_id, current_user.id,
        **body.model_dump(exclude_none=True),
    )
    return SuccessResponse(data=GoalResponse.from_domain(goal))


@router.delete("/{goal_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_goal(
    portfolio_id: uuid.UUID,
    goal_id: uuid.UUID,
    current_user: CurrentUser,
    service: GoalServiceDep,
) -> Response:
    await service.delete(goal_id, portfolio_id, current_user.id)
    return Response(status_code=204)


@router.post("/{goal_id}/activate", response_model=SuccessResponse[GoalResponse])
async def activate_goal(
    portfolio_id: uuid.UUID,
    goal_id: uuid.UUID,
    current_user: CurrentUser,
    service: GoalServiceDep,
) -> SuccessResponse[GoalResponse]:
    """Mark one goal as active (deactivates all others in the portfolio)."""
    goal = await service.set_active(goal_id, portfolio_id, current_user.id)
    return SuccessResponse(data=GoalResponse.from_domain(goal))
