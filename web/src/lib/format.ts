/** Pure formatting helpers (unit-tested with Jest). Kept free of React for testability. */
import type { Disposition, RunStatus, Severity } from "./types";

export const STATUS_LABEL: Record<RunStatus, string> = {
  uploaded: "Uploaded",
  preflight_passed: "Preflight passed",
  validating: "Validating",
  review_required: "Review required",
  ready_to_publish: "Ready to publish",
  published: "Published",
  failed: "Failed",
};

export const SEVERITY_LABEL: Record<Severity, string> = { error: "Error", warning: "Review", info: "Info" };

export const DISPOSITION_LABEL: Record<Disposition, string> = {
  incoming: "Incoming",
  valid: "Valid",
  quarantined: "Quarantined",
  review_required: "Review required",
  accepted_after_review: "Accepted after review",
  rejected_after_review: "Rejected after review",
};

export const RULE_TITLES: Record<string, string> = {
  "DQ-001": "Synthetic patient key required",
  "DQ-002": "Observation identifier must be unique",
  "DQ-003": "Timestamp must be a valid ISO 8601 value",
  "DQ-004": "Measurement value must be valid for the test",
  "DQ-005": "Test code and unit must be in the synthetic catalog",
  "DQ-006": "Patient and report references must be consistent",
  "DQ-007": "Exact duplicate record",
  "DQ-008": "Recorded and report dates must not precede observations",
  "DQ-009": "Unknown columns are ignored, never mapped",
  "DQ-010": "Identifiers must stay in the synthetic namespace",
  SCHEMA: "Header or schema preflight",
};

export function percent(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return `${(value * 100).toFixed(digits)} %`;
}

export function integer(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return new Intl.NumberFormat("en-GB").format(value);
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return `${date.toISOString().slice(0, 10)} ${date.toISOString().slice(11, 19)} UTC`;
}

export function shortHash(hash: string | null | undefined, length = 12): string {
  if (!hash) return "—";
  return hash.length > length ? `${hash.slice(0, length)}…` : hash;
}

export function bytes(size: number | null | undefined): string {
  if (size === null || size === undefined) return "—";
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / (1024 * 1024)).toFixed(2)} MB`;
}

/** Sum of disposition counts must equal the raw count; returns null-consistent reconciliation text. */
export function reconcile(totals: { raw: number; valid: number; quarantined: number; review_required: number; accepted_after_review: number; rejected_after_review: number } | null | undefined): { balanced: boolean; sum: number } {
  if (!totals) return { balanced: true, sum: 0 };
  const sum = totals.valid + totals.quarantined + totals.review_required + totals.accepted_after_review + totals.rejected_after_review;
  return { balanced: sum === totals.raw, sum };
}

export const ROLE_LABEL: Record<string, string> = {
  data_engineer: "Data Engineer",
  analyst: "Health Data Analyst",
  reviewer_admin: "Technical Reviewer",
};
