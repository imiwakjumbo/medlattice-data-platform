# ADR-002 — Dependency additions outside the explicit approved-stack list

**Status:** Accepted by the owner on 2026-12-30 after the P0 preflight

The engineering package lists an approved technology stack and requires that any direct dependency not
named in it be proposed and approved before use. The following were proposed and approved.

## Approved additions

| Package | Purpose | Why approved tools are insufficient |
|---|---|---|
| `psycopg[binary,pool]` (3.x) | PostgreSQL driver for the API, with its libpq binary wheel and the official `psycopg_pool` connection pool | Python's standard library has no PostgreSQL driver; FastAPI and Pydantic do not ship one |
| `uvicorn` | ASGI server hosting FastAPI | FastAPI is an application library, not a server |
| `python-multipart` | Multipart/form-data parsing for `UploadFile` endpoints | FastAPI requires it for file uploads; required by FR-01 |
| `httpx` | HTTP client behind Starlette's `TestClient` | The documented FastAPI testing approach depends on it |
| `ts-jest`, `@types/jest` | Execute TypeScript unit tests under Jest | Jest cannot transform TypeScript on its own |

## Explicitly not added

- ESLint — offered as optional and **not approved**; the web build is verified with `next build` and `tsc`.
- Any ORM, migration framework, JWT library, password-hashing library, FHIR validator library, validation
  library (e.g. zod), UI component library, icon library or chart library.

## Standard-library substitutes

| Need | Implementation |
|---|---|
| Password hashing | `hashlib.scrypt` with per-user random salt and constant-time comparison |
| Session tokens | `secrets.token_urlsafe` opaque tokens, stored only as SHA-256 digests |
| Migrations | Numbered SQL files applied by `app/migrations/runner.py` inside a transaction with advisory lock |
| Canonical JSON / hashes | `json.dumps(sort_keys=True, separators=(",", ":"))` + `hashlib.sha256` |
| Charts | Inline SVG rendered by React components |
| Icons | Inline SVG paths shipped with the application |

## Transitive dependencies

Transitive dependencies pulled in by the approved frameworks are pinned in `api/requirements.txt`
and `web/package-lock.json` and were not added discretionary.
