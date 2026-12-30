"""FHIR R4 subset reads: resources, collection bundles, provenance and canonical export (FR-15 … FR-18)."""
from __future__ import annotations

import json
import re
import uuid

import psycopg

from app.common.canonical import canonical_json, sha256_hex
from app.common.ids import as_uuid
from app.common.pagination import Page, encode_cursor
from app.errors import NotFound
from app.imports import service as imports
from app.review.service import _without_meta

RESOURCE_TYPES = ("Patient", "Observation", "DiagnosticReport")
RESOURCE_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9\-\.]{0,63}$")


def _resource_row(conn: psycopg.Connection, resource_type: str, resource_id: str, snapshot_id: str | None) -> dict | None:
    if resource_type not in RESOURCE_TYPES or not RESOURCE_ID_RE.match(resource_id):
        return None
    if snapshot_id and as_uuid(snapshot_id) is None:
        return None
    if snapshot_id:
        row = conn.execute(
            """
            SELECT f.*, rr.row_number, p.run_id, p.id AS snapshot_id, p.version FROM fhir_resource f
            JOIN published_snapshot p ON p.id = f.snapshot_id LEFT JOIN raw_record rr ON rr.id = f.source_record_id
            WHERE f.snapshot_id = %s AND f.resource_type = %s AND f.synthetic_resource_id = %s
            """,
            (snapshot_id, resource_type, resource_id),
        ).fetchone()
    else:
        row = conn.execute(
            """
            SELECT f.*, rr.row_number, p.run_id, p.id AS snapshot_id, p.version FROM fhir_resource f
            JOIN published_snapshot p ON p.id = f.snapshot_id LEFT JOIN raw_record rr ON rr.id = f.source_record_id
            WHERE f.resource_type = %s AND f.synthetic_resource_id = %s ORDER BY p.version DESC LIMIT 1
            """,
            (resource_type, resource_id),
        ).fetchone()
    return dict(row) if row else None


def read_resource(conn: psycopg.Connection, resource_type: str, resource_id: str, snapshot_id: str | None) -> dict:
    row = _resource_row(conn, resource_type, resource_id, snapshot_id)
    if row is None:
        raise NotFound(f"{resource_type}/{resource_id} is not available in a published snapshot")
    return {
        "resource": json.loads(row["canonical_json"]),
        "provenance": {
            "snapshot_id": str(row["snapshot_id"]),
            "snapshot_version": row["version"],
            "run_id": str(row["run_id"]),
            "source_record_id": str(row["source_record_id"]) if row["source_record_id"] else None,
            "source_row_number": row["row_number"],
            "content_hash": row["content_hash"],
            "canonical_json": row["canonical_json"],
        },
    }


def list_resources(conn: psycopg.Connection, snapshot_id: str | None, resource_type: str | None,
                   limit: int, cursor: str | None) -> Page:
    clauses, params = [], []
    if snapshot_id and as_uuid(snapshot_id) is None:
        return Page([], None)
    if snapshot_id:
        clauses.append("f.snapshot_id = %s")
        params.append(snapshot_id)
    else:
        clauses.append("f.snapshot_id = (SELECT id FROM published_snapshot ORDER BY version DESC LIMIT 1)")
    if resource_type:
        clauses.append("f.resource_type = %s")
        params.append(resource_type)
    if cursor:
        from app.common.pagination import decode_cursor

        parts = decode_cursor(cursor)
        clauses.append("(f.snapshot_id, f.sequence) > (%s, %s)")
        params.extend([parts["s"], parts["q"]])
    where = " WHERE " + " AND ".join(f"({c})" for c in clauses)
    rows = conn.execute(
        f"""
        SELECT f.resource_type, f.synthetic_resource_id, f.content_hash, f.sequence, f.snapshot_id,
               rr.row_number, p.run_id, p.version
        FROM fhir_resource f JOIN published_snapshot p ON p.id = f.snapshot_id
        LEFT JOIN raw_record rr ON rr.id = f.source_record_id
        {where} ORDER BY f.snapshot_id, f.sequence LIMIT %s
        """,
        (*params, limit + 1),
    ).fetchall()
    items = [
        {
            "resource_type": r["resource_type"], "id": r["synthetic_resource_id"], "content_hash": r["content_hash"],
            "sequence": r["sequence"], "snapshot_id": str(r["snapshot_id"]), "snapshot_version": r["version"],
            "run_id": str(r["run_id"]), "source_row_number": r["row_number"],
            "link": f"/api/v1/fhir/{r['resource_type']}/{r['synthetic_resource_id']}?snapshot_id={r['snapshot_id']}",
        }
        for r in rows
    ]
    next_cursor = None
    if len(items) > limit:
        last = rows[limit - 1]
        items = items[:limit]
        next_cursor = encode_cursor(s=str(last["snapshot_id"]), q=last["sequence"])
    return Page(items, next_cursor)


