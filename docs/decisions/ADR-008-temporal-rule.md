# ADR-008 — Temporal-order rule DQ-008 semantics

**Status:** Interpreted

## Context

DQ-008 says a report date must not precede required observation dates "where workflow semantics make this
impossible" and warns against blanket clinical assumptions. The seeded-defect fixture is expected to
contain an "implausible timestamp order".

## Decision

Two orderings are enforced. Both are record-keeping constraints, not clinical judgements.

1. **Observation:** `recorded_at` (when the result was recorded) must not be earlier than `observed_at`
   (when the specimen was collected or the measurement taken).
2. **Diagnostic report:** the report's `effective_date` must not be earlier than the `observed_at` of any
   observation it references.

Violations produce an `error` finding. Timestamps that carry no time-zone offset are accepted, normalised
to UTC with an `info` finding (DQ-003), and are never rejected for that reason alone.

## Input schema

Both input formats share these mapped columns/fields:

| Field | Required | Notes |
|---|---|---|
| `synthetic_patient_key` | yes | must match `^SYN-P\d{3,6}$` (synthetic namespace, DQ-010) |
| `observation_id` | yes | unique per patient within a file |
| `test_code` | yes | must be in the synthetic catalog |
| `value` | when not absent | decimal > 0 |
| `unit` | when value present | must be allowed for the test |
| `observed_at` | yes | ISO 8601 date-time |
| `recorded_at` | yes | ISO 8601 date-time, ≥ `observed_at` |
| `result_status` | no | `final` (default), `preliminary`, `corrected`, `entered-in-error` |
| `data_absent_reason` | when value absent | `unknown`, `not-performed`, `not-applicable`, `specimen-error` |
| `report_id` | no (JSON reports) | groups observations into a DiagnosticReport |
| `report_effective_date` | reports only | ISO 8601 date-time |

CSV files carry one observation per row with a header naming these columns. JSON files contain an
object with `schema_version`, `patients` (optional), `observations` and `reports` (optional).
