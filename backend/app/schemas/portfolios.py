"""Portfolio and Position API schemas."""
from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal, InvalidOperation

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.portfolio.entities import Portfolio, Position


# ── Requests ──────────────────────────────────────────────────────────────

class CreatePortfolioRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    base_currency: str = Field(default="USD", min_length=3, max_length=3)

    @field_validator("base_currency")
    @classmethod
    def normalize(cls, v: str) -> str:
        return v.upper()


class UpdatePortfolioRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=2000)


class UpsertPositionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset_id: uuid.UUID
    quantity: str | None = None        # Decimal string e.g. "10.5"
    target_weight: str | None = None   # Decimal string e.g. "0.25"

    @field_validator("quantity", "target_weight")
    @classmethod
    def validate_decimal(cls, v: str | None) -> str | None:
        if v is None:
            return v
        try:
            d = Decimal(v)
            if d < 0:
                raise ValueError("Must be non-negative.")
            return str(d)
        except InvalidOperation as e:
            raise ValueError("Must be a valid decimal string.") from e


# ── Responses ─────────────────────────────────────────────────────────────

class PositionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    portfolio_id: uuid.UUID
    asset_id: uuid.UUID
    ticker: str
    quantity: str | None
    target_weight: str | None
    current_value: str | None

    @classmethod
    def from_domain(cls, pos: Position) -> "PositionResponse":
        return cls(
            id=pos.id,
            portfolio_id=pos.portfolio_id,
            asset_id=pos.asset_id,
            ticker=pos.ticker,
            quantity=str(pos.quantity) if pos.quantity is not None else None,
            target_weight=str(pos.target_weight) if pos.target_weight is not None else None,
            current_value=str(pos.current_value) if pos.current_value is not None else None,
        )


class PortfolioResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    user_id: uuid.UUID
    name: str
    description: str | None
    base_currency: str
    is_active: bool
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_domain(cls, p: Portfolio) -> "PortfolioResponse":
        return cls(
            id=p.id,
            user_id=p.user_id,
            name=p.name,
            description=p.description,
            base_currency=p.base_currency,
            is_active=p.is_active,
            created_at=p.created_at,
            updated_at=p.updated_at,
        )


class PortfolioDetailResponse(PortfolioResponse):
    """Portfolio with embedded positions."""

    positions: list[PositionResponse] = Field(default_factory=list)
    total_weight: str

    @classmethod
    def from_domain(cls, p: Portfolio) -> "PortfolioDetailResponse":  # type: ignore[override]
        return cls(
            id=p.id,
            user_id=p.user_id,
            name=p.name,
            description=p.description,
            base_currency=p.base_currency,
            is_active=p.is_active,
            created_at=p.created_at,
            updated_at=p.updated_at,
            positions=[PositionResponse.from_domain(pos) for pos in p.positions],
            total_weight=str(p.total_weight),
        )
