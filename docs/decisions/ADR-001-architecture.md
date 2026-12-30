# ADR-001 — Architecture

**Status:** Accepted (proposed in the engineering package, accepted as the implementation baseline by the owner on 2026-12-30)

## Decisions

1. **Modular monolith.** One FastAPI service with internal modules (`auth`, `imports`, `validation`,
   `review`, `normalization`, `fhir`, `analytics`, `audit`) behind a versioned `/api/v1` REST interface,
   consumed by a single Next.js application. No message queue or background workers in the MVP;
   processing is synchronous and bounded by the upload size limit.
2. **Relational persistence.** PostgreSQL is the single source of record truth. Referential integrity,
   uniqueness and append-only invariants are enforced by database constraints and triggers, not only by
   application code or the UI.
3. **Server-side authorisation.** Every protected endpoint resolves the caller's role on the server and
   checks the permission matrix before any data access. The web UI never acts as an authorisation boundary.
4. **No machine learning.** The MVP contains no model, inference or clinical scoring.

## Rationale

A bounded single-developer project is easier to test, reproduce and operate as one deployable unit.
Transactions and joins needed for auditability map naturally onto a relational database.

## Consequences

- Scaling to large asynchronous runs (FR-06) would require a separate decision before adding Celery/Redis.
- The PostgreSQL schema is versioned through plain-SQL migrations applied by a small runner.
