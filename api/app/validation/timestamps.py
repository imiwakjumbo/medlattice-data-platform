"""Timestamp parsing and canonical UTC formatting (DQ-003).

Accepts ISO 8601 calendar dates and date-times with an optional offset. Values without an
offset are interpreted as UTC and flagged so the engine can record a non-blocking finding.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone

_DATE_ONLY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass(frozen=True)
class ParsedTimestamp:
    value: datetime
    precision: str  # "date" | "second" | "microsecond"
    had_offset: bool


def parse_timestamp(text: str) -> ParsedTimestamp | None:
    text = (text or "").strip()
    if not text:
        return None
    date_only = bool(_DATE_ONLY.match(text))
    candidate = text
    if date_only:
        candidate = text + "T00:00:00"
    if candidate.endswith(("Z", "z")):
        candidate = candidate[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError:
        return None
    had_offset = parsed.tzinfo is not None
    if had_offset:
        parsed = parsed.astimezone(timezone.utc)
    else:
        parsed = parsed.replace(tzinfo=timezone.utc)
    if parsed.microsecond:
        precision = "microsecond"
    else:
        precision = "date" if date_only else "second"
    return ParsedTimestamp(parsed, precision, had_offset)


def format_utc(value: datetime, precision: str = "second") -> str:
    value = value.astimezone(timezone.utc)
    if precision == "date":
        return value.strftime("%Y-%m-%d")
    if precision == "microsecond":
        return value.strftime("%Y-%m-%dT%H:%M:%S.%f").rstrip("0") + "Z"
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")
