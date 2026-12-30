"""Parse CSV and JSON sources into canonical ``Record`` objects.

Mapping is explicit: only known columns/keys enter ``fields``; everything else is kept in
``unknown`` so it remains available as raw evidence without overriding mapped fields (DQ-009).
Row numbers are 1-based positions: for JSON, observations first, then reports.
"""
from __future__ import annotations

import csv
import io
import json

from app.common.canonical import canonical_json, normalize_text, sha256_hex
from app.imports.preflight import MAX_ROWS
from app.errors import AppError
from app.validation.lab_catalog import CSV_KNOWN_COLUMNS
from app.validation.rules import Record

OBSERVATION_KEYS = (
    "synthetic_patient_key",
    "observation_id",
    "test_code",
    "value",
    "unit",
    "observed_at",
    "recorded_at",
    "result_status",
    "data_absent_reason",
    "report_id",
    "report_effective_date",
)
REPORT_KEYS = ("report_id", "synthetic_patient_key", "report_effective_date", "observation_ids")


def _finish(rec: Record) -> Record:
    rec.content_hash = sha256_hex(canonical_json({"fields": rec.fields, "unknown": rec.unknown}))
    return rec


def parse_csv(text: str) -> list[Record]:
    reader = csv.DictReader(io.StringIO(text, newline=""))
    records: list[Record] = []
    for index, raw in enumerate(reader, start=1):
        if index > MAX_ROWS:
            raise AppError("PAYLOAD_TOO_LARGE", f"File exceeds the {MAX_ROWS} row limit")
        fields: dict[str, str] = {}
        unknown: dict[str, str] = {}
        for column, value in raw.items():
            if column is None:  # extra cells beyond the header
                unknown["(extra columns)"] = normalize_text(",".join(v or "" for v in (value or [])))
                continue
            text_value = normalize_text(value)
            if column in CSV_KNOWN_COLUMNS:
                fields[column] = text_value
            elif text_value:
                unknown[column] = text_value
        for column in CSV_KNOWN_COLUMNS:
            fields.setdefault(column, "")
        records.append(_finish(Record(index, "observation", fields, unknown)))
    return records


def parse_json(document: dict) -> tuple[list[Record], dict[str, dict]]:
    records: list[Record] = []
    patients: dict[str, dict] = {}
    row = 0
    for item in document.get("observations") or []:
        if not isinstance(item, dict):
            raise AppError("INVALID_SCHEMA", "Each observation must be an object",
                           details=[{"field": "observations[]", "rule": "INVALID_TYPE"}])
        row += 1
        if row > MAX_ROWS:
            raise AppError("PAYLOAD_TOO_LARGE", f"File exceeds the {MAX_ROWS} row limit")
        fields = {k: normalize_text(item.get(k, "")) for k in OBSERVATION_KEYS}
        unknown = {
            k: normalize_text(v if isinstance(v, (str, int, float)) else json.dumps(v, sort_keys=True))
            for k, v in item.items()
            if k not in OBSERVATION_KEYS
        }
        unknown = {k: v for k, v in unknown.items() if v}
        records.append(_finish(Record(row, "observation", fields, unknown)))
    for item in document.get("reports") or []:
        if not isinstance(item, dict):
            raise AppError("INVALID_SCHEMA", "Each report must be an object",
                           details=[{"field": "reports[]", "rule": "INVALID_TYPE"}])
        row += 1
        members = item.get("observation_ids") or []
        if not isinstance(members, list):
            raise AppError("INVALID_SCHEMA", "observation_ids must be a list",
                           details=[{"field": "reports[].observation_ids", "rule": "INVALID_TYPE"}])
        fields = {
            "report_id": normalize_text(item.get("report_id", "")),
            "synthetic_patient_key": normalize_text(item.get("synthetic_patient_key", "")),
            "report_effective_date": normalize_text(item.get("report_effective_date", "")),
            "observation_ids": ",".join(normalize_text(m) for m in members),
        }
        unknown = {k: normalize_text(v) for k, v in item.items() if k not in REPORT_KEYS and isinstance(v, (str, int, float))}
        unknown = {k: v for k, v in unknown.items() if v}
        records.append(_finish(Record(row, "report", fields, unknown)))
    for item in document.get("patients") or []:
        if not isinstance(item, dict):
            raise AppError("INVALID_SCHEMA", "Each patient must be an object",
                           details=[{"field": "patients[]", "rule": "INVALID_TYPE"}])
        key = normalize_text(item.get("synthetic_patient_key", ""))
        if key:
            patients[key] = {
                "display_name": normalize_text(item.get("display_name", "")),
                "gender": normalize_text(item.get("gender", "unknown")).lower() or "unknown",
            }
    return records, patients
