# Traceability matrix

Status values: `PASS` (test executed and passed on 2026-12-30, see [evidence/test-results.md](evidence/test-results.md)),
`NOT RUN`, `N/A (deferred)`, `N/A (prohibited)`.

## Functional requirements

| Requirement | Test IDs | Status |
|---|---|---|
| FR-01 Import CSV/JSON | `test_clean_csv_import_is_ready_to_publish`, `test_json_report_import`, `test_file_level_rejections` | PASS |
| FR-02 Run identity and transitions | `test_import_fingerprint_is_unique`, `test_publish_transition_rules`, `test_lifecycle_is_audited_with_correlation_ids` | PASS |
| FR-03 Header/type/format validation | `test_bad_schema_records_failed_run_with_field_paths`, `test_preflight_*` (unit), E-KB-03 | PASS |
| FR-04 Raw record and source hash | `test_raw_bytes_are_preserved_byte_for_byte` | PASS |
| FR-05 Reconciled counts | `test_seeded_counts_reconcile`, `test_run_totals_must_conserve_raw_count` (DB CHECK) | PASS |
| FR-06 Background processing | — | N/A (deferred) |
| FR-07 Missing/type/date defects | `test_oracle_score` (seeded and held-out), `test_dq00*` | PASS |
| FR-08 Exact dedupe / repeats retained | `test_dq007_exact_duplicate_suppresses_later_row_only`, `test_repeat_observation_with_new_timestamp_is_not_a_duplicate` | PASS |
| FR-09 Reference integrity | `test_dq006_report_group_must_agree_on_date_and_patient`, `test_dq006_json_report_reference_integrity`, `test_no_invalid_record_is_published` | PASS |
| FR-10 Temporal and unit validation | `test_dq005_alternate_units_accepted_without_conversion`, `test_dq008_*` | PASS |
| FR-11 Finding schema | `test_every_finding_is_schema_valid_and_explainable`, `test_findings_filters_sorting_and_pagination` | PASS |
| FR-12 Authorized review | `test_decision_requires_reason_version_and_reviewable_record`, `test_role_rules_for_decisions`, `test_review_decisions_are_append_only_and_unique` | PASS |
| FR-13 Rule-version comparison | — | N/A (deferred) |
| FR-14 Stable normalization | `test_identical_input_yields_identical_output_hash`, `test_normalized_preview_keeps_unit_without_conversion` | PASS |
| FR-15 FHIR R4 mapping | `test_fhir_resource_reads_with_provenance`, `test_publish_clean_fixture_creates_deterministic_snapshot` | PASS |
| FR-16 FHIR structure/reference validation | `test_bundle_is_paged_and_validates`, `test_s_fhir_01_orphan_reference_blocks_export` | PASS |
| FR-17 Authenticated FHIR reads | `test_fhir_access_rules`, `test_s_authz_02_export_requires_session` | PASS |
| FR-18 Deterministic export | `test_canonical_export_hash_matches_snapshot` | PASS |
| FR-19 External FHIR server / SMART | — | N/A (deferred) |
| FR-20 Quality metrics | `test_metrics_reconcile_with_totals`, E-01 (analytics screen) | PASS |
| FR-21 Count denominators | `test_metrics_reconcile_with_totals`, `test_overview_totals_reconcile`, E-01 | PASS |
| FR-22 Filters | `test_findings_filters_sorting_and_pagination`, `test_run_list_filters`, `test_s_inj_01_*` | PASS |
| FR-23 Quality report download | `test_quality_report_json_and_csv`, `test_csv_export_neutralises_spreadsheet_formulas` | PASS |
| FR-24 Historical trends | — | N/A (deferred) |
| FR-25 Predictive insights | — | N/A (prohibited) |
| FR-26 Authentication + roles | `tests/api/test_auth.py` (12 tests), `test_role_rules_for_decisions`, E-05, E-06 | PASS |
| FR-27 Audit trail | `test_audit_events_are_append_only`, `test_lifecycle_is_audited_with_correlation_ids`, `test_audit_access_rules` | PASS |
| FR-28 Error envelopes | `test_error_envelope_shape_and_request_id`, `test_s_leak_01_internal_errors_are_sanitized` | PASS |
| FR-29 Deterministic reruns | `test_identical_input_yields_identical_output_hash` | PASS |
| FR-30 Sanitized status/errors | `test_s_leak_01_*`, `test_s_log_01_poisoned_values_never_reach_logs`, `test_bad_schema_records_failed_run_with_field_paths` | PASS |
| FR-31 Idempotent reimport | `test_idempotent_reimport_returns_existing_run`, `test_import_fingerprint_is_unique`, E-02 | PASS |

## Non-functional requirements

| Requirement | Test IDs | Status |
|---|---|---|
| NFR-01 Reproducibility | `test_identical_input_yields_identical_output_hash`, fixture regeneration check (byte-identical), documented commands | PASS |
| NFR-02 Data integrity | `test_no_invalid_record_is_published`, oracle score (0 false negatives), schema constraint tests | PASS |
| NFR-03 Traceability | `test_publish_clean_fixture_creates_deterministic_snapshot` (every FHIR resource links to a source record) | PASS |
| NFR-04 Security | `tests/security/test_negatives.py` (13 tests) + authorization negatives in `tests/api` | PASS |
| NFR-05 Maintainability | 55 unit tests over pure rules/engine; module boundaries in `docs/architecture.md` | PASS |
| NFR-06 Interoperability | `test_bundle_is_paged_and_validates`, bounded validator tests | PASS |
| NFR-07 Accessibility | E-KB-01, E-KB-02, E-KB-03 | PASS (keyboard/semantic; no manual screen-reader review) |
| NFR-08 Reliability | `test_publication_rolls_back_completely_on_failure`, `test_concurrent_publication_creates_exactly_one_snapshot` | PASS |
| NFR-09 Observability | `test_s_log_01_*`, `test_lifecycle_is_audited_with_correlation_ids` | PASS |
| NFR-10 Portability | Docker Compose verification | NOT RUN (no Docker daemon in sandbox — ADR-012); rootless PostgreSQL path verified |

## Bounded targets

| Target | Measurement | Result |
|---|---|---|
| 100 % detection of seeded blocking defects (held-out fixture) | oracle score | 17/17 expected findings detected, 0 false positives |
| 0 unauthorized successes in defined negative tests | security + API suites | 0 |
| 100 % of supported fixture resources pass subset checks | `validate_bundle` on every published bundle | PASS |
| 100 % mandatory tests pass on release commit | local run | 129 pytest, 5 Jest, 7 Playwright passed; GitHub Actions status reported in the completion report |
| 10 000 rows within 60 s, ≥ 3 repeats | PERF-10K | 11.60 s mean, 11.86 s max over 3 repeats |
