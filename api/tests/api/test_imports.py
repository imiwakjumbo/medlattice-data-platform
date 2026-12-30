"""Import API contract tests (FR-01 … FR-05, FR-11, FR-22, FR-28, FR-31)."""
from __future__ import annotations

import hashlib

import pytest

from app import db
from tests.conftest import as_role, fixture_bytes, upload, users  # noqa: F401


@pytest.fixture
def engineer(client, users):
    return as_role(client, "data_engineer")


def test_clean_csv_import_is_ready_to_publish(client, engineer):
    response = upload(client, engineer, "csv/fixture_clean.csv", label="Clean synthetic import")
    assert response.status_code == 201, response.text
    run = response.json()["run"]
    assert response.json()["idempotent_replay"] is False
    assert run["status"] == "ready_to_publish"
    assert run["format"] == "csv" and run["rule_version"] == "dq-rules/1.0"
    assert run["label"] == "Clean synthetic import"
    assert run["totals"]["raw"] == 100 and run["totals"]["valid"] == 100 and run["totals"]["quarantined"] == 0
    assert run["checksum_sha256"] == hashlib.sha256(fixture_bytes("csv/fixture_clean.csv")).hexdigest()
    assert run["finished_at"] is not None and run["failure_code"] is None


def test_json_report_import(client, engineer):
    response = upload(client, engineer, "json/fixture_report.json")
    assert response.status_code == 201, response.text
    totals = response.json()["run"]["totals"]
    assert totals["observations"] == 6 and totals["reports"] == 2 and totals["raw"] == 8
    assert response.json()["run"]["status"] == "ready_to_publish"


def test_seeded_counts_reconcile(client, engineer):
    run = upload(client, engineer, "csv/fixture_seeded_defects.csv").json()["run"]
    totals = run["totals"]
    assert totals["raw"] == 44
    assert totals["valid"] + totals["quarantined"] + totals["review_required"] == totals["raw"]
    assert totals["quarantined"] == 14 and totals["review_required"] == 1 and totals["valid"] == 29
    assert totals["exact_duplicates"] == 1 and totals["unique_rows"] == 43
    assert run["status"] == "review_required"
    with db.connection() as conn:
        by_disposition = {
            row["disposition"]: row["count"] for row in conn.execute(
                "SELECT disposition::text AS disposition, count(*) AS count FROM raw_record WHERE run_id = %s GROUP BY disposition",
                (run["id"],),
            ).fetchall()
        }
    assert by_disposition == {"valid": 29, "quarantined": 14, "review_required": 1}


def test_raw_bytes_are_preserved_byte_for_byte(client, engineer):
    run = upload(client, engineer, "csv/fixture_seeded_defects.csv").json()["run"]
    with db.connection() as conn:
        row = conn.execute(
            "SELECT s.raw_bytes, s.checksum_sha256, count(r.id) AS records "
            "FROM source_dataset s JOIN import_run i ON i.source_id = s.id LEFT JOIN raw_record r ON r.run_id = i.id "
            "WHERE i.id = %s GROUP BY s.id", (run["id"],)
        ).fetchone()
    assert bytes(row["raw_bytes"]) == fixture_bytes("csv/fixture_seeded_defects.csv")
    assert row["records"] == 44


def test_bad_schema_records_failed_run_with_field_paths(client, engineer):
    response = upload(client, engineer, "csv/fixture_bad_schema.csv")
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "INVALID_SCHEMA"
    fields = {d["field"]: d["rule"] for d in error["details"]}
    assert fields["header.recorded_at"] == "REQUIRED_COLUMN"
    assert fields["header.test_code"] == "DUPLICATE_COLUMN"
    run = client.get(f"/api/v1/imports/{error['run_id']}", headers=engineer).json()
    assert run["status"] == "failed" and run["failure_code"] == "INVALID_SCHEMA"


