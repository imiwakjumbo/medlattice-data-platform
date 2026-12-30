"""Security negative tests (Stage 07 threat cases, NFR-04). Every case must be denied or neutralised."""
from __future__ import annotations

import io
import json
import logging
import uuid

import pytest

from app import db
from app.fhir.validator import FhirSubsetError, validate_bundle
from app.request_id import new_request_id
from tests.conftest import as_role, fixture_bytes, upload, users  # noqa: F401


@pytest.fixture
def engineer(client, users):
    return as_role(client, "data_engineer")


@pytest.mark.parametrize("payload", ["' OR 1=1 --", "'; DROP TABLE import_run; --", "1; SELECT pg_sleep(5)", "%27%20OR%201%3D1"])
def test_s_inj_01_sql_injection_in_filters_is_harmless(client, engineer, payload):
    run_id = upload(client, engineer, "csv/fixture_seeded_defects.csv").json()["run"]["id"]
    response = client.get(f"/api/v1/imports/{run_id}/findings", headers=engineer, params={"rule_id": payload})
    assert response.status_code in (200, 400)
    if response.status_code == 200:
        assert response.json()["items"] == []
    assert client.get("/api/v1/imports", headers=engineer, params={"status": payload}).status_code == 400
    assert client.get(f"/api/v1/imports/{payload}", headers=engineer).status_code in (400, 404)
    with db.connection() as conn:
        assert conn.execute("SELECT count(*) AS n FROM import_run").fetchone()["n"] == 1


def test_s_leak_01_internal_errors_are_sanitized(client, engineer, monkeypatch):
    from app.imports import routes

    def explode(*args, **kwargs):
        raise RuntimeError("password=hunter2 SELECT secret FROM credentials")

    monkeypatch.setattr(routes.service, "list_runs", explode)
    from fastapi.testclient import TestClient

    from app.main import app

    quiet = TestClient(app, raise_server_exceptions=False)  # ASGI servers receive the sanitized response
    response = quiet.get("/api/v1/imports", headers=engineer)
    assert response.status_code == 500
    body = response.text
    assert "hunter2" not in body and "Traceback" not in body and "SELECT" not in body
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"
    assert response.json()["error"]["request_id"]


def test_s_log_01_poisoned_values_never_reach_logs(client, engineer, caplog):
    caplog.set_level(logging.DEBUG)
    marker = "POISON-4401195149-SECRET"
    data = fixture_bytes("csv/fixture_clean.csv").replace(b"SYN-P001", marker.encode(), 1)
    response = client.post("/api/v1/imports", headers=engineer,
                           files={"file": ("poison.csv", data, "text/csv")}, data={"schema_version": "medlattice-lab/1.0"})
    assert response.status_code == 201
    output = "\n".join(record.getMessage() for record in caplog.records)
    assert marker not in output
    assert "13.1" not in output  # no measurement values in logs


def test_s_path_01_traversal_filename_is_stored_as_text_only(client, engineer, tmp_path):
    before = set(tmp_path.iterdir())
    response = upload(client, engineer, "csv/fixture_clean.csv", filename="../../etc/passwd.csv")
    assert response.status_code == 201
    run = response.json()["run"]
    assert run["original_filename"] == "../../etc/passwd.csv"
    assert set(tmp_path.iterdir()) == before
    assert not any(p.name == "passwd.csv" for p in tmp_path.iterdir())


def test_s_rows_01_row_limit_is_enforced(client, engineer):
    header = "synthetic_patient_key,observation_id,test_code,value,unit,observed_at,recorded_at\n"
    rows = "".join(f"SYN-P001,OBS-{i},HGB,13.1,g/dL,2026-01-05T08:00:00Z,2026-01-05T09:00:00Z\n" for i in range(50_001))
    response = client.post("/api/v1/imports", headers=engineer,
                           files={"file": ("many.csv", (header + rows).encode(), "text/csv")}, data={"schema_version": "medlattice-lab/1.0"})
    # the row limit is detected while parsing, after run identity exists: a traceable failed run (ADR-004)
    assert response.status_code == 201
    assert response.json()["run"]["status"] == "failed"
    assert response.json()["run"]["failure_code"] == "PAYLOAD_TOO_LARGE"
    with db.connection() as conn:
        assert conn.execute("SELECT count(*) AS n FROM raw_record").fetchone()["n"] == 0


def test_s_cors_01_unlisted_origins_get_no_cors_headers(client, engineer):
    response = client.get("/api/v1/imports", headers={**engineer, "Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in response.headers
    allowed = client.get("/api/v1/imports", headers={**engineer, "Origin": "http://testserver"})
    assert allowed.headers.get("access-control-allow-origin") == "http://testserver"


def test_s_header_01_request_id_header_is_validated():
    assert new_request_id("valid-id_1234") == "valid-id_1234"
    assert new_request_id("bad id with spaces") != "bad id with spaces"
    assert new_request_id("x" * 200) != "x" * 200
    assert new_request_id(None)


def test_s_fhir_01_orphan_reference_blocks_export():
    patient = {"resourceType": "Patient", "id": "patient-1", "meta": {"versionId": "s", "lastUpdated": "2026-01-01T00:00:00Z",
              "tag": [{"system": "u", "code": "synthetic"}]}, "identifier": [{"system": "u", "value": "SYN-P001"}],
              "name": [{"text": "Synthetic Person 001"}], "gender": "unknown"}
    orphan = {"resourceType": "Observation", "id": "observation-1", "meta": patient["meta"], "status": "final",
              "code": {"coding": [{"system": "u", "code": "HGB"}]}, "subject": {"reference": "Patient/patient-missing"},
              "effectiveDateTime": "2026-01-05T08:00:00Z", "issued": "2026-01-05T09:00:00Z",
              "valueQuantity": {"value": 13.1, "unit": "g/dL", "system": "u", "code": "g/dL"}}
    with pytest.raises(FhirSubsetError, match="Unresolved local reference"):
        validate_bundle([patient, orphan])
    with pytest.raises(FhirSubsetError, match="Unsupported resourceType"):
        validate_bundle([{"resourceType": "Condition"}])
    bad_reference = {**orphan, "subject": {"reference": "http://example.invalid/Patient/1"}}
    with pytest.raises(FhirSubsetError):
        validate_bundle([patient, bad_reference])


def test_s_authz_01_analyst_cannot_read_quarantined_rows(client, users):
    engineer = as_role(client, "data_engineer")
    run_id = upload(client, engineer, "csv/fixture_seeded_defects.csv").json()["run"]["id"]
    client.post(f"/api/v1/imports/{run_id}/publish", headers=engineer)  # REVIEW_PENDING -> still unpublished
    analyst = as_role(client, "analyst")
    for path in (f"/api/v1/imports/{run_id}/findings", f"/api/v1/runs/{run_id}/metrics", f"/api/v1/runs/{run_id}/quality-report"):
        response = client.get(path, headers=analyst)
        assert response.status_code in (403, 404)
        assert "synthetic_patient_key" not in response.text


def test_s_authz_02_export_requires_session(client, users):
    engineer = as_role(client, "data_engineer")
    run_id = upload(client, engineer, "csv/fixture_clean.csv").json()["run"]["id"]
    client.post(f"/api/v1/imports/{run_id}/publish", headers=engineer)
    for path in (f"/api/v1/runs/{run_id}/export", "/api/v1/fhir/Bundle?snapshot_id=x", "/api/v1/fhir/resources"):
        assert client.get(path).status_code == 401
