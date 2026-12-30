-- MedLattice™ initial schema (rule-independent relational model).
-- Invariants are enforced by constraints and triggers, not only by application code.

CREATE TYPE user_role AS ENUM ('data_engineer', 'analyst', 'reviewer_admin');
CREATE TYPE run_status AS ENUM (
    'uploaded', 'preflight_passed', 'validating', 'review_required',
    'ready_to_publish', 'published', 'failed'
);
CREATE TYPE source_format AS ENUM ('csv', 'json');
CREATE TYPE finding_severity AS ENUM ('error', 'warning', 'info');
CREATE TYPE record_disposition AS ENUM (
    'incoming', 'valid', 'quarantined', 'review_required',
    'accepted_after_review', 'rejected_after_review'
);
CREATE TYPE review_decision_kind AS ENUM ('accept', 'reject');

-- Append-only / immutable guard: rejects UPDATE and DELETE on protected tables.
CREATE FUNCTION forbid_mutation() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION '% is not permitted on % (append-only table)', TG_OP, TG_TABLE_NAME
        USING ERRCODE = 'restrict_violation';
END;
$$;

-- ---------------------------------------------------------------------------
-- Identity and sessions
-- ---------------------------------------------------------------------------
CREATE TABLE app_user (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username      TEXT NOT NULL UNIQUE CHECK (username ~ '^[a-z0-9_]{3,32}$'),
    password_hash TEXT NOT NULL,
    role          user_role NOT NULL,
    display_name  TEXT NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE auth_session (
    token_hash TEXT PRIMARY KEY CHECK (token_hash ~ '^[0-9a-f]{64}$'),
    user_id    UUID NOT NULL REFERENCES app_user(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ,
    CHECK (expires_at > created_at)
);
CREATE INDEX auth_session_user_idx ON auth_session (user_id);

-- ---------------------------------------------------------------------------
-- Intake
-- ---------------------------------------------------------------------------
CREATE TABLE source_dataset (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    label            TEXT NOT NULL,
    format           source_format NOT NULL,
    byte_size        BIGINT NOT NULL CHECK (byte_size >= 0),
    checksum_sha256  TEXT NOT NULL CHECK (checksum_sha256 ~ '^[0-9a-f]{64}$'),
    schema_version   TEXT NOT NULL,
    original_filename TEXT NOT NULL,
    raw_bytes        BYTEA NOT NULL,
    created_by       UUID NOT NULL REFERENCES app_user(id),
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TRIGGER source_dataset_immutable BEFORE UPDATE OR DELETE ON source_dataset
    FOR EACH ROW EXECUTE FUNCTION forbid_mutation();

CREATE TABLE import_run (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_id    UUID NOT NULL UNIQUE REFERENCES source_dataset(id),
    fingerprint  TEXT NOT NULL UNIQUE CHECK (fingerprint ~ '^[0-9a-f]{64}$'),
    status       run_status NOT NULL DEFAULT 'uploaded',
    rule_version TEXT NOT NULL,
    started_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at  TIMESTAMPTZ,
    failure_code TEXT,
    totals       JSONB NOT NULL DEFAULT '{}'::jsonb,
    -- Total conservation (FR-05): dispositions always sum to the raw row count.
    CHECK ((
        totals = '{}'::jsonb
        OR (totals->>'raw')::int = (
            COALESCE((totals->>'valid')::int, 0)
            + COALESCE((totals->>'quarantined')::int, 0)
            + COALESCE((totals->>'review_required')::int, 0)
            + COALESCE((totals->>'accepted_after_review')::int, 0)
            + COALESCE((totals->>'rejected_after_review')::int, 0)
        )
    ))
);
CREATE INDEX import_run_status_idx ON import_run (status, started_at DESC);

CREATE TABLE raw_record (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id         UUID NOT NULL REFERENCES import_run(id),
    row_number     INTEGER NOT NULL CHECK (row_number > 0),
    record_type    TEXT NOT NULL CHECK (record_type IN ('observation', 'report')),
    payload        JSONB NOT NULL,
    content_hash   TEXT NOT NULL CHECK (content_hash ~ '^[0-9a-f]{64}$'),
    disposition    record_disposition NOT NULL DEFAULT 'incoming',
    review_version INTEGER NOT NULL DEFAULT 0,
    normalized     JSONB,
    UNIQUE (run_id, row_number)
);
CREATE INDEX raw_record_run_disposition_idx ON raw_record (run_id, disposition);
CREATE INDEX raw_record_content_hash_idx ON raw_record (run_id, content_hash);

-- ---------------------------------------------------------------------------
-- Validation and review
-- ---------------------------------------------------------------------------
CREATE TABLE validation_finding (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id        UUID NOT NULL REFERENCES import_run(id),
    raw_record_id UUID REFERENCES raw_record(id),
    rule_id       TEXT NOT NULL,
    rule_version  TEXT NOT NULL,
    severity      finding_severity NOT NULL,
    field_path    TEXT NOT NULL,
    message       TEXT NOT NULL,
    details       JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX validation_finding_run_rule_idx ON validation_finding (run_id, rule_id);
CREATE INDEX validation_finding_record_idx ON validation_finding (raw_record_id);
CREATE TRIGGER validation_finding_immutable BEFORE UPDATE OR DELETE ON validation_finding
    FOR EACH ROW EXECUTE FUNCTION forbid_mutation();

CREATE TABLE review_decision (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    raw_record_id UUID NOT NULL UNIQUE REFERENCES raw_record(id),
    finding_id    UUID NOT NULL REFERENCES validation_finding(id),
    actor_id      UUID NOT NULL REFERENCES app_user(id),
    decision      review_decision_kind NOT NULL,
    reason        TEXT NOT NULL CHECK (char_length(reason) BETWEEN 3 AND 500),
    decided_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TRIGGER review_decision_immutable BEFORE UPDATE OR DELETE ON review_decision
    FOR EACH ROW EXECUTE FUNCTION forbid_mutation();

-- ---------------------------------------------------------------------------
-- Published snapshot (immutable)
-- ---------------------------------------------------------------------------
CREATE TABLE published_snapshot (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id          UUID NOT NULL UNIQUE REFERENCES import_run(id),
    version         INTEGER NOT NULL CHECK (version >= 1),
    rule_version    TEXT NOT NULL,
    output_hash     TEXT NOT NULL CHECK (output_hash ~ '^[0-9a-f]{64}$'),
    resource_counts JSONB NOT NULL,
    published_by    UUID NOT NULL REFERENCES app_user(id),
    published_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TRIGGER published_snapshot_immutable BEFORE UPDATE OR DELETE ON published_snapshot
    FOR EACH ROW EXECUTE FUNCTION forbid_mutation();

CREATE TABLE patient (
    id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    snapshot_id          UUID NOT NULL REFERENCES published_snapshot(id),
    synthetic_patient_key TEXT NOT NULL,
    idempotency_key      TEXT NOT NULL UNIQUE,
    source_run_id        UUID NOT NULL REFERENCES import_run(id),
    display_name         TEXT NOT NULL,
    gender               TEXT NOT NULL CHECK (gender IN ('male', 'female', 'other', 'unknown')),
    UNIQUE (snapshot_id, id),
    UNIQUE (snapshot_id, synthetic_patient_key)
);
CREATE TRIGGER patient_immutable BEFORE UPDATE OR DELETE ON patient
    FOR EACH ROW EXECUTE FUNCTION forbid_mutation();

CREATE TABLE observation (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    snapshot_id        UUID NOT NULL REFERENCES published_snapshot(id),
    patient_id         UUID NOT NULL,
    observation_key    TEXT NOT NULL,
    test_code          TEXT NOT NULL,
    value              NUMERIC(18, 6),
    unit               TEXT,
    observed_at        TIMESTAMPTZ NOT NULL,
    recorded_at        TIMESTAMPTZ NOT NULL,
    result_status      TEXT NOT NULL,
    data_absent_reason TEXT,
    source_record_id   UUID NOT NULL UNIQUE REFERENCES raw_record(id),
    idempotency_key    TEXT NOT NULL UNIQUE,
    CHECK ((value IS NULL) = (unit IS NULL)),
    CHECK ((value IS NULL) = (data_absent_reason IS NOT NULL)),
    CHECK (recorded_at >= observed_at),
    FOREIGN KEY (snapshot_id, patient_id) REFERENCES patient (snapshot_id, id)
);
CREATE INDEX observation_snapshot_patient_idx ON observation (snapshot_id, patient_id);
CREATE TRIGGER observation_immutable BEFORE UPDATE OR DELETE ON observation
    FOR EACH ROW EXECUTE FUNCTION forbid_mutation();

CREATE TABLE diagnostic_report (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    snapshot_id      UUID NOT NULL REFERENCES published_snapshot(id),
    patient_id       UUID NOT NULL,
    report_key       TEXT NOT NULL,
    effective_at     TIMESTAMPTZ NOT NULL,
    source_record_id UUID NOT NULL UNIQUE REFERENCES raw_record(id),
    idempotency_key  TEXT NOT NULL UNIQUE,
    FOREIGN KEY (snapshot_id, patient_id) REFERENCES patient (snapshot_id, id),
    UNIQUE (snapshot_id, report_key)
);
CREATE TRIGGER diagnostic_report_immutable BEFORE UPDATE OR DELETE ON diagnostic_report
    FOR EACH ROW EXECUTE FUNCTION forbid_mutation();

CREATE TABLE report_observation (
    report_id      UUID NOT NULL REFERENCES diagnostic_report(id),
    observation_id UUID NOT NULL REFERENCES observation(id),
    PRIMARY KEY (report_id, observation_id)
);

-- report and observation must belong to the same snapshot and the same patient
CREATE FUNCTION report_observation_same_patient() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    rpt diagnostic_report;
    obs observation;
BEGIN
    SELECT * INTO rpt FROM diagnostic_report WHERE id = NEW.report_id;
    SELECT * INTO obs FROM observation WHERE id = NEW.observation_id;
    IF rpt.snapshot_id <> obs.snapshot_id OR rpt.patient_id <> obs.patient_id THEN
        RAISE EXCEPTION 'report_observation links records of different snapshots or patients'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER report_observation_check BEFORE INSERT OR UPDATE ON report_observation
    FOR EACH ROW EXECUTE FUNCTION report_observation_same_patient();
CREATE TRIGGER report_observation_immutable BEFORE UPDATE OR DELETE ON report_observation
    FOR EACH ROW EXECUTE FUNCTION forbid_mutation();

CREATE TABLE fhir_resource (
    id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    snapshot_id          UUID NOT NULL REFERENCES published_snapshot(id),
    resource_type        TEXT NOT NULL CHECK (resource_type IN ('Patient', 'Observation', 'DiagnosticReport')),
    synthetic_resource_id TEXT NOT NULL CHECK (synthetic_resource_id ~ '^[A-Za-z][A-Za-z0-9\-\.]{0,63}$'),
    canonical_json       TEXT NOT NULL,
    content_hash         TEXT NOT NULL CHECK (content_hash ~ '^[0-9a-f]{64}$'),
    source_record_id     UUID REFERENCES raw_record(id),
    sequence             INTEGER NOT NULL CHECK (sequence > 0),
    UNIQUE (snapshot_id, resource_type, synthetic_resource_id),
    UNIQUE (snapshot_id, sequence)
);
CREATE INDEX fhir_resource_snapshot_type_idx ON fhir_resource (snapshot_id, resource_type, sequence);
CREATE TRIGGER fhir_resource_immutable BEFORE UPDATE OR DELETE ON fhir_resource
    FOR EACH ROW EXECUTE FUNCTION forbid_mutation();

-- ---------------------------------------------------------------------------
-- Audit (append-only, no raw medical payloads)
-- ---------------------------------------------------------------------------
CREATE TABLE audit_event (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    occurred_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    actor_id     UUID REFERENCES app_user(id),
    action       TEXT NOT NULL,
    target_type  TEXT NOT NULL,
    target_id    TEXT,
    request_id   TEXT NOT NULL,
    run_id       UUID,
    rule_version TEXT,
    metadata     JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX audit_event_run_idx ON audit_event (run_id, occurred_at);
CREATE INDEX audit_event_actor_idx ON audit_event (actor_id, occurred_at);
CREATE TRIGGER audit_event_immutable BEFORE UPDATE OR DELETE ON audit_event
    FOR EACH ROW EXECUTE FUNCTION forbid_mutation();
