"use client";

import Link from "next/link";
import { Protected } from "@/components/Protected";
import { Panel } from "@/components/ui";

const RULES = [
  ["DQ-001", "Required synthetic patient key", "error", "The key must be present."],
  ["DQ-002", "Observation identifier unique", "error / review", "Missing identifier → error. Same (patient, identifier) with different content → review."],
  ["DQ-003", "Timestamps", "error / info", "Unparseable → error. No offset or date-only → info (normalised to UTC, never rejected for that alone)."],
  ["DQ-004", "Measurement value", "error", "Non-numeric, ≤ 0, missing without a reason, unknown absent reason, invalid status or unit on an absent value → error."],
  ["DQ-005", "Test code and unit", "error", "Code must be in the synthetic catalog; unit must be allowed for the test. Units are never converted."],
  ["DQ-006", "References", "error", "Report groups must agree on date and patient; JSON reports must list existing observations of the same patient."],
  ["DQ-007", "Exact duplicate", "error", "Row content identical to an earlier row in the same run; the first occurrence is retained."],
  ["DQ-008", "Temporal order", "error", "recorded_at must not precede observed_at; a report date must not precede its observations."],
  ["DQ-009", "Unknown columns", "info", "Columns outside the schema are kept as evidence and never mapped."],
  ["DQ-010", "Synthetic namespace", "error", "Keys must match SYN-P###; identifier-like values (10-digit numbers, e-mails) are rejected."],
];

export default function MethodologyPage() {
  return (
    <Protected>
      <div className="space-y-6 max-w-5xl">
        <div>
          <h1>Help & methodology</h1>
          <p className="text-sm text-muted mt-1">How records are validated, how metrics are defined, what the FHIR subset covers and how to reproduce the demonstration.</p>
        </div>

        <Panel title="What MedLattice™ is — and is not">
          <p className="text-sm">MedLattice™ is a portfolio demonstration of a healthcare data-quality and interoperability workflow: import, validate, review, publish, analyse and export synthetic laboratory records. It is <strong>not</strong> an electronic health record, a clinical device, a diagnostic tool or a FHIR server. Nothing here is clinical advice, and no regulatory certification or clinical validation is claimed.</p>
        </Panel>

        <Panel title="Validation rule set dq-rules/1.0" description="Every finding carries a rule ID, severity, field path and reason.">
          <table className="table">
            <caption className="sr-only">Validation rules</caption>
            <thead><tr><th scope="col">Rule</th><th scope="col">Name</th><th scope="col">Severity</th><th scope="col">Behaviour</th></tr></thead>
            <tbody>
              {RULES.map(([id, name, severity, behaviour]) => (
                <tr key={id}><td className="mono font-semibold">{id}</td><td>{name}</td><td>{severity}</td><td className="text-sm">{behaviour}</td></tr>
              ))}
            </tbody>
          </table>
          <p className="mt-3 text-xs text-muted">Dispositions: any error → quarantined (cannot be published); no error but a review finding → awaiting an authorised decision; otherwise valid. Accepting an ambiguous duplicate retires the earlier occurrence so identities stay unique.</p>
        </Panel>

        <Panel title="Metric definitions" description="Each rate is reported with its numerator and denominator.">
          <dl className="text-sm space-y-2">
            <dt className="font-semibold">Completeness</dt><dd className="text-muted">populated required fields ÷ eligible required fields (observation records).</dd>
            <dt className="font-semibold">Validity</dt><dd className="text-muted">records without a blocking finding ÷ processed records.</dd>
            <dt className="font-semibold">Exact-duplicate rate</dt><dd className="text-muted">confirmed exact duplicates ÷ processed records.</dd>
            <dt className="font-semibold">Quarantine rate</dt><dd className="text-muted">quarantined records ÷ processed records.</dd>
            <dt className="font-semibold">Review rate</dt><dd className="text-muted">records sent to review (decided or pending) ÷ processed records.</dd>
          </dl>
          <p className="mt-3 text-xs text-muted">These are data-quality measures over synthetic fixtures. They are not clinical accuracy, prevalence or performance indicators.</p>
        </Panel>

        <Panel title="FHIR R4 subset" description="FHIR 4.0.1 — Patient, Observation, DiagnosticReport and collection Bundles.">
          <ul className="text-sm list-disc pl-5 space-y-1">
            <li>Resource IDs are derived deterministically from logical keys, so identical input yields an identical export hash.</li>
            <li>Codes use the synthetic system <code className="mono">http://medlattice.example/fhir/synthetic-lab-codes</code>; units use UCUM code strings without terminology validation.</li>
            <li>Validation is bounded: required elements, primitive types and local reference integrity only. No profiles, invariants, extensions, search parameters or terminology bindings.</li>
            <li>Not supported: FHIR search/history, write operations, SMART on FHIR, HL7 v2, DHIS2. No CapabilityStatement is published.</li>
          </ul>
        </Panel>

        <Panel title="Fixture generation" description="Deterministic, seeded, synthetic.">
          <p className="text-sm">All fixtures are produced by <code className="mono">fixtures/generate.py</code> with seeded NumPy draws and fixed base timestamps; regenerating gives byte-identical files recorded in <code className="mono">fixtures/MANIFEST.json</code>. Seeded-defect fixtures ship with an oracle listing every expected finding; the validation engine never reads the oracle. Identifiers use the <code className="mono">SYN-P###</code> namespace and names the form “Synthetic Person 001”.</p>
        </Panel>

        <Panel title="Reproducing the demonstration">
          <ol className="text-sm list-decimal pl-5 space-y-1">
            <li>Copy <code className="mono">.env.example</code> to <code className="mono">.env</code> and run <code className="mono">python3 scripts/gen_env.py</code> to generate local secrets.</li>
            <li>Start the stack with <code className="mono">docker compose up --build</code> (or follow the README for a rootless PostgreSQL setup).</li>
            <li>Sign in as <code className="mono">demo_engineer</code>, upload <code className="mono">fixtures/csv/fixture_seeded_defects.csv</code>, review the ambiguous duplicate, publish the snapshot, then open Analytics and the FHIR explorer.</li>
            <li>Re-upload the same file: the API replays the identical run instead of creating a duplicate (HTTP 200, <code className="mono">idempotent_replay</code>).</li>
          </ol>
          <p className="mt-3 text-sm">Full instructions, architecture and test evidence: see the repository <Link href="https://github.com/imiwakjumbo/medlattice-data-platform" className="text-brand underline">README</Link> and <code className="mono">docs/</code>.</p>
        </Panel>
      </div>
    </Protected>
  );
}
