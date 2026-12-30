"""Quality analytics with explicit denominators (FR-20 … FR-23).

Metric definitions (Stage 04):
- Completeness  = populated required fields / eligible required fields
- Validity      = records without a blocking (error) finding / processed records
- Exact-dup rate= confirmed exact duplicates / processed records
- Quarantine rate = quarantined records / processed records
- Review rate   = records sent to review (decided or pending) / processed records
Pandas is used for the per-record completeness matrix and per-test breakdowns.
"""
from __future__ import annotations

import csv
import io
import json
from typing import Any

import pandas as pd
import psycopg

from app.errors import AppError, NotFound
from app.imports import service as imports

REQUIRED_SLOTS = ("synthetic_patient_key", "observation_id", "test_code", "observed_at", "recorded_at", "value_or_reason")


def neutralize_cell(value: Any) -> str:
    """Prefix spreadsheet formula-leading strings so exported CSV cells cannot execute (Stage 07)."""
    text = "" if value is None else str(value)
    if text[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def _rows(conn: psycopg.Connection, run_id: str) -> list[dict]:
    return conn.execute(
        """
        SELECT rr.row_number, rr.record_type, rr.disposition::text AS disposition, rr.normalized, rr.payload,
               (SELECT count(*) FROM validation_finding f WHERE f.raw_record_id = rr.id AND f.severity = 'error') AS errors,
               (SELECT count(*) FROM validation_finding f WHERE f.raw_record_id = rr.id AND f.severity = 'warning') AS warnings,
               (SELECT count(*) FROM validation_finding f WHERE f.raw_record_id = rr.id AND f.rule_id = 'DQ-007') AS is_duplicate
        FROM raw_record rr WHERE rr.run_id = %s ORDER BY rr.row_number
        """,
        (run_id,),
    ).fetchall()


def compute_metrics(conn: psycopg.Connection, run: dict) -> dict:
    rows = _rows(conn, run["id"])
    totals = run["totals"]
    raw = totals.get("raw", 0)
    observations = [r for r in rows if r["record_type"] == "observation"]

    # completeness matrix over required slots (observations only)
    populated = eligible = 0
    field_populated = {slot: 0 for slot in REQUIRED_SLOTS + ("unit",)}
    for r in observations:
        norm = r["normalized"] or {}
        has_value = norm.get("value") is not None
        slots = {
            "synthetic_patient_key": bool(norm.get("synthetic_patient_key")),
            "observation_id": bool(norm.get("observation_id")),
            "test_code": bool(norm.get("test_code")),
            "observed_at": bool(norm.get("observed_at")),
            "recorded_at": bool(norm.get("recorded_at")),
            "value_or_reason": has_value or bool(norm.get("data_absent_reason")),
        }
        for slot, ok in slots.items():
            eligible += 1
            populated += ok
            field_populated[slot] += ok
        if has_value:
            eligible += 1
            populated += bool(norm.get("unit"))
            field_populated["unit"] += bool(norm.get("unit"))

    def rate(numerator: int, denominator: int) -> float | None:
        return round(numerator / denominator, 6) if denominator else None

    quarantined = totals.get("quarantined", 0)
    decided = totals.get("accepted_after_review", 0) + totals.get("rejected_after_review", 0)
    review_total = decided + totals.get("review_required", 0)
    metrics = {
        "completeness": {"value": rate(populated, eligible), "numerator": populated, "denominator": eligible,
                         "definition": "populated required fields / eligible required fields (observation records)"},
        "validity": {"value": rate(raw - quarantined, raw), "numerator": raw - quarantined, "denominator": raw,
                     "definition": "records without a blocking (error) finding / processed records"},
        "exact_duplicate_rate": {"value": rate(totals.get("exact_duplicates", 0), raw),
                                 "numerator": totals.get("exact_duplicates", 0), "denominator": raw,
                                 "definition": "confirmed exact duplicate records / processed records"},
        "quarantine_rate": {"value": rate(quarantined, raw), "numerator": quarantined, "denominator": raw,
                            "definition": "quarantined records / processed records"},
        "review_rate": {"value": rate(review_total, raw), "numerator": review_total, "denominator": raw,
                        "definition": "records sent to review (decided or pending) / processed records"},
        "acceptance_rate": {"value": rate(totals.get("valid", 0) + totals.get("accepted_after_review", 0), raw),
                            "numerator": totals.get("valid", 0) + totals.get("accepted_after_review", 0), "denominator": raw,
                            "definition": "publishable records (valid + accepted after review) / processed records"},
        "field_completeness": {
            slot: {"value": rate(field_populated[slot], len(observations)), "numerator": field_populated[slot],
                   "denominator": len(observations)}
            for slot in field_populated
        },
        "denominators": {"processed_records": raw, "unique_rows": totals.get("unique_rows", 0),
                         "observations": totals.get("observations", 0), "reports": totals.get("reports", 0),
                         "missing_data_note": "Records quarantined for missing required fields are counted in the denominator."},
    }

    # per-rule summary
    rule_rows = conn.execute(
        """
        SELECT rule_id, severity::text AS severity, count(*) AS findings,
               count(DISTINCT raw_record_id) AS records
        FROM validation_finding WHERE run_id = %s GROUP BY rule_id, severity ORDER BY rule_id, severity
        """,
        (run["id"],),
    ).fetchall()
    metrics["rule_summary"] = [
        {"rule_id": r["rule_id"], "severity": r["severity"], "findings": r["findings"], "records": r["records"]} for r in rule_rows
    ]

    # per-test / unit breakdown of publishable observations via pandas
    frame = pd.DataFrame(
        [
            {"test_code": (r["normalized"] or {}).get("test_code"), "unit": (r["normalized"] or {}).get("unit"),
             "disposition": r["disposition"], "has_value": (r["normalized"] or {}).get("value") is not None}
            for r in observations
        ],
        columns=["test_code", "unit", "disposition", "has_value"],
    )
    publishable = frame[frame["disposition"].isin(["valid", "accepted_after_review"])] if not frame.empty else frame
    breakdown: list[dict] = []
    if not publishable.empty:
        grouped = publishable.groupby(["test_code", "unit"], dropna=False).agg(
            records=("disposition", "size"), with_value=("has_value", "sum")
        ).reset_index()
        for g in grouped.itertuples(index=False):
            breakdown.append({"test_code": g.test_code, "unit": None if pd.isna(g.unit) else g.unit, "records": int(g.records),
                              "with_value": int(g.with_value), "absent": int(g.records - g.with_value)})
    metrics["test_unit_breakdown"] = breakdown
    metrics["dispositions"] = {key: totals.get(key, 0) for key in
                               ("valid", "quarantined", "review_required", "accepted_after_review", "rejected_after_review")}
    return metrics


def _safe_metrics(metrics: dict) -> dict:
    return json.loads(json.dumps(metrics, default=str))


def quality_report(conn: psycopg.Connection, run: dict) -> dict:
    metrics = _safe_metrics(compute_metrics(conn, run))
    findings = conn.execute(
        """
        SELECT f.rule_id, f.severity::text AS severity, f.field_path, f.message, rr.row_number, rr.disposition::text AS disposition
        FROM validation_finding f LEFT JOIN raw_record rr ON rr.id = f.raw_record_id
        WHERE f.run_id = %s ORDER BY rr.row_number NULLS LAST, f.rule_id
        """,
        (run["id"],),
    ).fetchall()
    return {
        "report": "MedLattice data-quality report (synthetic demonstration data)",
        "dataset": {"run_id": run["id"], "label": run["label"], "format": run["format"], "original_filename": run["original_filename"]},
        "provenance": {"source_sha256": run["checksum_sha256"], "byte_size": run["byte_size"], "schema_version": run["schema_version"],
                       "rule_version": run["rule_version"], "status": run["status"], "snapshot_id": run["snapshot_id"]},
        "totals": run["totals"],
        "metrics": metrics,
        "findings": [
            {"row_number": f["row_number"], "rule_id": f["rule_id"], "severity": f["severity"], "field_path": f["field_path"],
             "message": f["message"], "disposition": f["disposition"]}
            for f in findings
        ],
        "redaction_policy": "Aggregate counts and finding messages only; no raw record values are included. "
                            "Spreadsheet-leading characters are neutralised in the CSV export.",
        "notice": "All records are synthetic. These figures are not epidemiological or clinical evidence.",
    }


def quality_report_csv(report: dict) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["section", "metric", "value", "numerator", "denominator", "definition"])
    for key, metric in report["metrics"].items():
        if key in ("rule_summary", "test_unit_breakdown", "dispositions", "denominators", "field_completeness"):
            continue
        writer.writerow(["metric", key, metric["value"], metric["numerator"], metric["denominator"], neutralize_cell(metric["definition"])])
    for slot, metric in report["metrics"]["field_completeness"].items():
        writer.writerow(["field_completeness", slot, metric["value"], metric["numerator"], metric["denominator"], ""])
    for key, value in report["totals"].items():
        writer.writerow(["total", key, value, "", "", ""])
    for key, value in report["metrics"]["dispositions"].items():
        writer.writerow(["disposition", key, value, "", "", ""])
    for rule in report["metrics"]["rule_summary"]:
        writer.writerow(["rule", rule["rule_id"], rule["findings"], rule["records"], "", rule["severity"]])
    for row in report["metrics"]["test_unit_breakdown"]:
        writer.writerow(["test_unit", neutralize_cell(row["test_code"]), neutralize_cell(row["unit"]), row["records"], row["with_value"], ""])
    for key, value in report["provenance"].items():
        writer.writerow(["provenance", key, neutralize_cell(value), "", "", ""])
    writer.writerow(["section", "row_number", "rule_id", "severity", "field_path", "message"])
    for finding in report["findings"]:
        writer.writerow(["finding", finding["row_number"] if finding["row_number"] is not None else "",
                         finding["rule_id"], finding["severity"], neutralize_cell(finding["field_path"]),
                         neutralize_cell(finding["message"])])
    return buffer.getvalue()


