#!/usr/bin/env bash
# Reset the end-to-end database to a clean state: empty application tables and fresh demo identities.
# Usage: E2E_DATABASE_URL=postgresql://... ./scripts/dev/reset_e2e_db.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
URL="${E2E_DATABASE_URL:-postgresql://postgres@127.0.0.1:5433/medlattice_e2e}"
export DATABASE_URL="$URL"
export DEMO_ENGINEER_PASSWORD="${DEMO_ENGINEER_PASSWORD:-Engine-Pass-123456}"
export DEMO_ANALYST_PASSWORD="${DEMO_ANALYST_PASSWORD:-Analyst-Pass-123456}"
export DEMO_REVIEWER_PASSWORD="${DEMO_REVIEWER_PASSWORD:-Reviewer-Pass-123456}"
export CORS_ORIGINS="${CORS_ORIGINS:-http://localhost:3000}"

psql "$URL" -v ON_ERROR_STOP=1 -q -c "TRUNCATE audit_event, fhir_resource, report_observation, diagnostic_report, observation,
  patient, published_snapshot, review_decision, validation_finding, raw_record, import_run, source_dataset,
  auth_session, app_user RESTART IDENTITY CASCADE"
(cd "$ROOT/api" && python -m app.migrations.runner && python scripts/bootstrap_demo.py)
echo "E2E database reset: $URL"
