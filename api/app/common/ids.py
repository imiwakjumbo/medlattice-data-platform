"""Identifier validation at the service boundary: malformed identifiers never reach SQL."""
from __future__ import annotations

import uuid


def as_uuid(value: str | None) -> uuid.UUID | None:
    """Return the UUID for a well-formed identifier, otherwise None (callers map that to 404)."""
    if not value or len(value) > 36:
        return None
    try:
        return uuid.UUID(value)
    except (ValueError, AttributeError, TypeError):
        return None
