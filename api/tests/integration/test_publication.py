"""Review decisions and atomic publication against PostgreSQL (FR-12, FR-14, FR-18, NFR-02, NFR-03, NFR-08)."""
from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest

from app import db
from app.auth.sessions import Actor
from app.review import service
from tests.conftest import as_role, fixture_bytes, upload, users  # noqa: F401


def engineer(client):
    return as_role(client, "data_engineer")


def _actor(client) -> Actor:
    headers = engineer(client)
    from app.common.canonical import sha256_hex

    token = headers["Authorization"].split(" ", 1)[1]
    with db.connection() as conn:
        from app.auth.sessions import resolve_session

        return resolve_session(conn, token)


def _import(client, name="csv/fixture_seeded_defects.csv") -> str:
    return upload(client, engineer(client), name).json()["run"]["id"]


def _review_finding(client, run_id: str, headers) -> dict:
    items = client.get(f"/api/v1/imports/{run_id}/findings", headers=headers,
                       params={"disposition": "review_required"}).json()["items"]
    return items[0]


def test_publish_clean_fixture_creates_deterministic_snapshot(client, users):
    run_id = _import(client, "csv/fixture_clean.csv")
    snapshot = client.post(f"/api/v1/imports/{run_id}/publish", headers=engineer(client))
    assert snapshot.status_code == 201, snapshot.text
    body = snapshot.json()
    assert body["resource_counts"] == {"Patient": 20, "Observation": 100, "DiagnosticReport": 0}
    assert body["version"] == 1 and len(body["output_hash"]) == 64
    with db.connection() as conn:
        assert conn.execute("SELECT count(*) FROM observation o JOIN published_snapshot p ON p.id = o.snapshot_id WHERE p.run_id = %s", (run_id,)).fetchone()["count"] == 100
        assert conn.execute("SELECT count(*) FROM patient").fetchone()["count"] == 20
        # every published resource traces to a raw record of the run (NFR-03)
        orphans = conn.execute(
            "SELECT count(*) FROM fhir_resource f LEFT JOIN raw_record r ON r.id = f.source_record_id "
            "WHERE r.id IS NULL OR r.run_id <> %s", (run_id,)
        ).fetchone()["count"]
    assert orphans == 0


def test_identical_input_yields_identical_output_hash(client, users):
    headers = engineer(client)
    first = _import(client, "csv/fixture_clean.csv")
    # a second import of the same bytes replays idempotently; a differently labelled but
    # byte-identical file is the same fingerprint, so use a label change + newline variant
    data = fixture_bytes("csv/fixture_clean.csv").replace(b"\n", b"\r\n")
    second = client.post("/api/v1/imports", headers=headers,
                         files={"file": ("clean.csv", data, "text/csv")}, data={"schema_version": "medlattice-lab/1.0"}).json()["run"]["id"]
    snap_a = client.post(f"/api/v1/imports/{first}/publish", headers=headers).json()
    snap_b = client.post(f"/api/v1/imports/{second}/publish", headers=headers).json()
    assert snap_a["output_hash"] == snap_b["output_hash"]
    assert snap_a["id"] != snap_b["id"] and snap_b["version"] == 2
    with db.connection() as conn:
        rows_a = conn.execute("SELECT test_code, value, unit, observed_at, recorded_at FROM observation WHERE snapshot_id = %s ORDER BY 1, 4, 5, 2", (snap_a["id"],)).fetchall()
        rows_b = conn.execute("SELECT test_code, value, unit, observed_at, recorded_at FROM observation WHERE snapshot_id = %s ORDER BY 1, 4, 5, 2", (snap_b["id"],)).fetchall()
    assert [tuple(r.values()) for r in rows_a] == [tuple(r.values()) for r in rows_b] and len(rows_a) == 100


def test_no_invalid_record_is_published(client, users):
    headers = engineer(client)
    run_id = _import(client)
    finding = _review_finding(client, run_id, headers)
    client.post(f"/api/v1/findings/{finding['id']}/decisions", headers=headers,
                json={"decision": "reject", "reason": "Conflicting value; earlier row retained", "expected_version": 0})
    snapshot = client.post(f"/api/v1/imports/{run_id}/publish", headers=headers)
    assert snapshot.status_code == 201, snapshot.text
    with db.connection() as conn:
        published_rows = {r["row_number"] for r in conn.execute(
            "SELECT rr.row_number FROM observation o JOIN raw_record rr ON rr.id = o.source_record_id WHERE o.snapshot_id = %s",
            (snapshot.json()["id"],)).fetchall()}
        blocked_rows = {r["row_number"] for r in conn.execute(
            "SELECT rr.row_number FROM raw_record rr WHERE rr.run_id = %s AND rr.disposition IN ('quarantined', 'rejected_after_review')",
            (run_id,)).fetchall()}
    assert published_rows.isdisjoint(blocked_rows)
    assert len(published_rows) == 29 and len(blocked_rows) == 15
    assert snapshot.json()["resource_counts"]["Observation"] == 29
    # the report group keeps only its consistent member; the inconsistent row is quarantined
    assert snapshot.json()["resource_counts"]["DiagnosticReport"] == 1


