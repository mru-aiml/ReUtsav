"""Standardized API exceptions matching api.md error envelope."""
from __future__ import annotations

from typing import Optional


class ApiError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        status: int = 400,
        details: Optional[dict] = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.details = details or {}


class UnauthorizedError(ApiError):
    def __init__(self, message: str = "Authentication required") -> None:
        super().__init__("UNAUTHORIZED", message, 401)


class ForbiddenError(ApiError):
    def __init__(self, message: str = "You do not have permission to perform this action") -> None:
        super().__init__("FORBIDDEN", message, 403)


class NotFoundError(ApiError):
    def __init__(self, label: str = "Resource") -> None:
        super().__init__("NOT_FOUND", f"{label} not found", 404)


class ConflictError(ApiError):
    def __init__(self, code: str, message: str, details: Optional[dict] = None) -> None:
        super().__init__(code, message, 409, details)


class ValidationApiError(ApiError):
    def __init__(self, message: str, details: Optional[dict] = None) -> None:
        super().__init__("VALIDATION_ERROR", message, 422, details)


class RateLimitError(ApiError):
    def __init__(self, message: str = "Too many requests. Please try again later.", retry_after: int = 60) -> None:
        super().__init__("RATE_LIMITED", message, 429, {"retryAfterSeconds": retry_after})


class DatabaseUnavailableError(ApiError):
    def __init__(self, message: str = "Storage service is temporarily unavailable") -> None:
        super().__init__("DATABASE_UNAVAILABLE", message, 503)
