"""Review decisions and atomic publication (FR-12, NFR-03, NFR-08, ADR-009)."""
from __future__ import annotations

import json
import logging
import uuid
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from app import db
from app.audit import service as audit
from app.auth.sessions import Actor
from app.common.canonical import canonical_json, sha256_hex
from app.common.ids import as_uuid
from app.errors import AppError, InvalidStateTransition, NotFound
from app.fhir import mapper
from app.fhir.validator import validate_bundle
from app.imports import service as imports
from app.validation.lab_catalog import RULE_VERSION

log = logging.getLogger("medlattice.review")
PUBLISH_LOCK = "medlattice_publish"

REVIEWABLE = ("review_required",)


def _finding_detail(conn: psycopg.Connection, finding_id: str) -> dict | None:
    row = conn.execute(
        """
        SELECT f.id, f.rule_id, f.severity, f.run_id, rr.id AS record_id, rr.disposition, rr.review_version
        FROM validation_finding f JOIN raw_record rr ON rr.id = f.raw_record_id
        WHERE f.id = %s
        """,
        (finding_id,),
    ).fetchone()
    return dict(row) if row else None


def decide(conn: psycopg.Connection, actor: Actor, finding_id: str, *, decision: str, reason: str,
           expected_version: int) -> dict:
    if decision not in ("accept", "reject"):
        raise AppError("VALIDATION_ERROR", "decision must be accept or reject",
                       details=[{"field": "decision", "rule": "enum"}])
    if as_uuid(finding_id) is None:
        raise NotFound("Finding not found")
    with conn.transaction():
        row = conn.execute(
            """
            SELECT f.id, f.rule_id, f.severity, f.run_id, rr.id AS record_id, rr.disposition, rr.review_version,
                   rr.row_number
            FROM validation_finding f JOIN raw_record rr ON rr.id = f.raw_record_id
            WHERE f.id = %s FOR UPDATE OF rr
            """,
            (finding_id,),
        ).fetchone()
        if row is None:
            raise NotFound("Finding not found")
        if row["disposition"] not in REVIEWABLE:
            if row["disposition"] in ("accepted_after_review", "rejected_after_review"):
                raise AppError("REVIEW_CONFLICT", "This record already has a review decision",
                               details=[{"field": "disposition", "rule": "already_decided"}])
            raise AppError(
                "INVALID_STATE_TRANSITION",
                f"Records in disposition '{row['disposition']}' cannot be decided by review",
                details=[{"field": "disposition", "rule": "not_reviewable", "allowed": list(REVIEWABLE)}],
            )
        if expected_version != row["review_version"]:
            raise AppError("REVIEW_CONFLICT", "The record changed since it was loaded; reload and retry",
                           details=[{"field": "expected_version", "rule": "stale_version",
                                     "current": row["review_version"]}])
        new_disposition = "accepted_after_review" if decision == "accept" else "rejected_after_review"
        updated = conn.execute(
            "UPDATE raw_record SET disposition = %s::record_disposition, review_version = review_version + 1 "
            "WHERE id = %s AND review_version = %s RETURNING id",
            (new_disposition, row["record_id"], expected_version),
        ).fetchone()
        if updated is None:
            raise AppError("REVIEW_CONFLICT", "The record changed concurrently; reload and retry")
        conn.execute(
            """
            INSERT INTO review_decision (raw_record_id, finding_id, actor_id, decision, reason)
            VALUES (%s, %s, %s, %s::review_decision_kind, %s)
            """,
            (row["record_id"], finding_id, actor.id, decision, reason.strip()),
        )
        audit.record(conn, actor_id=actor.id, action="review.decided", target_type="raw_record",
                     target_id=str(row["record_id"]), run_id=str(row["run_id"]), rule_version=RULE_VERSION,
                     metadata={"finding_id": finding_id, "rule_id": row["rule_id"], "row_number": row["row_number"],
                               "decision": decision, "review_version": expected_version + 1})
        superseded = _supersede_earlier_duplicate(conn, actor, row, reason) if decision == "accept" else None
        if superseded:
            audit.record(conn, actor_id=actor.id, action="review.superseded", target_type="raw_record",
                         target_id=str(superseded), run_id=str(row["run_id"]), rule_version=RULE_VERSION,
                         metadata={"superseded_by_row": row["row_number"], "rule_id": "DQ-002"})
        _refresh_run_status(conn, row["run_id"], actor.id)
    return {"finding_id": finding_id, "raw_record_id": str(row["record_id"]), "decision": decision,
            "reason": reason.strip(), "disposition": new_disposition, "review_version": expected_version + 1,
            "actor": actor.to_public()}


