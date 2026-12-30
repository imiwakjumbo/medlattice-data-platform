# ADR-004 — Import contract: synchronous 201, fingerprint idempotency, traceable preflight failures

**Status:** Interpreted

## Context

Stage 05 allows either an asynchronous 202 contract or a synchronous 201 contract and recommends the
latter for the MVP. FR-02 requires every attempt to be traceable, FR-31 requires idempotent reimport,
and Stage 04 defines an import fingerprint from source ID, input hash and schema + rule version.

## Decisions

1. **`POST /api/v1/imports` is synchronous.** The upload is validated and processed within the request and
   the endpoint returns **201 Created** with the run resource when a new run was created, or **200 OK** with
   `"idempotent_replay": true` when an identical import already exists.
2. **Fingerprint** = SHA-256 over `sha256(raw bytes) || schema_version || rule_version`. A unique constraint
   on `import_run.fingerprint` makes the database, not the API, the final guard against duplicate runs.
   A corrected input produces a different hash and therefore a new run.
3. **File-level rejections** (missing file, wrong extension, unsupported content type, oversize, undecodable
   bytes, non-object JSON) do not create a run because no records exist to preserve. They return
   400/413/415 with the standard error envelope and are recorded as `import.rejected` audit events, so the
   attempt remains traceable.
4. **Schema-level preflight failures** (missing or duplicate required columns, wrong `schema_version`)
   create a run in status `failed` with `failure_code = "INVALID_SCHEMA"`, persist the raw bytes and
   dataset-level findings with `field_path` values, and return **422** with the run ID in the error envelope.
5. **Run identity and raw bytes are persisted before validation** (transaction 1). Record parsing,
   validation and dispositions are written in transaction 2. If transaction 2 fails, the run is marked
   `failed` with a sanitized `failure_code` and the raw bytes remain available.

## Consequences

- Very large files block the request thread; the 5 MiB default limit keeps this bounded. FR-06 (background
  processing) remains deferred.
- Clients can safely retry a timed-out upload: the replay returns the original run.
