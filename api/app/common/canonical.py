"""Canonical serialisation and hashing used for idempotency and deterministic output (FR-18, FR-29)."""
from __future__ import annotations

import hashlib
import json
import unicodedata
from decimal import Decimal
from typing import Any


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def normalize_text(value: Any) -> str:
    """Trim, NFC-normalise and collapse internal whitespace."""
    if value is None:
        return ""
    text = unicodedata.normalize("NFC", str(value))
    return " ".join(text.strip().split())


def canonical_decimal(value: Decimal) -> str:
    """A stable plain (non-exponent) representation: 100.0 -> '100', 0.50 -> '0.5'."""
    normalized = value.normalize()
    if normalized == 0:
        return "0"
    return format(normalized, "f")
