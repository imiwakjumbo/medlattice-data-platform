# ADR-007 — Synthetic laboratory catalog and unit policy

**Status:** Interpreted

## Context

DQ-005 requires every test code to have an explicit list of allowed units and forbids unreviewed
clinical conversion. Stage 04 specifies four laboratory tests for the fixtures but does not enumerate them.

## Synthetic catalog (rule version `dq-rules/1.0`)

| Code | Display | Allowed units | Value must be |
|---|---|---|---|
| `HGB` | Haemoglobin | `g/dL`, `g/L` | a number > 0 |
| `GLU` | Glucose | `mg/dL`, `mmol/L` | a number > 0 |
| `WBC` | White blood cell count | `10^9/L`, `10*9/L`, `/uL` | a number > 0 |
| `CREA` | Creatinine | `mg/dL`, `umol/L` | a number > 0 |

- The catalog is data in `app/validation/lab_catalog.py`. These are **synthetic demonstration codes**,
  not LOINC codes, and no clinical interpretation is attached to them.
- Units are compared after trimming. They are stored exactly as supplied — **no unit conversion is ever
  performed**. Both allowed units for a test are published with their unit attached so that a consumer
  never receives a number without its unit.
- A value that is not a parseable decimal, or that is ≤ 0, fails DQ-004. An empty value together with a
  `data_absent_reason` code is a valid absent measurement (recorded, not treated as zero). An empty value
  without a reason fails DQ-004.
- FHIR `Observation.code` uses the synthetic code system `http://medlattice.example/fhir/synthetic-lab-codes`;
  units use the UCUM code system URI `http://unitsofmeasure.org` without claiming terminology validation.

## Consequences

Adding a test or unit is a catalog change and increments the rule version, which in turn changes the
import fingerprint (ADR-004) — already imported runs are not silently reinterpreted.
