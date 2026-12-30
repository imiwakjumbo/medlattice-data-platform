"use client";

import Link from "next/link";
import { Suspense, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { ApiRequestError, apiFetch, queryString } from "@/lib/api";
import { bytes, formatDateTime, integer, STATUS_LABEL } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import type { ImportRun, Page } from "@/lib/types";
import { Icons } from "@/components/icons";
import { Protected } from "@/components/Protected";
import { Button, EmptyState, ErrorSummary, Loading, Panel, StatusBadge } from "@/components/ui";

const ACCEPTED = ".csv,.json";
const MAX_BYTES = 5 * 1024 * 1024;

export default function ImportsPage() {
  return (
    <Suspense fallback={<Loading label="Loading imports" />}>
      <ImportsInner />
    </Suspense>
  );
}

function ImportsInner() {
  const search = useSearchParams();
  const { user } = useAuth();
  const canImport = user?.capabilities.includes("import:create") ?? false;
  const [status, setStatus] = useState(search.get("filter") === "review" ? "review_required" : "");
  const [source, setSource] = useState("");
  const [cursor, setCursor] = useState<string | null>(null);
  const [cursors, setCursors] = useState<(string | null)[]>([null]);
  const [uploaded, setUploaded] = useState<{ run: ImportRun; replay: boolean } | null>(null);
  const list = useApi<Page<ImportRun>>(`/imports${queryString({ status, source, limit: 25, cursor })}`, [status, source, cursor]);

  const goNext = () => {
    if (list.data?.next_cursor) {
      setCursors((prev) => [...prev, list.data!.next_cursor]);
      setCursor(list.data!.next_cursor);
    }
  };
  const goPrevious = () => {
    setCursors((prev) => prev.slice(0, -1));
    setCursor(cursors[cursors.length - 2] ?? null);
  };

  return (
    <Protected>
      <div className="space-y-6">
        <div>
          <h1>Imports</h1>
          <p className="text-sm text-muted mt-1">Upload synthetic laboratory exports and follow each run from intake to publication.</p>
        </div>

        {uploaded && <UploadConfirmation run={uploaded.run} replay={uploaded.replay} />}

        <div className="grid lg:grid-cols-[380px_1fr] gap-6 items-start">
          {canImport ? (
            <UploadForm onUploaded={(run, replay) => setUploaded({ run, replay })} />
          ) : (
            <Panel title="Upload synthetic dataset">
              <p className="text-sm text-muted">Your role can inspect runs and findings but cannot import datasets. Ask a data engineer to upload synthetic fixtures.</p>
            </Panel>
          )}
          <Panel title="Import runs" description="Most recent first. Analysts see published runs only.">
            <div className="flex flex-wrap gap-3 mb-4">
              <div>
                <label htmlFor="status-filter" className="block text-xs font-semibold uppercase text-muted">Status</label>
                <select id="status-filter" value={status} onChange={(e) => { setStatus(e.target.value); setCursor(null); setCursors([null]); }} className="mt-1 rounded-md border border-border bg-surface px-3 py-1.5 text-sm">
                  <option value="">All</option>
                  {Object.entries(STATUS_LABEL).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                </select>
              </div>
              <div>
                <label htmlFor="source-filter" className="block text-xs font-semibold uppercase text-muted">Source</label>
                <select id="source-filter" value={source} onChange={(e) => { setSource(e.target.value); setCursor(null); setCursors([null]); }} className="mt-1 rounded-md border border-border bg-surface px-3 py-1.5 text-sm">
                  <option value="">All</option>
                  <option value="csv">CSV</option>
                  <option value="json">JSON</option>
                </select>
              </div>
            </div>
            {list.loading && <Loading label="Loading runs" />}
            {list.error && <ErrorSummary title="Runs unavailable" message={list.error.message} requestId={list.error.requestId} />}
            {list.data && list.data.items.length === 0 && <EmptyState title="No import runs" body="Upload a synthetic fixture to create the first run." />}
            {list.data && list.data.items.length > 0 && (
              <>
                <table className="table">
                  <caption className="sr-only">Import runs</caption>
                  <thead><tr><th scope="col">Run</th><th scope="col">Status</th><th scope="col">Records</th><th scope="col">Quarantined</th><th scope="col">Review</th><th scope="col">Started</th></tr></thead>
                  <tbody>
                    {list.data.items.map((run) => (
                      <tr key={run.id}>
                        <td>
                          <Link href={`/imports/${run.id}`} className="text-brand underline decoration-brand/30 font-medium">{run.label}</Link>
                          <div className="text-xs text-muted mono">{run.id.slice(0, 8)} · {run.format.toUpperCase()} · {run.rule_version}</div>
                        </td>
                        <td><StatusBadge status={run.status} /></td>
                        <td className="tabular-nums">{integer(run.totals?.raw ?? 0)}</td>
                        <td className="tabular-nums">{integer(run.totals?.quarantined ?? 0)}</td>
                        <td className="tabular-nums">{integer(run.totals?.review_required ?? 0)}</td>
                        <td>{formatDateTime(run.started_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <div className="mt-3 flex items-center justify-between text-sm">
                  <span className="text-muted">Page {cursors.length}</span>
                  <div className="flex gap-2">
                    <Button variant="secondary" onClick={goPrevious} disabled={cursors.length === 1}>Previous</Button>
                    <Button variant="secondary" onClick={goNext} disabled={!list.data.next_cursor}>Next</Button>
                  </div>
                </div>
              </>
            )}
          </Panel>
        </div>
      </div>
    </Protected>
  );
}

function UploadForm({ onUploaded }: { onUploaded: (run: ImportRun, replay: boolean) => void }) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [label, setLabel] = useState("");
  const [schemaVersion, setSchemaVersion] = useState("medlattice-lab/1.0");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiRequestError | null>(null);

  const choose = (candidate: FileList | null) => {
    setError(null);
    if (!candidate || candidate.length === 0) return;
    const selected = candidate[0];
    if (!/\.(csv|json)$/i.test(selected.name)) {
      setError(new ApiRequestError(0, null, "Only .csv and .json files are accepted"));
      return;
    }
    if (selected.size > MAX_BYTES) {
      setError(new ApiRequestError(0, null, `File exceeds the ${bytes(MAX_BYTES)} limit`));
      return;
    }
    setFile(selected);
  };

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!file) return;
    setBusy(true);
    setError(null);
    const formData = new FormData();
    formData.append("file", file);
    formData.append("schema_version", schemaVersion);
    if (label.trim()) formData.append("label", label.trim());
    try {
      const result = await apiFetch<{ run: ImportRun; idempotent_replay: boolean }>("/imports", { method: "POST", formData });
      setFile(null);
      setLabel("");
      if (inputRef.current) inputRef.current.value = "";
      onUploaded(result.run, result.idempotent_replay);
    } catch (err) {
      setError(err instanceof ApiRequestError ? err : new ApiRequestError(0, null, String(err)));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Panel title="Upload synthetic dataset" description="CSV observations or JSON with reports. Files are processed synchronously.">
      <form onSubmit={submit} className="space-y-4">
        <label htmlFor="file" className="block text-sm font-medium">Synthetic dataset file</label>
        <div
          className={`rounded-lg border-2 border-dashed p-6 text-center ${dragging ? "border-accent bg-accent-soft" : "border-border bg-canvas"}`}
          onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => { e.preventDefault(); setDragging(false); choose(e.dataTransfer.files); }}
        >
          <Icons.upload className="mx-auto text-brand" width={28} height={28} />
          <p className="mt-2 text-sm font-medium">{file ? file.name : "Drag and drop a file here"}</p>
          <p className="text-xs text-muted mt-1">{file ? bytes(file.size) : `Accepted: ${ACCEPTED} · up to ${bytes(MAX_BYTES)}`}</p>
          <input ref={inputRef} id="file" name="file" type="file" accept={ACCEPTED} className="sr-only" onChange={(e) => choose(e.target.files)} required />
          <Button variant="secondary" className="mt-3" onClick={() => inputRef.current?.click()}>
            Choose file
          </Button>
        </div>
        <div>
          <label htmlFor="label" className="block text-sm font-medium">Label <span className="text-muted font-normal">(optional)</span></label>
          <input id="label" name="label" value={label} onChange={(e) => setLabel(e.target.value)} maxLength={200} className="mt-1 w-full rounded-md border border-border bg-surface px-3 py-2 text-sm" />
        </div>
        <div>
          <label htmlFor="schema_version" className="block text-sm font-medium">Schema version</label>
          <input id="schema_version" name="schema_version" value={schemaVersion} onChange={(e) => setSchemaVersion(e.target.value)} className="mt-1 w-full rounded-md border border-border bg-surface px-3 py-2 text-sm mono" required />
        </div>
        {error && (
          <ErrorSummary title="Upload rejected" message={error.message} requestId={error.requestId}>
            {error.details.length > 0 && (
              <ul className="mt-2 list-disc pl-5">
                {error.details.map((d, i) => <li key={i}><span className="mono">{d.field}</span> — {d.rule}</li>)}
              </ul>
            )}
            {error.runId && <p className="mt-2">A failed run was recorded: <Link href={`/imports/${error.runId}`} className="text-brand underline">view run</Link></p>}
          </ErrorSummary>
        )}
        <Button type="submit" disabled={!file || busy} className="w-full">{busy ? "Validating…" : "Upload and validate"}</Button>
      </form>
      <div className="mt-5 rounded-md bg-accent-soft border border-accent/30 p-3 text-xs text-ink">
        <strong>Synthetic data only.</strong> Identifiers must use the <code className="mono">SYN-P###</code> namespace.
        Plausible real identifiers are rejected by rule DQ-010. Never upload real patient records.
      </div>
      <details className="mt-3 text-xs text-muted">
        <summary className="cursor-pointer font-medium text-ink">Expected CSV columns</summary>
        <pre className="mt-2 overflow-x-auto rounded bg-canvas p-3 mono">{`synthetic_patient_key,observation_id,test_code,value,unit,
observed_at,recorded_at,result_status,data_absent_reason,
report_id,report_effective_date`}</pre>
        <p className="mt-2">Test codes: HGB, GLU, WBC, CREA. Timestamps: ISO 8601. Unknown columns are kept as evidence but never mapped (DQ-009).</p>
      </details>
    </Panel>
  );
}

function UploadConfirmation({ run, replay }: { run: ImportRun; replay: boolean }) {
  return (
    <div role="status" className="rounded-lg border border-success/30 bg-success-soft p-4 text-sm flex items-start gap-3">
      <Icons.check className="text-success mt-0.5" />
      <div>
        <p className="font-semibold">{replay ? "Identical import already exists — original run shown (idempotent replay):" : "Run created:"} {run.label}</p>
        <p className="text-muted">
          Status <strong>{STATUS_LABEL[run.status]}</strong> · {integer(run.totals?.raw ?? 0)} records · {integer(run.totals?.quarantined ?? 0)} quarantined · {integer(run.totals?.review_required ?? 0)} awaiting review.
        </p>
        <Link href={`/imports/${run.id}`} className="text-brand underline">Open run detail</Link>
      </div>
    </div>
  );
}
