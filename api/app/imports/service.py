"""Import lifecycle: upload → preflight → validate → disposition (FR-01 … FR-05, FR-29 … FR-31).

Two transactions per import (ADR-004): the first persists identity and raw bytes, the second
persists parsed records, findings and dispositions. A failure in the second leaves a traceable
run in status ``failed`` with the raw bytes intact.
"""
from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from app import db
from app.audit import service as audit
from app.auth.sessions import Actor
from app.common.canonical import sha256_bytes, sha256_hex
from app.common.ids import as_uuid
from app.common.pagination import Page, encode_cursor, paginate
from app.config import get_settings
from app.errors import AppError, InvalidStateTransition, NotFound
from app.imports import preflight, schemas
from app.imports.parser import parse_csv, parse_json
from app.validation import rules as R
from app.validation.engine import validate
from app.validation.lab_catalog import RULE_VERSION

log = logging.getLogger("medlattice.imports")
RUN_SELECT = """
SELECT r.*, s.label, s.format, s.byte_size, s.checksum_sha256, s.schema_version, s.original_filename,
       u.username AS created_by_username, u.display_name AS created_by_display,
       (SELECT p.id::text FROM published_snapshot p WHERE p.run_id = r.id) AS snapshot_id
FROM import_run r
JOIN source_dataset s ON s.id = r.source_id
JOIN app_user u ON u.id = s.created_by
"""


def _iso(value: datetime | None) -> str | None:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z") if value else None


CONSERVED_KEYS = ("raw", "valid", "quarantined", "review_required", "accepted_after_review", "rejected_after_review")


def _totals_json(totals: dict) -> dict:
    """Full totals with every conserved key present (the database CHECK relies on them)."""
    return {**{key: 0 for key in CONSERVED_KEYS}, **totals}


def run_to_dict(row) -> dict:
    return {
        "id": str(row["id"]),
        "status": row["status"],
        "label": row["label"],
        "format": row["format"],
        "schema_version": row["schema_version"],
        "rule_version": row["rule_version"],
        "checksum_sha256": row["checksum_sha256"],
        "byte_size": row["byte_size"],
        "original_filename": row["original_filename"],
        "started_at": _iso(row["started_at"]),
        "finished_at": _iso(row["finished_at"]),
        "failure_code": row["failure_code"],
        "totals": dict(row["totals"]),
        "snapshot_id": row["snapshot_id"],
        "created_by": {"username": row["created_by_username"], "display_name": row["created_by_display"]},
        "links": {
            "self": f"/api/v1/imports/{row['id']}",
            "findings": f"/api/v1/imports/{row['id']}/findings",
        },
    }


def load_run(conn: psycopg.Connection, run_id: str) -> dict | None:
    if as_uuid(run_id) is None:
        return None
    row = conn.execute(RUN_SELECT + " WHERE r.id = %s", (run_id,)).fetchone()
    return run_to_dict(row) if row else None


def load_run_row(conn: psycopg.Connection, run_id: str, for_update: bool = False) -> dict | None:
    if as_uuid(run_id) is None:
        return None
    sql = RUN_SELECT + " WHERE r.id = %s" + (" FOR UPDATE OF r" if for_update else "")
    return conn.execute(sql, (run_id,)).fetchone()


def visible_run(conn: psycopg.Connection, actor: Actor, run_id: str) -> dict:
    """Analysts may only see published runs; unknown and unauthorised runs both return 404."""
    run = load_run(conn, run_id)
    if run is None:
        raise NotFound("Run not found")
    if actor.role == "analyst" and run["status"] != "published":
        raise NotFound("Run not found")
    return run


