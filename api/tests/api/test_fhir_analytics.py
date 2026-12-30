"""FHIR subset, analytics, export and quality-report endpoint tests (FR-15 … FR-23)."""
from __future__ import annotations

import csv
import io
import json

import pytest

from app.fhir.validator import validate_bundle
from tests.conftest import as_role, upload, users  # noqa: F401


@pytest.fixture
def engineer(client, users):
    return as_role(client, "data_engineer")


def published_run(client, headers, name="csv/fixture_seeded_defects.csv", decide="reject") -> tuple[str, dict]:
    run_id = upload(client, headers, name).json()["run"]["id"]
    if decide:
        items = client.get(f"/api/v1/imports/{run_id}/findings", headers=headers, params={"disposition": "review_required"}).json()["items"]
        for item in items:
            client.post(f"/api/v1/findings/{item['id']}/decisions", headers=headers,
                        json={"decision": decide, "reason": "Resolved during the test journey", "expected_version": 0})
    snapshot = client.post(f"/api/v1/imports/{run_id}/publish", headers=headers).json()
    return run_id, snapshot


def test_fhir_resource_reads_with_provenance(client, engineer, users):
    run_id, snapshot = published_run(client, engineer)
    index = client.get("/api/v1/fhir/resources", headers=engineer, params={"snapshot_id": snapshot["id"], "resource_type": "Observation"}).json()
    assert index["count"] == 29
    target = index["items"][0]
    response = client.get(f"/api/v1/fhir/Observation/{target['id']}", headers=engineer)
    assert response.status_code == 200
    resource = response.json()
    assert resource["resourceType"] == "Observation" and resource["id"] == target["id"]
    assert resource["subject"]["reference"].startswith("Patient/patient-")
    assert resource["code"]["coding"][0]["system"].endswith("synthetic-lab-codes")
    assert (resource["valueQuantity"]["unit"] and resource["valueQuantity"]["value"] > 0) or resource["dataAbsentReason"]
    assert response.headers["X-MedLattice-Snapshot-Id"] == snapshot["id"]
    assert response.headers["X-MedLattice-Run-Id"] == run_id
    assert response.headers["X-MedLattice-Source-Row"]
    patient_ref = resource["subject"]["reference"].split("/")[1]
    patient = client.get(f"/api/v1/fhir/Patient/{patient_ref}", headers=engineer)
    assert patient.status_code == 200 and patient.json()["resourceType"] == "Patient"
    assert patient.json()["identifier"][0]["value"].startswith("SYN-P")
    reports = client.get("/api/v1/fhir/resources", headers=engineer, params={"snapshot_id": snapshot["id"], "resource_type": "DiagnosticReport"}).json()
    assert reports["count"] == 1
    report = client.get(f"/api/v1/fhir/DiagnosticReport/{reports['items'][0]['id']}", headers=engineer).json()
    member_ref = report["result"][0]["reference"].split("/")[1]
    member = client.get(f"/api/v1/fhir/Observation/{member_ref}", headers=engineer).json()
    assert len(report["result"]) == 1 and report["subject"]["reference"] == member["subject"]["reference"]
    assert client.get(f"/api/v1/fhir/DiagnosticReport/{reports['items'][0]['id']}",
                      headers={**engineer, "X-Request-ID": "fhir-read-0001"}).headers["X-Request-ID"] == "fhir-read-0001"


def test_fhir_access_rules(client, engineer, users):
    run_id, snapshot = published_run(client, engineer, "csv/fixture_clean.csv", decide=None)
    patient = client.get("/api/v1/fhir/resources", headers=engineer, params={"resource_type": "Patient"}).json()["items"][0]["id"]
    assert client.get(f"/api/v1/fhir/Patient/{patient}").status_code == 401
    assert client.get(f"/api/v1/fhir/Patient/{patient}", headers=as_role(client, "analyst")).status_code == 200
    assert client.get(f"/api/v1/fhir/Patient/{patient}", headers=as_role(client, "reviewer_admin")).status_code == 200
    assert client.get("/api/v1/fhir/Patient/does-not-exist", headers=engineer).status_code == 404
    assert client.get(f"/api/v1/fhir/Condition/{patient}", headers=engineer).status_code == 404
    assert client.get(f"/api/v1/fhir/Condition/{patient}", headers=engineer).json()["error"]["code"] == "NOT_FOUND"
    assert client.post("/api/v1/fhir/Patient", headers=engineer, json={}).status_code in (404, 405)  # no write routes exist


def test_bundle_is_paged_and_validates(client, engineer, users):
    run_id, snapshot = published_run(client, engineer, "csv/fixture_clean.csv", decide=None)
    page = client.get("/api/v1/fhir/Bundle", headers=engineer, params={"snapshot_id": snapshot["id"], "limit": 50}).json()
    assert page["resourceType"] == "Bundle" and page["type"] == "collection" and len(page["entry"]) == 50
    relations = {link["relation"]: link["url"] for link in page["link"]}
    assert "next" in relations
    resources = [e["resource"] for e in page["entry"]]
    cursor = relations["next"].split("cursor=")[1]
    while cursor:
        following = client.get("/api/v1/fhir/Bundle", headers=engineer,
                               params={"snapshot_id": snapshot["id"], "limit": 50, "cursor": cursor}).json()
        resources.extend(e["resource"] for e in following["entry"])
        links = {link["relation"]: link["url"] for link in following["link"]}
        cursor = links["next"].split("cursor=")[1] if "next" in links else None
    assert len(resources) == 120
    validate_bundle(resources)  # all local references resolve inside the export
    assert client.get("/api/v1/fhir/Bundle", headers=engineer, params={"snapshot_id": "00000000-0000-0000-0000-000000000000"}).status_code == 404
    assert client.get("/api/v1/fhir/Bundle", headers=engineer).status_code == 400


