# Test results — observed record

Generated from test executions on 2026-12-30 (UTC) in the environment documented in
[../testing.md](../testing.md). Commit references are filled in the completion report.

## Counts

| Suite | Tool | Passed | Failed | Skipped | Duration |
|---|---|---|---|---|---|
| Unit | pytest | 55 | 0 | 0 | 1.3 s |
| Integration | pytest | 16 | 0 | 0 | 3.1 s |
| API | pytest | 44 | 0 | 0 | 9.4 s |
| Security | pytest | 13 | 0 | 0 | 3.7 s |
| Performance | pytest | 1 | 0 | 0 | 35.8 s |
| **API total** | pytest | **129** | **0** | **0** | ~50 s |
| Web unit | Jest | 5 | 0 | 0 | 0.4 s |
| End-to-end | Playwright | 7 | 0 | 0 | 8.3 s |
| Type-check / build | tsc / next build | pass | — | — | — |

## Oracle score (rule-by-rule, expected vs observed)

| Rule | Seeded fixture (expected = observed) | Held-out fixture (expected = observed) |
|---|---|---|
| DQ-001 | 1 = 1 | 1 = 1 |
| DQ-002 | 1 = 1 | 1 = 1 |
| DQ-003 | 2 = 2 | 3 = 3 |
| DQ-004 | 5 = 5 | 5 = 5 |
| DQ-005 | 2 = 2 | 2 = 2 |
| DQ-006 | 1 = 1 | 1 = 1 |
| DQ-007 | 1 = 1 | 1 = 1 |
| DQ-008 | 2 = 2 | 1 = 1 |
| DQ-009 | 1 (dataset) = 1 | 0 = 0 |
| DQ-010 | 1 = 1 | 2 = 2 |

False negatives: 0. False positives (unexpected `error`/`warning` findings): 0.

## Performance gate (PERF-10K)

| Metric | Value |
|---|---|
| Fixture | `fixtures/csv/fixture_large.csv`, 10 000 rows, 500 synthetic patients |
| Repeats | 3 |
| Durations | 11.19 s, 11.74 s, 11.86 s (synchronous upload + validation + persistence) |
| Mean / median / max | 11.60 s / 11.74 s / 11.86 s |
| Throughput (mean) | ≈ 862 rows/s |
| Gate | 10 000 rows in 60 s — **met** |
| Database size after 3 runs | 44.8 MB |

Raw record: `evidence/performance.json`.

## End-to-end scenarios

| ID | Scenario | Result |
|---|---|---|
| E-01 | Upload seeded fixture → review ambiguous duplicate (reject) → publish → analytics → CSV report → FHIR explorer → methodology → populated overview | PASS |
| E-02 | Re-upload of identical bytes replays the original run (one run in the database) | PASS |
| E-KB-01 | Keyboard-only sign-in (Tab → username → Tab → password → Enter) | PASS |
| E-KB-02 | Skip link focuses main content; sidebar links expose a visible focus outline; synthetic-data indicator present | PASS |
| E-KB-03 | Upload validation feedback announced via `role=alert` (wrong extension, schema preflight failure with field path) | PASS |
| E-05 | Analyst: no Imports, Validation Queue or Audit navigation; analytics reachable | PASS |
| E-06 | Reviewer: audit trail with all actors; upload form hidden | PASS |

## Not executed

| Item | Status | Reason |
|---|---|---|
| `docker compose up --build` | NOT RUN | no Docker daemon in the sandbox (ADR-012) |
| Image builds (`api/Dockerfile`, `web/Dockerfile`) | NOT RUN | same |
| Cross-browser E2E (Firefox, WebKit) | NOT RUN | Chromium only |
| Manual screen-reader review | NOT RUN | keyboard and semantic checks only |
