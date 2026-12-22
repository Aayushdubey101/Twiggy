"""Typed application exceptions mapped cleanly to HTTP error responses."""

from typing import Any


class AppError(Exception):
    """Base application exception with HTTP status and machine-readable code."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "internal_error",
        status_code: int = 500,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details or {}


class ValidationError(AppError):
    """Raised when input or domain validation fails."""

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message,
            code="validation_error",
            status_code=422,
            details=details,
        )


class AuthenticationError(AppError):
    """Raised when authentication credentials or bearer token are invalid."""

    def __init__(self, message: str = "Authentication required") -> None:
        super().__init__(message, code="authentication_error", status_code=401)


class AuthorizationError(AppError):
    """Raised when a user attempts to access a resource they do not own."""

    def __init__(self, message: str = "Access denied") -> None:
        super().__init__(message, code="authorization_error", status_code=403)


class NotFoundError(AppError):
    """Raised when a requested resource does not exist."""

    def __init__(self, message: str = "Resource not found") -> None:
        super().__init__(message, code="not_found", status_code=404)


class ConflictError(AppError):
    """Raised on state conflicts such as duplicate orders or stale confirmations."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "conflict",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, code=code, status_code=409, details=details)


class GuardrailViolationError(AppError):
    """Raised when a hard dietary, allergen, budget, or safety rule blocks an action."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "guardrail_violation",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, code=code, status_code=400, details=details)
