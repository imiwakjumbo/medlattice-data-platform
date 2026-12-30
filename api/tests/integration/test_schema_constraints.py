"""Schema-level invariants (NFR-02, NFR-03, FR-27): enforced by PostgreSQL itself."""
from __future__ import annotations

import uuid

import psycopg
import pytest

USER_ID = uuid.uuid4()
SOURCE_ID = uuid.uuid4()
RUN_ID = uuid.uuid4()
SNAPSHOT_ID = uuid.uuid4()


def seed(conn) -> None:
    conn.execute(
        "INSERT INTO app_user (id, username, password_hash, role, display_name) VALUES (%s, 'engineer', 'x', 'data_engineer', 'E')",
        (USER_ID,),
    )
    conn.execute(
        "INSERT INTO source_dataset (id, label, format, byte_size, checksum_sha256, schema_version, original_filename, raw_bytes, created_by) "
        "VALUES (%s, 'f', 'csv', 3, repeat('a', 64), 'medlattice-lab/1.0', 'f.csv', '\\x010203', %s)",
        (SOURCE_ID, USER_ID),
    )
    conn.execute(
        "INSERT INTO import_run (id, source_id, fingerprint, status, rule_version) VALUES (%s, %s, repeat('b', 64), 'ready_to_publish', 'dq-rules/1.0')",
        (RUN_ID, SOURCE_ID),
    )


def add_raw(conn, run_id=RUN_ID, row_number=1, payload=None, content_hash=None) -> uuid.UUID:
    rid = uuid.uuid4()
    conn.execute(
        "INSERT INTO raw_record (id, run_id, row_number, record_type, payload, content_hash) VALUES (%s, %s, %s, 'observation', %s::jsonb, %s)",
        (rid, run_id, row_number, psycopg.types.json.Jsonb(payload or {"a": row_number}), content_hash or uuid.uuid4().hex * 2),
    )
    return rid


def publish(conn, output_hash=None) -> uuid.UUID:
    conn.execute(
        "INSERT INTO published_snapshot (id, run_id, version, rule_version, output_hash, resource_counts, published_by) "
        "VALUES (%s, %s, 1, 'dq-rules/1.0', %s, '{}'::jsonb, %s)",
        (SNAPSHOT_ID, RUN_ID, output_hash or uuid.uuid4().hex * 2, USER_ID),
    )
    return SNAPSHOT_ID


def test_source_dataset_is_immutable(conn):
    seed(conn)
    with pytest.raises(psycopg.errors.RestrictViolation):
        conn.execute("UPDATE source_dataset SET label = 'changed' WHERE id = %s", (SOURCE_ID,))
    with pytest.raises(psycopg.errors.RestrictViolation):
        conn.execute("DELETE FROM source_dataset WHERE id = %s", (SOURCE_ID,))


def test_import_fingerprint_is_unique(conn):
    seed(conn)
    with pytest.raises(psycopg.errors.UniqueViolation):
        conn.execute(
            "INSERT INTO import_run (source_id, fingerprint, rule_version) VALUES (%s, repeat('b', 64), 'dq-rules/1.0')",
            (SOURCE_ID,),
        )


def test_run_totals_must_conserve_raw_count(conn):
    seed(conn)
    balanced = {"raw": 3, "valid": 2, "quarantined": 1, "review_required": 0, "accepted_after_review": 0, "rejected_after_review": 0}
    conn.execute("UPDATE import_run SET totals = %s::jsonb WHERE id = %s", (psycopg.types.json.Jsonb(balanced), RUN_ID))
    unbalanced = {**balanced, "valid": 3}
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute("UPDATE import_run SET totals = %s::jsonb WHERE id = %s", (psycopg.types.json.Jsonb(unbalanced), RUN_ID))


def test_audit_events_are_append_only(conn):
    seed(conn)
    event = uuid.uuid4()
    conn.execute(
        "INSERT INTO audit_event (id, actor_id, action, target_type, target_id, request_id) VALUES (%s, %s, 'test', 'run', 'x', 'req-1')",
        (event, USER_ID),
    )
    with pytest.raises(psycopg.errors.RestrictViolation):
        conn.execute("UPDATE audit_event SET metadata = '{}'::jsonb WHERE id = %s", (event,))
    with pytest.raises(psycopg.errors.RestrictViolation):
        conn.execute("DELETE FROM audit_event WHERE id = %s", (event,))


