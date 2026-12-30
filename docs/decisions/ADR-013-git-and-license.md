# ADR-013 — Git identity, branching and license default

**Status:** Noted

- **Repository:** `imiwakjumbo/medlattice-data-platform`, private. Visibility changes require explicit
  owner authorisation.
- **Commit identity:** `Imiwak Jumbo <375378901+imiwakjumbo@users.noreply.github.com>` (GitHub noreply
  address; no private e-mail is published).
- **Branching:** `main` is the default branch. Work is committed on `feat/<scope>` / `fix/<scope>` branches
  and merged into `main` without force pushes or history rewriting.
- **Review:** The implementing agent is also the author of the commits. Pull-request style review notes are
  recorded in `CHANGELOG.md` per milestone, but **no independent human review has occurred** and none is
  claimed.
- **License:** No `LICENSE` file is added while the repository is private; the owner decides on a license
  before any public release. Third-party components remain under their own licenses.
- **Credential handling:** The owner-supplied GitHub token is used only in `Authorization` headers for
  API calls, is never written to any file, remote URL, log or document, and must be revoked by the owner
  after the pushes are verified.
