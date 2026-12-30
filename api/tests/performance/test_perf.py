"""Performance gate: 10 000 synthetic rows within 60 seconds, repeated at least 3 times (PERF-10K).

Environment, repeat count and percentiles are written to docs/evidence/performance.json.
Timings depend on hardware; they are reported, never assumed.
"""
from __future__ import annotations

import json
import platform
import statistics
import time
from pathlib import Path

import pytest

from app import db
from tests.conftest import as_role, fixture_bytes, users  # noqa: F401

pytestmark = pytest.mark.performance
GATE_SECONDS = 60.0
REPEATS = 3
EVIDENCE = Path(__file__).resolve().parents[3] / "docs" / "evidence" / "performance.json"


def test_perf_10k_rows_within_gate(client, users):
    headers = as_role(client, "data_engineer")
    base = fixture_bytes("csv/fixture_large.csv")
    durations = []
    run_ids = []
    for repeat in range(REPEATS):
        # blank trailing lines change the fingerprint without changing any record
        data = base + b"\n" * (repeat + 1)
        started = time.perf_counter()
        response = client.post("/api/v1/imports", headers=headers,
                               files={"file": (f"fixture_large_{repeat}.csv", data, "text/csv")},
                               data={"schema_version": "medlattice-lab/1.0", "label": f"Performance repeat {repeat + 1}"})
        durations.append(time.perf_counter() - started)
        assert response.status_code == 201, response.text
        run = response.json()["run"]
        assert run["totals"]["raw"] == 10_000 and run["status"] == "ready_to_publish"
        assert run["totals"]["valid"] == 10_000
        run_ids.append(run["id"])

    with db.connection() as conn:
        db_bytes = conn.execute("SELECT pg_database_size(current_database()) AS size").fetchone()["size"]
        rows = conn.execute("SELECT count(*) AS n FROM raw_record").fetchone()["n"]
    assert rows == 10_000 * REPEATS
    mean = statistics.mean(durations)
    report = {
        "test": "PERF-10K",
        "fixture": "csv/fixture_large.csv",
        "rows_per_run": 10_000,
        "repeats": REPEATS,
        "gate_seconds": GATE_SECONDS,
        "durations_seconds": [round(d, 3) for d in durations],
        "mean_seconds": round(mean, 3),
        "max_seconds": round(max(durations), 3),
        "min_seconds": round(min(durations), 3),
        "median_seconds": round(statistics.median(durations), 3),
        "p95_seconds": round(sorted(durations)[-1], 3) if REPEATS < 20 else None,
        "rows_per_second_mean": round(10_000 / mean, 1),
        "database_bytes_after": db_bytes,
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "machine": platform.machine(),
            "processor_count": __import__("os").cpu_count(),
            "database": "PostgreSQL 17 (rootless local cluster, ADR-012)",
            "note": "Sandbox VM; figures are indicative for this environment only.",
        },
        "passed": all(d <= GATE_SECONDS for d in durations),
        "run_ids": run_ids,
    }
    EVIDENCE.parent.mkdir(parents=True, exist_ok=True)
    EVIDENCE.write_text(json.dumps(report, indent=2) + "\n")
    assert report["passed"], report
