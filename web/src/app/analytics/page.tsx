"use client";

import Link from "next/link";
import { Suspense, use, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useApi } from "@/lib/useApi";
import { formatDateTime, integer, percent, RULE_TITLES } from "@/lib/format";
import type { ImportRun, Page, RunMetrics } from "@/lib/types";
import { Icons } from "@/components/icons";
import { Protected } from "@/components/Protected";
import { EmptyState, ErrorSummary, Loading, Panel, Stat } from "@/components/ui";

export default function AnalyticsPage() {
  return (
    <Protected>
      <Suspense fallback={<Loading label="Loading analytics" />}>
        <Analytics />
      </Suspense>
    </Protected>
  );
}

const DISPOSITIONS = ["valid", "quarantined", "review_required", "accepted_after_review", "rejected_after_review"] as const;
const DISPOSITION_COLORS: Record<(typeof DISPOSITIONS)[number], string> = { valid: "bg-success", quarantined: "bg-error", review_required: "bg-warning", accepted_after_review: "bg-accent", rejected_after_review: "bg-muted" };

function Analytics() {
  const search = useSearchParams();
  const [runId, setRunId] = useState<string>(search.get("run_id") ?? "");
  const runs = useApi<Page<ImportRun>>("/imports?limit=50", []);
  const metrics = useApi<RunMetrics>(runId ? `/runs/${runId}/metrics` : null, [runId]);
  const m = metrics.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1>Analytics</h1>
          <p className="text-sm text-muted mt-1">Data-quality metrics for one import run. Every rate shows its numerator and denominator.</p>
        </div>
        <div className="flex items-end gap-2">
          <div>
            <label htmlFor="run" className="block text-xs font-semibold uppercase text-muted">Import run</label>
            <select id="run" value={runId} onChange={(e) => setRunId(e.target.value)} className="mt-1 min-w-[20rem] rounded-md border border-border bg-surface px-3 py-1.5 text-sm">
              <option value="">Select a run</option>
              {runs.data?.items.map((r) => <option key={r.id} value={r.id}>{r.label} — {r.status.replace(/_/g, " ")}</option>)}
            </select>
          </div>
        </div>
      </div>

      <div className="rounded-lg border border-accent/40 bg-accent-soft p-3 text-sm flex items-start gap-2" role="note">
        <Icons.info className="text-[#066a65] mt-0.5 shrink-0" />
        <div>
          <strong>Sample-data notice.</strong> All figures describe synthetic demonstration records for the selected run. They are not prevalence estimates, clinical indicators or epidemiological evidence.
        </div>
      </div>

      {!runId && <EmptyState title="Choose an import run" body="Metrics are computed per run so that denominators stay explicit." />}
      {metrics.loading && runId && <Loading label="Computing metrics" />}
      {metrics.error && <ErrorSummary title="Metrics unavailable" message={metrics.error.message} requestId={metrics.error.requestId} />}
      {m && (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-3 gap-4">
            <MetricCard title="Completeness" metric={m.completeness} />
            <MetricCard title="Validity" metric={m.validity} />
            <MetricCard title="Acceptance" metric={m.acceptance_rate} />
            <MetricCard title="Exact-duplicate rate" metric={m.exact_duplicate_rate} />
            <MetricCard title="Quarantine rate" metric={m.quarantine_rate} />
            <MetricCard title="Review rate" metric={m.review_rate} />
          </div>

          <Panel title="Dispositions" description={`Denominator: ${integer(m.denominators.processed_records as number)} processed records (${integer(m.denominators.unique_rows as number)} unique rows).`}>
            <div className="flex h-4 w-full overflow-hidden rounded" role="img" aria-label="Disposition share">
              {DISPOSITIONS.map((d) => m.dispositions[d] > 0 ? <div key={d} className={`h-full border-r border-surface ${DISPOSITION_COLORS[d]}`} style={{ width: `${(m.dispositions[d] / (m.denominators.processed_records as number)) * 100}%` }} title={`${d}: ${m.dispositions[d]}`} /> : null)}
            </div>
            <table className="table mt-4">
              <caption className="sr-only">Dispositions</caption>
              <thead><tr><th scope="col">Disposition</th><th scope="col">Records</th><th scope="col">Share of processed</th></tr></thead>
              <tbody>
                {DISPOSITIONS.map((d) => (
                  <tr key={d}><td className="capitalize">{d.replace(/_/g, " ")}</td><td className="tabular-nums">{integer(m.dispositions[d])}</td><td className="tabular-nums">{percent(m.dispositions[d] / (m.denominators.processed_records as number || 1))}</td></tr>
                ))}
              </tbody>
            </table>
          </Panel>

          <div className="grid lg:grid-cols-2 gap-6">
            <Panel title="Findings by rule" description="Findings and affected records per rule in this run.">
              {m.rule_summary.length === 0 ? <EmptyState title="No findings" /> : (
                <table className="table">
                  <caption className="sr-only">Findings by rule</caption>
                  <thead><tr><th scope="col">Rule</th><th scope="col">Severity</th><th scope="col">Findings</th><th scope="col">Records</th></tr></thead>
                  <tbody>
                    {m.rule_summary.map((r) => (
                      <tr key={`${r.rule_id}-${r.severity}`}>
                        <td><span className="mono font-semibold">{r.rule_id}</span><div className="text-xs text-muted">{RULE_TITLES[r.rule_id] ?? ""}</div></td>
                        <td className="capitalize">{r.severity}</td>
                        <td className="tabular-nums">{integer(r.findings)}</td>
                        <td className="tabular-nums">{integer(r.records)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </Panel>
            <Panel title="Publishable observations by test and unit" description="Units are reported exactly as supplied; no conversion is performed.">
              {m.test_unit_breakdown.length === 0 ? <EmptyState title="No publishable observations" /> : (
                <table className="table">
                  <caption className="sr-only">Test and unit breakdown</caption>
                  <thead><tr><th scope="col">Test</th><th scope="col">Unit</th><th scope="col">Records</th><th scope="col">With value</th><th scope="col">Absent</th></tr></thead>
                  <tbody>
                    {m.test_unit_breakdown.map((b) => (
                      <tr key={`${b.test_code}-${b.unit ?? "none"}`}>
                        <td className="mono">{b.test_code}</td>
                        <td className="mono">{b.unit ?? "—"}</td>
                        <td className="tabular-nums">{integer(b.records)}</td>
                        <td className="tabular-nums">{integer(b.with_value)}</td>
                        <td className="tabular-nums">{integer(b.absent)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </Panel>
          </div>

          <Panel title="Field completeness" description="Populated required fields per slot over observation records.">
            <ul className="space-y-2 text-sm">
              {Object.entries(m.field_completeness).map(([slot, metric]) => (
                <li key={slot} className="grid grid-cols-[180px_1fr_120px] items-center gap-3">
                  <span className="mono text-muted">{slot}</span>
                  <div className="h-2 rounded bg-canvas overflow-hidden"><div className="h-full bg-accent" style={{ width: `${(metric.value ?? 0) * 100}%` }} /></div>
                  <span className="tabular-nums text-right">{percent(metric.value)} <span className="text-xs text-muted">({integer(metric.numerator)}/{integer(metric.denominator)})</span></span>
                </li>
              ))}
            </ul>
          </Panel>

          <Panel title="Download quality report" description="Aggregate counts, rule summary, denominators and finding messages. CSV cells are neutralised against spreadsheet formulas.">
            <div className="flex flex-wrap gap-3">
              <a href={`/api/v1/runs/${m.run_id}/quality-report?format=json`} className="inline-flex items-center gap-2 rounded-md bg-brand px-4 py-2 text-sm font-semibold text-white"><Icons.download /> JSON report</a>
              <a href={`/api/v1/runs/${m.run_id}/quality-report?format=csv`} className="inline-flex items-center gap-2 rounded-md border border-border bg-surface px-4 py-2 text-sm font-semibold"><Icons.download /> CSV report</a>
              {m.snapshot_id && <Link href={`/fhir?snapshot_id=${m.snapshot_id}`} className="inline-flex items-center gap-2 rounded-md border border-border bg-surface px-4 py-2 text-sm font-semibold">FHIR explorer</Link>}
            </div>
            <p className="mt-3 text-xs text-muted">Generated on demand from the database for run <span className="mono">{m.run_id}</span> · rule set <span className="mono">{m.rule_version}</span>.</p>
          </Panel>
        </>
      )}
    </div>
  );
}

function MetricCard({ title, metric }: { title: string; metric: { value: number | null; numerator: number; denominator: number; definition: string } }) {
  return (
    <Stat
      label={title}
      value={percent(metric.value)}
      hint={`${integer(metric.numerator)} / ${integer(metric.denominator)} · ${metric.definition}`}
    />
  );
}
