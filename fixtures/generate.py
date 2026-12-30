#!/usr/bin/env python3
"""Deterministic synthetic fixture generator for MedLattice™.

Every record is synthetic. Values are drawn from a seeded NumPy generator; timestamps are
fixed offsets from a constant base date so output never depends on the wall clock.
Fixtures with seeded defects are written together with an oracle file that lists the expected
findings rule by rule. The validation engine never reads the oracle.

Usage: python3 fixtures/generate.py   (writes fixtures/csv, fixtures/json, fixtures/oracle, fixtures/MANIFEST.json)
"""
from __future__ import annotations

import csv
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

GENERATOR_VERSION = "fixture-generator/1.0"
SCHEMA_VERSION = "medlattice-lab/1.0"
RULE_VERSION = "dq-rules/1.0"
BASE = datetime(2026, 1, 5, 8, 0, 0, tzinfo=timezone.utc)

ROOT = Path(__file__).resolve().parent
CSV_DIR = ROOT / "csv"
JSON_DIR = ROOT / "json"
ORACLE_DIR = ROOT / "oracle"

COLUMNS = [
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
]

# Synthetic value model per test: mean, sd, decimals and the units the generator may emit.
# Scale factors only help the generator emit values directly in either unit; the platform
# itself never converts units (ADR-007).
TESTS = {
    "HGB": {"mean": 13.5, "sd": 1.4, "decimals": 1, "units": {"g/dL": 1.0, "g/L": 10.0}},
    "GLU": {"mean": 102.0, "sd": 18.0, "decimals": 0, "units": {"mg/dL": 1.0, "mmol/L": 1 / 18.0}},
    "WBC": {"mean": 7.1, "sd": 1.9, "decimals": 2, "units": {"10^9/L": 1.0, "10*9/L": 1.0, "/uL": 1000.0}},
    "CREA": {"mean": 1.0, "sd": 0.22, "decimals": 2, "units": {"mg/dL": 1.0, "umol/L": 88.4}},
}
TEST_CODES = sorted(TESTS)


def iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def patient_key(n: int) -> str:
    return f"SYN-P{n:03d}"


def row_for(rng: np.random.Generator, patient: int, obs: int, offset_minutes: int, unit_mode: str = "mixed") -> dict:
    test = TEST_CODES[int(rng.integers(0, len(TEST_CODES)))]
    model = TESTS[test]
    units = sorted(model["units"])
    unit = units[0]
    if unit_mode == "mixed" and rng.random() < 0.5:
        unit = units[int(rng.integers(1, len(units)))]
    raw = max(rng.normal(model["mean"], model["sd"]), model["mean"] / 4)
    value = round(raw * model["units"][unit], model["decimals"])
    observed = BASE + timedelta(minutes=offset_minutes)
    recorded = observed + timedelta(minutes=int(rng.integers(5, 240)))
    return {
        "synthetic_patient_key": patient_key(patient),
        "observation_id": f"OBS-{patient:03d}-{obs:04d}",
        "test_code": test,
        "value": f"{value:.{model['decimals']}f}" if model["decimals"] else str(int(value)),
        "unit": unit,
        "observed_at": iso(observed),
        "recorded_at": iso(recorded),
        "result_status": "final",
        "data_absent_reason": "",
        "report_id": "",
        "report_effective_date": "",
    }


