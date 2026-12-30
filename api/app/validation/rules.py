"""Pure data-quality rule functions (rule set dq-rules/1.0).

Every function is deterministic and side-effect free: it receives a record (or a set of
records) and returns findings. Nothing here touches the database, which keeps the rules
unit-testable (NFR-05).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Iterable

from app.validation.lab_catalog import (
    DATA_ABSENT_REASONS,
    EMAIL_LIKE_RE,
    IDENTIFIER_LIKE_RE,
    LAB_TESTS,
    RESULT_STATUSES,
    SYNTHETIC_KEY_RE,
    SYNTHETIC_NAME_RE,
)
from app.validation.timestamps import parse_timestamp

SEVERITIES = ("error", "warning", "info")
SEVERITY_RANK = {"info": 0, "warning": 1, "error": 2}
RECORD_PATH = "record"


@dataclass(frozen=True)
class Finding:
    rule_id: str
    severity: str
    field_path: str
    message: str
    details: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "rule_id": self.rule_id,
            "severity": self.severity,
            "field_path": self.field_path,
            "message": self.message,
            "details": dict(self.details),
        }


@dataclass
class Record:
    """One parsed source record: an observation or (for JSON) a report."""

    row_number: int
    record_type: str  # observation | report
    fields: dict[str, str]
    unknown: dict[str, str]
    content_hash: str = ""

    @property
    def key(self) -> str:
        return self.fields.get("synthetic_patient_key", "")

    @property
    def observation_id(self) -> str:
        return self.fields.get("observation_id", "")


def _truncate(value: str, limit: int = 80) -> str:
    return value if len(value) <= limit else value[: limit - 1] + "…"


def _decimal(text: str) -> Decimal | None:
    try:
        value = Decimal(text)
    except (InvalidOperation, ValueError):
        return None
    if not value.is_finite():
        return None
    return value


# --------------------------------------------------------------------------- per-record rules
def dq001_required_key(rec: Record) -> list[Finding]:
    if not rec.key:
        return [Finding("DQ-001", "error", "synthetic_patient_key", "Synthetic patient key is required")]
    return []


def dq002_identifier_present(rec: Record) -> list[Finding]:
    if rec.record_type != "observation":
        return []
    if not rec.observation_id:
        return [Finding("DQ-002", "error", "observation_id", "Observation identifier is required")]
    return []


def dq003_timestamps(rec: Record) -> list[Finding]:
    findings: list[Finding] = []
    for name in ("observed_at", "recorded_at", "report_effective_date"):
        text = rec.fields.get(name, "")
        if not text:
            if name in ("observed_at", "recorded_at") and rec.record_type == "observation":
                findings.append(Finding("DQ-003", "error", name, f"{name} is required"))
            continue
        parsed = parse_timestamp(text)
        if parsed is None:
            findings.append(
                Finding("DQ-003", "error", name, f"{name} is not a valid ISO 8601 date-time",
                        {"value": _truncate(text)})
            )
        elif not parsed.had_offset:
            findings.append(
                Finding("DQ-003", "info", name, f"{name} has no time-zone offset; interpreted as UTC",
                        {"value": _truncate(text), "normalized": True})
            )
        elif parsed.precision == "date":
            findings.append(
                Finding("DQ-003", "info", name, f"{name} is date-only; time set to 00:00:00 UTC",
                        {"value": _truncate(text), "normalized": True})
            )
    return findings


def dq004_value_type(rec: Record) -> list[Finding]:
    if rec.record_type != "observation":
        return []
    findings: list[Finding] = []
    value_text = rec.fields.get("value", "")
    unit = rec.fields.get("unit", "")
    reason = rec.fields.get("data_absent_reason", "")
    status = rec.fields.get("result_status", "")
    if not value_text:
        if not reason:
            findings.append(
                Finding("DQ-004", "error", "value", "Measurement value is missing and no data_absent_reason is given")
            )
        elif reason not in DATA_ABSENT_REASONS:
            findings.append(
                Finding("DQ-004", "error", "data_absent_reason",
                        f"data_absent_reason '{_truncate(reason)}' is not a supported code",
                        {"allowed": sorted(DATA_ABSENT_REASONS)})
            )
        elif unit:
            findings.append(Finding("DQ-004", "error", "unit", "Unit supplied for an absent measurement"))
    else:
        number = _decimal(value_text)
        if number is None:
            findings.append(
                Finding("DQ-004", "error", "value", f"Value '{_truncate(value_text)}' is not a decimal number",
                        {"value": _truncate(value_text)})
            )
        elif number <= 0:
            findings.append(
                Finding("DQ-004", "error", "value", f"Value '{_truncate(value_text)}' is not a plausible positive measurement",
                        {"value": _truncate(value_text)})
            )
    if status and status not in RESULT_STATUSES:
        findings.append(
            Finding("DQ-004", "error", "result_status", f"result_status '{_truncate(status)}' is not a supported code",
                    {"allowed": sorted(RESULT_STATUSES), "value": _truncate(status)})
        )
    return findings


def dq005_test_and_unit(rec: Record) -> list[Finding]:
    if rec.record_type != "observation":
        return []
    findings: list[Finding] = []
    code = rec.fields.get("test_code", "")
    unit = rec.fields.get("unit", "")
    has_value = bool(rec.fields.get("value", ""))
    test = LAB_TESTS.get(code)
    if not code:
        findings.append(Finding("DQ-005", "error", "test_code", "Test code is required"))
    elif test is None:
        findings.append(
            Finding("DQ-005", "error", "test_code", f"Test code '{_truncate(code)}' is not in the synthetic catalog",
                    {"value": _truncate(code), "allowed": sorted(LAB_TESTS)})
        )
    if has_value and not unit:
        findings.append(Finding("DQ-005", "error", "unit", "Unit is required when a value is present"))
    elif has_value and test is not None and unit not in test["units"]:
        findings.append(
            Finding("DQ-005", "error", "unit",
                    f"Unit '{_truncate(unit)}' is not allowed for test {code}; no conversion is performed",
                    {"value": _truncate(unit), "allowed": list(test["units"])})
        )
    return findings


def dq006_report_fields_present(rec: Record) -> list[Finding]:
    if rec.record_type != "observation":
        return []
    report_id = rec.fields.get("report_id", "")
    effective = rec.fields.get("report_effective_date", "")
    if report_id and not effective:
        return [Finding("DQ-006", "error", "report_effective_date", "report_id given without report_effective_date")]
    if effective and not report_id:
        return [Finding("DQ-006", "error", "report_id", "report_effective_date given without report_id")]
    return []


def dq008_recorded_not_before_observed(rec: Record) -> list[Finding]:
    if rec.record_type != "observation":
        return []
    observed = parse_timestamp(rec.fields.get("observed_at", ""))
    recorded = parse_timestamp(rec.fields.get("recorded_at", ""))
    if observed and recorded and recorded.value < observed.value:
        return [Finding("DQ-008", "error", "recorded_at", "recorded_at precedes observed_at")]
    effective = parse_timestamp(rec.fields.get("report_effective_date", ""))
    if observed and effective and effective.value < observed.value:
        return [Finding("DQ-008", "error", "report_effective_date", "Report date precedes the observation date")]
    return []


def dq010_synthetic_identifier(rec: Record) -> list[Finding]:
    if rec.record_type != "observation":
        return []
    key = rec.key
    if key and not SYNTHETIC_KEY_RE.match(key):
        return [
            Finding("DQ-010", "error", "synthetic_patient_key",
                    "Identifier is outside the synthetic namespace SYN-P###; plausible real identifiers are rejected",
                    {"value": _truncate(key)})
        ]
    for name, value in rec.fields.items():
        if name in ("value", "observed_at", "recorded_at", "report_effective_date", "synthetic_patient_key", "observation_id"):
            continue
        if value and (IDENTIFIER_LIKE_RE.search(value) or EMAIL_LIKE_RE.match(value)):
            return [
                Finding("DQ-010", "error", name, "Value resembles a real identifier; synthetic material only",
                        {"value": _truncate(value)})
            ]
    for name, value in rec.unknown.items():
        if value and (IDENTIFIER_LIKE_RE.search(value) or EMAIL_LIKE_RE.match(value)):
            return [
                Finding("DQ-010", "error", name, "Unknown column contains an identifier-like value",
                        {"value": _truncate(value)})
            ]
    return []


PER_RECORD_RULES = (
    dq001_required_key,
    dq002_identifier_present,
    dq003_timestamps,
    dq004_value_type,
    dq005_test_and_unit,
    dq006_report_fields_present,
    dq008_recorded_not_before_observed,
    dq010_synthetic_identifier,
)


# --------------------------------------------------------------------------- cross-record rules
def dq007_exact_duplicates(records: Iterable[Record]) -> list[tuple[int, Finding]]:
    seen: dict[str, int] = {}
    out: list[tuple[int, Finding]] = []
    for rec in records:
        if rec.content_hash in seen:
            out.append(
                (
                    rec.row_number,
                    Finding("DQ-007", "error", RECORD_PATH,
                            f"Exact duplicate of row {seen[rec.content_hash]}; the first occurrence is retained",
                            {"duplicate_of_row": seen[rec.content_hash]}),
                )
            )
        else:
            seen[rec.content_hash] = rec.row_number
    return out


def dq002_ambiguous_duplicates(records: Iterable[Record]) -> list[tuple[int, Finding]]:
    seen: dict[tuple[str, str], tuple[int, str]] = {}
    out: list[tuple[int, Finding]] = []
    for rec in records:
        if rec.record_type != "observation":
            continue
        identity = (rec.key, rec.observation_id)
        if not all(identity):
            continue
        previous = seen.get(identity)
        if previous is None:
            seen[identity] = (rec.row_number, rec.content_hash)
        elif previous[1] != rec.content_hash:
            out.append(
                (
                    rec.row_number,
                    Finding("DQ-002", "warning", "observation_id",
                            f"Observation identifier {rec.observation_id} for {rec.key} already appears in row "
                            f"{previous[0]} with different content",
                            {"first_row": previous[0]}),
                )
            )
    return out


def dq006_report_groups(records: Iterable[Record]) -> list[tuple[int, Finding]]:
    """Observations that name a report_id form a group; the group must agree on report date and patient."""
    groups: dict[str, tuple[str, str, int]] = {}
    out: list[tuple[int, Finding]] = []
    for rec in records:
        if rec.record_type != "observation":
            continue
        report_id = rec.fields.get("report_id", "")
        if not report_id:
            continue
        effective = rec.fields.get("report_effective_date", "")
        key = rec.key
        first = groups.get(report_id)
        if first is None:
            groups[report_id] = (effective, key, rec.row_number)
            continue
        if effective != first[0]:
            out.append(
                (
                    rec.row_number,
                    Finding("DQ-006", "error", "report_effective_date",
                            f"Report {report_id} has a different effective date than row {first[2]}",
                            {"first_row": first[2]}),
                )
            )
        if key != first[1]:
            out.append(
                (
                    rec.row_number,
                    Finding("DQ-006", "error", "synthetic_patient_key",
                            f"Report {report_id} mixes patients; row {first[2]} belongs to {first[1] or '(empty)'}",
                            {"first_row": first[2]}),
                )
            )
    return out


def dq006_json_reports(records: list[Record], patients: dict[str, dict]) -> list[tuple[int, Finding]]:
    out: list[tuple[int, Finding]] = []
    observations = {r.observation_id: r for r in records if r.record_type == "observation"}
    reports = [r for r in records if r.record_type == "report"]
    report_ids = {r.fields.get("report_id", "") for r in reports}
    seen_report_ids: dict[str, int] = {}
    for rep in reports:
        report_id = rep.fields.get("report_id", "")
        if not report_id:
            out.append((rep.row_number, Finding("DQ-006", "error", "report_id", "Report identifier is required")))
            continue
        if report_id in seen_report_ids:
            out.append(
                (
                    rep.row_number,
                    Finding("DQ-006", "error", "report_id",
                            f"Report identifier {report_id} is already used by row {seen_report_ids[report_id]}"),
                )
            )
        else:
            seen_report_ids[report_id] = rep.row_number
        members = [m for m in rep.fields.get("observation_ids", "").split(",") if m]
        if not members:
            out.append((rep.row_number, Finding("DQ-006", "error", "observation_ids", "Report references no observations")))
        for member in members:
            obs = observations.get(member)
            if obs is None:
                out.append(
                    (
                        rep.row_number,
                        Finding("DQ-006", "error", "observation_ids",
                                f"Referenced observation '{_truncate(member)}' does not exist in this file",
                                {"observation_id": _truncate(member)}),
                    )
                )
            elif obs.key != rep.key:
                out.append(
                    (
                        rep.row_number,
                        Finding("DQ-006", "error", "synthetic_patient_key",
                                f"Observation {member} belongs to {obs.key or '(empty)'} but the report names {rep.key or '(empty)'}"),
                    )
                )
        if patients and rep.key not in patients:
            out.append(
                (
                    rep.row_number,
                    Finding("DQ-006", "error", "synthetic_patient_key",
                            f"Report patient {rep.key} is not declared in the patients section"),
                )
            )
    # Membership is only checkable when the source declares report records (JSON). CSV sources
    # use implicit groups whose consistency is covered by dq006_report_groups.
    for obs in (r for r in records if r.record_type == "observation") if reports else ():
        named = obs.fields.get("report_id", "")
        if named and named not in report_ids:
            out.append(
                (
                    obs.row_number,
                    Finding("DQ-006", "error", "report_id",
                            f"Report '{_truncate(named)}' does not exist in this file"),
                )
            )
        elif named:
            rep = next(r for r in reports if r.fields.get("report_id") == named)
            if obs.observation_id not in rep.fields.get("observation_ids", "").split(","):
                out.append(
                    (
                        obs.row_number,
                        Finding("DQ-006", "error", "report_id",
                                f"Report {named} does not list observation {obs.observation_id}"),
                    )
                )
    return out


def dq006_unreferenced_patients(records: list[Record], patients: dict[str, dict]) -> list[Finding]:
    """Patients declared in JSON whose key is used by no record are dataset-level reference errors."""
    used = {r.key for r in records}
    return [
        Finding("DQ-006", "error", f"patients.{key}", f"Declared patient {key} is not referenced by any record")
        for key in patients
        if key not in used
    ]


def dq010_patient_registry(records: list[Record], patients: dict[str, dict]) -> list[tuple[int, Finding]]:
    out: list[tuple[int, Finding]] = []
    bad = {k for k, v in patients.items() if not SYNTHETIC_NAME_RE.match(v.get("display_name", ""))}
    if not bad:
        return out
    for rec in records:
        if rec.record_type == "observation" and rec.key in bad:
            out.append(
                (
                    rec.row_number,
                    Finding("DQ-010", "error", f"patients.{rec.key}.display_name",
                            "Patient display name is not in the synthetic form 'Synthetic Person NNN'"),
                )
            )
    return out


def worst_severity(findings: Iterable[Finding]) -> str | None:
    rank = max((SEVERITY_RANK[f.severity] for f in findings), default=-1)
    return None if rank < 0 else ("info", "warning", "error")[rank]
