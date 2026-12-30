# Security and data handling

## Controls implemented in the backend

| Control | Implementation | Evidence |
|---|---|---|
| Authentication | opaque random session tokens stored only as SHA-256 digests; scrypt password hashes with per-user salts; sessions expire and can be revoked | `tests/api/test_auth.py` |
| Login throttle | 429 after the configured number of failed attempts per username/client per minute | `test_login_throttle_returns_429_after_limit` |
| Authorization | server-side permission matrix per endpoint; unknown and unauthorised resources both return 404 | `test_auth.py`, `test_review.py`, `tests/security/test_negatives.py` |
| Input validation | file type/size, schema version, header preflight, bounded rows, Pydantic request models with strict enums and lengths | `test_imports.py` |
| SQL injection | every query uses bound parameters; identifiers are validated as UUIDs or resource-id patterns before SQL | `test_s_inj_01_*` |
| Identifier boundary | malformed `run_id`, `finding_id`, `snapshot_id`, resource ids → 404, never a database error | `app/common/ids.py` |
| Audit immutability | database trigger rejects UPDATE/DELETE on audit events, decisions, snapshots and published rows | `tests/integration/test_schema_constraints.py` |
| Sanitized errors | 500 responses expose only `INTERNAL_ERROR` and a request id; messages never contain rows, SQL or secrets | `test_s_leak_01_*` |
| Log hygiene | record values and poisoned strings are never logged; logs carry the request id | `test_s_log_01_*` |
| Spreadsheet injection | CSV export prefixes formula-leading cells with an apostrophe | `test_csv_export_neutralises_spreadsheet_formulas` |
| CORS | only configured origins are reflected | `test_s_cors_01_*` |
| Idempotency | unique import fingerprint; one snapshot per run; advisory lock serialises publication | `test_idempotent_reimport_returns_existing_run`, `test_concurrent_publication_creates_exactly_one_snapshot` |
| FHIR reference integrity | bundles are validated before publication; orphan references block export | `test_s_fhir_01_*` |

## Data policy

- Only synthetic data is processed. Identifiers must match `SYN-P###`; identifier-like values
  (10-digit numbers, e-mails) are rejected by DQ-010. The fixture generator is deterministic and
  documented in `fixtures/README.md`.
- No real patient data, employer assets or third-party healthcare integrations are used.
- Uploaded bytes are retained with the run for provenance; there is no deletion endpoint in the MVP
  (retention is documented as a limitation).

## Configuration and secrets

- `.env` is git-ignored; `.env.example` contains no secrets; `scripts/gen_env.py` generates random
  values locally.
- Demo passwords must be supplied through `DEMO_*_PASSWORD`; bootstrap refuses to run otherwise.
- The CI workflow uses `permissions: contents: read` and contains only CI-only throwaway values.
- The GitHub token used to publish the repository was supplied by the owner, used only in
  `Authorization` headers, never written to any file, and must be revoked by the owner (ADR-013).

## Known limitations

- The login throttle is in-memory per API process; it is not shared across replicas.
- Sessions are bearer tokens; transport security (TLS) must be provided by the deployment environment.
- No CSRF token is needed because the API is token-authenticated (no cookies).
- Docker image hardening (non-root users) is defined in the Dockerfiles but the images were not built in the sandbox.
