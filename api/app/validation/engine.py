"""Validation engine: runs the pure rule set over parsed records and assigns dispositions.

The engine is independent of storage. Callers persist ``ValidationOutput`` inside a
transaction (see app/imports/service.py).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Iterable

from app.common.canonical import canonical_decimal
from app.validation import rules as R
from app.validation.lab_catalog import LAB_TESTS, RULE_VERSION
from app.validation.timestamps import format_utc, parse_timestamp

DISPOSITIONS = ("valid", "quarantined", "review_required")


@dataclass
class RecordResult:
    row_number: int
    record_type: str
    findings: list[R.Finding] = field(default_factory=list)
    disposition: str = "valid"
    normalized: dict | None = None


@dataclass
class ValidationOutput:
    rule_version: str
    records: list[RecordResult]
    dataset_findings: list[R.Finding]
    totals: dict

    @property
    def by_row(self) -> dict[int, RecordResult]:
        return {r.row_number: r for r in self.records}


def _normalized_observation(rec: R.Record) -> dict | None:
    observed = parse_timestamp(rec.fields.get("observed_at", ""))
    recorded = parse_timestamp(rec.fields.get("recorded_at", ""))
    effective = parse_timestamp(rec.fields.get("report_effective_date", ""))
    value_text = rec.fields.get("value", "")
    value = None
    if value_text:
        try:
            value = canonical_decimal(Decimal(value_text))
        except Exception:  # noqa: BLE001 - invalid decimals stay None
            value = None
    return {
        "synthetic_patient_key": rec.key or None,
        "observation_id": rec.observation_id or None,
        "test_code": rec.fields.get("test_code") or None,
        "test_display": LAB_TESTS.get(rec.fields.get("test_code", ""), {}).get("display"),
        "value": value,
        "unit": rec.fields.get("unit") or None,
        "observed_at": format_utc(observed.value, observed.precision) if observed else None,
        "recorded_at": format_utc(recorded.value, recorded.precision) if recorded else None,
        "result_status": rec.fields.get("result_status") or "final",
        "data_absent_reason": rec.fields.get("data_absent_reason") or None,
        "report_id": rec.fields.get("report_id") or None,
        "report_effective_date": format_utc(effective.value, effective.precision) if effective else None,
    }


def _normalized_report(rec: R.Record) -> dict | None:
    effective = parse_timestamp(rec.fields.get("report_effective_date", ""))
    return {
        "report_id": rec.fields.get("report_id") or None,
        "synthetic_patient_key": rec.key or None,
        "report_effective_date": format_utc(effective.value, effective.precision) if effective else None,
        "observation_ids": [m for m in rec.fields.get("observation_ids", "").split(",") if m],
    }


def validate(
    records: list[R.Record],
    patients: dict[str, dict] | None = None,
    unknown_columns: Iterable[str] = (),
) -> ValidationOutput:
    patients = patients or {}
    results: dict[int, RecordResult] = {}
    for rec in records:
        result = RecordResult(row_number=rec.row_number, record_type=rec.record_type)
        if rec.record_type == "observation":
            for rule in R.PER_RECORD_RULES:
                result.findings.extend(rule(rec))
        else:
            result.findings.extend(R.dq003_timestamps(rec))
        results[rec.row_number] = result

    def attach(pairs: Iterable[tuple[int, R.Finding]]) -> None:
        for row_number, finding in pairs:
            results[row_number].findings.append(finding)

    attach(R.dq007_exact_duplicates(records))
    attach(R.dq002_ambiguous_duplicates(records))
    attach(R.dq006_report_groups(records))
    attach(R.dq006_json_reports(records, patients))
    attach(R.dq010_patient_registry(records, patients))

    dataset_findings: list[R.Finding] = [
        R.Finding("DQ-009", "info", f"header.{col}", f"Column '{col}' is not part of the mapped schema and was ignored")
        for col in unknown_columns
    ]
    dataset_findings.extend(R.dq006_unreferenced_patients(records, patients))

    exact_duplicates = 0
    for rec in records:
        result = results[rec.row_number]
        severity = R.worst_severity(result.findings)
        result.disposition = (
            "quarantined" if severity == "error" else "review_required" if severity == "warning" else "valid"
        )
        exact_duplicates += any(f.rule_id == "DQ-007" for f in result.findings)
        result.normalized = (
            _normalized_observation(rec) if rec.record_type == "observation" else _normalized_report(rec)
        )

    ordered = [results[r.row_number] for r in records]
    totals = {
        "raw": len(ordered),
        "valid": sum(1 for r in ordered if r.disposition == "valid"),
        "quarantined": sum(1 for r in ordered if r.disposition == "quarantined"),
        "review_required": sum(1 for r in ordered if r.disposition == "review_required"),
        "accepted_after_review": 0,
        "rejected_after_review": 0,
        "exact_duplicates": exact_duplicates,
        "unique_rows": len(ordered) - exact_duplicates,
        "observations": sum(1 for r in records if r.record_type == "observation"),
        "reports": sum(1 for r in records if r.record_type == "report"),
        "blocking_findings": sum(1 for r in ordered for f in r.findings if f.severity == "error"),
        "review_findings": sum(1 for r in ordered for f in r.findings if f.severity == "warning"),
        "info_findings": sum(1 for r in ordered for f in r.findings if f.severity == "info"),
        "dataset_blocking_findings": sum(1 for f in dataset_findings if f.severity == "error"),
    }
    return ValidationOutput(RULE_VERSION, ordered, dataset_findings, totals)
