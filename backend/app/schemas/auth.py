"""Authentication and current-user API schemas."""

from __future__ import annotations

import re
import uuid
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.identity.entities import User

RiskProfileValue = Literal["conservative", "balanced", "aggressive", "very_aggressive"]


def _validate_email(value: str) -> str:
    normalized = value.strip().lower()
    pattern = r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$"
    if not re.match(pattern, normalized):
        raise ValueError("Invalid email address.")
    return normalized


def _validate_decimal_string(value: str | None) -> str | None:
    if value is None:
        return None
    try:
        return str(Decimal(value))
    except InvalidOperation as exc:
        raise ValueError("Value must be a valid decimal string.") from exc


class RegisterRequest(BaseModel):
    """Request body for user registration."""

    model_config = ConfigDict(extra="forbid")

    email: str
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=255)
    risk_profile: RiskProfileValue = "balanced"
    base_currency: str = Field(default="USD", min_length=3, max_length=3)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return _validate_email(value)

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        if not re.search(r"[A-Za-z]", value) or not re.search(r"\d", value):
            raise ValueError("Password must contain at least one letter and one number.")
        return value

    @field_validator("base_currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        return value.upper()


class LoginRequest(BaseModel):
    """Request body for email/password login."""

    model_config = ConfigDict(extra="forbid")

    email: str
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return _validate_email(value)


class UserResponse(BaseModel):
    """Public user profile returned by auth/user endpoints."""

    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    email: str
    full_name: str | None
    risk_profile: RiskProfileValue
    base_currency: str
    onboarding_complete: bool
    is_active: bool
    drift_alert_threshold: str
    health_score_alert_threshold: str
    sentiment_alert_threshold: str
    disclaimer_version_accepted: str | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_domain(cls, user: User) -> UserResponse:
        return cls(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            risk_profile=user.risk_profile.value,
            base_currency=user.base_currency,
            onboarding_complete=user.onboarding_complete,
            is_active=user.is_active,
            drift_alert_threshold=user.drift_alert_threshold,
            health_score_alert_threshold=user.health_score_alert_threshold,
            sentiment_alert_threshold=user.sentiment_alert_threshold,
            disclaimer_version_accepted=user.disclaimer_version_accepted,
            created_at=user.created_at,
            updated_at=user.updated_at,
        )


class AuthTokenResponse(BaseModel):
    """Access token plus authenticated user profile."""

    model_config = ConfigDict(extra="forbid")

    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105
    user: UserResponse


class RefreshTokenResponse(BaseModel):
    """New access token returned after refresh-token rotation."""

    model_config = ConfigDict(extra="forbid")

    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105


class UpdateProfileRequest(BaseModel):
    """Patchable current-user profile fields."""

    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, max_length=255)
    risk_profile: RiskProfileValue | None = None
    base_currency: str | None = Field(default=None, min_length=3, max_length=3)
    drift_alert_threshold: str | None = None
    health_score_alert_threshold: str | None = None
    sentiment_alert_threshold: str | None = None

    @field_validator("base_currency")
    @classmethod
    def normalize_currency(cls, value: str | None) -> str | None:
        return value.upper() if value is not None else None

    @field_validator(
        "drift_alert_threshold",
        "health_score_alert_threshold",
        "sentiment_alert_threshold",
    )
    @classmethod
    def validate_decimal_fields(cls, value: str | None) -> str | None:
        return _validate_decimal_string(value)


class AcceptDisclaimerRequest(BaseModel):
    """Request body for accepting a platform disclaimer version."""

    model_config = ConfigDict(extra="forbid")

    version: str = Field(min_length=1, max_length=20)