def clean_rows(rng: np.random.Generator, count: int, patients: int) -> list[dict]:
    rows: list[dict] = []
    per_patient = max(count // patients, 1)
    for p in range(1, patients + 1):
        for i in range(per_patient):
            rows.append(row_for(rng, p, i + 1, offset_minutes=(p * 1440) + (i * 37)))
    return rows[:count] if count <= patients * per_patient else rows


def write_csv(path: Path, rows: list[dict], columns: list[str] | None = None) -> None:
    columns = columns or COLUMNS
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({c: row.get(c, "") for c in columns})


def defect(kind: str, **fields) -> dict:
    return {"kind": kind, **fields}


def build_seeded(seed: int, plan: list[dict]) -> tuple[list[dict], list[dict]]:
    """Interleave one valid filler row with each planned record.

    Oracle ``row`` values are 1-based data row numbers (the header is not counted).
    Duplicate references use named marks instead of positions.
    """
    rng = np.random.default_rng(seed)
    filler = iter(clean_rows(np.random.default_rng(seed + 1), len(plan), len(plan)))
    rows: list[dict] = []
    oracle: list[dict] = []
    marks: dict[str, int] = {}
    counter = 0

    def base_row() -> dict:
        nonlocal counter
        counter += 1
        return row_for(rng, 1 + (counter % 7), counter, offset_minutes=600 + counter * 11)

    def expect(rule: str, severity: str, field: str) -> None:
        oracle.append({"row": len(rows) + 1, "rule": rule, "severity": severity, "field": field})

    for spec in plan:
        rows.append(next(filler))
        row = base_row()
        kind = spec["kind"]
        if kind == "valid":
            if "mark" in spec:
                marks[spec["mark"]] = len(rows)
        elif kind == "missing_key":
            row["synthetic_patient_key"] = ""
            expect("DQ-001", "error", "synthetic_patient_key")
        elif kind == "malformed_date":
            row["observed_at"] = spec["value"]
            expect("DQ-003", "error", "observed_at")
        elif kind == "bad_unit":
            row["test_code"], row["unit"] = spec["test"], spec["unit"]
            expect("DQ-005", "error", "unit")
        elif kind == "unknown_test":
            row["test_code"] = spec["code"]
            expect("DQ-005", "error", "test_code")
        elif kind in ("invalid_value", "zero_value"):
            row["value"] = spec.get("value", "0")
            expect("DQ-004", "error", "value")
        elif kind == "missing_value":
            row["value"], row["unit"] = "", ""
            expect("DQ-004", "error", "value")
        elif kind == "absent_with_reason":
            row["value"], row["unit"], row["data_absent_reason"] = "", "", spec["reason"]
        elif kind == "bad_absent_reason":
            row["value"], row["unit"], row["data_absent_reason"] = "", "", spec["reason"]
            expect("DQ-004", "error", "data_absent_reason")
        elif kind == "temporal_order":
            row["observed_at"], row["recorded_at"] = iso(BASE + timedelta(hours=2)), iso(BASE + timedelta(hours=1))
            expect("DQ-008", "error", "recorded_at")
        elif kind == "report_before_observation":
            row["report_id"] = spec["report"]
            row["report_effective_date"] = iso(BASE + timedelta(days=-1))
            row["observed_at"] = iso(BASE + timedelta(days=1))
            row["recorded_at"] = iso(BASE + timedelta(days=1, hours=1))
            expect("DQ-008", "error", "report_effective_date")
        elif kind == "realistic_identifier":
            row["synthetic_patient_key"] = spec["value"]
            expect("DQ-010", "error", "synthetic_patient_key")
        elif kind == "naive_timestamp":
            # only observed_at loses its offset; recorded_at stays an offset-aware value after it
            row["observed_at"] = spec["value"]
            row["recorded_at"] = iso(datetime.fromisoformat(spec["value"]) + timedelta(hours=1))
            expect("DQ-003", "info", "observed_at")
        elif kind == "exact_duplicate":
            row = dict(rows[marks[spec["of_mark"]]])
            expect("DQ-007", "error", "record")
        elif kind == "ambiguous_duplicate":
            row = dict(rows[marks[spec["of_mark"]]])
            row["value"] = spec["value"]
            expect("DQ-002", "warning", "observation_id")
        elif kind == "repeat_observation":
            row = dict(rows[marks[spec["of_mark"]]])
            row["observation_id"] = row["observation_id"] + "-R"
            row["observed_at"] = iso(BASE + timedelta(days=9))
            row["recorded_at"] = iso(BASE + timedelta(days=9, hours=2))
        elif kind == "report_group_start":
            row["report_id"] = spec["report"]
            row["report_effective_date"] = iso(BASE + timedelta(days=3))
            marks[spec["mark"]] = len(rows)
        elif kind == "report_group_inconsistent":
            row = dict(rows[marks[spec["of_mark"]]])
            row["observation_id"] = row["observation_id"] + "-B"
            row["report_effective_date"] = iso(BASE + timedelta(days=5))
            expect("DQ-006", "error", "report_effective_date")
        else:  # pragma: no cover
            raise ValueError(kind)
        rows.append(row)
    return rows, oracle


SEEDED_PLAN = [
    defect("missing_key"),
    defect("malformed_date", value="2026-13-45T09:00:00Z"),
    defect("bad_unit", test="HGB", unit="mg/dL"),
    defect("valid", mark="exact_source"),
    defect("exact_duplicate", of_mark="exact_source"),
    defect("valid", mark="ambiguous_source"),
    defect("ambiguous_duplicate", of_mark="ambiguous_source", value="9.9"),
    defect("invalid_value", value="abc"),
    defect("zero_value"),
    defect("missing_value"),
    defect("absent_with_reason", reason="not-performed"),
    defect("temporal_order"),
    defect("report_group_start", report="RPT-SEED-1", mark="report_source"),
    defect("report_group_inconsistent", of_mark="report_source"),
    defect("report_before_observation", report="RPT-SEED-2"),
    defect("realistic_identifier", value="4401195149"),
    defect("unknown_test", code="XYZ"),
    defect("naive_timestamp", value="2026-01-05T09:30:00"),
    defect("bad_absent_reason", reason="not-a-code"),
    defect("invalid_value", value="-3"),
    defect("valid", mark="repeat_source"),
    defect("repeat_observation", of_mark="repeat_source"),
]

HELD_OUT_PLAN = [
    defect("missing_key"),
    defect("bad_unit", test="CREA", unit="g/dL"),
    defect("valid", mark="exact_source"),
    defect("exact_duplicate", of_mark="exact_source"),
    defect("zero_value"),
    defect("invalid_value", value="12.3.4"),
    defect("realistic_identifier", value="0101010101"),
    defect("naive_timestamp", value="2026-02-11T07:45:00"),
    defect("absent_with_reason", reason="specimen-error"),
    defect("temporal_order"),
    defect("report_group_start", report="RPT-HELD-1", mark="report_source"),
    defect("report_group_inconsistent", of_mark="report_source"),
    defect("malformed_date", value="05/01/2026 10:00"),
    defect("bad_absent_reason", reason="lost"),
    defect("missing_value"),
    defect("unknown_test", code="HDL"),
    defect("valid", mark="ambiguous_source"),
    defect("ambiguous_duplicate", of_mark="ambiguous_source", value="77"),
    defect("naive_timestamp", value="2026-02-20T23:59:59"),
    defect("realistic_identifier", value="SYN-P9999999"),
    defect("invalid_value", value="-0.5"),
    defect("valid", mark="repeat_source"),
    defect("repeat_observation", of_mark="repeat_source"),
]


def oracle_for(fixture: str, findings: list[dict], dataset_findings: list[dict] | None = None) -> dict:
    return {
        "fixture": fixture,
        "schema_version": SCHEMA_VERSION,
        "rule_version": RULE_VERSION,
        "note": "Expected findings by 1-based data row number. Independent of the validation engine.",
        "dataset_findings": dataset_findings or [],
        "expected_findings": findings,
    }


def main() -> None:
    for directory in (CSV_DIR, JSON_DIR, ORACLE_DIR):
        directory.mkdir(parents=True, exist_ok=True)
    manifest: dict = {
        "generator": GENERATOR_VERSION,
        "schema_version": SCHEMA_VERSION,
        "rule_version": RULE_VERSION,
        "synthetic": True,
        "disclaimer": "All records are generated deterministically from seeded random draws. "
        "They contain no real person, patient or epidemiological information.",
        "files": [],
    }

    def record(path: Path, rows: int, **extra) -> None:
        manifest["files"].append({"path": str(path.relative_to(ROOT)), "rows": rows, **extra})

    # 1. Clean fixture: 100 rows, 20 patients, 4 tests, mixed units
    rows = clean_rows(np.random.default_rng(1001), 100, 20)
    write_csv(CSV_DIR / "fixture_clean.csv", rows)
    record(CSV_DIR / "fixture_clean.csv", len(rows), patients=20, seeded_defects=0)

    # 2. Seeded defects (plus an unknown column for DQ-009)
    seeded_rows, seeded_oracle = build_seeded(2002, SEEDED_PLAN)
    write_csv(CSV_DIR / "fixture_seeded_defects.csv", seeded_rows, columns=COLUMNS + ["fhir_resource_id"])
    record(CSV_DIR / "fixture_seeded_defects.csv", len(seeded_rows), seeded_defects=len(seeded_oracle))
    (ORACLE_DIR / "seeded_defects.oracle.json").write_text(
        json.dumps(
            oracle_for(
                "csv/fixture_seeded_defects.csv",
                seeded_oracle,
                [{"rule": "DQ-009", "severity": "info", "field_path": "header.fhir_resource_id"}],
            ),
            indent=2,
        )
        + "\n"
    )

    # 3. Held-out fixture: different seed and a different defect mix
    held_rows, held_oracle = build_seeded(3003, HELD_OUT_PLAN)
    write_csv(CSV_DIR / "fixture_held_out.csv", held_rows)
    record(CSV_DIR / "fixture_held_out.csv", len(held_rows), seeded_defects=len(held_oracle))
    (ORACLE_DIR / "held_out.oracle.json").write_text(
        json.dumps(oracle_for("csv/fixture_held_out.csv", held_oracle), indent=2) + "\n"
    )

    # 4. Large fixture for the performance gate
    large_rows = clean_rows(np.random.default_rng(4004), 10_000, 500)
    write_csv(CSV_DIR / "fixture_large.csv", large_rows)
    record(CSV_DIR / "fixture_large.csv", len(large_rows), patients=500, seeded_defects=0)

    # 5. DiagnosticReport grouping fixture (JSON)
    rng = np.random.default_rng(5005)
    patients = [
        {"synthetic_patient_key": "SYN-P901", "display_name": "Synthetic Person 901", "gender": "female"},
        {"synthetic_patient_key": "SYN-P902", "display_name": "Synthetic Person 902", "gender": "male"},
    ]
    observations = []
    for p in (901, 902):
        for i in range(3):
            row = row_for(rng, p, i + 1, offset_minutes=(p * 60) + i * 15)
            observations.append({k: row[k] for k in COLUMNS if k not in ("report_id", "report_effective_date")})
    reports = [
        {
            "report_id": f"RPT-{p}-A",
            "synthetic_patient_key": patient_key(p),
            "report_effective_date": iso(BASE + timedelta(days=1)),
            "observation_ids": [o["observation_id"] for o in observations if o["synthetic_patient_key"] == patient_key(p)],
        }
        for p in (901, 902)
    ]
    (JSON_DIR / "fixture_report.json").write_text(
        json.dumps(
            {
                "schema_version": SCHEMA_VERSION,
                "source": {"label": "Synthetic diagnostic report grouping", "namespace": "fixture-report"},
                "patients": patients,
                "observations": observations,
                "reports": reports,
            },
            indent=2,
        )
        + "\n"
    )
    record(JSON_DIR / "fixture_report.json", len(observations) + len(reports), seeded_defects=0)

    # 6. Schema-failure fixtures (FR-03): missing required columns + duplicate header
    (CSV_DIR / "fixture_bad_schema.csv").write_text(
        "synthetic_patient_key,observation_id,test_code,value,unit,observed_at,test_code\n"
        "SYN-P001,OBS-1,HGB,13.1,g/dL,2026-01-05T08:00:00Z,HGB\n",
        encoding="utf-8",
    )
    record(CSV_DIR / "fixture_bad_schema.csv", 1, seeded_defects=0, purpose="preflight failure")
    (CSV_DIR / "fixture_empty.csv").write_text(",".join(COLUMNS) + "\n", encoding="utf-8")
    record(CSV_DIR / "fixture_empty.csv", 0, seeded_defects=0, purpose="zero-row boundary")

    # 7. CSV-injection fixture for the export-neutralisation test
    injection = clean_rows(np.random.default_rng(6006), 4, 2)
    for row in injection:
        row["result_status"] = '=HYPERLINK("http://example.invalid","x")'
        row["=SUM(1,1)"] = "identifier 4401195149"  # formula-leading header, identifier-like value (DQ-010)
    write_csv(CSV_DIR / "fixture_injection.csv", injection, columns=COLUMNS + ["=SUM(1,1)"])
    record(CSV_DIR / "fixture_injection.csv", len(injection), seeded_defects=4, purpose="security test input")

    for entry in manifest["files"]:
        entry["sha256"] = sha256(ROOT / entry["path"])
    (ROOT / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
