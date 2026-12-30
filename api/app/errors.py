"""Application errors and the stable error envelope (FR-28).

Every error response has the shape::

    {"error": {"code": "...", "message": "...", "request_id": "...",
               "details": [{"field": "...", "rule": "..."}]}}

Messages never echo raw rows, secrets or stack traces.
"""
from __future__ import annotations

from typing import Any

ERROR_STATUS = {
    "VALIDATION_ERROR": 400,
    "INVALID_REQUEST": 400,
    "UNAUTHENTICATED": 401,
    "FORBIDDEN": 403,
    "NOT_FOUND": 404,
    "INVALID_STATE_TRANSITION": 409,
    "REVIEW_PENDING": 409,
    "NOTHING_TO_PUBLISH": 409,
    "REVIEW_CONFLICT": 409,
    "IDEMPOTENCY_CONFLICT": 409,
    "PAYLOAD_TOO_LARGE": 413,
    "UNSUPPORTED_MEDIA_TYPE": 415,
    "INVALID_SCHEMA": 422,
    "SEMANTIC_ERROR": 422,
    "RATE_LIMITED": 429,
    "INTERNAL_ERROR": 500,
}


class AppError(Exception):
    """An error with a stable machine-readable code."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        status: int | None = None,
        details: list[dict[str, Any]] | None = None,
        extra: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        if status is None:
            status = ERROR_STATUS.get(code)
        if status is None:
            raise ValueError(f"Unknown error code: {code}")
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.details = details or []
        self.extra = extra or {}
        self.headers = headers or {}


class Unauthenticated(AppError):
    def __init__(self, message: str = "Authentication required") -> None:
        super().__init__("UNAUTHENTICATED", message, headers={"WWW-Authenticate": "Bearer"})


class Forbidden(AppError):
    def __init__(self, message: str = "You do not have permission to perform this action") -> None:
        super().__init__("FORBIDDEN", message)


class NotFound(AppError):
    def __init__(self, message: str = "Resource not found") -> None:
        super().__init__("NOT_FOUND", message)


class InvalidStateTransition(AppError):
    def __init__(self, current: str, allowed: list[str]) -> None:
        super().__init__(
            "INVALID_STATE_TRANSITION",
            f"Operation is not allowed while the run is in status '{current}'",
            details=[{"field": "status", "rule": "transition", "current": current, "allowed": allowed}],
        )