def _supersede_earlier_duplicate(conn: psycopg.Connection, actor: Actor, row: dict, reason: str) -> uuid.UUID | None:
    """Accepting an ambiguous duplicate (DQ-002) means the reviewed row supersedes the earlier
    occurrence of the same identity, so the published set keeps one observation per identity."""
    detail = conn.execute("SELECT details FROM validation_finding WHERE id = %s", (row["id"],)).fetchone()
    first_row = (detail["details"] or {}).get("first_row") if row["rule_id"] == "DQ-002" else None
    if first_row is None:
        return None
    earlier = conn.execute(
        "SELECT id, disposition FROM raw_record WHERE run_id = %s AND row_number = %s FOR UPDATE",
        (row["run_id"], first_row),
    ).fetchone()
    if earlier is None or earlier["disposition"] != "valid":
        return None
    conn.execute(
        "UPDATE raw_record SET disposition = 'rejected_after_review', review_version = review_version + 1 WHERE id = %s",
        (earlier["id"],),
    )
    conn.execute(
        """
        INSERT INTO review_decision (raw_record_id, finding_id, actor_id, decision, reason)
        VALUES (%s, %s, %s, 'reject', %s)
        """,
        (earlier["id"], row["id"], actor.id, f"Superseded by accepted row {row['row_number']}: {reason.strip()}"[:500]),
    )
    return earlier["id"]


def _refresh_run_status(conn: psycopg.Connection, run_id: uuid.UUID, actor_id: str) -> dict:
    totals = imports.recompute_dispositions(conn, run_id)
    pending = totals["review_required"]
    status_row = conn.execute("SELECT status FROM import_run WHERE id = %s FOR UPDATE", (run_id,)).fetchone()
    status = status_row["status"]
    if status == "review_required" and pending == 0:
        conn.execute("UPDATE import_run SET status = 'ready_to_publish', totals = %s WHERE id = %s",
                     (Jsonb(totals), run_id))
        audit.record(conn, actor_id=actor_id, action="run.status_changed", target_type="run", target_id=str(run_id),
                     run_id=str(run_id), rule_version=RULE_VERSION,
                     metadata={"status": "ready_to_publish", "reason": "all review records decided"})
    else:
        conn.execute("UPDATE import_run SET totals = %s WHERE id = %s", (Jsonb(totals), run_id))
    return totals