def test_accepted_after_review_is_published(client, users):
    headers = engineer(client)
    run_id = _import(client)
    finding = _review_finding(client, run_id, headers)
    response = client.post(f"/api/v1/findings/{finding['id']}/decisions", headers=headers,
                           json={"decision": "accept", "reason": "Reviewed against the source export", "expected_version": 0})
    assert response.status_code == 201
    assert response.json()["disposition"] == "accepted_after_review" and response.json()["review_version"] == 1
    run = client.get(f"/api/v1/imports/{run_id}", headers=headers).json()
    assert run["status"] == "ready_to_publish"
    totals = run["totals"]
    # accepting the reviewed row supersedes the earlier occurrence of the same identity (ADR-006)
    assert totals["accepted_after_review"] == 1 and totals["rejected_after_review"] == 1 and totals["review_required"] == 0
    assert totals["valid"] == 28
    assert totals["valid"] + totals["accepted_after_review"] + totals["quarantined"] + totals["rejected_after_review"] == 44
    with db.connection() as conn:
        decisions = conn.execute(
            "SELECT decision::text, reason FROM review_decision ORDER BY decided_at, reason"
        ).fetchall()
        assert sorted(d["decision"] for d in decisions) == ["accept", "reject"]
        assert any(d["reason"].startswith("Superseded by accepted row") for d in decisions)
        assert conn.execute("SELECT count(*) AS n FROM audit_event WHERE action = 'review.superseded'").fetchone()["n"] == 1
    snapshot = client.post(f"/api/v1/imports/{run_id}/publish", headers=headers)
    assert snapshot.status_code == 201 and snapshot.json()["resource_counts"]["Observation"] == 29


def test_publication_rolls_back_completely_on_failure(client, users, monkeypatch):
    run_id = _import(client, "csv/fixture_clean.csv")
    actor = _actor(client)

    def boom(resources):
        raise RuntimeError("simulated failure after writes")

    monkeypatch.setattr(service, "validate_bundle", boom)
    with db.connection() as conn:
        with pytest.raises(RuntimeError):
            service.publish(conn, actor, run_id)
    with db.connection() as conn:
        for table in ("published_snapshot", "patient", "observation", "diagnostic_report", "fhir_resource", "report_observation"):
            assert conn.execute(f"SELECT count(*) AS n FROM {table}").fetchone()["n"] == 0, table
        assert conn.execute("SELECT status FROM import_run WHERE id = %s", (run_id,)).fetchone()["status"] == "ready_to_publish"
        assert conn.execute("SELECT count(*) AS n FROM audit_event WHERE action = 'run.published'").fetchone()["n"] == 0
    monkeypatch.undo()
    assert client.post(f"/api/v1/imports/{run_id}/publish", headers=engineer(client)).status_code == 201


def test_concurrent_publication_creates_exactly_one_snapshot(client, users):
    run_id = _import(client, "csv/fixture_clean.csv")
    headers = engineer(client)
    results = []

    def attempt():
        results.append(client.post(f"/api/v1/imports/{run_id}/publish", headers=headers).status_code)

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda _: attempt(), range(2)))
    assert sorted(results) == [201, 409]
    with db.connection() as conn:
        assert conn.execute("SELECT count(*) AS n FROM published_snapshot").fetchone()["n"] == 1
        assert conn.execute("SELECT count(*) AS n FROM fhir_resource").fetchone()["n"] == 120


def test_review_decisions_are_append_only_and_unique(client, users):
    headers = engineer(client)
    run_id = _import(client)
    finding = _review_finding(client, run_id, headers)
    client.post(f"/api/v1/findings/{finding['id']}/decisions", headers=headers,
                json={"decision": "accept", "reason": "Looks right to me", "expected_version": 0})
    with db.connection() as conn:
        with pytest.raises(psycopg.errors.RestrictViolation):
            conn.execute("UPDATE review_decision SET reason = 'tampered'")
        with pytest.raises(psycopg.errors.UniqueViolation):
            conn.execute(
                "INSERT INTO review_decision (raw_record_id, finding_id, actor_id, decision, reason) "
                "SELECT raw_record_id, id, actor_id, 'reject', 'second attempt' FROM review_decision"
            )


def test_lifecycle_is_audited_with_correlation_ids(client, users):
    headers = {**engineer(client), "X-Request-ID": "corr-import-0001"}
    run_id = upload(client, headers, "csv/fixture_seeded_defects.csv").json()["run"]["id"]
    finding = _review_finding(client, run_id, headers)
    client.post(f"/api/v1/findings/{finding['id']}/decisions", headers={**headers, "X-Request-ID": "corr-review-0001"},
                json={"decision": "reject", "reason": "Duplicate identifier", "expected_version": 0})
    client.post(f"/api/v1/imports/{run_id}/publish", headers={**headers, "X-Request-ID": "corr-publish-0001"})
    reviewer = as_role(client, "reviewer_admin")
    events = client.get("/api/v1/audit-events", headers=reviewer, params={"run_id": run_id, "limit": 100}).json()
    actions = [e["action"] for e in events["items"]]
    for expected in ("run.created", "run.status_changed", "run.processed", "review.decided", "run.published"):
        assert expected in actions
    assert all(e["request_id"] for e in events["items"])
    assert {e["request_id"] for e in events["items"]} >= {"corr-import-0001", "corr-review-0001", "corr-publish-0001"}
    assert all(e["actor"]["username"] == "demo_engineer" for e in events["items"] if e["action"] != "auth.login")
    # no raw medical payload leaks into audit metadata: metadata keys are limited to an allow-list
    # (an earlier substring check over the whole response was flaky: timestamps can contain "13.1")
    import json as _json

    allowed = {"format", "byte_size", "checksum_sha256", "schema_version", "status", "failure_code", "totals",
               "exact_duplicates", "dataset_blocking_findings", "reason", "finding_id", "rule_id", "row_number",
               "decision", "review_version", "version", "output_hash", "resource_counts", "superseded_by_row", "client"}
    used = set().union(*(e["metadata"].keys() for e in events["items"])) if events["items"] else set()
    assert used <= allowed, used - allowed
    blob = _json.dumps([e["metadata"] for e in events["items"]])
    for forbidden in ("synthetic_patient_key", "payload", "normalized", '"value"', "observed_at", "OBS-"):
        assert forbidden not in blob
