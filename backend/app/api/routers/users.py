"""Current-user profile API router."""

from __future__ import annotations

from fastapi import APIRouter, status

from app.core.dependencies import CurrentUser, UserServiceDep
from app.schemas.auth import AcceptDisclaimerRequest, UpdateProfileRequest, UserResponse
from app.schemas.common import SuccessResponse

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/me", response_model=SuccessResponse[UserResponse])
async def get_me(
    current_user: CurrentUser,
    service: UserServiceDep,
) -> SuccessResponse[UserResponse]:
    """Return the authenticated user's profile."""
    user = await service.get_by_id(current_user.id)
    return SuccessResponse(data=UserResponse.from_domain(user))


@router.patch("/me", response_model=SuccessResponse[UserResponse])
async def update_me(
    payload: UpdateProfileRequest,
    current_user: CurrentUser,
    service: UserServiceDep,
) -> SuccessResponse[UserResponse]:
    """Update the authenticated user's profile."""
    user = await service.update_profile(
        current_user.id,
        full_name=payload.full_name,
        risk_profile=payload.risk_profile,
        base_currency=payload.base_currency,
        drift_alert_threshold=payload.drift_alert_threshold,
        health_score_alert_threshold=payload.health_score_alert_threshold,
        sentiment_alert_threshold=payload.sentiment_alert_threshold,
    )
    return SuccessResponse(data=UserResponse.from_domain(user))


@router.post(
    "/me/onboarding/complete",
    response_model=SuccessResponse[UserResponse],
    status_code=status.HTTP_200_OK,
)
async def complete_onboarding(
    current_user: CurrentUser,
    service: UserServiceDep,
) -> SuccessResponse[UserResponse]:
    """Mark onboarding complete for the authenticated user."""
    user = await service.complete_onboarding(current_user.id)
    return SuccessResponse(data=UserResponse.from_domain(user))


@router.post("/me/disclaimer", response_model=SuccessResponse[dict[str, bool]])
async def accept_disclaimer(
    payload: AcceptDisclaimerRequest,
    current_user: CurrentUser,
    service: UserServiceDep,
) -> SuccessResponse[dict[str, bool]]:
    """Record disclaimer acceptance for the authenticated user."""
    await service.accept_disclaimer(current_user.id, payload.version)
    return SuccessResponse(data={"accepted": True})
