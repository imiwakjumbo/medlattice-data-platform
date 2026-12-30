# Changelog

Milestones with their requirement scope, executed commands and observed outcomes. Dates are UTC.
No entry implies independent human review; all commits were authored by the implementing agent
(ADR-013).

## 2026-12-30

### P0 — Preflight and specification (`ad0e671`)

- Package SHA-256 manifest verified (19/19 files); GitHub token owner verified as `imiwakjumbo`;
  target repository confirmed absent.
- Owner approvals recorded as ADR-002 (dependency additions), provisional baseline, rootless
  PostgreSQL (ADR-012).
- Limitation recorded: Docker unavailable in the sandbox.

### P1 — Scaffold (`01a725f`)

- FastAPI factory, error envelope, request-ID correlation, CORS, pooled PostgreSQL access,
  transactional SQL migration runner, initial schema with constraints and append-only triggers,
  scrypt hashing and demo bootstrap, Dockerfile, Compose, CI skeleton.
- Tests: 10 passed.

### P2 — Fixtures and schema constraints (`96cee9c`)

- Deterministic generator (clean, seeded defects, held-out, large, report JSON, bad-schema,
  injection) with oracle files and manifest; regeneration verified byte-identical.
- Tests: 18 passed (schema constraint tests added).

### P3 — Ingestion and validation (`cc72ec3`)

- Rule set DQ-001 … DQ-010, engine, parser, preflight, two-transaction import lifecycle with
  fingerprint idempotency, sessions/RBAC/throttle, import and findings endpoints, audit writer.
- Oracle score: seeded 16/16, held-out 17/17, 0 false positives.
- Tests: 92 passed.

### P4 — Review and publication (`8a9ef03`)

- Optimistic-concurrency decisions; accept of an ambiguous duplicate supersedes the earlier row
  (ADR-006); three-stage atomic publication; FHIR mapper and bounded validator; audit index;
  migration 0002.
- Tests: 105 passed (rollback and concurrent-publication race included).

### P5 / P6 API — FHIR reads, export and analytics (`4abf74a`)

- Resource reads with provenance, paged collection bundles, provenance index, canonical export
  (hash equals snapshot output_hash), capabilities document; metrics with denominators, JSON/CSV
  quality report with formula neutralisation, role-aware overview; single-finding endpoint.
- Tests: 115 passed.

### P6 — Web application (`882c197`)

- Next.js dashboard with nine screens, brand identity, role-aware navigation, keyboard and focus
  support, loading/empty/error states.
- Tests: 7 Playwright scenarios, 5 Jest tests, type-check and build clean; 11 screenshots.
- Fixed during E2E: session restore path, file-input reset after upload, FHIR preview data shape,
  accessible file label, role-aware empty state and upload form, focusable main content.

### P7 — Hardening (`32f3acd`)

- Security negatives (injection, sanitized errors, log hygiene, traversal, CORS, orphan
  references, row limit), identifier validation at the service boundary, request-ID propagation
  on errors, PERF-10K (11.60 s mean).
- Tests: 129 passed.

### P8 — Evidence and documentation

- README, architecture, database, API, testing and security documentation; traceability matrix;
  evidence records; completion report; CI with API, web and end-to-end jobs.

### P8 — Publication

- Repository created private under `imiwakjumbo`; `main` pushed with a one-off transport header
  (token never written to disk).
- First CI run (`9d3af37`) failed to parse the workflow (unquoted colon in a job name, zero jobs
  executed); fixed in `f069326` after validating the YAML with a parser.
- CI run #2 on `f069326`: API, web and end-to-end jobs succeeded on GitHub-hosted runners.
- CI run #3 (`9a396d7`) failed on a flaky assertion in the audit test (substring match against a
  timestamp); replaced with a metadata key allow-list.
- Repository visibility changed from private to public at the owner's explicit request, after a
  full-history scan (no token patterns, no `.env`, no build artefacts, no third-party names).
