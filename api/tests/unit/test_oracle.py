"""Score the validation engine against the fixture oracles (FR-07, FR-08, NFR-02).

The oracle files are produced by the fixture generator from its defect plan; the engine
never reads them. Each expected finding must be found (no false negatives) and no
unexpected error/warning finding may appear (no false positives).
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

from app.imports.parser import parse_csv
from app.imports.preflight import csv_columns
from app.validation.engine import validate

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"


def load(fixture: str):
    text = (FIXTURES / fixture).read_text(encoding="utf-8")
    records = parse_csv(text)
    _, unknown = csv_columns(text)
    oracle = json.loads((FIXTURES / "oracle" / f"{Path(fixture).stem.removeprefix('fixture_')}.oracle.json").read_text())
    return validate(records, unknown_columns=unknown), oracle


@pytest.mark.parametrize("fixture", ["csv/fixture_seeded_defects.csv", "csv/fixture_held_out.csv"])
def test_oracle_score(fixture):
    output, oracle = load(fixture)
    observed = {
        (result.row_number, f.rule_id): f
        for result in output.records
        for f in result.findings
    }
    false_negatives = []
    for expected in oracle["expected_findings"]:
        match = observed.get((expected["row"], expected["rule"]))
        if match is None:
            false_negatives.append(expected)
        else:
            assert match.severity == expected["severity"], (expected, match.to_dict())
            assert match.field_path == expected["field"] or expected["field"] == "record", (expected, match.to_dict())
    false_positives = [
        (row, f.to_dict()) for (row, _), f in observed.items()
        if f.severity in ("error", "warning") and not any(
            e["row"] == row and e["rule"] == f.rule_id for e in oracle["expected_findings"]
        )
    ]
    assert false_negatives == []
    assert false_positives == []
    for expected in oracle.get("dataset_findings", []):
        assert any(f.rule_id == expected["rule"] and f.field_path == expected["field_path"] for f in output.dataset_findings)


def test_oracle_scores_are_recorded_for_evidence():
    """Emit the per-rule confusion counts so they can be copied into the evidence record."""
    for fixture in ("csv/fixture_seeded_defects.csv", "csv/fixture_held_out.csv"):
        output, oracle = load(fixture)
        observed = Counter(f.rule_id for r in output.records for f in r.findings)
        expected = Counter(e["rule"] for e in oracle["expected_findings"])
        rules = sorted(set(observed) | set(expected))
        print(f"\n{fixture}")
        print("rule   expected  observed")
        for rule in rules:
            print(f"{rule}  {expected[rule]:8d}  {observed[rule]:8d}")
        print("totals:", output.totals)


def test_clean_fixture_has_no_error_or_warning_findings():
    output, _ = load("csv/fixture_seeded_defects.csv")  # ensure loader works
    text = (FIXTURES / "csv/fixture_clean.csv").read_text(encoding="utf-8")
    clean = validate(parse_csv(text))
    blocking = [f for r in clean.records for f in r.findings if f.severity != "info"]
    assert blocking == []
    assert clean.totals["raw"] == 100 and clean.totals["valid"] == 100
    assert clean.totals["observations"] == 100
