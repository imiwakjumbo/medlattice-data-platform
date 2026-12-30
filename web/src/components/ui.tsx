"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { DISPOSITION_LABEL, SEVERITY_LABEL, STATUS_LABEL } from "@/lib/format";
import type { Disposition, RunStatus, Severity } from "@/lib/types";
import { Icons } from "./icons";

type Tone = "neutral" | "brand" | "accent" | "success" | "warning" | "error";

const TONE: Record<Tone, string> = {
  neutral: "bg-canvas text-muted border-border",
  brand: "bg-brand-soft text-brand border-brand/30",
  accent: "bg-accent-soft text-[#066a65] border-accent/40",
  success: "bg-success-soft text-success border-success/30",
  warning: "bg-warning-soft text-warning border-warning/30",
  error: "bg-error-soft text-error border-error/30",
};

export function Badge({ tone = "neutral", icon, children }: { tone?: Tone; icon?: ReactNode; children: ReactNode }) {
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${TONE[tone]}`}>
      {icon}
      {children}
    </span>
  );
}

const SEVERITY_TONE: Record<Severity, Tone> = { error: "error", warning: "warning", info: "accent" };
const SEVERITY_ICON = { error: Icons.x, warning: Icons.alert, info: Icons.info };

export function SeverityBadge({ severity }: { severity: Severity }) {
  const Icon = SEVERITY_ICON[severity];
  return (
    <Badge tone={SEVERITY_TONE[severity]} icon={<Icon />}>
      {SEVERITY_LABEL[severity]}
    </Badge>
  );
}

const STATUS_TONE: Record<RunStatus, Tone> = {
  uploaded: "neutral",
  preflight_passed: "neutral",
  validating: "brand",
  review_required: "warning",
  ready_to_publish: "accent",
  published: "success",
  failed: "error",
};

export function StatusBadge({ status }: { status: RunStatus }) {
  const Icon = status === "published" ? Icons.check : status === "failed" ? Icons.x : status === "review_required" ? Icons.alert : Icons.info;
  return (
    <Badge tone={STATUS_TONE[status]} icon={<Icon />}>
      {STATUS_LABEL[status]}
    </Badge>
  );
}

const DISPOSITION_TONE: Record<Disposition, Tone> = {
  incoming: "neutral",
  valid: "success",
  quarantined: "error",
  review_required: "warning",
  accepted_after_review: "success",
  rejected_after_review: "neutral",
};

export function DispositionBadge({ disposition }: { disposition: Disposition | null }) {
  if (!disposition) return <span className="text-xs text-muted">Dataset level</span>;
  return <Badge tone={DISPOSITION_TONE[disposition]}>{DISPOSITION_LABEL[disposition]}</Badge>;
}

export function Stat({ label, value, hint, tone = "neutral" }: { label: string; value: string | number; hint?: string; tone?: Tone }) {
  return (
    <div className={`rounded-lg border p-4 bg-surface ${tone === "neutral" ? "border-border" : TONE[tone].replace("bg-", "border-")}`}>
      <div className="text-xs font-semibold uppercase tracking-wide text-muted">{label}</div>
      <div className="mt-1 text-2xl font-semibold tabular-nums">{value}</div>
      {hint && <div className="mt-1 text-xs text-muted">{hint}</div>}
    </div>
  );
}

export function Panel({ title, description, actions, children, className = "" }: { title?: string; description?: string; actions?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-lg border border-border bg-surface ${className}`} aria-labelledby={title ? undefined : undefined}>
      {(title || actions) && (
        <div className="flex items-start justify-between gap-4 border-b border-border px-5 py-4">
          <div>
            {title && <h2 className="text-base font-semibold">{title}</h2>}
            {description && <p className="mt-0.5 text-sm text-muted">{description}</p>}
          </div>
          {actions && <div className="flex items-center gap-2 shrink-0">{actions}</div>}
        </div>
      )}
      <div className="p-5">{children}</div>
    </section>
  );
}

export function EmptyState({ title, body, action }: { title: string; body?: string; action?: ReactNode }) {
  return (
    <div className="rounded-lg border border-dashed border-border bg-canvas p-8 text-center">
      <Icons.info className="mx-auto text-muted" width={28} height={28} />
      <h3 className="mt-3 text-base font-semibold">{title}</h3>
      {body && <p className="mt-1 text-sm text-muted max-w-md mx-auto">{body}</p>}
      {action && <div className="mt-4 flex justify-center">{action}</div>}
    </div>
  );
}

export function Loading({ label = "Loading" }: { label?: string }) {
  return (
    <div className="flex items-center gap-3 text-sm text-muted py-8 justify-center" role="status" aria-live="polite">
      <span className="h-4 w-4 rounded-full border-2 border-brand border-t-transparent animate-spin" aria-hidden="true" />
      {label}…
    </div>
  );
}

export function ErrorSummary({ title, message, requestId, children }: { title: string; message: string; requestId?: string; children?: ReactNode }) {
  return (
    <div role="alert" className="rounded-lg border border-error/30 bg-error-soft p-4 text-sm">
      <div className="flex items-start gap-2 font-semibold text-error">
        <Icons.x className="mt-0.5 shrink-0" /> {title}
      </div>
      <p className="mt-1 text-ink">{message}</p>
      {requestId && <p className="mt-1 text-xs text-muted mono">Request ID: {requestId}</p>}
      {children}
    </div>
  );
}

export function Button({ variant = "primary", children, className = "", ...props }: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "danger" }) {
  const styles = {
    primary: "bg-brand text-white hover:bg-brand-dark disabled:bg-muted",
    secondary: "bg-surface border border-border text-ink hover:bg-canvas",
    danger: "bg-error text-white hover:opacity-90",
  }[variant];
  return (
    <button
      type="button"
      {...props}
      className={`inline-flex items-center justify-center gap-2 rounded-md px-4 py-2 text-sm font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-60 ${styles} ${className}`}
    >
      {children}
    </button>
  );
}

export function InlineLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <Link href={href} className="text-brand underline decoration-brand/30 hover:decoration-brand">
      {children}
    </Link>
  );
}

export function KeyValue({ items }: { items: { label: string; value: ReactNode }[] }) {
  return (
    <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-3 text-sm">
      {items.map((item) => (
        <div key={item.label}>
          <dt className="text-xs font-semibold uppercase tracking-wide text-muted">{item.label}</dt>
          <dd className="mt-0.5 break-all">{item.value}</dd>
        </div>
      ))}
    </dl>
  );
}
