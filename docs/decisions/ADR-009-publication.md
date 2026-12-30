# ADR-009 — Publication readiness, atomicity and repeat-publication conflict

**Status:** Interpreted

## Context

Stage 02 requires publication to be an atomic transaction that succeeds "only if no blocking findings",
and Stage 05 says publication "is idempotent, with status conflict semantics if already published".

## Decisions

1. **Readiness.** A run can be published only from `ready_to_publish`. A run in `review_required` with
   undecided review records returns 409 `REVIEW_PENDING`; a run with no publishable records returns
   409 `NOTHING_TO_PUBLISH`. Publication is restricted to `data_engineer` (the matrix gives
   `reviewer_admin` review-only rights by default).
2. **Invariant re-check inside the transaction.** Before writing, publication re-asserts that no record
   in the accepted set has an `error` finding. This is a defence-in-depth check; by construction such a
   record cannot reach `valid` or `accepted_after_review`.
3. **Atomicity.** `published_snapshot`, normalized patients/observations/reports, FHIR resources and the
   `run.published` audit event are written in one transaction. Any failure rolls everything back and the
   run stays `ready_to_publish`.
4. **Immutability.** `published_snapshot.run_id` is unique and database triggers reject UPDATE or DELETE
   on snapshot-owned tables, so a second publication attempt cannot create or alter a snapshot.
5. **Repeat publication** of a published run returns **409 `INVALID_STATE_TRANSITION`** with
   `details: [{"field": "status", "rule": "published"}]`. The effect is idempotent (exactly one snapshot,
   unchanged resources); the response is a status conflict, as Stage 05 specifies.
6. **Deterministic output.** Every published resource is serialised with sorted keys and the snapshot's
   `output_hash` is the SHA-256 of the canonical resource sequence, so the same input and rule version
   produce the same hash (FR-18, FR-29).