def create_import(
    conn: psycopg.Connection,
    actor: Actor,
    *,
    filename: str,
    label: str | None,
    schema_version: str | None,
    content_type: str | None,
    data: bytes,
) -> tuple[dict, bool]:
    settings = get_settings()
    fmt = preflight.sniff_format(filename, content_type, data)
    preflight.check_size(len(data), settings.max_upload_bytes)
    preflight.check_schema_version(schema_version)
    text = preflight.decode_text(data)
    checksum = sha256_bytes(data)
    fingerprint = sha256_hex(f"{checksum}|{schema_version}|{RULE_VERSION}")

    existing = conn.execute("SELECT id FROM import_run WHERE fingerprint = %s", (fingerprint,)).fetchone()
    if existing:
        audit.record(conn, actor_id=actor.id, action="import.replayed", target_type="run",
                     target_id=str(existing["id"]), rule_version=RULE_VERSION,
                     metadata={"checksum_sha256": checksum})
        return load_run(conn, str(existing["id"])), True

    run_id, source_id = uuid.uuid4(), uuid.uuid4()
    with conn.transaction():
        conn.execute(
            """
            INSERT INTO source_dataset (id, label, format, byte_size, checksum_sha256, schema_version,
                                        original_filename, raw_bytes, created_by)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (source_id, label or filename[:200], fmt, len(data), checksum, schema_version,
             filename[:200], data, actor.id),
        )
        conn.execute(
            """
            INSERT INTO import_run (id, source_id, fingerprint, status, rule_version)
            VALUES (%s, %s, %s, 'uploaded', %s)
            """,
            (run_id, source_id, fingerprint, RULE_VERSION),
        )
        audit.record(conn, actor_id=actor.id, action="run.created", target_type="run", target_id=str(run_id),
                     run_id=str(run_id), rule_version=RULE_VERSION,
                     metadata={"format": fmt, "byte_size": len(data), "checksum_sha256": checksum,
                               "schema_version": schema_version})

    process_run(conn, run_id, actor.id, text=text, fmt=fmt, schema_version=schema_version)
    return load_run(conn, str(run_id)), False


def _set_status(conn, run_id: uuid.UUID, status: str, actor_id: str, *, failure_code: str | None = None,
                totals: dict | None = None, finished: bool = False) -> None:
    conn.execute(
        """
        UPDATE import_run
        SET status = %s::run_status, failure_code = %s, totals = COALESCE(%s, totals)::jsonb,
            finished_at = CASE WHEN %s THEN now() ELSE finished_at END
        WHERE id = %s
        """,
        (status, failure_code, Jsonb(_totals_json(totals)) if totals else None, finished, run_id),
    )
    audit.record(conn, actor_id=actor_id, action="run.status_changed", target_type="run", target_id=str(run_id),
                 run_id=str(run_id), rule_version=RULE_VERSION, metadata={"status": status, "failure_code": failure_code})


def _mark_failed(conn, run_id: uuid.UUID, actor_id: str, code: str) -> None:
    with conn.transaction():
        _set_status(conn, run_id, "failed", actor_id, failure_code=code, finished=True)


def process_run(conn: psycopg.Connection, run_id: uuid.UUID, actor_id: str, *, text: str, fmt: str,
                schema_version: str) -> None:
    try:
        with conn.transaction():
            conn.execute("SELECT id FROM import_run WHERE id = %s FOR UPDATE", (run_id,))
            problems: list[preflight.SchemaProblem] = []
            records: list[R.Record] = []
            patients: dict[str, dict] = {}
            unknown_columns: list[str] = []
            if fmt == "csv":
                problems = preflight.preflight_csv(text)
                if not problems:
                    _, unknown_columns = preflight.csv_columns(text)
                    records = parse_csv(text)
            else:
                problems, document = preflight.preflight_json(text)
                if document.get("schema_version") != schema_version:
                    problems.append(preflight.SchemaProblem("schema_version", "MISMATCH",
                                                            "schema_version in the file differs from the declared one"))
                if not problems:
                    records, patients = parse_json(document)
                    conn.execute("UPDATE import_run SET patients_registry = %s WHERE id = %s", (Jsonb(patients), run_id))
            if problems:
                for problem in problems:
                    conn.execute(
                        """
                        INSERT INTO validation_finding (run_id, rule_id, rule_version, severity, field_path, message, details)
                        VALUES (%s, 'SCHEMA', %s, 'error', %s, %s, %s)
                        """,
                        (run_id, RULE_VERSION, problem.field, problem.message,
                         Jsonb({"preflight_rule": problem.rule})),
                    )
                _set_status(conn, run_id, "failed", actor_id, failure_code="INVALID_SCHEMA", finished=True)
                audit.record(conn, actor_id=actor_id, action="run.preflight_failed", target_type="run",
                             target_id=str(run_id), run_id=str(run_id), rule_version=RULE_VERSION,
                             metadata={"problems": [p.to_dict() for p in problems][:50]})
                return
            _set_status(conn, run_id, "preflight_passed", actor_id)
            _set_status(conn, run_id, "validating", actor_id)

            output = validate(records, patients, unknown_columns)
            record_ids: dict[int, str] = {}
            if records:
                conn.cursor().executemany(
                    """
                    INSERT INTO raw_record (id, run_id, row_number, record_type, payload, content_hash, disposition, normalized)
                    VALUES (%(id)s, %(run_id)s, %(row)s, %(type)s, %(payload)s, %(hash)s, %(disposition)s::record_disposition, %(normalized)s)
                    """,
                    [
                        {
                            "id": uuid.uuid4(), "run_id": run_id, "row": rec.row_number, "type": rec.record_type,
                            "payload": Jsonb({"fields": rec.fields, "unknown": rec.unknown}),
                            "hash": rec.content_hash,
                            "disposition": output.by_row[rec.row_number].disposition,
                            "normalized": Jsonb(output.by_row[rec.row_number].normalized),
                        }
                        for rec in records
                    ],
                )
                for row in conn.execute("SELECT id, row_number FROM raw_record WHERE run_id = %s", (run_id,)).fetchall():
                    record_ids[row["row_number"]] = str(row["id"])
                finding_rows = [
                    (run_id, record_ids[result.row_number], f.rule_id, RULE_VERSION, f.severity,
                     f.field_path, f.message, Jsonb(f.details))
                    for result in output.records
                    for f in result.findings
                ]
                if finding_rows:
                    conn.cursor().executemany(
                        """
                        INSERT INTO validation_finding (run_id, raw_record_id, rule_id, rule_version, severity, field_path, message, details)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        finding_rows,
                    )
            if output.dataset_findings:
                conn.cursor().executemany(
                    """
                    INSERT INTO validation_finding (run_id, rule_id, rule_version, severity, field_path, message, details)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    [(run_id, f.rule_id, RULE_VERSION, f.severity, f.field_path, f.message, Jsonb(f.details))
                     for f in output.dataset_findings],
                )
            status = "review_required" if output.totals["review_required"] else "ready_to_publish"
            _set_status(conn, run_id, status, actor_id, totals=output.totals, finished=True)
            audit.record(conn, actor_id=actor_id, action="run.processed", target_type="run", target_id=str(run_id),
                         run_id=str(run_id), rule_version=RULE_VERSION,
                         metadata={"status": status, "totals": {k: output.totals[k] for k in CONSERVED_KEYS},
                                   "exact_duplicates": output.totals["exact_duplicates"],
                                   "dataset_blocking_findings": output.totals["dataset_blocking_findings"]})
    except AppError as exc:
        log.warning("import %s failed: %s", run_id, exc.code)
        _mark_failed(conn, run_id, actor_id, exc.code)
    except Exception:  # noqa: BLE001 - the run must remain traceable
        log.exception("import %s failed unexpectedly", run_id)
        _mark_failed(conn, run_id, actor_id, "PROCESSING_ERROR")


# ------------------------------------------------------------------------------- queries
def list_runs(conn: psycopg.Connection, actor: Actor, *, status: str | None, source: str | None,
              created_from: datetime | None, created_to: datetime | None, limit: int, cursor: str | None) -> Page:
    clauses, params = [], []
    if actor.role == "analyst":
        clauses.append("r.status = 'published'")
    if status:
        clauses.append("r.status = %s::run_status")
        params.append(status)
    if source:
        clauses.append("s.format = %s::source_format")
        params.append(source)
    if created_from:
        clauses.append("r.started_at >= %s")
        params.append(created_from)
    if created_to:
        clauses.append("r.started_at <= %s")
        params.append(created_to)
    order = "ASC"
    if cursor:
        from app.common.pagination import decode_cursor

        parts = decode_cursor(cursor)
        order = "DESC" if parts.get("d") == "desc" else "ASC"
        cmp_op = "<" if order == "DESC" else ">"
        clauses.append(f"(r.started_at, r.id) {cmp_op} (%s, %s)")
        params.extend([parts["t"], parts["id"]])
    where = (" WHERE " + " AND ".join(f"({c})" for c in clauses)) if clauses else ""
    sql = RUN_SELECT + where + f" ORDER BY r.started_at {order}, r.id {order} LIMIT %s"
    params.append(limit + 1)
    rows = conn.execute(sql, params).fetchall()
    items = [run_to_dict(r) for r in rows]
    direction = "desc" if order == "DESC" else "asc"
    if len(items) > limit:
        last = items[limit - 1]
        return Page(items[:limit], encode_cursor(t=last["started_at"], id=last["id"], d=direction))
    return Page(items, None)


def list_findings(conn: psycopg.Connection, run_id: str | None, *, rule_id: str | None, severity: str | None,
                  record_type: str | None, disposition: str | None, row_number: int | None,
                  limit: int, cursor: str | None, sort: str = "row_number", order: str = "asc") -> Page:
    clauses, params = [], []
    if run_id:
        if as_uuid(run_id) is None:
            return Page([], None)
        clauses.append("f.run_id = %s")
        params.append(run_id)
    if rule_id:
        clauses.append("f.rule_id = %s")
        params.append(rule_id)
    if severity:
        clauses.append("f.severity = %s::finding_severity")
        params.append(severity)
    if record_type:
        clauses.append("rr.record_type = %s")
        params.append(record_type)
    if disposition:
        clauses.append("rr.disposition = %s::record_disposition")
        params.append(disposition)
    if row_number is not None:
        clauses.append("f.raw_record_id IS NOT NULL AND rr.row_number = %s")
        params.append(row_number)
    severity_rank = "CASE f.severity WHEN 'error' THEN 3 WHEN 'warning' THEN 2 ELSE 1 END"
    # dataset-level findings have no row; sort and key them after every record finding
    row_key = "COALESCE(rr.row_number, 2147483647)"
    sort_column = {"row_number": row_key, "severity": severity_rank, "rule_id": "f.rule_id", "created_at": "f.id"}[sort]
    direction = "DESC" if order == "desc" else "ASC"
    if cursor:
        from app.common.pagination import decode_cursor

        parts = decode_cursor(cursor)
        cmp_op = "<" if direction == "DESC" else ">"
        clauses.append(f"(f.id) {cmp_op} %s" if sort == "created_at" else f"({sort_column}, f.id) {cmp_op} (%s, %s)")
        if sort == "created_at":
            params.append(parts["id"])
        else:
            params.extend([parts["k"], parts["id"]])
    where = (" WHERE " + " AND ".join(f"({c})" for c in clauses)) if clauses else ""
    sql = f"""
        SELECT f.*, rr.row_number, rr.record_type, rr.disposition, rr.review_version, rr.payload, rr.normalized,
               (SELECT json_build_object('decision', d.decision::text, 'reason', d.reason, 'decided_at', d.decided_at,
                                          'actor', u.display_name)
                  FROM review_decision d JOIN app_user u ON u.id = d.actor_id WHERE d.raw_record_id = rr.id) AS decision
        FROM validation_finding f
        LEFT JOIN raw_record rr ON rr.id = f.raw_record_id
        {where}
        ORDER BY {sort_column} {direction}, f.id {direction}
        LIMIT %s
    """
    params.append(limit + 1)
    rows = conn.execute(sql, params).fetchall()
    items = [_finding_dict(r) for r in rows]
    if len(items) > limit:
        last_row = rows[limit - 1]
        key = {"error": 3, "warning": 2, "info": 1}[last_row["severity"]] if sort == "severity" else (
            last_row["rule_id"] if sort == "rule_id" else (last_row["row_number"] or 2147483647))
        return Page(items[:limit], encode_cursor(k=key, id=str(last_row["id"])))
    return Page(items, None)


def _finding_dict(row) -> dict:
    return {
        "id": str(row["id"]),
        "run_id": str(row["run_id"]),
        "row_number": row["row_number"],
        "record_type": row["record_type"],
        "rule_id": row["rule_id"],
        "rule_version": row["rule_version"],
        "severity": row["severity"],
        "field_path": row["field_path"],
        "message": row["message"],
        "details": dict(row["details"] or {}),
        "disposition": row["disposition"],
        "review_version": row["review_version"],
        "source": (row["payload"] or {}).get("fields") if row["payload"] else None,
        "unknown_columns": (row["payload"] or {}).get("unknown") if row["payload"] else None,
        "normalized": row["normalized"],
        "decision": row["decision"],
    }


def rule_counts(conn: psycopg.Connection, run_id: str) -> dict[str, dict[str, int]]:
    rows = conn.execute(
        "SELECT rule_id, severity, count(*) AS n FROM validation_finding WHERE run_id = %s GROUP BY rule_id, severity",
        (run_id,),
    ).fetchall()
    counts: dict[str, dict[str, int]] = {}
    for r in rows:
        counts.setdefault(r["rule_id"], {})[r["severity"]] = r["n"]
    return counts


def current_totals(conn: psycopg.Connection, run_id: str) -> dict:
    row = conn.execute("SELECT totals FROM import_run WHERE id = %s", (run_id,)).fetchone()
    return dict(row["totals"]) if row else {}


def recompute_dispositions(conn: psycopg.Connection, run_id: uuid.UUID) -> dict:
    """Recompute totals from raw_record dispositions (total conservation is checked by the DB)."""
    rows = conn.execute(
        "SELECT disposition, count(*) AS n, count(*) FILTER (WHERE EXISTS "
        "(SELECT 1 FROM validation_finding f WHERE f.raw_record_id = r.id AND f.rule_id = 'DQ-007')) AS dups "
        "FROM raw_record r WHERE run_id = %s GROUP BY disposition",
        (run_id,),
    ).fetchall()
    previous = conn.execute("SELECT totals FROM import_run WHERE id = %s", (run_id,)).fetchone()["totals"]
    totals = dict(previous)
    for key in ("valid", "quarantined", "review_required", "accepted_after_review", "rejected_after_review"):
        totals[key] = 0
    totals["exact_duplicates"] = 0
    for r in rows:
        totals[r["disposition"]] = r["n"]
        totals["exact_duplicates"] += r["dups"]
    totals["unique_rows"] = totals["raw"] - totals["exact_duplicates"]
    return totals


# ------------------------------------------------------------------------------- snapshots
def load_snapshot(conn: psycopg.Connection, snapshot_id: str) -> dict | None:
    if as_uuid(snapshot_id) is None:
        return None
    row = conn.execute(
        """
        SELECT p.*, u.username AS published_by_username, u.display_name AS published_by_display
        FROM published_snapshot p JOIN app_user u ON u.id = p.published_by WHERE p.id = %s
        """,
        (snapshot_id,),
    ).fetchone()
    if row is None:
        return None
    return {
        "id": str(row["id"]),
        "run_id": str(row["run_id"]),
        "version": row["version"],
        "rule_version": row["rule_version"],
        "output_hash": row["output_hash"],
        "resource_counts": dict(row["resource_counts"]),
        "published_at": _iso(row["published_at"]),
        "published_by": {"username": row["published_by_username"], "display_name": row["published_by_display"]},
        "links": {"bundle": f"/api/v1/fhir/Bundle?snapshot_id={row['id']}", "run": f"/api/v1/imports/{row['run_id']}"},
    }


def snapshot_for_run(conn: psycopg.Connection, run_id: str) -> dict | None:
    row = conn.execute("SELECT id FROM published_snapshot WHERE run_id = %s", (run_id,)).fetchone()
    return load_snapshot(conn, str(row["id"])) if row else None


def latest_published_snapshot(conn: psycopg.Connection) -> dict | None:
    row = conn.execute("SELECT id FROM published_snapshot ORDER BY version DESC LIMIT 1").fetchone()
    return load_snapshot(conn, str(row["id"])) if row else None


def list_snapshots(conn: psycopg.Connection, limit: int = 50) -> list[dict]:
    rows = conn.execute("SELECT id FROM published_snapshot ORDER BY version DESC LIMIT %s", (limit,)).fetchall()
    return [load_snapshot(conn, str(r["id"])) for r in rows]


def list_findings_by_ids(conn: psycopg.Connection, ids: list[str]) -> list[dict]:
    valid_ids = [str(as_uuid(i)) for i in ids if as_uuid(i) is not None]
    if not valid_ids:
        return []
    rows = conn.execute(
        """
        SELECT f.*, rr.row_number, rr.record_type, rr.disposition, rr.review_version, rr.payload, rr.normalized,
               (SELECT json_build_object('decision', d.decision::text, 'reason', d.reason, 'decided_at', d.decided_at,
                                          'actor', u.display_name)
                  FROM review_decision d JOIN app_user u ON u.id = d.actor_id WHERE d.raw_record_id = rr.id) AS decision
        FROM validation_finding f LEFT JOIN raw_record rr ON rr.id = f.raw_record_id
        WHERE f.id = ANY(%s)
        """,
        (valid_ids,),
    ).fetchall()
    return [_finding_dict(r) for r in rows]
