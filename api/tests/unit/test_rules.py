"""Unit tests for the pure DQ rules (NFR-05) — no database involved."""
from __future__ import annotations

import pytest

from app.common.canonical import sha256_hex
from app.validation import rules as R
from app.validation.engine import validate


def rec(row: int, **overrides) -> R.Record:
    fields = {
        "synthetic_patient_key": "SYN-P001",
        "observation_id": f"OBS-{row}",
        "test_code": "HGB",
        "value": "13.1",
        "unit": "g/dL",
        "observed_at": "2026-01-05T08:00:00Z",
        "recorded_at": "2026-01-05T09:00:00Z",
        "result_status": "final",
        "data_absent_reason": "",
        "report_id": "",
        "report_effective_date": "",
    }
    fields.update(overrides)
    record = R.Record(row, "observation", fields, {}, content_hash=sha256_hex(repr(sorted(fields.items()))))
    return record


def rule_ids(findings) -> list[str]:
    return [f.rule_id for f in findings]


def test_dq001_missing_key():
    assert rule_ids(R.dq001_required_key(rec(1, synthetic_patient_key=""))) == ["DQ-001"]
    assert R.dq001_required_key(rec(1)) == []


def test_dq002_missing_observation_id():
    assert rule_ids(R.dq002_identifier_present(rec(1, observation_id=""))) == ["DQ-002"]


@pytest.mark.parametrize("bad", ["2026-13-45T09:00:00Z", "05/01/2026 10:00", "yesterday", "2026-02-30T00:00:00Z"])
def test_dq003_malformed_timestamps(bad):
    findings = R.dq003_timestamps(rec(1, observed_at=bad))
    assert [(f.rule_id, f.severity, f.field_path) for f in findings] == [("DQ-003", "error", "observed_at")]


def test_dq003_naive_timestamp_is_info_not_error():
    findings = R.dq003_timestamps(rec(1, observed_at="2026-01-05T09:30:00"))
    assert [(f.rule_id, f.severity) for f in findings] == [("DQ-003", "info")]
    assert R.worst_severity(findings) == "info"


def test_dq003_date_only_is_info():
    findings = R.dq003_timestamps(rec(1, observed_at="2026-01-05"))
    assert [(f.rule_id, f.severity) for f in findings] == [("DQ-003", "info")]


def test_dq003_missing_required_timestamp():
    findings = R.dq003_timestamps(rec(1, recorded_at=""))
    assert (findings[0].rule_id, findings[0].severity, findings[0].field_path) == ("DQ-003", "error", "recorded_at")


@pytest.mark.parametrize("value", ["abc", "12.3.4", "-3", "-0.5", "0", "NaN"])
def test_dq004_invalid_values(value):
    findings = R.dq004_value_type(rec(1, value=value))
    assert ("DQ-004", "error", "value") in [(f.rule_id, f.severity, f.field_path) for f in findings]


def test_dq004_missing_value_without_reason():
    findings = R.dq004_value_type(rec(1, value="", unit=""))
    assert [(f.rule_id, f.severity, f.field_path) for f in findings] == [("DQ-004", "error", "value")]


def test_dq004_absent_measurement_with_reason_is_valid():
    assert R.dq004_value_type(rec(1, value="", unit="", data_absent_reason="not-performed")) == []


def test_dq004_absent_reason_must_be_known():
    findings = R.dq004_value_type(rec(1, value="", unit="", data_absent_reason="not-a-code"))
    assert [(f.rule_id, f.severity, f.field_path) for f in findings] == [("DQ-004", "error", "data_absent_reason")]


def test_dq004_invalid_result_status():
    findings = R.dq004_value_type(rec(1, result_status="=HYPERLINK(1)"))
    assert (findings[0].rule_id, findings[0].field_path) == ("DQ-004", "result_status")


def test_dq005_unknown_test_and_bad_unit():
    assert R.dq005_test_and_unit(rec(1, test_code="XYZ"))[0].rule_id == "DQ-005"
    assert R.dq005_test_and_unit(rec(1, unit="mg/dL"))[0].field_path == "unit"
    assert R.dq005_test_and_unit(rec(1, unit=""))[0].field_path == "unit"


@pytest.mark.parametrize("test,unit", [("HGB", "g/L"), ("GLU", "mmol/L"), ("WBC", "10*9/L"), ("WBC", "/uL"), ("CREA", "umol/L")])
def test_dq005_alternate_units_accepted_without_conversion(test, unit):
    assert R.dq005_test_and_unit(rec(1, test_code=test, unit=unit)) == []


def test_dq005_units_are_case_sensitive():
    assert R.dq005_test_and_unit(rec(1, unit="G/DL"))[0].rule_id == "DQ-005"


def test_dq008_recorded_before_observed():
    findings = R.dq008_recorded_not_before_observed(rec(1, observed_at="2026-01-05T10:00:00Z", recorded_at="2026-01-05T09:00:00Z"))
    assert [(f.rule_id, f.severity, f.field_path) for f in findings] == [("DQ-008", "error", "recorded_at")]


def test_dq008_report_before_observation():
    findings = R.dq008_recorded_not_before_observed(
        rec(1, report_id="R1", report_effective_date="2026-01-04T00:00:00Z", observed_at="2026-01-05T08:00:00Z")
    )
    assert [(f.rule_id, f.field_path) for f in findings] == [("DQ-008", "report_effective_date")]


