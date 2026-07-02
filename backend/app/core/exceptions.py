"""Custom exception hierarchy for the AI Wealth Management Platform.

Layer rules:
- domain/ and services/ raise these exceptions
- api/error_handlers.py converts them to JSON responses
- NEVER raise HTTPException in domain/ or services/
"""
from __future__ import annotations

import uuid


class WealthPlatformError(Exception):
    """Base exception for all platform-specific errors.

    Attributes:
        error_code: Machine-readable error code (matches API_SPEC.md error table).
        http_status: Default HTTP status code for this error type.
        message: Human-readable error message.
    """

    error_code: str = "INTERNAL_ERROR"
    http_status: int = 500

    def __init__(self, message: str = "An internal error occurred.") -> None:
        self.message = message
        super().__init__(message)


class AuthenticationError(WealthPlatformError):
    """Raised when authentication fails (missing, expired, or invalid token)."""

    error_code = "AUTHENTICATION_REQUIRED"
    http_status = 401


class InvalidCredentialsError(WealthPlatformError):
    """Raised when login credentials are incorrect."""

    error_code = "INVALID_CREDENTIALS"
    http_status = 401

    def __init__(self) -> None:
        super().__init__("Invalid email or password.")


class AccountInactiveError(WealthPlatformError):
    """Raised when an authenticated user's account has been deactivated."""

    error_code = "ACCOUNT_INACTIVE"
    http_status = 403


class ForbiddenError(WealthPlatformError):
    """Raised when the user is authenticated but lacks permission."""

    error_code = "FORBIDDEN"
    http_status = 403


class DisclaimerNotAcceptedError(WealthPlatformError):
    """Raised when the user has not accepted the current platform disclaimer."""

    error_code = "DISCLAIMER_NOT_ACCEPTED"
    http_status = 403

    def __init__(self, required_version: str = "1.0") -> None:
        super().__init__(
            f"Platform disclaimer version {required_version} must be accepted before using this feature."
        )
        self.required_version = required_version


class OnboardingIncompleteError(WealthPlatformError):
    """Raised when a feature requires onboarding to be completed first."""

    error_code = "ONBOARDING_INCOMPLETE"
    http_status = 403

    def __init__(self) -> None:
        super().__init__("Please complete the onboarding flow before accessing this feature.")


class NotFoundError(WealthPlatformError):
    """Raised when a resource does not exist or is not owned by the current user.

    Deliberately does not distinguish between 'not found' and 'not owned'
    to prevent resource enumeration attacks.
    """

    error_code = "NOT_FOUND"
    http_status = 404

    def __init__(self, entity: str, id: uuid.UUID | str | None = None) -> None:
        self.entity = entity
        self.entity_id = str(id) if id is not None else None
        msg = f"{entity} not found."
        if id is not None:
            msg = f"{entity} with id '{id}' not found."
        super().__init__(msg)


class EmailAlreadyExistsError(WealthPlatformError):
    """Raised during registration when the email is already in use."""

    error_code = "EMAIL_ALREADY_EXISTS"
    http_status = 409

    def __init__(self) -> None:
        super().__init__("An account with this email address already exists.")


class GoalDeletionBlockedError(WealthPlatformError):
    """Raised when trying to delete the active goal while a run is pending action."""

    error_code = "GOAL_DELETION_BLOCKED"
    http_status = 409

    def __init__(self) -> None:
        super().__init__(
            "The active goal cannot be deleted while an optimization result is awaiting your decision."
        )


class ActiveGoalRequiredError(WealthPlatformError):
    """Raised when Monte Carlo or similar requires an active goal but none is set."""

    error_code = "ACTIVE_GOAL_REQUIRED"
    http_status = 422

    def __init__(self) -> None:
        super().__init__(
            "This portfolio has no active goal. Set an active goal before running this analysis."
        )


class ConstraintInfeasibleError(WealthPlatformError):
    """Raised when the constraint set is mathematically infeasible before optimization."""

    error_code = "CONSTRAINT_INFEASIBLE"
    http_status = 422

    def __init__(
        self,
        conflicts: list[dict[str, object]],
        suggestions: list[dict[str, object]],
    ) -> None:
        self.conflicts = conflicts
        self.suggestions = suggestions
        super().__init__(
            "The provided constraint set is mathematically infeasible. "
            "See 'conflicts' for details and 'suggestions' for possible resolutions."
        )


class OptimizationFailedError(WealthPlatformError):
    """Raised when all re-optimization iterations are exhausted without a feasible result."""

    error_code = "OPTIMIZATION_FAILED"
    http_status = 422

    def __init__(self, iterations_used: int = 3) -> None:
        self.iterations_used = iterations_used
        super().__init__(
            f"All {iterations_used} optimization iterations were exhausted. "
            "The constraint set cannot be satisfied with the current asset universe. "
            "Consider relaxing your constraints."
        )


class DataUnavailableError(WealthPlatformError):
    """Raised when a market data provider fails with no available fallback."""

    error_code = "DATA_UNAVAILABLE"
    http_status = 503

    def __init__(self, provider: str, asset: str | None = None) -> None:
        self.provider = provider
        msg = f"Market data from {provider} is currently unavailable."
        if asset:
            msg = f"Market data for '{asset}' from {provider} is currently unavailable."
        super().__init__(msg)


class AIProviderUnavailableError(WealthPlatformError):
    """Raised when the configured LLM provider cannot be reached."""

    error_code = "AI_PROVIDER_UNAVAILABLE"
    http_status = 503

    def __init__(self, provider: str) -> None:
        self.provider = provider
        super().__init__(f"The configured AI provider '{provider}' is currently unreachable.")


class TaskNotFoundError(WealthPlatformError):
    """Raised when a background task ID does not exist or is not owned by the user."""

    error_code = "TASK_NOT_FOUND"
    http_status = 404

    def __init__(self, task_id: str) -> None:
        self.task_id = task_id
        super().__init__(f"Task '{task_id}' not found.")


class ReportNotReadyError(WealthPlatformError):
    """Raised when a report download is requested before the report is generated."""

    error_code = "REPORT_NOT_READY"
    http_status = 409

    def __init__(self, report_id: str) -> None:
        super().__init__(f"Report '{report_id}' is not yet ready for download.")


class RateLimitExceededError(WealthPlatformError):
    """Raised when a rate limit is exceeded."""

    error_code = "RATE_LIMIT_EXCEEDED"
    http_status = 429

    def __init__(self, retry_after: int = 60) -> None:
        self.retry_after = retry_after
        super().__init__(f"Rate limit exceeded. Please retry after {retry_after} seconds.")
