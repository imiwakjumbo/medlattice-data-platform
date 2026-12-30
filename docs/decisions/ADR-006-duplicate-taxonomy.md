# ADR-006 — Duplicate taxonomy and record dispositions

**Status:** Interpreted

## Context

Stage 02 requires exact duplicates to be suppressed, "similar values across distinct timestamped
observations" to be retained, and "ambiguous duplicates" to be sent for review, without defining the
boundary between an exact and an ambiguous duplicate.

## Definitions

Two records are compared on their **canonical row content**: the mapped columns after trimming and
Unicode normalisation, excluding the row number. Unknown columns are included in the comparison so a
differing unknown column still makes two rows non-identical.

| Case | Rule | Finding severity | Disposition of the later row |
|---|---|---|---|
| Canonical content identical to an earlier row **in the same run** | DQ-007 | `error` (blocking) | `quarantined` — the first occurrence is retained |
| Same `(synthetic_patient_key, observation_id)` but different content | DQ-002 | `warning` (review) | `review_required` — the first occurrence is unaffected |
| Same patient, test, value and unit but a different `observation_id` and/or different timestamps | none | — | treated as independent repeat observations |

## Dispositions and severity taxonomy

```
incoming ──► valid
         ├─► quarantined            (any `error` finding; cannot be accepted by review)
         └─► review_required        (no `error`, at least one `warning` finding)
                ├─► accepted_after_review
                └─► rejected_after_review
```

| Severity | Meaning |
|---|---|
| `error` | Blocking data defect. The record can never be published from this run. |
| `warning` | Ambiguous or inconsistent data that requires an authorised human decision. |
| `info` | Non-blocking observation (for example a naive timestamp normalised to UTC). |

**Resolution semantics for an ambiguous duplicate (DQ-002):** the decision applies to the *later*
row. `reject` keeps the first occurrence. `accept` means the reviewed row supersedes the earlier
occurrence: the earlier row is retired as `rejected_after_review` with its own audited decision
(`review.superseded`), so a published snapshot never contains two observations with the same
`(synthetic_patient_key, observation_id)` identity.

A record with only `info` findings, or no findings, is `valid`. A review decision applies to the
whole record and is recorded once (`review_decision.raw_record_id` is unique); this is the optimistic
concurrency boundary for `POST /findings/{id}/decisions`.
