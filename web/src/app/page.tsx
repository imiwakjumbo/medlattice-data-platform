"use client";

import Link from "next/link";
import { useState } from "react";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { formatDateTime, integer, percent, reconcile, STATUS_LABEL } from "@/lib/format";
import type { Overview as OverviewData } from "@/lib/types";
import { Icons } from "@/components/icons";
import { Protected } from "@/components/Protected";
import { EmptyState, ErrorSummary, Loading, Panel, Stat, StatusBadge, Button } from "@/components/ui";

const RATE_LABELS: { key: "valid" | "quarantined" | "review_required" | "accepted_after_review" | "rejected_after_review"; label: string; cls: string }[] = [
  { key: "valid", label: "Valid", cls: "bg-success" },
  { key: "quarantined", label: "Quarantined", cls: "bg-error" },
  { key: "review_required", label: "Awaiting review", cls: "bg-warning" },
  { key: "accepted_after_review", label: "Accepted after review", cls: "bg-accent" },
  { key: "rejected_after_review", label: "Rejected after review", cls: "bg-muted" },
];

export default function OverviewPage() {
  const [source, setSource] = useState<"" | "csv" | "json">("");
  const { data, loading, error, reload } = useApi<OverviewData>(`/analytics/overview${source ? `?source=${source}` : ""}`, [source]);
  const { user } = useAuth();
  const canImport = user?.capabilities.includes("import:create") ?? false;
  const totals = data?.totals ?? null;
  const reconciliation = reconcile(totals);

  return (
    <Protected>
      <div className="space-y-6">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1>Overview</h1>
            <p className="text-sm text-muted mt-1">
              Synthetic laboratory intake, validation dispositions and publication status across all import runs.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <label htmlFor="source-filter" className="text-sm text-muted">Source</label>
            <select
              id="source-filter"
              value={source}
              onChange={(e) => setSource(e.target.value as "" | "csv" | "json")}
              className="rounded-md border border-border bg-surface px-3 py-1.5 text-sm"
            >
              <option value="">All sources</option>
              <option value="csv">CSV</option>
              <option value="json">JSON</option>
            </select>
            <Button variant="secondary" onClick={() => void reload()}>
              <Icons.search /> Refresh
            </Button>
          </div>
        </div>

        {loading && <Loading label="Loading overview" />}
        {error && <ErrorSummary title="Overview unavailable" message={error.message} requestId={error.requestId} />}
        {data && !loading && (
          <>
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
              <Stat label="Import runs" value={integer(data.runs)} hint={`${data.published_snapshots} published snapshots`} />
              <Stat label="Records processed" value={integer(totals?.raw ?? 0)} hint={`${integer(totals?.unique_rows ?? 0)} unique rows`} />
              <Stat label="Publishable" value={integer((totals?.valid ?? 0) + (totals?.accepted_after_review ?? 0))} hint="valid + accepted after review" tone="success" />
              <Stat label="Quarantined" value={integer(totals?.quarantined ?? 0)} hint={percent(totals && totals.raw ? totals.quarantined / totals.raw : null)} tone="error" />
            </div>

            <Panel title="Record dispositions" description="Every processed record has exactly one disposition; the segments sum to the processed total.">
              {totals && totals.raw > 0 ? (
                <>
                  <div className="flex h-4 w-full overflow-hidden rounded" role="img" aria-label={`Disposition breakdown of ${totals.raw} records`}>
                    {RATE_LABELS.map((segment) => {
                      const value = totals[segment.key];
                      return value > 0 ? <div key={segment.key} className={`${segment.cls} h-full`} style={{ width: `${(value / totals.raw) * 100}%` }} title={`${segment.label}: ${value}`} /> : null;
                    })}
                  </div>
                  <table className="table mt-4">
                    <caption className="sr-only">Record dispositions</caption>
                    <thead>
                      <tr><th scope="col">Disposition</th><th scope="col">Records</th><th scope="col">Share</th></tr>
                    </thead>
                    <tbody>
                      {RATE_LABELS.map((segment) => (
                        <tr key={segment.key}>
                          <td><span className={`inline-block h-2.5 w-2.5 rounded-sm mr-2 ${segment.cls}`} aria-hidden="true" />{segment.label}</td>
                          <td className="tabular-nums">{integer(totals[segment.key])}</td>
                          <td className="tabular-nums">{percent(totals[segment.key] / totals.raw)}</td>
                        </tr>
                      ))}
                      <tr className="font-semibold">
                        <td>Total processed</td>
                        <td className="tabular-nums">{integer(totals.raw)}</td>
                        <td className="tabular-nums">{reconciliation.balanced ? "Reconciled" : "Does not reconcile"}</td>
                      </tr>
                    </tbody>
                  </table>
                </>
              ) : (
                <EmptyState
                  title="No records processed yet"
                  body={canImport ? "Import a synthetic CSV or JSON fixture to populate the overview." : "Published runs will appear here once a data engineer imports and publishes a synthetic dataset."}
                  action={canImport ? <Link href="/imports" className="text-brand underline">Go to Imports</Link> : undefined}
                />
              )}
            </Panel>

            <Panel title="Recent runs" description="Latest import attempts with lifecycle status.">
              {data.recent_runs.length === 0 ? (
                <EmptyState title="No import runs" />
              ) : (
                <table className="table">
                  <caption className="sr-only">Recent import runs</caption>
                  <thead><tr><th scope="col">Label</th><th scope="col">Status</th><th scope="col">Started</th><th scope="col">Format</th></tr></thead>
                  <tbody>
                    {data.recent_runs.map((run) => (
                      <tr key={run.id}>
                        <td><Link href={`/imports/${run.id}`} className="text-brand underline decoration-brand/30">{run.label}</Link></td>
                        <td><StatusBadge status={run.status} /></td>
                        <td>{formatDateTime(run.started_at)}</td>
                        <td className="mono uppercase">{run.format}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </Panel>
          </>
        )}
      </div>
    </Protected>
  );
}