def test_idempotent_reimport_returns_existing_run(client, engineer):
    first = upload(client, engineer, "csv/fixture_seeded_defects.csv")
    second = upload(client, engineer, "csv/fixture_seeded_defects.csv", label="different label is ignored for replay")
    assert first.status_code == 201 and second.status_code == 200
    assert second.json()["idempotent_replay"] is True
    assert second.json()["run"]["id"] == first.json()["run"]["id"]
    with db.connection() as conn:
        assert conn.execute("SELECT count(*) AS n FROM import_run").fetchone()["n"] == 1
        assert conn.execute("SELECT count(*) AS n FROM raw_record").fetchone()["n"] == 44
        replay = conn.execute("SELECT count(*) AS n FROM audit_event WHERE action = 'import.replayed'").fetchone()["n"]
    assert replay == 1


def test_changed_input_creates_new_run(client, engineer):
    first = upload(client, engineer, "csv/fixture_clean.csv").json()["run"]["id"]
    data = fixture_bytes("csv/fixture_clean.csv").replace(b"HGB", b"GLU", 1)
    second = client.post("/api/v1/imports", headers=engineer,
                         files={"file": ("clean.csv", data, "text/csv")}, data={"schema_version": "medlattice-lab/1.0"})
    assert second.status_code == 201
    assert second.json()["run"]["id"] != first


@pytest.mark.parametrize("name,schema,status,code,rejected_events", [
    ("csv/fixture_clean.csv", "medlattice-lab/0.9", 422, "INVALID_SCHEMA", 1),
    ("csv/fixture_clean.csv", "", 400, "VALIDATION_ERROR", 0),  # malformed request: no attempt to audit
])
def test_unsupported_schema_version_is_rejected_without_run(client, engineer, name, schema, status, code, rejected_events):
    response = upload(client, engineer, name, schema_version=schema)
    assert response.status_code == status and response.json()["error"]["code"] == code
    with db.connection() as conn:
        assert conn.execute("SELECT count(*) AS n FROM import_run").fetchone()["n"] == 0
        assert conn.execute("SELECT count(*) AS n FROM audit_event WHERE action = 'import.rejected'").fetchone()["n"] == rejected_events


def test_file_level_rejections(client, engineer):
    base = fixture_bytes("csv/fixture_clean.csv")
    txt = client.post("/api/v1/imports", headers=engineer, files={"file": ("clean.txt", base, "text/plain")},
                      data={"schema_version": "medlattice-lab/1.0"})
    assert txt.status_code == 415 and txt.json()["error"]["code"] == "UNSUPPORTED_MEDIA_TYPE"
    big = client.post("/api/v1/imports", headers=engineer, files={"file": ("big.csv", b"x" * (5 * 1024 * 1024 + 1), "text/csv")},
                      data={"schema_version": "medlattice-lab/1.0"})
    assert big.status_code == 413 and big.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"
    empty = client.post("/api/v1/imports", headers=engineer, files={"file": ("empty.csv", b"", "text/csv")},
                        data={"schema_version": "medlattice-lab/1.0"})
    assert empty.status_code == 400
    binary = client.post("/api/v1/imports", headers=engineer, files={"file": ("bin.csv", b"\xff\xfe\x00\x01", "text/csv")},
                         data={"schema_version": "medlattice-lab/1.0"})
    assert binary.status_code == 400 and binary.json()["error"]["code"] == "INVALID_REQUEST"
    with db.connection() as conn:
        assert conn.execute("SELECT count(*) AS n FROM import_run").fetchone()["n"] == 0
        assert conn.execute("SELECT count(*) AS n FROM audit_event WHERE action = 'import.rejected'").fetchone()["n"] == 4


def test_empty_csv_is_a_valid_zero_record_run(client, engineer):
    run = upload(client, engineer, "csv/fixture_empty.csv").json()["run"]
    assert run["status"] == "ready_to_publish" and run["totals"]["raw"] == 0


