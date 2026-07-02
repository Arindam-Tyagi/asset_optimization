"""Identity domain — User entity and value objects.

Rules:
- No SQLAlchemy imports here.
- No FastAPI imports here.
- Pure Python only. Testable without a database.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum


class RiskProfile(StrEnum):
    CONSERVATIVE = "conservative"
    BALANCED = "balanced"
    AGGRESSIVE = "aggressive"
    VERY_AGGRESSIVE = "very_aggressive"


class AccountStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    DELETED = "deleted"


@dataclass(frozen=True)
class Email:
    """Validated email value object."""

    value: str

    def __post_init__(self) -> None:
        import re
        pattern = r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$"
        if not re.match(pattern, self.value):
            raise ValueError(f"'{self.value}' is not a valid email address.")

    def __str__(self) -> str:
        return self.value


@dataclass
class User:
    """User domain entity.

    This is the authoritative business representation of a user.
    ORM models (UserORM) are infrastructure — they should never be
    passed beyond the repository layer.
    """

    id: uuid.UUID
    email: str
    hashed_password: str
    full_name: str | None
    risk_profile: RiskProfile
    base_currency: str
    onboarding_complete: bool
    is_active: bool
    drift_alert_threshold: str
    health_score_alert_threshold: str
    sentiment_alert_threshold: str
    disclaimer_version_accepted: str | None
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None = None

    @property
    def status(self) -> AccountStatus:
        if self.deleted_at is not None:
            return AccountStatus.DELETED
        if not self.is_active:
            return AccountStatus.INACTIVE
        return AccountStatus.ACTIVE

    @property
    def is_usable(self) -> bool:
        """True when the account can be used (active and not deleted)."""
        return self.status == AccountStatus.ACTIVE

    def has_accepted_disclaimer(self, required_version: str) -> bool:
        """Return True if the user has accepted at least the required version."""
        if self.disclaimer_version_accepted is None:
            return False
        # Simple lexicographic comparison works for "1.0", "1.1", "2.0" etc.
        return self.disclaimer_version_accepted >= required_version
