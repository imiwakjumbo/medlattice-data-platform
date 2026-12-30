"use client";

import Link from "next/link";
import { use, useState } from "react";
import { ApiRequestError, apiFetch } from "@/lib/api";
import { formatDateTime, RULE_TITLES } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import type { Finding } from "@/lib/types";
import { Icons } from "@/components/icons";
import { Protected } from "@/components/Protected";
import { Button, ErrorSummary, Loading, Panel, SeverityBadge } from "@/components/ui";

const SOURCE_FIELDS = ["synthetic_patient_key", "observation_id", "test_code", "value", "unit", "observed_at", "recorded_at", "result_status", "data_absent_reason", "report_id", "report_effective_date"];

export default function ReviewPage({ params }: { params: Promise<{ runId: string; findingId: string }> }) {
  const { runId, findingId } = use(params);
  return (
    <Protected>
      <ReviewDecision runId={runId} findingId={findingId} />
    </Protected>
  );
}

function ReviewDecision({ runId, findingId }: { runId: string; findingId: string }) {
  const finding = useApi<Finding>(`/findings/${findingId}`, []);
  const [decision, setDecision] = useState<"accept" | "reject">("reject");
  const [reason, setReason] = useState("");
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiRequestError | null>(null);

  const item = finding.data ?? null;

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      await apiFetch(`/findings/${findingId}/decisions`, {
        method: "POST",
        body: { decision, reason: reason.trim(), expected_version: item?.review_version ?? 0 },
      });
      setConfirmOpen(false);
      await finding.reload();
    } catch (err) {
      setError(err instanceof ApiRequestError ? err : new ApiRequestError(0, null, String(err)));
      setConfirmOpen(false);
    } finally {
      setBusy(false);
    }
  };

  const source = item?.source ?? {};
  const normalized = item?.normalized ?? {};
  const decided = item?.decision;

  return (
    <div className="space-y-6 max-w-5xl">
      <div>
        <Link href={`/imports/${runId}/findings`} className="text-sm text-brand underline">← Quality findings</Link>
        <h1 className="mt-1">Review decision</h1>
        <p className="text-sm text-muted mt-1">Compare the source row with its normalized preview, then record an audited decision with a justification.</p>
      </div>
      {finding.loading && <Loading label="Loading record" />}
      {finding.error && <ErrorSummary title="Record unavailable" message={finding.error.message} requestId={finding.error.requestId} />}
      {finding.data && !item && <ErrorSummary title="Finding not found" message="It may belong to another run or no longer exist." />}
      {item && (
        <>
          <Panel title={`Row ${item.row_number} · ${item.rule_id} — ${RULE_TITLES[item.rule_id] ?? ""}`}>
            <div className="flex flex-wrap items-center gap-3">
              <SeverityBadge severity={item.severity} />
              <span className="text-sm">{item.message}</span>
            </div>
            {Object.keys(item.details).length > 0 && (
              <pre className="mt-3 rounded bg-canvas p-3 mono text-xs overflow-x-auto">{JSON.stringify(item.details, null, 2)}</pre>
            )}
          </Panel>

          <div className="grid lg:grid-cols-2 gap-6">
            <Panel title="Source row" description="Values exactly as supplied (after trimming and Unicode normalisation).">
              <dl className="text-sm">
                {SOURCE_FIELDS.map((field) => (
                  <div key={field} className="grid grid-cols-[160px_1fr] gap-3 py-1.5 border-b border-border last:border-0">
                    <dt className="mono text-muted">{field}</dt>
                    <dd className={`mono break-all ${source[field] ? "" : "text-muted"}`}>{highlight(source[field], normalized[field])}</dd>
                  </div>
                ))}
                {Object.entries(item.unknown_columns ?? {}).map(([column, value]) => (
                  <div key={column} className="grid grid-cols-[160px_1fr] gap-3 py-1.5 border-b border-border last:border-0">
                    <dt className="mono text-muted" title="Unknown column (not mapped)">{column}</dt>
                    <dd className="mono break-all text-muted">{value}</dd>
                  </div>
                ))}
              </dl>
            </Panel>
            <Panel title="Normalized preview" description="What would be published if this record is accepted. Units are never converted.">
              <dl className="text-sm">
                {Object.entries(normalized).map(([field, value]) => (
                  <div key={field} className="grid grid-cols-[160px_1fr] gap-3 py-1.5 border-b border-border last:border-0">
                    <dt className="mono text-muted">{field}</dt>
                    <dd className={`mono break-all ${value === null || value === undefined ? "text-muted" : ""}`}>{value === null ? "—" : String(value)}</dd>
                  </div>
                ))}
              </dl>
              <p className="mt-3 text-xs text-muted">
                <Icons.info width={14} height={14} className="inline mr-1" />Highlighted values were normalised (for example a timestamp without an offset interpreted as UTC, or a decimal rewritten in canonical form).
              </p>
            </Panel>
          </div>

          {decided ? (
            <Panel title="Decision recorded">
              <p className="text-sm">
                <strong className={decided.decision === "accept" ? "text-success" : "text-ink"}>{decided.decision === "accept" ? "Accepted" : "Rejected"}</strong> by {decided.actor} at {formatDateTime(decided.decided_at)}.
              </p>
              <p className="mt-2 text-sm">Justification: {decided.reason}</p>
              <p className="mt-3 text-sm text-muted">Decisions are append-only. A different outcome requires a corrected source file and a new import run.</p>
              <Link href={`/imports/${runId}/findings`} className="mt-3 inline-block text-brand underline">Back to findings</Link>
            </Panel>
          ) : item.disposition === "review_required" ? (
            <Panel title="Record a decision" description="The decision and justification are written to the append-only audit trail.">
              <fieldset className="space-y-2">
                <legend className="text-sm font-semibold">Decision</legend>
                <label className="flex items-center gap-2 text-sm"><input type="radio" name="decision" value="accept" checked={decision === "accept"} onChange={() => setDecision("accept")} /> Accept — publish this record{item.rule_id === "DQ-002" ? " and retire the earlier occurrence of the same identifier" : ""}</label>
                <label className="flex items-center gap-2 text-sm"><input type="radio" name="decision" value="reject" checked={decision === "reject"} onChange={() => setDecision("reject")} /> Reject — exclude this record from publication</label>
              </fieldset>
              <label htmlFor="reason" className="block mt-4 text-sm font-medium">Justification <span className="text-muted font-normal">(3–500 characters, required)</span></label>
              <textarea id="reason" value={reason} onChange={(e) => setReason(e.target.value)} minLength={3} maxLength={500} rows={3} className="mt-1 w-full rounded-md border border-border bg-surface px-3 py-2 text-sm" aria-describedby="reason-help" />
              <p id="reason-help" className="text-xs text-muted mt-1">Describe why this value is the correct one. Do not enter clinical interpretations or real identifiers.</p>
              {error && <div className="mt-3"><ErrorSummary title="Decision not recorded" message={error.message} requestId={error.requestId} /></div>}
              <div className="mt-4 flex items-center gap-3">
                <Button onClick={() => setConfirmOpen(true)} disabled={reason.trim().length < 3}>Continue</Button>
                <Link href={`/imports/${runId}/findings`} className="text-sm text-muted underline">Cancel</Link>
              </div>
              {confirmOpen && (
                <div role="dialog" aria-modal="true" aria-labelledby="confirm-title" className="mt-4 rounded-lg border border-warning/40 bg-warning-soft p-4">
                  <h3 id="confirm-title" className="font-semibold text-sm flex items-center gap-2"><Icons.alert className="text-warning" />Confirm irreversible decision</h3>
                  <p className="mt-2 text-sm">You are about to <strong>{decision}</strong> row {item.row_number}. This cannot be undone or edited later.</p>
                  <div className="mt-3 flex gap-2">
                    <Button variant={decision === "reject" ? "danger" : "primary"} onClick={() => void submit()} disabled={busy}>{busy ? "Recording…" : `Confirm ${decision}`}</Button>
                    <Button variant="secondary" onClick={() => setConfirmOpen(false)}>Go back</Button>
                  </div>
                </div>
              )}
            </Panel>
          ) : (
            <Panel title="Not reviewable">
              <p className="text-sm">Records in disposition “{item.disposition}” cannot be decided by review. Hard-invalid records require a corrected source file and a new import.</p>
            </Panel>
          )}
        </>
      )}
    </div>
  );
}

function highlight(source: string | undefined, normalized: unknown): React.ReactNode {
  if (!source) return <span className="text-muted">(empty)</span>;
  const normalizedText = normalized === null || normalized === undefined ? null : String(normalized);
  const differs = normalizedText !== null && normalizedText !== source && !source.endsWith(normalizedText) && normalizedText !== source;
  return differs ? <mark className="bg-warning-soft text-ink rounded px-0.5">{source}</mark> : source;
}