def test_findings_filters_sorting_and_pagination(client, engineer):
    run_id = upload(client, engineer, "csv/fixture_seeded_defects.csv").json()["run"]["id"]
    url = f"/api/v1/imports/{run_id}/findings"
    dupes = client.get(url, headers=engineer, params={"rule_id": "DQ-007"}).json()
    assert dupes["count"] == 1 and dupes["items"][0]["row_number"] == 10
    assert dupes["items"][0]["disposition"] == "quarantined"
    assert dupes["items"][0]["source"]["synthetic_patient_key"].startswith("SYN-P")
    assert dupes["rule_counts"]["DQ-004"] == {"error": 5}
    review = client.get(url, headers=engineer, params={"disposition": "review_required"}).json()
    assert [i["rule_id"] for i in review["items"]] == ["DQ-002"] and review["items"][0]["severity"] == "warning"
    errors_first = client.get(url, headers=engineer, params={"sort": "severity", "order": "desc", "limit": 5}).json()
    assert all(i["severity"] == "error" for i in errors_first["items"]) and errors_first["next_cursor"]
    first_page = client.get(url, headers=engineer, params={"limit": 10}).json()
    assert first_page["count"] == 10 and first_page["next_cursor"]
    second_page = client.get(url, headers=engineer, params={"limit": 10, "cursor": first_page["next_cursor"]}).json()
    everything = first_page["items"] + second_page["items"]
    assert len(everything) == 17 and second_page["next_cursor"] is None  # 16 record findings + 1 dataset-level DQ-009
    rows = [i["row_number"] for i in everything if i["row_number"] is not None]
    assert len(rows) == len(set(rows)) == 16
    assert client.get(url, headers=engineer, params={"limit": 101}).status_code == 400
    assert client.get(url, headers=engineer, params={"cursor": "not-a-cursor"}).status_code == 400
    assert client.get(url, headers=engineer, params={"severity": "fatal"}).status_code == 400


def test_run_list_filters(client, engineer):
    csv_run = upload(client, engineer, "csv/fixture_clean.csv").json()["run"]["id"]
    json_run = upload(client, engineer, "json/fixture_report.json").json()["run"]["id"]
    listing = client.get("/api/v1/imports", headers=engineer, params={"source": "json"}).json()
    assert [r["id"] for r in listing["items"]] == [json_run]
    listing = client.get("/api/v1/imports", headers=engineer, params={"status": "ready_to_publish", "limit": 1}).json()
    assert listing["count"] == 1 and listing["next_cursor"]
    assert client.get("/api/v1/imports", headers=engineer, params={"status": "bogus"}).status_code == 400
    assert client.get("/api/v1/imports", headers=engineer, params={"created_from": "2026-13-01"}).status_code == 400


def test_unknown_run_is_404_with_envelope(client, engineer):
    response = client.get("/api/v1/imports/00000000-0000-0000-0000-000000000000", headers=engineer)
    assert response.status_code == 404 and response.json()["error"]["code"] == "NOT_FOUND"


def test_error_envelope_shape_and_request_id(client, engineer):
    response = client.get("/api/v1/imports/00000000-0000-0000-0000-000000000000", headers={**engineer, "X-Request-ID": "req-abcdef12"})
    error = response.json()["error"]
    assert set(error) == {"code", "message", "request_id"}
    assert error["request_id"] == "req-abcdef12" == response.headers["X-Request-ID"]


def test_single_finding_endpoint_returns_source_normalized_and_decision(client, engineer):
    run_id = upload(client, engineer, "csv/fixture_seeded_defects.csv").json()["run"]["id"]
    items = client.get(f"/api/v1/imports/{run_id}/findings", headers=engineer, params={"disposition": "review_required"}).json()["items"]
    detail = client.get(f"/api/v1/findings/{items[0]['id']}", headers=engineer)
    assert detail.status_code == 200
    body = detail.json()
    assert body["source"]["observation_id"].startswith("OBS-") and body["normalized"]["unit"] in ("g/dL", "g/L", "mg/dL", "mmol/L", "10^9/L", "10*9/L", "/uL", "umol/L")
    assert body["decision"] is None and body["review_version"] == 0
    assert client.get("/api/v1/findings/00000000-0000-0000-0000-000000000000", headers=engineer).status_code == 404
    assert client.get(f"/api/v1/findings/{items[0]['id']}", headers=as_role(client, "analyst")).status_code == 403
