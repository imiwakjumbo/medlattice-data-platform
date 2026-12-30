# Decision records

Each record captures a decision that is not fully determined by the engineering package,
or an interpretation of a provisional specification. Status values:

- **Accepted** – confirmed by the project owner (operator) and implemented as described.
- **Interpreted** – the package was ambiguous; this is the interpretation implemented. Open to revision by the owner.
- **Noted** – an environment or governance fact recorded for traceability.

| ID | Title | Status |
|---|---|---|
| ADR-001 | Architecture: modular monolith, relational persistence, server-side RBAC, no ML | Accepted |
| ADR-002 | Dependency additions outside the explicit approved-stack list | Accepted |
| ADR-003 | Authentication: opaque database-backed sessions and scrypt hashing | Interpreted |
| ADR-004 | Import contract: synchronous 201, fingerprint idempotency, traceable preflight failures | Interpreted |
| ADR-005 | Run state machine | Interpreted |
| ADR-006 | Duplicate taxonomy and record dispositions | Interpreted |
| ADR-007 | Synthetic laboratory catalog and unit policy | Interpreted |
| ADR-008 | Temporal-order rule DQ-008 semantics | Interpreted |
| ADR-009 | Publication readiness, atomicity and repeat-publication conflict | Interpreted |
| ADR-010 | FHIR R4 subset scope and bounded validation | Interpreted |
| ADR-011 | Design tokens: reconciling the two palettes in Stage 06 | Interpreted |
| ADR-012 | Local database runtime without Docker; Docker verification status | Noted |
| ADR-013 | Git identity, branching and license default | Noted |

## Governance status of the source package

The engineering package marks Stage 01 as a draft that was not formally approved and
Stages 02–12 as provisional defaults. On 2026-12-30 the owner authorised implementation
of the provisional MVP as the baseline, with every interpretation logged here for later review.
