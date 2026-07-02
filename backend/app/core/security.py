"""JWT creation/validation and bcrypt password hashing.

This module is the single authority for all authentication cryptography.
It never raises HTTPException — callers handle error translation.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import bcrypt
from jose import JWTError, jwt

from app.core.config import settings
from app.core.exceptions import AuthenticationError


def hash_password(plain_password: str) -> str:
    """Hash a plain-text password using bcrypt (work factor 12)."""
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(plain_password.encode(), salt).decode()


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Return True if plain_password matches the stored bcrypt hash."""
    return bcrypt.checkpw(plain_password.encode(), hashed_password.encode())


def create_access_token(
    subject: str,
    additional_claims: dict[str, Any] | None = None,
) -> tuple[str, str]:
    """Create a signed JWT access token.

    Args:
        subject: The user UUID as a string (becomes the `sub` claim).
        additional_claims: Extra claims merged into the payload.

    Returns:
        Tuple of (encoded_jwt, jti) where jti is the unique token ID.
    """
    jti = str(uuid.uuid4())
    now = datetime.now(UTC)
    expire = now + timedelta(minutes=settings.jwt_access_token_expire_minutes)

    payload: dict[str, Any] = {
        "sub": subject,
        "jti": jti,
        "iat": now,
        "exp": expire,
        "type": "access",
    }
    if additional_claims:
        payload.update(additional_claims)

    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, jti


def create_refresh_token(subject: str) -> tuple[str, str]:
    """Create a signed JWT refresh token.

    Returns:
        Tuple of (encoded_jwt, jti).
    """
    jti = str(uuid.uuid4())
    now = datetime.now(UTC)
    expire = now + timedelta(days=settings.jwt_refresh_token_expire_days)

    payload: dict[str, Any] = {
        "sub": subject,
        "jti": jti,
        "iat": now,
        "exp": expire,
        "type": "refresh",
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, jti


def decode_token(token: str, expected_type: str = "access") -> dict[str, Any]:
    """Decode and validate a JWT token.

    Args:
        token: The encoded JWT string.
        expected_type: "access" or "refresh". Validates the `type` claim.

    Returns:
        The decoded token payload.

    Raises:
        AuthenticationError: If the token is expired, invalid, or wrong type.
    """
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except JWTError as e:
        raise AuthenticationError(f"Invalid token: {e}") from e

    if payload.get("type") != expected_type:
        raise AuthenticationError(
            f"Invalid token type: expected '{expected_type}', got '{payload.get('type')}'"
        )

    return payload
