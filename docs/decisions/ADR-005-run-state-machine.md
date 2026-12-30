# ADR-005 — Run state machine

**Status:** Interpreted

## Context

Stage 02 gives the diagram
`uploaded → preflight_passed → validating → review_required | ready_to_publish | failed → published`,
which leaves the exit from `review_required` and the entry into `failed` ambiguous.

## Decision

```
uploaded ──► preflight_passed ──► validating ──┬─► ready_to_publish ──► published
   │                                           ├─► review_required ───┘
   │                                           │        (after every review record is decided)
   └───────────────────────────────────────────┴─► failed
```

| Transition | Trigger |
|---|---|
| `uploaded → preflight_passed` | header/schema preflight succeeded |
| `uploaded → failed` | preflight failed (`failure_code = INVALID_SCHEMA`) |
| `preflight_passed → validating` | parsing begins |
| `validating → ready_to_publish` | processing finished; no undecided review records |
| `validating → review_required` | processing finished; ≥ 1 record awaits review |
| `validating → failed` | processing error (sanitized `failure_code`) |
| `review_required → ready_to_publish` | last review record decided |
| `ready_to_publish → published` | atomic publication succeeded |
| `published → *` | none; the snapshot is immutable. Revisions require a new run |

Any other transition is rejected with HTTP 409 `INVALID_STATE_TRANSITION`. Because processing is
synchronous, the intermediate states are recorded as `run.status_changed` audit events, which also
provide the stage progress shown in the run detail view.
