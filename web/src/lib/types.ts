/** Manually maintained API contracts (no codegen dependency; see architecture decision in Stage 03). */

export type Role = "data_engineer" | "analyst" | "reviewer_admin";
export type RunStatus = "uploaded" | "preflight_passed" | "validating" | "review_required" | "ready_to_publish" | "published" | "failed";
export type Severity = "error" | "warning" | "info";
export type Disposition = "incoming" | "valid" | "quarantined" | "review_required" | "accepted_after_review" | "rejected_after_review";

export interface User {
  id: string;
  username: string;
  role: Role;
  display_name: string;
  capabilities: string[];
}

export interface Totals {
  raw: number;
  valid: number;
  quarantined: number;
  review_required: number;
  accepted_after_review: number;
  rejected_after_review: number;
  exact_duplicates: number;
  unique_rows: number;
  observations: number;
  reports: number;
}

export interface ImportRun {
  id: string;
  status: RunStatus;
  label: string;
  format: "csv" | "json";
  schema_version: string;
  rule_version: string;
  checksum_sha256: string;
  byte_size: number;
  original_filename: string;
  started_at: string;
  finished_at: string | null;
  failure_code: string | null;
  totals: Totals;
  snapshot_id: string | null;
  created_by: { username: string; display_name: string } | null;
  links: Record<string, string>;
}

export interface Finding {
  id: string;
  run_id: string;
  row_number: number | null;
  record_type: "observation" | "report" | null;
  rule_id: string;
  rule_version: string;
  severity: Severity;
  field_path: string;
  message: string;
  details: Record<string, unknown>;
  disposition: Disposition | null;
  review_version: number | null;
  source: Record<string, string> | null;
  unknown_columns: Record<string, string> | null;
  normalized: Record<string, unknown> | null;
  decision: { decision: "accept" | "reject"; reason: string; decided_at: string; actor: string } | null;
}

export interface Page<T> {
  items: T[];
  next_cursor: string | null;
  count: number;
}

export interface FindingsPage extends Page<Finding> {
  rule_counts: Record<string, Partial<Record<Severity, number>>>;
}

export interface Metric {
  value: number | null;
  numerator: number;
  denominator: number;
  definition: string;
}

export interface RunMetrics {
  run_id: string;
  status: RunStatus;
  rule_version: string;
  snapshot_id: string | null;
  completeness: Metric;
  validity: Metric;
  exact_duplicate_rate: Metric;
  quarantine_rate: Metric;
  review_rate: Metric;
  acceptance_rate: Metric;
  field_completeness: Record<string, Metric>;
  denominators: Record<string, number | string>;
  rule_summary: { rule_id: string; severity: Severity; findings: number; records: number }[];
  test_unit_breakdown: { test_code: string; unit: string | null; records: number; with_value: number; absent: number }[];
  dispositions: Record<Disposition, number>;
}

export interface Overview {
  runs: number;
  published_snapshots: number;
  status_counts: Record<string, number>;
  totals: Totals;
  recent_runs: { id: string; status: RunStatus; started_at: string; finished_at: string | null; failure_code: string | null; label: string; format: string }[];
  scope: "all" | "published";
  notice: string;
}

export interface Snapshot {
  id: string;
  run_id: string;
  version: number;
  rule_version: string;
  output_hash: string;
  resource_counts: Record<string, number>;
  published_at: string;
  published_by: { username: string; display_name: string };
  links: Record<string, string>;
}

export interface FhirIndexItem {
  resource_type: "Patient" | "Observation" | "DiagnosticReport";
  id: string;
  content_hash: string;
  snapshot_id: string;
  snapshot_version: number;
  run_id: string;
  source_row_number: number | null;
  link: string;
}

export interface AuditEvent {
  id: string;
  occurred_at: string;
  actor: { username: string; display_name: string } | null;
  action: string;
  target_type: string;
  target_id: string | null;
  request_id: string;
  run_id: string | null;
  rule_version: string | null;
  metadata: Record<string, unknown>;
}

export interface ApiError {
  error: { code: string; message: string; request_id: string; details?: { field: string; rule: string; [key: string]: unknown }[]; run_id?: string };
}
