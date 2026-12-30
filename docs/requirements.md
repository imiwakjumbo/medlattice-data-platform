# Requirements register

Reproduced from the MedLattice™ Engineering Master Package v1.0 (Stage 01).
Priority **M** = MVP mandatory, **L** = later, **OUT** = prohibited in MVP.
Verification evidence is recorded per test ID in [traceability.md](traceability.md).

## Functional requirements

| ID | Priority | Behaviour | Acceptance oracle |
|---|---|---|---|
| FR-01 | M | Import synthetic CSV/JSON | Valid samples yield identified import run; unsupported format rejected |
| FR-02 | M | Unique immutable run ID, source/version/status | Each attempt traceable; status transitions valid |
| FR-03 | M | Validate header, types and supported formats | Fixture bad schema rejected with field paths |
| FR-04 | M | Preserve raw record and source hash | Accepted records link to byte-equivalent archived source metadata |
| FR-05 | M | Count accepted/quarantined/review-required | Counts reconcile to total unique input rows, no invisible drops |
| FR-06 | L | Large-run background processing | Explicit later gate; not required for MVP |
| FR-07 | M | Missing/type/date validation | Held-out seeded defects detected |
| FR-08 | M | Exact dedupe with repeat-observation safeguards | Exact duplicate suppressed, separate timestamp retained |
| FR-09 | M | Check patient/report/observation references | Invalid refs blocked from publication |
| FR-10 | M | Temporal/unit validation | Unsupported unit flagged; valid alternate unit permitted without unsafe conversion |
| FR-11 | M | Findings include rule, severity, path and reason | Every finding schema-valid and explainable |
| FR-12 | M | Authorized review/resolve ambiguous cases | Reviewer decision audited; raw source preserved |
| FR-13 | L | Rule-version comparison | Deferred |
| FR-14 | M | Normalize approved records into stable schema | Re-run fixture yields identical normalized content |
| FR-15 | M | Map subset to FHIR R4 resources | Fixture maps Patient/Observation/DiagnosticReport |
| FR-16 | M | Validate FHIR structures and local references | All release fixtures pass specified validator checks |
| FR-17 | M | Read-only authenticated resource retrieval | Authorized read succeeds; unauthorized denied |
| FR-18 | M | Deterministic accepted export | Same input/rules produce same canonical export/hash |
| FR-19 | L | External FHIR server / SMART on FHIR | Deferred; developing only |
| FR-20 | M | Display data-quality metrics | Numbers correct against database and fixture oracle |
| FR-21 | M | Raw, accepted, rejected, review counts | Denominators visible and reconcilable |
| FR-22 | M | Filters by run, source, record type, time | Filtered queries match test fixtures |
| FR-23 | M | Download human-readable quality report | Includes rule summary and denominators |
| FR-24 | L | Historical run trends | Later |
| FR-25 | OUT | Predictive clinical insights | Prohibited MVP |
| FR-26 | M | Authentication + roles | Unauthorized create/review/export denied |
| FR-27 | M | Audit event trail | Each material action attributed + timestamped |
| FR-28 | M | Defined error envelopes | Invalid requests return stable code and field details |
| FR-29 | M | Deterministic reruns | Equivalent inputs and rule version yield identical outputs |
| FR-30 | M | Progress and failures without sensitive data leaks | Run status available; sanitized errors |
| FR-31 | M | Idempotent reimport | Duplicate submission does not duplicate published records |

## Non-functional requirements

| ID | Attribute | Acceptance |
|---|---|---|
| NFR-01 | Reproducibility | Repeated fixture run comparable by canonical hashes and metadata |
| NFR-02 | Data integrity | No known blocking defect in published fixture records |
| NFR-03 | Traceability | Every published resource has intake source and run reference |
| NFR-04 | Security | All defined unauthorized test cases denied |
| NFR-05 | Maintainability | Services separated; unit tests cover pure rule logic |
| NFR-06 | Interoperability | Supported FHIR R4 resources validated for subset |
| NFR-07 | Accessibility | Keyboard primary flows, labels, visible focus, readable errors |
| NFR-08 | Reliability | Import failure atomic at publish boundary; no incomplete publication |
| NFR-09 | Observability | Sanitized status/errors and event correlations |
| NFR-10 | Portability | A clean Linux/Docker setup follows README successfully |

## Bounded targets (targets, not results)

- 100 % detection of **seeded blocking defects in the held-out synthetic release fixture** — not real-world diagnostic accuracy.
- 0 unauthorized successful actions across the **defined** negative tests.
- 100 % of **defined supported resource fixtures** pass the specified FHIR R4 subset checks.
- 100 % of mandatory automated tests pass on the release commit.
- Illustrative performance gate: 10 000 synthetic source rows in 60 seconds on a documented machine, ≥ 3 repeats, with percentiles. Measured results are reported in the evidence records; they are never assumed.

## Change control

Scope or target changes are made only through a decision record in `docs/decisions/` that documents the effect on tests, CI and final claims.
