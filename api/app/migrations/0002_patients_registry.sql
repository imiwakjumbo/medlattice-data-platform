-- Persist the optional JSON patients registry alongside the run (used for display names and
-- gender at publication and for DQ-006/DQ-010 reference checks).
ALTER TABLE import_run ADD COLUMN patients_registry JSONB NOT NULL DEFAULT '{}'::jsonb;

-- A publication sequence number shared by all snapshots (serialised by an advisory lock).
ALTER TABLE published_snapshot ADD CONSTRAINT published_snapshot_version_unique UNIQUE (version);