def test_canonical_export_hash_matches_snapshot(client, engineer, users):
    run_id, snapshot = published_run(client, engineer)
    export = client.get(f"/api/v1/runs/{run_id}/export", headers=engineer).json()
    assert export["export_sha256"] == snapshot["output_hash"] and export["matches_snapshot_output_hash"] is True
    assert len(export["canonical_resources"]) == sum(snapshot["resource_counts"].values())
    assert all("meta" not in r for r in export["canonical_resources"])
    validate_bundle([dict(r, meta={"versionId": "x", "lastUpdated": "2026-01-01T00:00:00Z", "tag": []}) for r in export["canonical_resources"]])
    assert client.get(f"/api/v1/runs/{run_id}/export", headers=as_role(client, "analyst")).status_code == 200


def test_metrics_reconcile_with_totals(client, engineer, users):
    run_id = upload(client, engineer, "csv/fixture_seeded_defects.csv").json()["run"]["id"]
    metrics = client.get(f"/api/v1/runs/{run_id}/metrics", headers=engineer).json()
    assert metrics["dispositions"] == {"valid": 29, "quarantined": 14, "review_required": 1, "accepted_after_review": 0, "rejected_after_review": 0}
    assert metrics["validity"]["numerator"] == 30 and metrics["validity"]["denominator"] == 44
    assert metrics["quarantine_rate"]["numerator"] == 14 and metrics["quarantine_rate"]["denominator"] == 44
    assert metrics["exact_duplicate_rate"]["numerator"] == 1
    assert metrics["review_rate"]["numerator"] == 1
    assert metrics["completeness"]["numerator"] <= metrics["completeness"]["denominator"] > 0
    assert metrics["denominators"]["processed_records"] == 44
    rules = {r["rule_id"]: r for r in metrics["rule_summary"]}
    assert rules["DQ-004"]["findings"] == 5 and rules["DQ-002"]["severity"] == "warning"
    assert any(b["test_code"] == "HGB" for b in metrics["test_unit_breakdown"])
    assert client.get(f"/api/v1/runs/{run_id}/metrics", headers=as_role(client, "analyst")).status_code == 404


def test_quality_report_json_and_csv(client, engineer, users):
    run_id = upload(client, engineer, "csv/fixture_seeded_defects.csv").json()["run"]["id"]
    report = client.get(f"/api/v1/runs/{run_id}/quality-report", headers=engineer).json()
    assert report["provenance"]["source_sha256"] == upload(client, engineer, "csv/fixture_seeded_defects.csv").json()["run"]["checksum_sha256"]
    assert report["provenance"]["rule_version"] == "dq-rules/1.0"
    assert "rule_summary" in report["metrics"] and report["metrics"]["denominators"]["processed_records"] == 44
    assert len(report["findings"]) == 17
    csv_response = client.get(f"/api/v1/runs/{run_id}/quality-report", headers=engineer, params={"format": "csv"})
    assert csv_response.status_code == 200 and csv_response.headers["content-type"].startswith("text/csv")
    assert "attachment" in csv_response.headers["content-disposition"]
    rows = list(csv.reader(io.StringIO(csv_response.text)))
    assert any(r[0] == "metric" and r[1] == "validity" for r in rows)
    assert any(r[0] == "rule" and r[1] == "DQ-004" for r in rows)
    assert any(r[0] == "finding" and r[2] == "DQ-007" for r in rows)


def test_csv_export_neutralises_spreadsheet_formulas(client, engineer, users):
    run_id = upload(client, engineer, "csv/fixture_injection.csv").json()["run"]["id"]
    assert run_id
    csv_response = client.get(f"/api/v1/runs/{run_id}/quality-report", headers=engineer, params={"format": "csv"})
    rows = list(csv.reader(io.StringIO(csv_response.text)))
    dangerous = [cell for row in rows for cell in row if cell[:1] in ("=", "+", "@", "\t", "\r")]
    assert dangerous == []
    # the formula-leading unknown column name appears as a finding field path and must be prefixed
    assert any(cell == "'=SUM(1,1)" for row in rows for cell in row)


def test_overview_totals_reconcile(client, engineer, users):
    upload(client, engineer, "csv/fixture_clean.csv")
    upload(client, engineer, "csv/fixture_seeded_defects.csv")
    overview = client.get("/api/v1/analytics/overview", headers=engineer).json()
    assert overview["runs"] == 2 and overview["totals"]["raw"] == 144
    assert overview["totals"]["valid"] == 129 and overview["totals"]["quarantined"] == 14
    assert len(overview["recent_runs"]) == 2
    filtered = client.get("/api/v1/analytics/overview", headers=engineer, params={"source": "json"}).json()
    assert filtered["runs"] == 0
    analyst = client.get("/api/v1/analytics/overview", headers=as_role(client, "analyst")).json()
    assert analyst["scope"] == "published" and analyst["runs"] == 0


def test_capabilities_document(client, engineer):
    caps = client.get("/api/v1/fhir/capabilities", headers=engineer).json()
    assert caps["fhir_version"] == "4.0.1" and caps["supported_resources"] == ["Patient", "Observation", "DiagnosticReport"]
    assert "SMART on FHIR" in caps["not_supported"]