def bundle(conn: psycopg.Connection, snapshot_id: str, resource_type: str | None, limit: int, cursor: str | None,
           base_path: str) -> dict:
    """A FHIR Bundle of type collection: a read-only paged export of supported resources."""
    snapshot = imports.load_snapshot(conn, snapshot_id)
    if snapshot is None:
        raise NotFound("Snapshot not found")
    if resource_type and resource_type not in RESOURCE_TYPES:
        raise NotFound("Unsupported resource type")
    clauses, params = ["f.snapshot_id = %s"], [snapshot_id]
    if resource_type:
        clauses.append("f.resource_type = %s")
        params.append(resource_type)
    if cursor:
        from app.common.pagination import decode_cursor

        parts = decode_cursor(cursor)
        clauses.append("f.sequence > %s")
        params.append(parts["q"])
    rows = conn.execute(
        f"""
        SELECT f.resource_type, f.synthetic_resource_id, f.canonical_json, f.sequence FROM fhir_resource f
        WHERE {" AND ".join(f"({c})" for c in clauses)} ORDER BY f.sequence LIMIT %s
        """,
        (*params, limit + 1),
    ).fetchall()
    next_cursor = None
    if len(rows) > limit:
        rows = rows[:limit]
        next_cursor = encode_cursor(q=rows[-1]["sequence"])
    entries = [
        {
            "fullUrl": f"urn:uuid:{uuid.uuid5(uuid.NAMESPACE_URL, snapshot_id + '/' + r['resource_type'] + '/' + r['synthetic_resource_id'])}",
            "resource": json.loads(r["canonical_json"]),
        }
        for r in rows
    ]
    links = [{"relation": "self", "url": f"{base_path}/fhir/Bundle?snapshot_id={snapshot_id}"}]
    if next_cursor:
        links.append({"relation": "next", "url": f"{base_path}/fhir/Bundle?snapshot_id={snapshot_id}&limit={limit}&cursor={next_cursor}"})
    return {
        "resourceType": "Bundle",
        "type": "collection",
        "id": f"bundle-{snapshot_id}",
        "timestamp": snapshot["published_at"],
        "link": links,
        "entry": entries,
    }


def canonical_export(conn: psycopg.Connection, run_id: str) -> dict:
    """Resources of a run's snapshot with meta removed, in canonical form; sha256 == snapshot.output_hash."""
    snapshot = imports.snapshot_for_run(conn, run_id)
    if snapshot is None:
        raise NotFound("Run has no published snapshot")
    rows = conn.execute(
        "SELECT canonical_json FROM fhir_resource WHERE snapshot_id = %s ORDER BY sequence", (snapshot["id"],)
    ).fetchall()
    resources = [_without_meta(json.loads(r["canonical_json"])) for r in rows]
    digest = sha256_hex("\n".join(canonical_json(r) for r in resources))
    return {
        "run_id": run_id,
        "snapshot_id": snapshot["id"],
        "rule_version": snapshot["rule_version"],
        "resource_counts": snapshot["resource_counts"],
        "canonical_resources": resources,
        "export_sha256": digest,
        "matches_snapshot_output_hash": digest == snapshot["output_hash"],
    }


def capabilities() -> dict:
    return {
        "fhir_version": "4.0.1",
        "supported_resources": list(RESOURCE_TYPES),
        "operations": ["read", "collection bundle export (paged)"],
        "code_systems": {
            "synthetic_lab_codes": "http://medlattice.example/fhir/synthetic-lab-codes",
            "synthetic_patient_keys": "http://medlattice.example/fhir/synthetic-patient-keys",
            "ucum_units": "http://unitsofmeasure.org",
            "data_absent_reason": "http://terminology.hl7.org/CodeSystem/data-absent-reason",
        },
        "validation": "Bounded structural checks for the subset only (required elements, primitive types, local references).",
        "not_supported": [
            "FHIR search or history", "create, update or delete", "SMART on FHIR", "terminology validation",
            "profiles, extensions or invariants", "CapabilityStatement conformance claim", "any clinical interoperability accreditation",
        ],
        "data_notice": "All resources are synthetic demonstration records.",
    }
