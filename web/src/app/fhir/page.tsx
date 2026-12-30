"use client";

import Link from "next/link";
import { Suspense, use, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useApi } from "@/lib/useApi";
import { queryString } from "@/lib/api";
import { formatDateTime, shortHash } from "@/lib/format";
import type { FhirIndexItem, ImportRun, Page } from "@/lib/types";
import { Protected } from "@/components/Protected";
import { EmptyState, ErrorSummary, KeyValue, Loading, Panel } from "@/components/ui";

const TYPES = ["Patient", "Observation", "DiagnosticReport"] as const;
type ResourceType = (typeof TYPES)[number];

export default function FhirPage() {
  return (
    <Protected>
      <Suspense fallback={<Loading label="Loading FHIR explorer" />}>
        <Explorer />
      </Suspense>
    </Protected>
  );
}

function Explorer() {
  const search = useSearchParams();
  const [snapshotId, setSnapshotId] = useState<string>(search.get("snapshot_id") ?? "");
  const [type, setType] = useState<ResourceType | "">("");
  const [selected, setSelected] = useState<{ type: ResourceType; id: string; snapshot: string } | null>(null);
  const snapshots = useApi<Page<ImportRun>>("/imports?status=published&limit=25", []);
  const index = useApi<Page<FhirIndexItem>>(`/fhir/resources${queryString({ snapshot_id: snapshotId || undefined, resource_type: type || undefined, limit: 100 })}`, [snapshotId, type]);
  const resource = useApi<Record<string, unknown>>(selected ? `/fhir/${selected.type}/${selected.id}${queryString({ snapshot_id: selected.snapshot })}` : null, [selected?.id]);

  return (
    <div className="space-y-6">
      <div>
        <h1>Approved data & FHIR explorer</h1>
        <p className="text-sm text-muted mt-1">Read-only view of the bounded FHIR R4 subset (Patient, Observation, DiagnosticReport) published from approved runs.</p>
      </div>
      <Panel>
        <div className="grid sm:grid-cols-2 gap-3">
          <div>
            <label htmlFor="snapshot" className="block text-xs font-semibold uppercase text-muted">Published snapshot</label>
            <select id="snapshot" value={snapshotId} onChange={(e) => { setSnapshotId(e.target.value); setSelected(null); }} className="mt-1 w-full rounded-md border border-border bg-surface px-3 py-1.5 text-sm">
              <option value="">Latest published</option>
              {snapshots.data?.items.filter((r) => r.snapshot_id).map((r) => <option key={r.snapshot_id} value={r.snapshot_id!}>{r.label} — {shortHash(r.snapshot_id, 8)}</option>)}
            </select>
          </div>
          <div>
            <label htmlFor="type" className="block text-xs font-semibold uppercase text-muted">Resource type</label>
            <select id="type" value={type} onChange={(e) => setType(e.target.value as ResourceType | "")} className="mt-1 w-full rounded-md border border-border bg-surface px-3 py-1.5 text-sm">
              <option value="">All types</option>
              {TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
            </select>
          </div>
        </div>
      </Panel>
      <div className="grid lg:grid-cols-[1fr_1.2fr] gap-6 items-start">
        <Panel title="Resources" description="Deterministic identifiers; each resource links to the source row it was derived from.">
          {index.loading && <Loading label="Listing resources" />}
          {index.error && <ErrorSummary title="Resources unavailable" message={index.error.message} requestId={index.error.requestId} />}
          {index.data && index.data.items.length === 0 && <EmptyState title="No published resources" body="Publish a run to populate the explorer." />}
          {index.data && index.data.items.length > 0 && (
            <ul className="divide-y divide-border max-h-[36rem] overflow-y-auto">
              {index.data.items.map((item) => (
                <li key={`${item.resource_type}/${item.id}`}>
                  <button
                    type="button"
                    onClick={() => setSelected({ type: item.resource_type, id: item.id, snapshot: item.snapshot_id })}
                    aria-pressed={selected?.id === item.id}
                    className={`w-full text-left px-2 py-2 rounded hover:bg-canvas ${selected?.id === item.id ? "bg-brand-soft" : ""}`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium text-sm">{item.resource_type}</span>
                      <span className="text-xs text-muted">row {item.source_row_number ?? "—"}</span>
                    </div>
                    <div className="mono text-xs text-muted break-all">{item.id}</div>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Panel>
        <Panel title={selected ? `${selected.type} JSON preview` : "Resource preview"} description="Validated against the bounded structural subset; local references resolve inside the same snapshot.">
          {!selected && <EmptyState title="Select a resource" body="Choose a resource on the left to inspect its FHIR JSON and provenance." />}
          {selected && resource.loading && <Loading label="Loading resource" />}
          {selected && resource.error && <ErrorSummary title="Resource unavailable" message={resource.error.message} requestId={resource.error.requestId} />}
          {selected && resource.data && (
            <>
              <pre className="rounded bg-canvas border border-border p-4 text-xs mono overflow-x-auto max-h-[28rem]">{JSON.stringify(resource.data, null, 2)}</pre>
              <div className="mt-4">
                <KeyValue items={[
                  { label: "Resource ID", value: <span className="mono">{selected.id}</span> },
                  { label: "Snapshot", value: <span className="mono">{selected.snapshot}</span> },
                  { label: "Reference", value: <span className="mono">{selected.type}/{selected.id}</span> },
                ]} />
              </div>
              <div className="mt-4 flex flex-wrap gap-4 text-sm">
                <a href={`/api/v1/fhir/Bundle?snapshot_id=${selected.snapshot}`} className="text-brand underline">Open snapshot bundle</a>
                <Link href="/methodology" className="text-brand underline">What is and is not validated</Link>
              </div>
            </>
          )}
        </Panel>
      </div>
      {snapshots.data && snapshots.data.items.length > 0 && (
        <Panel title="Published snapshots" description="Immutable publications with deterministic output hashes.">
          <ul className="space-y-2 text-sm">
            {snapshots.data.items.filter((r) => r.snapshot_id).map((r) => (
              <li key={r.snapshot_id} className="flex flex-wrap gap-3 items-center">
                <Link href={`/imports/${r.id}`} className="text-brand underline">{r.label}</Link>
                <span className="mono text-xs text-muted">snapshot {shortHash(r.snapshot_id, 12)}</span>
                <span className="text-xs text-muted">{formatDateTime(r.started_at)}</span>
              </li>
            ))}
          </ul>
        </Panel>
      )}
      <div className="rounded-lg border border-border bg-surface p-4 text-sm">
        <h2 className="text-sm font-semibold">Supported and unsupported operations</h2>
        <p className="mt-1 text-muted">Supported: read Patient/Observation/DiagnosticReport and paged collection bundles for a snapshot. Not supported: FHIR search or history, create/update/delete, SMART on FHIR, terminology validation, profiles or extensions. MedLattice™ is not a FHIR server and makes no conformance claim.</p>
      </div>
    </div>
  );
}

