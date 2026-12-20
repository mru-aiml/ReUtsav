"""Safe API errors for the Phase 3 listing assistant."""
from __future__ import annotations

from app.core.errors import ApiError


class AIConfigurationError(ApiError):
    def __init__(self, message: str = "The AI assistant is not configured") -> None:
        super().__init__("AI_NOT_CONFIGURED", message, 503)


class AIUnavailableError(ApiError):
    def __init__(self, message: str = "The AI assistant is temporarily unavailable") -> None:
        super().__init__("AI_UNAVAILABLE", message, 503)


class AITimeoutError(ApiError):
    def __init__(self, message: str = "The AI assistant took too long to respond") -> None:
        super().__init__("AI_TIMEOUT", message, 504)


class AIInvalidOutputError(ApiError):
    def __init__(self, message: str = "The AI assistant returned an unusable draft") -> None:
        super().__init__("AI_INVALID_OUTPUT", message, 502)
