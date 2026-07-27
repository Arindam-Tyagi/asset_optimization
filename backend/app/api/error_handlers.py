"""FastAPI exception â†’ JSON response mapping.

This is the ONLY place in the codebase where WealthPlatformError subclasses
are caught and converted to HTTP responses. All other layers raise domain
exceptions and let them propagate here.
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.exceptions import (
    AccountInactiveError,
    ActiveGoalRequiredError,
    AIProviderUnavailableError,
    AuthenticationError,
    ConstraintInfeasibleError,
    DataUnavailableError,
    DisclaimerNotAcceptedError,
    EmailAlreadyExistsError,
    ForbiddenError,
    GoalDeletionBlockedError,
    InvalidCredentialsError,
    NotFoundError,
    OnboardingIncompleteError,
    OptimizationFailedError,
    RateLimitExceededError,
    ReportNotReadyError,
    TaskNotFoundError,
    WealthPlatformError,
)
from app.core.logging import get_logger
from app.schemas.common import ErrorDetail, ErrorResponse

logger = get_logger(__name__)


def _error_response(code: str, message: str, status: int, meta: dict | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content=ErrorResponse(
            error=ErrorDetail(code=code, message=message, meta=meta)
        ).model_dump(),
    )


def register_error_handlers(app: FastAPI) -> None:  # noqa: C901
    """Register all exception handlers on the FastAPI application instance."""

    @app.exception_handler(WealthPlatformError)
    async def handle_platform_error(request: Request, exc: WealthPlatformError) -> JSONResponse:
        """Catch-all handler for unregistered WealthPlatformError subclasses."""
        logger.error(
            "Unhandled platform error",
            extra={"error_code": exc.error_code, "path": str(request.url), "message": exc.message},
        )
        return _error_response(exc.error_code, exc.message, exc.http_status)

    @app.exception_handler(AuthenticationError)
    async def handle_auth_error(request: Request, exc: AuthenticationError) -> JSONResponse:
        return _error_response("AUTHENTICATION_REQUIRED", exc.message, 401)

    @app.exception_handler(InvalidCredentialsError)
    async def handle_invalid_credentials(
        request: Request, exc: InvalidCredentialsError
    ) -> JSONResponse:
        return _error_response("INVALID_CREDENTIALS", exc.message, 401)

    @app.exception_handler(AccountInactiveError)
    async def handle_account_inactive(request: Request, exc: AccountInactiveError) -> JSONResponse:
        return _error_response("ACCOUNT_INACTIVE", exc.message, 403)

    @app.exception_handler(ForbiddenError)
    async def handle_forbidden(request: Request, exc: ForbiddenError) -> JSONResponse:
        return _error_response("FORBIDDEN", exc.message, 403)

    @app.exception_handler(DisclaimerNotAcceptedError)
    async def handle_disclaimer(request: Request, exc: DisclaimerNotAcceptedError) -> JSONResponse:
        return _error_response(
            "DISCLAIMER_NOT_ACCEPTED",
            exc.message,
            403,
            meta={"required_version": exc.required_version},
        )

    @app.exception_handler(OnboardingIncompleteError)
    async def handle_onboarding(request: Request, exc: OnboardingIncompleteError) -> JSONResponse:
        return _error_response("ONBOARDING_INCOMPLETE", exc.message, 403)

    @app.exception_handler(NotFoundError)
    async def handle_not_found(request: Request, exc: NotFoundError) -> JSONResponse:
        return _error_response("NOT_FOUND", exc.message, 404)

    @app.exception_handler(EmailAlreadyExistsError)
    async def handle_email_exists(request: Request, exc: EmailAlreadyExistsError) -> JSONResponse:
        return _error_response("EMAIL_ALREADY_EXISTS", exc.message, 409)

    @app.exception_handler(GoalDeletionBlockedError)
    async def handle_goal_deletion(request: Request, exc: GoalDeletionBlockedError) -> JSONResponse:
        return _error_response("GOAL_DELETION_BLOCKED", exc.message, 409)

    @app.exception_handler(ConstraintInfeasibleError)
    async def handle_infeasible(request: Request, exc: ConstraintInfeasibleError) -> JSONResponse:
        return _error_response(
            "CONSTRAINT_INFEASIBLE",
            exc.message,
            422,
            meta={"conflicts": exc.conflicts, "suggestions": exc.suggestions},
        )

    @app.exception_handler(OptimizationFailedError)
    async def handle_optimization_failed(
        request: Request, exc: OptimizationFailedError
    ) -> JSONResponse:
        return _error_response(
            "OPTIMIZATION_FAILED",
            exc.message,
            422,
            meta={"iterations_used": exc.iterations_used},
        )

    @app.exception_handler(ActiveGoalRequiredError)
    async def handle_active_goal(request: Request, exc: ActiveGoalRequiredError) -> JSONResponse:
        return _error_response("ACTIVE_GOAL_REQUIRED", exc.message, 422)

    @app.exception_handler(DataUnavailableError)
    async def handle_data_unavailable(request: Request, exc: DataUnavailableError) -> JSONResponse:
        return _error_response("DATA_UNAVAILABLE", exc.message, 503)

    @app.exception_handler(AIProviderUnavailableError)
    async def handle_ai_unavailable(
        request: Request, exc: AIProviderUnavailableError
    ) -> JSONResponse:
        return _error_response("AI_PROVIDER_UNAVAILABLE", exc.message, 503)

    @app.exception_handler(TaskNotFoundError)
    async def handle_task_not_found(request: Request, exc: TaskNotFoundError) -> JSONResponse:
        return _error_response("TASK_NOT_FOUND", exc.message, 404)

    @app.exception_handler(ReportNotReadyError)
    async def handle_report_not_ready(request: Request, exc: ReportNotReadyError) -> JSONResponse:
        return _error_response("REPORT_NOT_READY", exc.message, 409)

    @app.exception_handler(RateLimitExceededError)
    async def handle_rate_limit(request: Request, exc: RateLimitExceededError) -> JSONResponse:
        response = _error_response("RATE_LIMIT_EXCEEDED", exc.message, 429)
        response.headers["Retry-After"] = str(exc.retry_after)
        return response

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        """Convert Pydantic v2 validation errors to the standard error envelope."""
        errors = exc.errors()
        sanitized_errors: list[dict] = []
        for error in errors:
            sanitized = dict(error)
            if "ctx" in sanitized:
                sanitized["ctx"] = {key: str(value) for key, value in sanitized["ctx"].items()}
            sanitized_errors.append(sanitized)

        first = sanitized_errors[0] if sanitized_errors else {}
        return _error_response(
            "VALIDATION_ERROR",
            first.get("msg", "Validation failed"),
            422,
            meta={"errors": sanitized_errors},
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        """Convert any raw Starlette HTTP exceptions (e.g., 405 Method Not Allowed)."""
        return _error_response("HTTP_ERROR", str(exc.detail), exc.status_code)