def test_dq006_incomplete_report_fields():
    assert R.dq006_report_fields_present(rec(1, report_id="R1"))[0].field_path == "report_effective_date"
    assert R.dq006_report_fields_present(rec(1, report_effective_date="2026-01-05T00:00:00Z"))[0].field_path == "report_id"


def test_dq010_rejects_plausible_identifiers():
    assert R.dq010_synthetic_identifier(rec(1, synthetic_patient_key="4401195149"))[0].rule_id == "DQ-010"
    assert R.dq010_synthetic_identifier(rec(1, synthetic_patient_key="SYN-P9999999"))[0].rule_id == "DQ-010"
    assert R.dq010_synthetic_identifier(rec(1, synthetic_patient_key="SYN-P001")) == []


def test_dq010_scans_unknown_columns_for_identifiers():
    record = rec(1)
    record.unknown["note"] = "call 020 7946 0958 or nhs 4401195149"
    assert R.dq010_synthetic_identifier(record)[0].field_path == "note"


def test_dq007_exact_duplicate_suppresses_later_row_only():
    original = rec(1, observation_id="OBS-1")
    duplicate = rec(2, observation_id="OBS-1")
    duplicate.content_hash = original.content_hash
    pairs = R.dq007_exact_duplicates([original, duplicate])
    assert [row for row, _ in pairs] == [2]
    assert pairs[0][1].details == {"duplicate_of_row": 1}


def test_dq002_ambiguous_duplicate_flags_later_row_as_review():
    first = rec(1, observation_id="OBS-1", value="13.1")
    later = rec(2, observation_id="OBS-1", value="9.9")
    pairs = R.dq002_ambiguous_duplicates([first, later])
    assert [(row, f.rule_id, f.severity) for row, f in pairs] == [(2, "DQ-002", "warning")]


def test_repeat_observation_with_new_timestamp_is_not_a_duplicate():
    first = rec(1, observation_id="OBS-1")
    repeat = rec(2, observation_id="OBS-1-R", observed_at="2026-01-09T08:00:00Z", recorded_at="2026-01-09T10:00:00Z")
    output = validate([first, repeat])
    assert [r.disposition for r in output.records] == ["valid", "valid"]
    assert output.totals["exact_duplicates"] == 0


def test_dq006_report_group_must_agree_on_date_and_patient():
    a = rec(1, report_id="R1", report_effective_date="2026-01-08T00:00:00Z")
    b = rec(2, report_id="R1", report_effective_date="2026-01-10T00:00:00Z")
    c = rec(3, report_id="R1", report_effective_date="2026-01-08T00:00:00Z", synthetic_patient_key="SYN-P002")
    pairs = R.dq006_report_groups([a, b, c])
    assert [(row, f.field_path) for row, f in pairs] == [(2, "report_effective_date"), (3, "synthetic_patient_key")]


def test_dq006_json_report_reference_integrity():
    obs = rec(1, observation_id="OBS-1", synthetic_patient_key="SYN-P001")
    other = rec(2, observation_id="OBS-2", synthetic_patient_key="SYN-P002")
    report = R.Record(3, "report", {"report_id": "R1", "synthetic_patient_key": "SYN-P001",
                                     "report_effective_date": "2026-01-08T00:00:00Z", "observation_ids": "OBS-1,OBS-2,OBS-9"}, {})
    pairs = R.dq006_json_reports([obs, other, report], {"SYN-P001": {"display_name": "Synthetic Person 001"}})
    assert sorted(f.field_path for _, f in pairs) == ["observation_ids", "synthetic_patient_key"]
    assert all(row == 3 for row, _ in pairs)


def test_dispositions_follow_worst_severity():
    output = validate([rec(1), rec(2, value="bad"), rec(3, observed_at="2026-01-05T10:00:00Z", recorded_at="2026-01-05T09:00:00Z")])
    assert [r.disposition for r in output.records] == ["valid", "quarantined", "quarantined"]
    assert output.totals["raw"] == 3 and output.totals["valid"] == 1 and output.totals["quarantined"] == 2


def test_every_finding_is_schema_valid_and_explainable():
    output = validate([rec(1, value="x", observed_at="nope")])
    for result in output.records:
        for finding in result.findings:
            body = finding.to_dict()
            assert set(body) == {"rule_id", "severity", "field_path", "message", "details"}
            assert body["severity"] in R.SEVERITIES and body["rule_id"].startswith("DQ-")
            assert body["field_path"] and body["message"]


def test_normalized_preview_keeps_unit_without_conversion():
    output = validate([rec(1, test_code="HGB", value="135", unit="g/L")])
    normalized = output.records[0].normalized
    assert normalized["value"] == "135" and normalized["unit"] == "g/L"
    assert normalized["observed_at"] == "2026-01-05T08:00:00Z"


def test_naive_timestamp_normalized_to_utc_with_info_finding():
    output = validate([rec(1, observed_at="2026-01-05T09:30:00", recorded_at="2026-01-05T10:00:00Z")])
    assert output.records[0].disposition == "valid"
    assert output.records[0].normalized["observed_at"] == "2026-01-05T09:30:00Z"
    assert [f.rule_id for f in output.records[0].findings] == ["DQ-003"]


def test_unknown_columns_are_dataset_level_info_findings():
    output = validate([rec(1)], unknown_columns=["fhir_resource_id"])
    assert [(f.rule_id, f.severity, f.field_path) for f in output.dataset_findings] == [("DQ-009", "info", "header.fhir_resource_id")]