# ------------------------------------------------------------------------------- publication
def publish(conn: psycopg.Connection, actor: Actor, run_id: str) -> dict:
    """Publish the accepted set of a ready run.

    Stage A computes the normalized plan purely from the accepted raw records; stage B builds
    and validates the FHIR bundle and its deterministic hash; stage C inserts everything in
    foreign-key order inside the caller's transaction (ADR-009).
    """
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (PUBLISH_LOCK,))
        row = imports.load_run_row(conn, run_id, for_update=True)
        if row is None:
            raise NotFound("Run not found")
        status = row["status"]
        if status == "published":
            raise InvalidStateTransition("published", [])
        if status == "review_required":
            pending = conn.execute(
                "SELECT count(*) AS n FROM raw_record WHERE run_id = %s AND disposition = 'review_required'", (run_id,)
            ).fetchone()["n"]
            raise AppError("REVIEW_PENDING", f"{pending} record(s) still require a review decision",
                           details=[{"field": "status", "rule": "review_pending", "pending": pending}])
        if status != "ready_to_publish":
            raise InvalidStateTransition(status, ["ready_to_publish"])

        records = conn.execute(
            """
            SELECT id, row_number, record_type, normalized FROM raw_record
            WHERE run_id = %s AND disposition IN ('valid', 'accepted_after_review') ORDER BY row_number
            """,
            (run_id,),
        ).fetchall()
        blocking = conn.execute(
            """
            SELECT count(*) AS n FROM validation_finding f JOIN raw_record r ON r.id = f.raw_record_id
            WHERE r.run_id = %s AND f.severity = 'error' AND r.disposition IN ('valid', 'accepted_after_review')
            """,
            (run_id,),
        ).fetchone()["n"]
        if blocking:  # defence in depth: impossible by construction (ADR-006)
            raise AppError("INTERNAL_ERROR", "Publication blocked by an integrity invariant")
        observations = [r for r in records if r["record_type"] == "observation"]
        if not observations:
            raise AppError("NOTHING_TO_PUBLISH", "The run has no publishable observations")

        # ---- stage A: normalized plan
        registry = row["patients_registry"] or {}
        patients: dict[str, dict] = {}
        for rec in observations:
            key = rec["normalized"]["synthetic_patient_key"]
            if key not in patients:
                info = registry.get(key, {})
                patients[key] = {
                    "display_name": info.get("display_name") or f"Synthetic Person {key[len('SYN-P'):].lstrip('P')}",
                    "gender": info.get("gender") or "unknown",
                    "source": rec["id"],
                }
        observation_rows = [(rec, rec["normalized"]) for rec in observations]
        recorded_by_key = {(n["synthetic_patient_key"], n["observation_id"]): n["recorded_at"] for _, n in observation_rows}
        groups: dict[str, dict] = {}
        for _, norm in observation_rows:
            if norm.get("report_id"):
                group = groups.setdefault(norm["report_id"], {"patient_key": norm["synthetic_patient_key"],
                                                              "effective": norm["report_effective_date"],
                                                              "members": [], "source": None})
                group["members"].append((norm["synthetic_patient_key"], norm["observation_id"]))
        report_specs: list[dict] = [
            {"report_id": rid, "patient_key": g["patient_key"], "effective": g["effective"], "members": g["members"], "source": g["source"]}
            for rid, g in groups.items()
        ]
        for rec in records:
            if rec["record_type"] != "report":
                continue
            norm = rec["normalized"]
            members = [(norm["synthetic_patient_key"], m) for m in norm["observation_ids"]
                       if (norm["synthetic_patient_key"], m) in recorded_by_key]
            if members:
                report_specs.append({"report_id": norm["report_id"], "patient_key": norm["synthetic_patient_key"],
                                     "effective": norm["report_effective_date"], "members": members, "source": rec["id"]})
        for spec in report_specs:  # the first member's record is the provenance anchor of implicit groups
            if spec["source"] is None:
                spec["source"] = next(rec["id"] for rec, n in observation_rows if (n["synthetic_patient_key"], n["observation_id"]) == spec["members"][0])

        # ---- stage B: FHIR bundle (deterministic order) and hash
        snapshot_id = uuid.uuid4()
        published_at = conn.execute("SELECT now() AS now").fetchone()["now"]
        published_iso = _iso(published_at)
        resources: list[dict] = [
            mapper.patient_resource(k, v["display_name"], v["gender"], str(snapshot_id), published_iso)
            for k, v in sorted(patients.items())
        ]
        for _, norm in observation_rows:
            resources.append(mapper.observation_resource(norm, norm["synthetic_patient_key"], str(snapshot_id), published_iso))
        for spec in report_specs:
            issued = max(recorded_by_key[m] for m in spec["members"])
            refs = [mapper.resource_id("Observation", pk, oid) for pk, oid in spec["members"]]
            resources.append(mapper.report_resource(spec["report_id"], spec["patient_key"], spec["effective"], issued, refs,
                                                    str(snapshot_id), published_iso))
        validate_bundle(resources)
        # The export hash covers resource content; meta carries the snapshot id and publication
        # time, which legitimately differ between publications of identical input (FR-18).
        output_hash = sha256_hex("\n".join(canonical_json(_without_meta(r)) for r in resources))
        counts = {t: sum(1 for r in resources if r["resourceType"] == t) for t in ("Patient", "Observation", "DiagnosticReport")}
        version = conn.execute("SELECT coalesce(max(version), 0) + 1 AS v FROM published_snapshot").fetchone()["v"]

        # ---- stage C: inserts in foreign-key order
        conn.execute(
            """
            INSERT INTO published_snapshot (id, run_id, version, rule_version, output_hash, resource_counts, published_by, published_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (snapshot_id, run_id, version, RULE_VERSION, output_hash, Jsonb(counts), actor.id, published_at),
        )
        patient_ids = {}
        for key, info in patients.items():
            pid = uuid.uuid4()
            conn.execute(
                """
                INSERT INTO patient (id, snapshot_id, synthetic_patient_key, idempotency_key, source_run_id, display_name, gender)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (pid, snapshot_id, key, f"patient:{snapshot_id}:{key}", run_id, info["display_name"], info["gender"]),
            )
            patient_ids[key] = pid
        observation_ids: dict[tuple[str, str], uuid.UUID] = {}
        for rec, norm in observation_rows:
            oid = uuid.uuid4()
            key = norm["synthetic_patient_key"]
            conn.execute(
                """
                INSERT INTO observation (id, snapshot_id, patient_id, observation_key, test_code, value, unit, observed_at,
                    recorded_at, result_status, data_absent_reason, source_record_id, idempotency_key)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (oid, snapshot_id, patient_ids[key], norm["observation_id"], norm["test_code"], norm["value"], norm["unit"],
                 norm["observed_at"], norm["recorded_at"], norm["result_status"], norm["data_absent_reason"], rec["id"],
                 f"observation:{snapshot_id}:{key}:{norm['observation_id']}"),
            )
            observation_ids[(key, norm["observation_id"])] = oid
        for spec in report_specs:
            rid = uuid.uuid4()
            conn.execute(
                """
                INSERT INTO diagnostic_report (id, snapshot_id, patient_id, report_key, effective_at, source_record_id, idempotency_key)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (rid, snapshot_id, patient_ids[spec["patient_key"]], spec["report_id"], spec["effective"], spec["source"],
                 f"report:{snapshot_id}:{spec['report_id']}"),
            )
            conn.cursor().executemany("INSERT INTO report_observation (report_id, observation_id) VALUES (%s, %s)",
                                      [(rid, observation_ids[m]) for m in spec["members"]])
        source_of: dict[str, uuid.UUID] = {mapper.resource_id("Patient", k): v["source"] for k, v in patients.items()}
        for rec, norm in observation_rows:
            source_of[mapper.resource_id("Observation", norm["synthetic_patient_key"], norm["observation_id"])] = rec["id"]
        for spec in report_specs:
            source_of[mapper.resource_id("DiagnosticReport", spec["report_id"])] = spec["source"]
        conn.cursor().executemany(
            """
            INSERT INTO fhir_resource (snapshot_id, resource_type, synthetic_resource_id, canonical_json, content_hash, source_record_id, sequence)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            [
                (snapshot_id, res["resourceType"], res["id"], canonical_json(res), sha256_hex(canonical_json(res)),
                 source_of[res["id"]], i)
                for i, res in enumerate(resources, start=1)
            ],
        )
        conn.execute("UPDATE import_run SET status = 'published', finished_at = now() WHERE id = %s", (run_id,))
        audit.record(conn, actor_id=actor.id, action="run.status_changed", target_type="run", target_id=run_id,
                     run_id=run_id, rule_version=RULE_VERSION, metadata={"status": "published"})
        audit.record(conn, actor_id=actor.id, action="run.published", target_type="snapshot", target_id=str(snapshot_id),
                     run_id=run_id, rule_version=RULE_VERSION,
                     metadata={"version": version, "output_hash": output_hash, "resource_counts": counts})
    return imports.load_snapshot(conn, str(snapshot_id))


def _without_meta(resource: dict) -> dict:
    return {k: v for k, v in resource.items() if k != "meta"}


def _iso(value) -> str:
    from datetime import timezone

    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
