# ADR-013 — Git identity, branching and license default

**Status:** Noted

- **Repository:** `imiwakjumbo/medlattice-data-platform`. Created private on 2026-12-30; changed to **public** on the
  same day at the owner's explicit request after a release scan of the full history (no secrets, no `.env`, no build
  artefacts, no third-party names). Visibility changes require explicit owner authorisation.
- **Commit identity:** `Imiwak Jumbo <375378901+imiwakjumbo@users.noreply.github.com>` (GitHub noreply
  address; no private e-mail is published).
- **Branching:** `main` is the default branch. Work is committed on `feat/<scope>` / `fix/<scope>` branches
  and merged into `main` without force pushes or history rewriting.
- **Review:** The implementing agent is also the author of the commits. Pull-request style review notes are
  recorded in `CHANGELOG.md` per milestone, but **no independent human review has occurred** and none is
  claimed.
- **License:** No `LICENSE` file has been added; the owner's license decision is still pending, so the default
  "all rights reserved" applies until one is chosen. Third-party components remain under their own licenses.
- **Credential handling:** The owner-supplied GitHub token is used only in `Authorization` headers for
  API calls, is never written to any file, remote URL, log or document, and must be revoked by the owner
  after the pushes are verified.
