"""Authentication API router."""

from __future__ import annotations

from fastapi import APIRouter, Cookie, Request, Response, status

from app.core.config import settings
from app.core.dependencies import AuthServiceDep, CurrentUser
from app.schemas.auth import (
    AuthTokenResponse,
    LoginRequest,
    RefreshTokenResponse,
    RegisterRequest,
    UserResponse,
)
from app.schemas.common import SuccessResponse

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _set_refresh_cookie(response: Response, refresh_token: str) -> None:
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        max_age=settings.jwt_refresh_token_expire_days * 24 * 60 * 60,
        httponly=True,
        secure=settings.environment == "production",
        samesite="lax",
        path="/api/v1/auth",
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(key="refresh_token", path="/api/v1/auth", samesite="lax")


@router.post(
    "/register",
    response_model=SuccessResponse[AuthTokenResponse],
    status_code=status.HTTP_201_CREATED,
)
async def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    service: AuthServiceDep,
) -> SuccessResponse[AuthTokenResponse]:
    """Register a user and issue an access/refresh token pair."""
    user, access_token, refresh_token = await service.register(
        email=payload.email,
        password=payload.password,
        full_name=payload.full_name,
        risk_profile=payload.risk_profile,
        base_currency=payload.base_currency,
        user_agent=request.headers.get("user-agent"),
    )
    _set_refresh_cookie(response, refresh_token)
    return SuccessResponse(
        data=AuthTokenResponse(
            access_token=access_token,
            user=UserResponse.from_domain(user),
        )
    )


@router.post("/login", response_model=SuccessResponse[AuthTokenResponse])
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    service: AuthServiceDep,
) -> SuccessResponse[AuthTokenResponse]:
    """Authenticate a user and issue an access/refresh token pair."""
    user, access_token, refresh_token = await service.login(
        email=payload.email,
        password=payload.password,
        user_agent=request.headers.get("user-agent"),
    )
    _set_refresh_cookie(response, refresh_token)
    return SuccessResponse(
        data=AuthTokenResponse(
            access_token=access_token,
            user=UserResponse.from_domain(user),
        )
    )


@router.post("/refresh", response_model=SuccessResponse[RefreshTokenResponse])
async def refresh(
    request: Request,
    response: Response,
    service: AuthServiceDep,
    refresh_token: str | None = Cookie(default=None),
) -> SuccessResponse[RefreshTokenResponse]:
    """Rotate the refresh token cookie and return a new access token."""
    new_access, new_refresh = await service.refresh_tokens(
        refresh_token=refresh_token or "",
        user_agent=request.headers.get("user-agent"),
    )
    _set_refresh_cookie(response, new_refresh)
    return SuccessResponse(data=RefreshTokenResponse(access_token=new_access))


@router.post("/logout", response_model=SuccessResponse[dict[str, bool]])
async def logout(
    response: Response,
    service: AuthServiceDep,
    current_user: CurrentUser,
    refresh_token: str | None = Cookie(default=None),
) -> SuccessResponse[dict[str, bool]]:
    """Revoke refresh tokens for the authenticated user."""
    await service.logout(refresh_token=refresh_token, user_id=current_user.id)
    _clear_refresh_cookie(response)
    return SuccessResponse(data={"logged_out": True})
