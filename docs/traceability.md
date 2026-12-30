# Traceability matrix

Status values: `PASS`, `FAIL`, `NOT RUN`, `BLOCKED`, `N/A (deferred)`.
Every `PASS` cites a test ID that exists in the repository test suites; results are produced by running the
commands in [testing.md](testing.md). Evidence records with observed outcomes live in `docs/evidence/`.

## Functional requirements

| Requirement | Test IDs | Status | Notes |
|---|---|---|---|
| FR-01 Import CSV/JSON | A-EP-04, A-EP-05, S-FMT-01 | _pending_ | |
| FR-02 Run identity and transitions | I-DB-03, A-EP-06, A-EP-09 | _pending_ | |
| FR-03 Header/type/format validation | U-PRE-01, A-EP-05b | _pending_ | |
| FR-04 Raw record and source hash | I-DB-01, A-EP-06 | _pending_ | |
| FR-05 Reconciled counts | U-ENG-05, A-EP-16 | _pending_ | |
| FR-06 Background processing | — | N/A (deferred) | Later gate |
| FR-07 Missing/type/date defects | U-DQ-001, U-DQ-003, U-DQ-004, I-ORACLE | _pending_ | |
| FR-08 Exact dedupe / repeats retained | U-DQ-007, U-DQ-002 | _pending_ | |
| FR-09 Reference integrity | U-DQ-006, I-PUB-02 | _pending_ | |
| FR-10 Temporal and unit validation | U-DQ-005, U-DQ-008 | _pending_ | |
| FR-11 Finding schema | U-ENG-03, A-EP-07 | _pending_ | |
| FR-12 Authorized review | A-EP-08, A-AUTHZ-03, I-DB-05 | _pending_ | |
| FR-13 Rule-version comparison | — | N/A (deferred) | |
| FR-14 Stable normalization | I-PUB-01, I-DET-01 | _pending_ | |
| FR-15 FHIR R4 mapping | U-FHIR-01..03, I-FHIR-01 | _pending_ | |
| FR-16 FHIR structure/reference validation | U-FHIR-04, I-FHIR-02 | _pending_ | |
| FR-17 Authenticated FHIR reads | A-EP-11..13, A-AUTHZ-05 | _pending_ | |
| FR-18 Deterministic export | I-DET-02, A-EP-14 | _pending_ | |
| FR-19 External FHIR server / SMART | — | N/A (deferred) | |
| FR-20 Quality metrics | U-AN-01..03, A-EP-15, E-05 | _pending_ | |
| FR-21 Count denominators | A-EP-15, E-01 | _pending_ | |
| FR-22 Filters | A-EP-07b, S-INJ-01 | _pending_ | |
| FR-23 Quality report download | A-EP-17, S-CSV-01 | _pending_ | |
| FR-24 Historical trends | — | N/A (deferred) | |
| FR-25 Predictive insights | — | N/A (prohibited) | |
| FR-26 Authentication + roles | A-AUTHZ-01..08 | _pending_ | |
| FR-27 Audit trail | I-DB-04, A-EP-18, S-AUD-01 | _pending_ | |
| FR-28 Error envelopes | A-EP-19, S-LEAK-01 | _pending_ | |
| FR-29 Deterministic reruns | I-DET-01 | _pending_ | |
| FR-30 Sanitized status/errors | A-EP-06, S-LEAK-01, S-LOG-01 | _pending_ | |
| FR-31 Idempotent reimport | A-EP-10, I-DB-02 | _pending_ | |

## Non-functional requirements

| Requirement | Test IDs | Status | Notes |
|---|---|---|---|
| NFR-01 Reproducibility | I-DET-01, I-DET-02 | _pending_ | |
| NFR-02 Data integrity | I-PUB-02, I-ORACLE | _pending_ | |
| NFR-03 Traceability | I-PUB-03 | _pending_ | |
| NFR-04 Security | S-* suite | _pending_ | |
| NFR-05 Maintainability | unit suite coverage of pure rules | _pending_ | |
| NFR-06 Interoperability | U-FHIR-04, I-FHIR-02 | _pending_ | |
| NFR-07 Accessibility | E-KB-01..03 | _pending_ | |
| NFR-08 Reliability | I-PUB-04, S-RACE-01 | _pending_ | |
| NFR-09 Observability | S-LOG-01, A-EP-18 | _pending_ | |
| NFR-10 Portability | Docker Compose verification | NOT RUN | No Docker daemon in sandbox — see ADR-012 |

## Bounded targets

| Target | Measurement | Status |
|---|---|---|
| 100 % detection of seeded blocking defects (held-out fixture) | I-ORACLE (rule-by-rule manifest) | _pending_ |
| 0 unauthorized successes in defined negative tests | S-AUTHZ suite | _pending_ |
| 100 % of supported fixture resources pass subset checks | I-FHIR-02 | _pending_ |
| 100 % mandatory tests pass on release commit | CI run on final commit | _pending_ |
| 10 000 rows within 60 s, ≥ 3 repeats | PERF-10K | _pending_ |
