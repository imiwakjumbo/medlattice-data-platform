"""Cursor pagination helpers: opaque cursors over a stable (key, id) order."""
from __future__ import annotations

import base64
import json
from dataclasses import dataclass

from app.errors import AppError

DEFAULT_LIMIT = 50
MAX_LIMIT = 100


@dataclass(frozen=True)
class Page:
    items: list
    next_cursor: str | None


def normalize_limit(limit: int | None) -> int:
    if limit is None:
        return DEFAULT_LIMIT
    if limit < 1 or limit > MAX_LIMIT:
        raise AppError("VALIDATION_ERROR", f"limit must be between 1 and {MAX_LIMIT}",
                       details=[{"field": "limit", "rule": "range"}])
    return limit


def encode_cursor(**parts) -> str:
    return base64.urlsafe_b64encode(json.dumps(parts, sort_keys=True, default=str).encode()).decode().rstrip("=")


def decode_cursor(cursor: str | None) -> dict | None:
    if not cursor:
        return None
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        parts = json.loads(base64.urlsafe_b64decode(padded.encode()))
        if not isinstance(parts, dict):
            raise ValueError
    except Exception as exc:  # noqa: BLE001 - any malformed cursor is a client error
        raise AppError("VALIDATION_ERROR", "cursor is malformed", details=[{"field": "cursor", "rule": "format"}]) from exc
    return parts


def paginate(rows: list, limit: int, **cursor_parts) -> Page:
    """Split a fetched page (limit + 1 rows) and emit the cursor for the last returned row."""
    if len(rows) > limit:
        return Page(rows[:limit], encode_cursor(**cursor_parts))
    return Page(rows, None)