def test_published_snapshot_is_immutable_and_unique_per_run(conn):
    seed(conn)
    publish(conn)
    with pytest.raises(psycopg.errors.UniqueViolation):
        conn.execute(
            "INSERT INTO published_snapshot (run_id, version, rule_version, output_hash, resource_counts, published_by) "
            "VALUES (%s, 2, 'dq-rules/1.0', repeat('c', 64), '{}'::jsonb, %s)",
            (RUN_ID, USER_ID),
        )
    with pytest.raises(psycopg.errors.RestrictViolation):
        conn.execute("UPDATE published_snapshot SET output_hash = repeat('d', 64) WHERE id = %s", (SNAPSHOT_ID,))


def test_observation_rejects_recorded_before_observed(conn):
    seed(conn)
    raw = add_raw(conn)
    publish(conn)
    patient = uuid.uuid4()
    conn.execute(
        "INSERT INTO patient (id, snapshot_id, synthetic_patient_key, idempotency_key, source_run_id, display_name, gender) "
        "VALUES (%s, %s, 'SYN-P001', 'pat-1', %s, 'Synthetic Person 001', 'female')",
        (patient, SNAPSHOT_ID, RUN_ID),
    )
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute(
            "INSERT INTO observation (snapshot_id, patient_id, observation_key, test_code, value, unit, observed_at, recorded_at, "
            "result_status, source_record_id, idempotency_key) VALUES (%s, %s, 'O1', 'HGB', 13.1, 'g/dL', '2026-01-05T10:00:00Z', '2026-01-05T09:00:00Z', 'final', %s, 'obs-1')",
            (SNAPSHOT_ID, patient, raw),
        )


def test_observation_requires_unit_iff_value(conn):
    seed(conn)
    raw = add_raw(conn)
    publish(conn)
    patient = uuid.uuid4()
    conn.execute(
        "INSERT INTO patient (id, snapshot_id, synthetic_patient_key, idempotency_key, source_run_id, display_name, gender) "
        "VALUES (%s, %s, 'SYN-P001', 'pat-1', %s, 'Synthetic Person 001', 'female')",
        (patient, SNAPSHOT_ID, RUN_ID),
    )
    with pytest.raises(psycopg.errors.CheckViolation):  # value without unit
        conn.execute(
            "INSERT INTO observation (snapshot_id, patient_id, observation_key, test_code, value, unit, observed_at, recorded_at, "
            "result_status, source_record_id, idempotency_key) VALUES (%s, %s, 'O1', 'HGB', 13.1, NULL, '2026-01-05T10:00:00Z', '2026-01-05T11:00:00Z', 'final', %s, 'obs-1')",
            (SNAPSHOT_ID, patient, raw),
        )


def test_report_observation_links_same_patient_only(conn):
    seed(conn)
    raw_a, raw_b, raw_r = add_raw(conn, row_number=1), add_raw(conn, row_number=2), add_raw(conn, row_number=3)
    publish(conn)
    pa, pb = uuid.uuid4(), uuid.uuid4()
    for pid, key in ((pa, "SYN-P001"), (pb, "SYN-P002")):
        conn.execute(
            "INSERT INTO patient (id, snapshot_id, synthetic_patient_key, idempotency_key, source_run_id, display_name, gender) "
            "VALUES (%s, %s, %s, %s, %s, %s, 'female')",
            (pid, SNAPSHOT_ID, key, f"pat-{key}", RUN_ID, f"Synthetic {key}"),
        )
    obs = {}
    for pid, raw in ((pa, raw_a), (pb, raw_b)):
        obs[pid] = uuid.uuid4()
        conn.execute(
            "INSERT INTO observation (id, snapshot_id, patient_id, observation_key, test_code, value, unit, observed_at, recorded_at, result_status, source_record_id, idempotency_key) "
            "VALUES (%s, %s, %s, %s, 'HGB', 13.1, 'g/dL', now(), now(), 'final', %s, %s)",
            (obs[pid], SNAPSHOT_ID, pid, f"O-{pid}", raw, f"obs-{pid}"),
        )
    report = uuid.uuid4()
    conn.execute(
        "INSERT INTO diagnostic_report (id, snapshot_id, patient_id, report_key, effective_at, source_record_id, idempotency_key) "
        "VALUES (%s, %s, %s, 'R1', now(), %s, 'rpt-1')",
        (report, SNAPSHOT_ID, pa, raw_r),
    )
    conn.execute("INSERT INTO report_observation VALUES (%s, %s)", (report, obs[pa]))
    with pytest.raises(psycopg.errors.IntegrityError, match="different snapshots or patients"):
        conn.execute("INSERT INTO report_observation VALUES (%s, %s)", (report, obs[pb]))
