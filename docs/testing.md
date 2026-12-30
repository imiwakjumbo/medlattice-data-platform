# Testing

## Commands

```bash
# API: unit, integration, API, security and performance tests (PostgreSQL required)
cd api
pip install -r requirements-dev.txt
export TEST_DATABASE_URL=postgresql://user:pass@localhost:5432/medlattice_test
export DATABASE_URL=$TEST_DATABASE_URL CORS_ORIGINS=http://localhost:3000
python -m pytest                 # everything (129 tests)
python -m pytest -m "not performance"   # skip the 10k-row gate

# Web: unit tests, type-check, build
cd web && npm ci
npm test          # Jest (5 tests)
npx tsc --noEmit
npm run build

# End-to-end (starts API + web against the E2E database; requires a build)
cd web
npx playwright install chromium
npx playwright test          # 7 scenarios; SCREENSHOT_DIR=../docs/screenshots to capture
```

Integration tests are skipped (never reported as passed) when `TEST_DATABASE_URL` is not set.

## Environment used for the recorded evidence

| Item | Value |
|---|---|
| Date | 2026-12-30 (UTC) |
| OS | Debian GNU/Linux 13 (trixie), x86_64, 2 vCPU, 7.9 GiB RAM (sandbox VM) |
| Python | 3.12.16 |
| Packages | fastapi 0.128.0, pydantic 2.12.5, psycopg 3.3.11, pandas 2.2.3, numpy 2.1.3, pytest 9.0.2 |
| Database | PostgreSQL 17.12 (Debian packages unpacked into a user prefix, ADR-012) |
| Node | v24.24.0, npm 11.21.3 |
| Web | next 16.5.3, react 19.3.1, typescript 5.9.3, tailwindcss 4.3.5, jest 30.5.2, @playwright/test 1.66.1 (Chromium headless shell 161) |
| Docker | not available in the sandbox — Compose stack NOT RUN |

## Observed results

See [evidence/test-results.md](evidence/test-results.md) for counts, timings and the
requirement-to-test mapping. Results are produced by running the commands above; they are
never copied from expectations.

## Test design

- **Unit** (`api/tests/unit`): pure rule functions DQ-001 … DQ-010, timestamp parsing, password
  hashing, the engine's dispositions and normalized previews, and the oracle score against the
  seeded and held-out fixtures (expected vs observed findings per rule).
- **Integration** (`api/tests/integration`): schema constraints (immutability, uniqueness, total
  conservation, same-patient report links), publication determinism, rollback on failure,
  concurrent publication race, append-only decisions, lifecycle audit.
- **API** (`api/tests/api`): every endpoint's success path and authorization negatives, contract
  shapes, pagination, filters, error envelopes.
- **Security** (`api/tests/security`): SQL injection payloads, sanitized 500s, log hygiene,
  path traversal, row limit, CORS, request-ID handling, orphan FHIR references, analyst data
  isolation.
- **Performance** (`api/tests/performance`): PERF-10K — 10 000 rows, 3 repeats, writes
  `evidence/performance.json`.
- **Web unit** (`web/src/lib/__tests__`): formatting and reconciliation helpers (Jest).
- **End-to-end** (`web/e2e`): the primary journey (sign in → upload → findings → review →
  publish → analytics → CSV download → FHIR explorer → methodology), idempotent re-upload,
  keyboard-only sign-in, skip link and focus visibility, upload validation feedback, analyst and
  reviewer role restrictions.

## Oracle fixtures

`fixtures/oracle/*.oracle.json` list every expected finding by 1-based data row. The validation
engine never reads them. The held-out fixture uses a different seed and defect mix from the seeded
fixture. Both the generator and the rules were written by the same implementer, so the
"independence" of the oracle is structural (different code paths), not organisational.

## Reproducibility limits

- Performance figures depend on hardware; only the environment above is documented.
- Docker/Compose verification was not possible in the sandbox.
- Playwright runs against Chromium only; other browsers were not exercised.
