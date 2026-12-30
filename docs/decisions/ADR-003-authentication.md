# ADR-003 — Authentication: opaque database-backed sessions and scrypt hashing

**Status:** Interpreted

## Context

Stage 07 permits "JWT/OAuth 2.0 patterns only as correctly implemented, not compliance claims", and
Stage 05 requires `POST /auth/login` to issue a short-lived session/token with **no hardcoded credential**.
A JWT library would be a new direct dependency, and hand-rolling JWT signature handling is a known source
of subtle security defects.

## Decision

- **Sessions are opaque, random, server-side tokens.** `secrets.token_urlsafe(32)` is returned once to the
  client; only its SHA-256 digest is stored in `auth_session` together with the user, creation time, expiry
  and optional revocation time. A tampered or unknown token matches no digest and is rejected with 401.
- Sessions expire after a configured lifetime (default 60 minutes) and can be revoked by `POST /auth/logout`.
- **Passwords are hashed with `hashlib.scrypt`** (N = 2^14, r = 8, p = 1, 32-byte key, 16-byte random salt),
  stored as `scrypt$N$r$p$salt$hash`, and verified in constant time.
- **Login throttling:** after a configurable number of failed attempts for the same username and client
  address within one minute, the endpoint returns 429. The throttle is in-memory per API process.
- **Demo identities** (`demo_engineer`, `demo_analyst`, `demo_reviewer`) are created by
  `scripts/bootstrap_demo.py`. Passwords must be supplied through `DEMO_*_PASSWORD` environment variables;
  bootstrap refuses to run when any is missing. `scripts/gen_env.py` can generate random values into the
  git-ignored `.env`.

## Consequences

- Session state lives in PostgreSQL, which also makes expiry and revocation directly testable.
- The threat-model case "tampered token/session → denied (invalid signature, expiry)" is satisfied by
  digest mismatch and expiry checks rather than by signature verification.
- No claim of OAuth 2.0 or OpenID Connect compliance is made.
