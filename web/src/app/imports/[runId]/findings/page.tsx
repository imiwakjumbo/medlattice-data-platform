"use client";

import Link from "next/link";
import { Suspense, use, useState } from "react";
import { useSearchParams } from "next/navigation";
import { queryString } from "@/lib/api";
import { integer, RULE_TITLES } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import type { FindingsPage, ImportRun } from "@/lib/types";
import { Protected } from "@/components/Protected";
import { DispositionBadge, EmptyState, ErrorSummary, Loading, Panel, SeverityBadge } from "@/components/ui";

export default function FindingsPage({ params }: { params: Promise<{ runId: string }> }) {
  const { runId } = use(params);
  return (
    <Protected>
      <Suspense fallback={<Loading label="Loading findings" />}>
        <FindingsTable runId={runId} />
      </Suspense>
    </Protected>
  );
}

function FindingsTable({ runId }: { runId: string }) {
  const search = useSearchParams();
  const [rule, setRule] = useState(search.get("rule_id") ?? "");
  const [severity, setSeverity] = useState(search.get("severity") ?? "");
  const [disposition, setDisposition] = useState(search.get("disposition") ?? "");
  const [sort, setSort] = useState<"row_number" | "severity" | "rule_id">(search.get("sort") === "severity" ? "severity" : "row_number");
  const [order, setOrder] = useState<"asc" | "desc">(search.get("order") === "desc" ? "desc" : "asc");
  const run = useApi<ImportRun>(`/imports/${runId}`);
  const page = useApi<FindingsPage>(`/imports/${runId}/findings${queryString({ rule_id: rule, severity, disposition, sort, order, limit: 100 })}`, [rule, severity, disposition, sort, order]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <Link href={`/imports/${runId}`} className="text-sm text-brand underline">← Run detail</Link>
          <h1 className="mt-1">Quality findings</h1>
          <p className="text-sm text-muted mt-1">{run.data?.label} · rule set <span className="mono">{run.data?.rule_version}</span></p>
        </div>
        <div>
          <label htmlFor="sort" className="block text-xs font-semibold uppercase text-muted">Sort by</label>
          <div className="flex gap-2">
            <select id="sort" value={sort} onChange={(e) => setSort(e.target.value as typeof sort)} className="mt-1 rounded-md border border-border bg-surface px-3 py-1.5 text-sm">
              <option value="row_number">Row</option>
              <option value="severity">Severity</option>
              <option value="rule_id">Rule</option>
            </select>
            <select aria-label="Sort order" value={order} onChange={(e) => setOrder(e.target.value as typeof order)} className="mt-1 rounded-md border border-border bg-surface px-3 py-1.5 text-sm">
              <option value="asc">Ascending</option>
              <option value="desc">Descending</option>
            </select>
          </div>
        </div>
      </div>
      <Panel>
        <div className="grid sm:grid-cols-3 gap-3">
          <div>
            <label htmlFor="filter-rule" className="block text-xs font-semibold uppercase text-muted">Rule</label>
            <select id="filter-rule" value={rule} onChange={(e) => setRule(e.target.value)} className="mt-1 w-full rounded-md border border-border bg-surface px-3 py-1.5 text-sm">
              <option value="">All rules</option>
              {Object.entries(RULE_TITLES).map(([id, title]) => <option key={id} value={id}>{id} — {title}</option>)}
            </select>
          </div>
          <div>
            <label htmlFor="filter-severity" className="block text-xs font-semibold uppercase text-muted">Severity</label>
            <select id="filter-severity" value={severity} onChange={(e) => setSeverity(e.target.value)} className="mt-1 w-full rounded-md border border-border bg-surface px-3 py-1.5 text-sm">
              <option value="">All</option>
              <option value="error">Error</option>
              <option value="warning">Review</option>
              <option value="info">Info</option>
            </select>
          </div>
          <div>
            <label htmlFor="filter-disposition" className="block text-xs font-semibold uppercase text-muted">Disposition</label>
            <select id="filter-disposition" value={disposition} onChange={(e) => setDisposition(e.target.value)} className="mt-1 w-full rounded-md border border-border bg-surface px-3 py-1.5 text-sm">
              <option value="">All</option>
              <option value="quarantined">Quarantined</option>
              <option value="review_required">Awaiting review</option>
              <option value="accepted_after_review">Accepted after review</option>
              <option value="rejected_after_review">Rejected after review</option>
              <option value="valid">Valid</option>
            </select>
          </div>
        </div>
      </Panel>
      {page.loading && <Loading label="Loading findings" />}
      {page.error && <ErrorSummary title="Findings unavailable" message={page.error.message} requestId={page.error.requestId} />}
      {page.data && page.data.items.length === 0 && <EmptyState title={disposition === "review_required" ? "Nothing awaiting review" : "No findings match these filters"} body="Adjust the filters or upload a fixture with seeded defects." />}
      {page.data && page.data.items.length > 0 && (
        <Panel title={`${integer(page.data.count)} finding${page.data.count === 1 ? "" : "s"}`} description="Row numbers refer to data rows in the uploaded file (the header is not counted).">
          <table className="table">
            <caption className="sr-only">Validation findings</caption>
            <thead>
              <tr><th scope="col">Row</th><th scope="col">Rule</th><th scope="col">Severity</th><th scope="col">Field</th><th scope="col">Reason</th><th scope="col">Disposition</th><th scope="col"><span className="sr-only">Actions</span></th></tr>
            </thead>
            <tbody>
              {page.data.items.map((f) => (
                <tr key={f.id}>
                  <td className="tabular-nums">{f.row_number ?? "—"}</td>
                  <td><span className="mono font-semibold">{f.rule_id}</span><div className="text-xs text-muted">{RULE_TITLES[f.rule_id] ?? f.rule_id}</div></td>
                  <td><SeverityBadge severity={f.severity} /></td>
                  <td className="mono">{f.field_path}</td>
                  <td className="max-w-md">{f.message}</td>
                  <td><DispositionBadge disposition={f.disposition} /></td>
                  <td>
                    {f.disposition === "review_required" && (
                      <Link href={`/imports/${runId}/findings/${f.id}`} className="text-brand underline">Review</Link>
                    )}
                    {f.decision && <span className="text-xs text-muted">{f.decision.decision === "accept" ? "Accepted" : "Rejected"}: {f.decision.reason}</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Panel>
      )}
    </div>
  );
}