def overview(conn: psycopg.Connection, *, role: str, source: str | None, record_type: str | None,
             created_from, created_to) -> dict:
    """Cross-run totals for the Overview screen. Analysts only see published runs."""
    clauses, params = [], []
    if role == "analyst":
        clauses.append("r.status = 'published'")
    if source:
        clauses.append("s.format = %s::source_format")
        params.append(source)
    if created_from:
        clauses.append("r.started_at >= %s")
        params.append(created_from)
    if created_to:
        clauses.append("r.started_at <= %s")
        params.append(created_to)
    where = (" WHERE " + " AND ".join(f"({c})" for c in clauses)) if clauses else ""
    rows = conn.execute(
        f"SELECT r.status::text AS status, r.totals FROM import_run r JOIN source_dataset s ON s.id = r.source_id{where}",
        params,
    ).fetchall()
    keys = ("raw", "valid", "quarantined", "review_required", "accepted_after_review", "rejected_after_review", "exact_duplicates", "unique_rows")
    totals = {k: 0 for k in keys}
    status_counts: dict[str, int] = {}
    for r in rows:
        status_counts[r["status"]] = status_counts.get(r["status"], 0) + 1
        for k in keys:
            totals[k] += int((r["totals"] or {}).get(k, 0) or 0)
    recent = conn.execute(
        f"""
        SELECT r.id, r.status::text AS status, r.started_at, r.finished_at, r.failure_code, s.label, s.format::text AS format
        FROM import_run r JOIN source_dataset s ON s.id = r.source_id{where}
        ORDER BY r.started_at DESC LIMIT 8
        """,
        params,
    ).fetchall()
    return {
        "runs": len(rows),
        "status_counts": status_counts,
        "totals": totals,
        "published_snapshots": sum(1 for r in rows if r["status"] == "published"),
        "recent_runs": [
            {"id": str(r["id"]), "status": r["status"], "started_at": imports._iso(r["started_at"]),
             "finished_at": imports._iso(r["finished_at"]), "failure_code": r["failure_code"], "label": r["label"],
             "format": r["format"]}
            for r in recent
        ],
        "scope": "published" if role == "analyst" else "all",
        "record_type_filter": record_type,
        "notice": "Synthetic demonstration data; totals reconcile to processed rows.",
    }


def run_metrics(conn: psycopg.Connection, run: dict) -> dict:
    return {"run_id": run["id"], "status": run["status"], "rule_version": run["rule_version"],
            "snapshot_id": run["snapshot_id"], **_safe_metrics(compute_metrics(conn, run))}
