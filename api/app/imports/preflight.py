"""Preflight checks for uploaded synthetic files (FR-01, FR-03).

File-level problems (wrong type, too large, undecodable) raise ``AppError`` because no
records exist to preserve. Schema-level problems are returned as problem lists so the
caller can record a failed run with dataset-level findings (ADR-004).
"""
from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass

from app.errors import AppError
from app.validation.lab_catalog import CSV_KNOWN_COLUMNS, CSV_REQUIRED_COLUMNS, SUPPORTED_SCHEMA_VERSIONS

MAX_ROWS = 50_000


@dataclass(frozen=True)
class SchemaProblem:
    field: str
    rule: str
    message: str

    def to_dict(self) -> dict:
        return {"field": self.field, "rule": self.rule}


def sniff_format(filename: str, content_type: str | None, data: bytes) -> str:
    lowered = filename.lower()
    if lowered.endswith(".csv"):
        return "csv"
    if lowered.endswith(".json"):
        return "json"
    raise AppError("UNSUPPORTED_MEDIA_TYPE", "Only .csv and .json synthetic files are accepted")


def check_size(size: int, limit: int) -> None:
    if size == 0:
        raise AppError("INVALID_REQUEST", "Uploaded file is empty")
    if size > limit:
        raise AppError(
            "PAYLOAD_TOO_LARGE",
            f"Uploaded file exceeds the {limit} byte limit",
            details=[{"field": "file", "rule": "max_size", "limit": limit}],
        )


def check_schema_version(version: str | None) -> None:
    if version not in SUPPORTED_SCHEMA_VERSIONS:
        raise AppError(
            "INVALID_SCHEMA",
            "Unsupported schema_version",
            details=[{"field": "schema_version", "rule": "unsupported", "allowed": sorted(SUPPORTED_SCHEMA_VERSIONS)}],
        )


def decode_text(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise AppError("INVALID_REQUEST", "File is not valid UTF-8 text") from exc


def preflight_csv(text: str) -> list[SchemaProblem]:
    reader = csv.reader(io.StringIO(text, newline=""))
    try:
        header = next(reader)
    except StopIteration:
        return [SchemaProblem("header", "missing", "File has no header row")]
    header = [h.strip() for h in header]
    problems: list[SchemaProblem] = []
    seen: set[str] = set()
    for column in header:
        if column in seen:
            problems.append(SchemaProblem(f"header.{column}", "DUPLICATE_COLUMN", f"Column '{column}' appears more than once"))
        seen.add(column)
    for column in CSV_REQUIRED_COLUMNS:
        if column not in header:
            problems.append(SchemaProblem(f"header.{column}", "REQUIRED_COLUMN", f"Required column '{column}' is missing"))
    return problems


def csv_columns(text: str) -> tuple[list[str], list[str]]:
    reader = csv.reader(io.StringIO(text, newline=""))
    header = [h.strip() for h in next(reader)]
    unknown = [h for h in header if h not in CSV_KNOWN_COLUMNS]
    return header, unknown


def preflight_json(text: str) -> tuple[list[SchemaProblem], dict]:
    try:
        document = json.loads(text)
    except json.JSONDecodeError as exc:
        raise AppError("INVALID_REQUEST", "File is not valid JSON") from exc
    problems: list[SchemaProblem] = []
    if not isinstance(document, dict):
        return [SchemaProblem("$", "INVALID_ROOT", "JSON root must be an object")], {}
    if "observations" not in document:
        problems.append(SchemaProblem("observations", "REQUIRED_KEY", "Required key 'observations' is missing"))
    elif not isinstance(document.get("observations"), list):
        problems.append(SchemaProblem("observations", "INVALID_TYPE", "'observations' must be a list"))
    for key in ("reports", "patients"):
        if key in document and not isinstance(document[key], list):
            problems.append(SchemaProblem(key, "INVALID_TYPE", f"'{key}' must be a list"))
    return problems, document
