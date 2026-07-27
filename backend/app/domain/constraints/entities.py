"""Constraint domain: ConstraintSet entity, feasibility checker, repository, service, schemas, router."""
from __future__ import annotations

# ══════════════════════════════════════════════════════════════════════════
# DOMAIN ENTITY
# ══════════════════════════════════════════════════════════════════════════
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal


@dataclass
class ConstraintSet:
    """Tier-1 optimization constraints passed directly into the optimizer."""

    id: uuid.UUID
    portfolio_id: uuid.UUID
    name: str | None
    risk_profile: str
    max_single_asset_weight: Decimal
    min_single_asset_weight: Decimal
    max_portfolio_volatility: Decimal | None
    min_expected_return: Decimal | None
    max_cvar_95: Decimal | None
    sector_limits: dict | None           # {sector_name: max_weight_decimal}
    excluded_asset_ids: list[str] | None
    esg_filter_enabled: bool
    created_at: datetime
    updated_at: datetime

    def validate_internal_consistency(self) -> list[str]:
        """Return a list of conflict descriptions, empty if feasible."""
        errors: list[str] = []
        if self.min_single_asset_weight > self.max_single_asset_weight:
            errors.append(
                f"min_single_asset_weight ({self.min_single_asset_weight}) "
                f"> max_single_asset_weight ({self.max_single_asset_weight})."
            )
        if self.max_portfolio_volatility is not None and self.max_portfolio_volatility <= 0:
            errors.append("max_portfolio_volatility must be positive.")
        if self.min_expected_return is not None and self.min_expected_return >= Decimal("1"):
            errors.append("min_expected_return should be a decimal fraction (e.g. 0.08 for 8%), not a percentage.")
        if self.sector_limits:
            total_sector_cap = sum(Decimal(str(v)) for v in self.sector_limits.values())
            if total_sector_cap < Decimal("1"):
                errors.append(
                    f"Sector caps sum to {total_sector_cap}, which is less than 1.0. "
                    "Full portfolio allocation may be impossible."
                )
        return errors


class AbstractConstraintRepository(ABC):

    @abstractmethod
    async def get_for_portfolio(self, portfolio_id: uuid.UUID) -> ConstraintSet | None: ...

    @abstractmethod
    async def upsert(self, portfolio_id: uuid.UUID, **kwargs) -> ConstraintSet: ...
