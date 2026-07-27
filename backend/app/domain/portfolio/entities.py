"""Portfolio and Position domain entities."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING


@dataclass
class Position:
    """A single holding within a portfolio."""

    id: uuid.UUID
    portfolio_id: uuid.UUID
    asset_id: uuid.UUID
    ticker: str                    # Denormalised for convenience (joined from Asset)
    quantity: Decimal | None       # None = target-weight only, no quantity tracking
    target_weight: Decimal | None  # None = quantity-only tracking
    current_price: Decimal | None = None   # Populated by service when requested

    @property
    def current_value(self) -> Decimal | None:
        if self.quantity is not None and self.current_price is not None:
            return self.quantity * self.current_price
        return None


@dataclass
class Portfolio:
    """A collection of positions belonging to one user."""

    id: uuid.UUID
    user_id: uuid.UUID
    name: str
    description: str | None
    base_currency: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
    positions: list[Position] = field(default_factory=list)

    @property
    def total_weight(self) -> Decimal:
        weights = [p.target_weight for p in self.positions if p.target_weight is not None]
        return sum(weights, Decimal("0"))

    def weight_drift(self, asset_id: uuid.UUID, current_weight: Decimal) -> Decimal:
        """Return |current_weight - target_weight| for a given asset."""
        for pos in self.positions:
            if pos.asset_id == asset_id and pos.target_weight is not None:
                return abs(current_weight - pos.target_weight)
        return Decimal("0")
