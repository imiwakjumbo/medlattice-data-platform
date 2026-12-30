# Database

PostgreSQL 17. Schema changes are numbered SQL files in `api/app/migrations/`, applied by
`python -m app.migrations.runner` inside a transaction under an advisory lock. No ORM or
migration library is used (ADR-002).

## Tables

| Table | Purpose | Key invariants |
|---|---|---|
| `app_user` | demo identities | unique `username`; `role` enum (`data_engineer`, `analyst`, `reviewer_admin`) |
| `auth_session` | opaque session digests | PK is SHA-256 of the token; `expires_at > created_at` |
| `source_dataset` | immutable raw upload | stores the original bytes; SHA-256 checksum; immutable trigger |
| `import_run` | run lifecycle | unique `source_id`; unique `fingerprint`; `status` enum; `totals` CHECK: dispositions sum to `raw`; `patients_registry` (JSON only) |
| `raw_record` | parsed rows | unique `(run_id, row_number)`; `content_hash` for exact-duplicate detection; `disposition` enum; `review_version` for optimistic concurrency |
| `validation_finding` | findings | immutable trigger; `raw_record_id` is NULL for dataset-level findings |
| `review_decision` | decisions | unique `raw_record_id` (one decision per record); reason length 3–500; immutable trigger |
| `published_snapshot` | immutable publication | unique `run_id`; unique `version` (global publication sequence); `output_hash`; immutable trigger |
| `patient` | normalized patients per snapshot | unique `(snapshot_id, synthetic_patient_key)`; unique `idempotency_key` |
| `observation` | normalized observations | FK to patient within the same snapshot; `source_record_id` unique; `recorded_at >= observed_at`; value/unit/absence consistency CHECKs |
| `diagnostic_report` | normalized reports | unique `(snapshot_id, report_key)`; FK to patient within the same snapshot |
| `report_observation` | report ↔ observation | trigger enforces same snapshot and same patient |
| `fhir_resource` | published FHIR JSON | unique `(snapshot_id, resource_type, id)`; unique `(snapshot_id, sequence)`; every row links to a `raw_record` |
| `audit_event` | append-only audit | immutable trigger; carries `request_id`, `run_id`, `rule_version` |

## Enums

`user_role`, `run_status`, `source_format`, `finding_severity` (`error`, `warning`, `info`),
`record_disposition` (`incoming`, `valid`, `quarantined`, `review_required`, `accepted_after_review`,
`rejected_after_review`), `review_decision_kind` (`accept`, `reject`).

## Append-only enforcement

`forbid_mutation()` raises on `UPDATE`/`DELETE` for `source_dataset`, `validation_finding`,
`review_decision`, `published_snapshot`, `patient`, `observation`, `diagnostic_report`,
`report_observation`, `fhir_resource` and `audit_event`. Tests in
`api/tests/integration/test_schema_constraints.py` exercise each constraint directly.

## Indexes

Findings by `(run_id, rule_id)` and by record; raw records by `(run_id, disposition)` and
`(run_id, content_hash)`; FHIR resources by `(snapshot_id, resource_type, sequence)`; audit events
by `(run_id, occurred_at)` and `(actor_id, occurred_at)`.

## Determinism

Idempotency keys are `patient|observation|report` + snapshot id + logical key. FHIR resource IDs are
derived from logical keys with SHA-256, so the same input and rule version produce the same
`output_hash` (computed over resources with `meta` removed, because `meta` carries the snapshot id and
publication time).
