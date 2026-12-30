"use client";

import Link from "next/link";
import { use, useState } from "react";
import { ApiRequestError, apiFetch } from "@/lib/api";
import { bytes, formatDateTime, integer, percent, shortHash } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import type { AuditEvent, ImportRun, Page, Snapshot } from "@/lib/types";
import { Icons } from "@/components/icons";
import { Protected } from "@/components/Protected";
import { Button, EmptyState, ErrorSummary, KeyValue, Loading, Panel, Stat, StatusBadge } from "@/components/ui";

const STAGES = ["uploaded", "preflight_passed", "validating", "review_required", "ready_to_publish", "published"] as const;

export default function RunDetailPage({ params }: { params: Promise<{ runId: string }> }) {
  const { runId } = use(params);
  return <RunDetail runId={runId} />;
}

function RunDetail({ runId }: { runId: string }) {
  const [publishing, setPublishing] = useState(false);
  const [publishError, setPublishError] = useState<ApiRequestError | null>(null);
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const run = useApi<ImportRun>(`/imports/${runId}`);
  const events = useApi<Page<AuditEvent>>(`/audit-events?run_id=${runId}&limit=100`, [run.data?.status]);
  const data = run.data;

  const publish = async () => {
    setPublishing(true);
    setPublishError(null);
    try {
      setSnapshot(await apiFetch<Snapshot>(`/imports/${runId}/publish`, { method: "POST" }));
      await run.reload();
    } catch (err) {
      setPublishError(err instanceof ApiRequestError ? err : new ApiRequestError(0, null, String(err)));
    } finally {
      setPublishing(false);
    }
  };

  const stageIndex = data ? STAGES.indexOf(data.status === "failed" ? "uploaded" : (data.status as (typeof STAGES)[number])) : -1;
  const canPublish = data?.status === "ready_to_publish";

  return (
    <Protected>
      <div className="space-y-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <Link href="/imports" className="text-sm text-brand underline">← Imports</Link>
            <h1 className="mt-1">{data?.label ?? "Run"}</h1>
            <p className="text-sm text-muted mt-1 mono">{runId}</p>
          </div>
          {data && <StatusBadge status={data.status} />}
        </div>
        {run.loading && <Loading label="Loading run" />}
        {run.error && <ErrorSummary title="Run unavailable" message={run.error.message} requestId={run.error.requestId} />}
        {data && (
          <>
            {data.status === "failed" && (
              <ErrorSummary title="Run failed" message={`Failure code: ${data.failure_code ?? "unknown"}. Inspect the preflight findings below; correct the file and upload again.`} />
            )}
            <Panel title="Lifecycle" description="Each stage is recorded as an audited status change.">
              <ol className="flex flex-wrap gap-2" aria-label="Run stages">
                {STAGES.map((stage, index) => (
                  <li key={stage} className={`flex items-center gap-2 rounded-full px-3 py-1 text-xs font-semibold ${data.status === "failed" ? (index === 0 ? "bg-error-soft text-error" : "bg-canvas text-muted") : index < stageIndex ? "bg-success-soft text-success" : index === stageIndex ? "bg-brand text-white" : "bg-canvas text-muted"}`}>
                    {index < stageIndex || index === stageIndex ? <Icons.check width={14} height={14} /> : <Icons.info width={14} height={14} />}
                    {stage.replace(/_/g, " ")}
                  </li>
                ))}
              </ol>
            </Panel>
            <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
              <Stat label="Raw records" value={integer(data.totals?.raw ?? 0)} hint={`${integer(data.totals?.unique_rows ?? 0)} unique`} />
              <Stat label="Valid" value={integer(data.totals?.valid ?? 0)} tone="success" />
              <Stat label="Quarantined" value={integer(data.totals?.quarantined ?? 0)} hint={percent(data.totals?.raw ? data.totals.quarantined / data.totals.raw : null)} tone="error" />
              <Stat label="Review" value={integer((data.totals?.review_required ?? 0) + (data.totals?.accepted_after_review ?? 0) + (data.totals?.rejected_after_review ?? 0))} hint={`${integer(data.totals?.review_required ?? 0)} undecided`} tone="warning" />
              <Stat label="Exact duplicates" value={integer(data.totals?.exact_duplicates ?? 0)} hint="suppressed" />
            </div>
            <div className="grid lg:grid-cols-2 gap-6">
              <Panel title="Source and provenance">
                <KeyValue items={[
                  { label: "Source SHA-256", value: <span className="mono" title={data.checksum_sha256}>{data.checksum_sha256}</span> },
                  { label: "File", value: `${data.original_filename} (${bytes(data.byte_size)})` },
                  { label: "Format", value: data.format.toUpperCase() },
                  { label: "Schema version", value: <span className="mono">{data.schema_version}</span> },
                  { label: "Rule version", value: <span className="mono">{data.rule_version}</span> },
                  { label: "Started", value: formatDateTime(data.started_at) },
                  { label: "Finished", value: formatDateTime(data.finished_at) },
                  { label: "Imported by", value: data.created_by?.display_name ?? "—" },
                ]} />
              </Panel>
              <Panel title="Next step" description="Publication writes an immutable snapshot with normalized records and FHIR resources in one transaction.">
                {data.status === "published" ? (
                  <div className="space-y-3">
                    <p className="text-sm">Published as <strong>snapshot {data.snapshot_id?.slice(0, 8)}</strong>.</p>
                    <div className="flex flex-wrap gap-2">
                      <Link href={`/fhir?snapshot_id=${data.snapshot_id}`} className="text-brand underline">Open FHIR explorer</Link>
                      <Link href={`/analytics?run_id=${data.id}`} className="text-brand underline">Open analytics</Link>
                      <a href={`/api/v1/runs/${data.id}/export`} className="text-brand underline">Download canonical export</a>
                    </div>
                  </div>
                ) : canPublish ? (
                  <div className="space-y-3">
                    <p className="text-sm">All review decisions are complete. {integer((data.totals?.valid ?? 0) + (data.totals?.accepted_after_review ?? 0))} records will be published; {integer((data.totals?.quarantined ?? 0) + (data.totals?.rejected_after_review ?? 0))} are excluded.</p>
                    <Button onClick={() => void publish()} disabled={publishing}>{publishing ? "Publishing…" : "Publish snapshot"}</Button>
                    {publishError && <ErrorSummary title="Publication not possible" message={publishError.message} />}
                  </div>
                ) : data.status === "review_required" ? (
                  <p className="text-sm">Resolve the <Link href={`/imports/${data.id}/findings?disposition=review_required`} className="text-brand underline">{integer(data.totals?.review_required ?? 0)} record(s) awaiting review</Link> before publishing.</p>
                ) : (
                  <p className="text-sm text-muted">No action available in status {data.status}.</p>
                )}
              </Panel>
            </div>
            <Panel title="Findings by rule" description="Count of findings per rule for this run.">
              <FindingsSummary runId={data.id} />
            </Panel>
            <Panel title="Audit trail for this run" description="Status changes, decisions and publication events.">
              {events.data && events.data.items.length > 0 ? (
                <table className="table">
                  <caption className="sr-only">Audit events</caption>
                  <thead><tr><th scope="col">Time</th><th scope="col">Actor</th><th scope="col">Action</th><th scope="col">Request ID</th></tr></thead>
                  <tbody>
                    {events.data.items.map((e) => (
                      <tr key={e.id}><td>{formatDateTime(e.occurred_at)}</td><td>{e.actor?.display_name ?? "system"}</td><td className="mono">{e.action}</td><td className="mono">{shortHash(e.request_id, 16)}</td></tr>
                    ))}
                  </tbody>
                </table>
              ) : events.error ? <p className="text-sm text-muted">Your role does not permit reading the audit trail for this run.</p> : <EmptyState title="No audit events visible" />}
            </Panel>
          </>
        )}
      </div>
    </Protected>
  );
}

function FindingsSummary({ runId }: { runId: string }) {
  const findings = useApi<Page<{ rule_id: string; severity: string }>>(`/imports/${runId}/findings?limit=100`, []);
  if (findings.loading) return <Loading label="Counting findings" />;
  if (findings.error) return <p className="text-sm text-muted">Findings are not available for your role.</p>;
  const counts = new Map<string, { error: number; warning: number; info: number }>();
  for (const item of findings.data?.items ?? []) {
    const entry = counts.get(item.rule_id) ?? { error: 0, warning: 0, info: 0 };
    entry[item.severity as "error" | "warning" | "info"] += 1;
    counts.set(item.rule_id, entry);
  }
  return (
    <ul className="space-y-2 text-sm">
      {[...counts.entries()].sort().map(([rule, c]) => (
        <li key={rule} className="flex items-center gap-3">
          <span className="mono font-semibold w-16">{rule}</span>
          <span className="text-error">{c.error} error</span>
          <span className="text-warning">{c.warning} review</span>
          <span className="text-muted">{c.info} info</span>
        </li>
      ))}
    </ul>
  );
}
