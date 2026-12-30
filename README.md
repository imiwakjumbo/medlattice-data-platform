<img src="web/public/brand/medlattice-logo.png" alt="MedLattice™ logo" width="480">

# MedLattice™

**Healthcare Data Quality, Analytics & FHIR Interoperability — a reproducible demonstration using synthetic records.**

[![CI](https://github.com/imiwakjumbo/medlattice-data-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/imiwakjumbo/medlattice-data-platform/actions/workflows/ci.yml)

> **Portfolio demonstration — not a healthcare product.** MedLattice™ is not an electronic health record, a clinical
> device, a diagnostic tool or a FHIR server. Every record it processes is **synthetic** and generated deterministically.
> Nothing in this repository is clinical advice, and no regulatory certification, clinical validation or production
> readiness is claimed.

![Analytics screen showing synthetic data-quality metrics](docs/screenshots/07-analytics.png)

## What MedLattice™ does

MedLattice™ demonstrates a complete, auditable path from a laboratory export to normalized relational data, a bounded
FHIR R4 export and data-quality analytics:

1. **Import** a synthetic CSV or JSON dataset (schema preflight, byte-exact source archive with SHA-256, idempotent
   re-import of identical files).
2. **Validate** every record with a documented rule set (DQ-001 … DQ-010): missing identifiers, malformed timestamps,
   invalid values, unsupported units (never converted), broken report references, exact and ambiguous duplicates,
   temporal ordering, unknown columns and non-synthetic identifiers.
3. **Review** ambiguous records: compare the source row with its normalized preview and record an audited accept or
   reject decision with a justification.
4. **Publish** the accepted set atomically: normalized patients, observations and reports, a validated FHIR bundle and a
   deterministic output hash, all in one database transaction.
5. **Analyse** completeness, validity, duplicate, quarantine and review rates with explicit denominators, and download
   a JSON or CSV quality report.
6. **Explore** the published FHIR resources (Patient, Observation, DiagnosticReport) with provenance back to the
   source row, and export a canonical bundle whose SHA-256 equals the snapshot hash.

Everything is protected by server-side role-based access (`data_engineer`, `analyst`, `reviewer_admin`) and recorded in
an append-only audit trail with request correlation IDs.

## Architecture

```mermaid
flowchart LR
  U[Browser · Next.js dashboard] --> W[Next.js server · /api/* proxy]
  W --> A[FastAPI · /api/v1]
  A --> P[(PostgreSQL 17)]
  A --- M[modular monolith: auth · imports · validation · review · fhir · analytics · audit]
```

| Layer | Technology |
|---|---|
| API | Python 3.12, FastAPI, Pydantic, psycopg 3, Pandas/NumPy |
| Web | Next.js 16, React 19, TypeScript, Tailwind CSS 4 (no component, icon or chart libraries) |
| Database | PostgreSQL 17 (constraints and triggers enforce the invariants) |
| Tests | pytest, Jest, Playwright |
| CI / runtime | GitHub Actions, Docker Compose |

Details: [docs/architecture.md](docs/architecture.md), [docs/database.md](docs/database.md),
[docs/api.md](docs/api.md), decision records in [docs/decisions](docs/decisions/README.md).

## Local setup

Requirements: Docker with Compose **or** Python 3.12 + Node.js 20+ and a PostgreSQL 17 instance.

### Docker Compose (reference setup)

```bash
git clone https://github.com/imiwakjumbo/medlattice-data-platform.git
cd medlattice-data-platform
cp .env.example .env
python3 scripts/gen_env.py          # generates random database and demo passwords into .env
docker compose up --build
```

Open http://localhost:3000 and the API documentation at http://localhost:8000/api/docs.

> The Compose stack was **not executed** in the environment where this repository was built (no Docker daemon).
> It is documented in good faith but its verification status is `NOT RUN`; see ADR-012.

### Without Docker (the path used to produce the evidence)

```bash
# 1. PostgreSQL 17 — on Debian 13 without root:
scripts/dev/postgres_rootless.sh       # cluster on 127.0.0.1:5433, databases medlattice and medlattice_test
# 2. Configuration
cp .env.example .env && python3 scripts/gen_env.py
export $(grep -v '^#' .env | xargs)    # load DATABASE_URL, DEMO_*_PASSWORD, CORS_ORIGINS …
# adjust DATABASE_URL to your PostgreSQL instance, e.g. postgresql://postgres@127.0.0.1:5433/medlattice
# 3. API
cd api && pip install -r requirements-dev.txt
python -m app.migrations.runner && python scripts/bootstrap_demo.py
uvicorn app.main:app --host 127.0.0.1 --port 8000
# 4. Web (second terminal)
cd web && npm ci && npm run build && npm run start
```

### Demo identities

`demo_engineer` (imports, reviews, publishes), `demo_analyst` (published data, analytics, FHIR),
`demo_reviewer` (findings, review decisions, audit). **There are no default passwords**: they are generated into your
local `.env` by `scripts/gen_env.py` and must be supplied through `DEMO_*_PASSWORD` for bootstrap.

## Walkthrough

1. Sign in as `demo_engineer`.
2. **Imports** → upload `fixtures/csv/fixture_seeded_defects.csv` (44 rows with 16 seeded defects).
3. Open the run: 44 raw records, 29 valid, 14 quarantined, 1 awaiting review, 1 exact duplicate.
4. **Validation Queue** → open the DQ-002 finding → compare source and normalized preview → reject or accept with a
   justification (accepting supersedes the earlier occurrence of the identifier).
5. Back in the run: **Publish snapshot**.
6. **Analytics** shows validity 30/44, quarantine 14/44, and the per-rule summary; download the CSV report.
7. **Approved Data & FHIR** lists the published Patient, Observation and DiagnosticReport resources with provenance.
8. Re-upload the same file: the API replays the original run (HTTP 200, `idempotent_replay`).

Other fixtures: `fixture_clean.csv` (100 rows), `fixture_held_out.csv` (independent oracle),
`fixture_large.csv` (10 000 rows, performance gate), `fixture_report.json` (DiagnosticReport grouping),
`fixture_bad_schema.csv` (preflight failure), `fixture_injection.csv` (spreadsheet-formula cells).

## Synthetic data provenance

All fixtures are generated by `fixtures/generate.py` from seeded NumPy draws with fixed base timestamps; regenerating
produces byte-identical files listed in `fixtures/MANIFEST.json`. Identifiers use the `SYN-P###` namespace and names
the form "Synthetic Person 001"; DQ-010 rejects identifier-like values. See `fixtures/README.md`.

## API

REST under `/api/v1` with a stable error envelope, cursor pagination and request IDs. Endpoints cover authentication,
imports, findings, review decisions, publication, metrics, quality reports, canonical export, FHIR reads, bundles and
audit events — see [docs/api.md](docs/api.md) and the generated OpenAPI document at `/api/docs`.

### FHIR R4 subset

FHIR 4.0.1 `Patient`, `Observation`, `DiagnosticReport` and collection `Bundle` only. Codes use a synthetic code
system; units are UCUM code strings without terminology validation. Validation is a bounded structural check (required
elements, primitive types, local reference integrity). **Not supported**: FHIR search/history, write operations, SMART
on FHIR, terminology validation, profiles, extensions, HL7 v2 or DHIS2. No `CapabilityStatement` is published.

## Testing

```bash
cd api && python -m pytest        # 129 tests: unit 55, integration 16, API 44, security 13, performance 1
cd web && npm test                # 5 Jest tests
cd web && npx playwright test     # 7 end-to-end scenarios (requires a build and the E2E database)
```

Observed on 2026-12-30 (Debian 13 sandbox, 2 vCPU, PostgreSQL 17.12): **129 pytest, 5 Jest and 7 Playwright tests
passed**; `tsc` and `next build` clean. Performance gate: 10 000 rows in 11.6 s mean over 3 repeats (gate 60 s).
Oracle score: every seeded and held-out defect detected, zero false positives. Full record:
[docs/evidence/test-results.md](docs/evidence/test-results.md); requirement mapping:
[docs/traceability.md](docs/traceability.md).

## Security

Server-side RBAC, opaque hashed sessions, scrypt password hashing, login throttling, bound SQL parameters with
identifier validation, append-only audit and decision tables enforced by database triggers, sanitized errors, log
hygiene, CSV formula neutralisation and CORS allow-listing. Negative tests cover each threat case. Details:
[docs/security.md](docs/security.md).

## Known limitations

- Docker Compose and image builds were not executed in the build environment (`NOT RUN`).
- Import processing is synchronous (bounded by a 5 MiB upload limit and a 50 000-row limit); background processing
  (FR-06) is deferred.
- No deletion or retention workflow for uploaded bytes; no password reset or user management UI.
- Login throttling is per API process; TLS must be provided by the deployment.
- FHIR support is a bounded subset validated structurally, not a FHIR validator or server.
- Accessibility was checked with keyboard navigation and semantic HTML in Chromium; no manual screen-reader audit.
- End-to-end tests run on Chromium only.
- No independent human code review has been performed (single implementer).

## Roadmap

Background processing for large runs · rule-version comparison · historical run trends · retention and deletion
policy · additional browsers and assistive-technology review · terminology-bound code systems · an operator-approved
license and public release review.

## Author

Imiwak Jumbo — designed and implemented as a portfolio project. The implementing agent authored the commits; all
test evidence in this repository was produced by executing the documented commands.

## License

No license has been assigned yet (ADR-013), so the default "all rights reserved" applies until the owner chooses one.
Third-party components remain under their own licenses.
