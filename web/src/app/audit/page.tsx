"use client";

import Link from "next/link";
import { useState } from "react";
import { queryString } from "@/lib/api";
import { formatDateTime, shortHash } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import type { AuditEvent, Page } from "@/lib/types";
import { Protected } from "@/components/Protected";
import { Badge, EmptyState, ErrorSummary, Loading, Panel } from "@/components/ui";

export default function AuditPage() {
  const [runId, setRunId] = useState("");
  const [action, setAction] = useState("");
  const page = useApi<{ items: AuditEvent[]; next_cursor: string | null; count: number; scope: string }>(`/audit-events${queryString({ run_id: runId, action, limit: 100 })}`, [runId, action]);

  return (
    <Protected>
      <div className="space-y-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1>Audit trail</h1>
            <p className="text-sm text-muted mt-1">Append-only events: who did what, when, to which object, under which request and rule version. Raw record values are never stored in events.</p>
          </div>
          {page.data && <Badge tone={page.data.scope === "all" ? "brand" : "accent"}>{page.data.scope === "all" ? "All actors (reviewer)" : "Your own activity"}</Badge>}
        </div>
        <Panel>
          <div className="grid sm:grid-cols-2 gap-3">
            <div>
              <label htmlFor="audit-run" className="block text-xs font-semibold uppercase text-muted">Run ID</label>
              <input id="audit-run" value={runId} onChange={(e) => setRunId(e.target.value)} placeholder="00000000-…" className="mt-1 w-full rounded-md border border-border bg-surface px-3 py-1.5 text-sm mono" />
            </div>
            <div>
              <label htmlFor="audit-action" className="block text-xs font-semibold uppercase text-muted">Action</label>
              <input id="audit-action" value={action} onChange={(e) => setAction(e.target.value)} placeholder="run.published" className="mt-1 w-full rounded-md border border-border bg-surface px-3 py-1.5 text-sm mono" />
            </div>
          </div>
        </Panel>
        {page.loading && <Loading label="Loading events" />}
        {page.error && <ErrorSummary title="Audit trail unavailable" message={page.error.message} requestId={page.error.requestId} />}
        {page.data && page.data.items.length === 0 && <EmptyState title="No events match" />}
        {page.data && page.data.items.length > 0 && (
          <Panel title={`${page.data.count} event${page.data.count === 1 ? "" : "s"}`}>
            <table className="table">
              <caption className="sr-only">Audit events</caption>
              <thead><tr><th scope="col">Time (UTC)</th><th scope="col">Actor</th><th scope="col">Action</th><th scope="col">Target</th><th scope="col">Request ID</th><th scope="col">Run</th></tr></thead>
              <tbody>
                {page.data.items.map((e) => (
                  <tr key={e.id}>
                    <td className="whitespace-nowrap">{formatDateTime(e.occurred_at)}</td>
                    <td>{e.actor?.display_name ?? <span className="text-muted">anonymous</span>}</td>
                    <td className="mono">{e.action}</td>
                    <td className="mono text-xs">{e.target_type}{e.target_id ? ` · ${shortHash(e.target_id, 12)}` : ""}</td>
                    <td className="mono text-xs">{shortHash(e.request_id, 16)}</td>
                    <td>{e.run_id ? <Link href={`/imports/${e.run_id}`} className="text-brand underline">{shortHash(e.run_id, 8)}</Link> : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Panel>
        )}
      </div>
    </Protected>
  );
}
