"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense } from "react";
import React, { useEffect, useState } from "react";
import { Icons } from "./icons";
import type { IconProps } from "./icons";
import { useAuth } from "@/lib/auth";
import { ROLE_LABEL } from "@/lib/format";

const NAV: { href: string; label: string; icon: (p: IconProps) => React.ReactElement; anyOf: string[] }[] = [
  { href: "/", label: "Overview", icon: Icons.overview, anyOf: [] },
  { href: "/imports", label: "Imports", icon: Icons.upload, anyOf: ["import:create", "runs:read:any"] },
  { href: "/imports?filter=review", label: "Validation Queue", icon: Icons.queue, anyOf: ["findings:read"] },
  { href: "/fhir", label: "Approved Data & FHIR", icon: Icons.fhir, anyOf: ["fhir:read"] },
  { href: "/analytics", label: "Analytics", icon: Icons.analytics, anyOf: ["analytics:read"] },
  { href: "/audit", label: "Audit", icon: Icons.audit, anyOf: ["audit:read:any", "audit:read:own"] },
  { href: "/methodology", label: "Help & Methodology", icon: Icons.help, anyOf: [] },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <Suspense fallback={null}>
      <ShellInner>{children}</ShellInner>
    </Suspense>
  );
}

function ShellInner({ children }: { children: React.ReactNode }) {
  const { user, signOut } = useAuth();
  const pathname = usePathname();
  const search = useSearchParams();
  const queueView = search.get("filter") === "review";
  const router = useRouter();
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    setMenuOpen(false);
  }, [pathname]);

  const handleSignOut = async () => {
    await signOut();
    router.push("/login");
  };

  return (
    <div className="min-h-screen flex">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:bg-surface focus:px-3 focus:py-2 focus:rounded">
        Skip to main content
      </a>
      <aside className="hidden lg:flex w-64 shrink-0 flex-col border-r border-border bg-surface" aria-label="Primary navigation">
        <Link href="/" className="flex items-center px-5 py-4 border-b border-border" aria-label="MedLattice home">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src="/brand/medlattice-logo.png" alt="MedLattice, healthcare data quality and interoperability platform" className="h-9 w-auto" />
        </Link>
        <nav className="flex-1 py-4">
          <ul className="space-y-1 px-3">
            {NAV.filter((item) => item.anyOf.length === 0 || item.anyOf.some((c) => user?.capabilities.includes(c))).map((item) => {
              const base = item.href.split("?")[0];
              const isQueue = item.href.includes("filter=review");
              const onImports = pathname === "/imports";
              const active = isQueue
                ? onImports && queueView
                : base === "/"
                  ? pathname === "/"
                  : base === "/imports"
                    ? (onImports && !queueView) || pathname.startsWith("/imports/")
                    : pathname === base || pathname.startsWith(base + "/");
              const Icon = item.icon;
              return (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    aria-current={active ? "page" : undefined}
                    className={`flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                      active ? "bg-brand-soft text-brand" : "text-ink hover:bg-canvas"
                    }`}
                  >
                    <Icon />
                    {item.label}
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>
        <div className="px-5 py-4 border-t border-border text-xs text-muted">
          MedLattice™ v0.1 · rule set dq-rules/1.0
        </div>
      </aside>

      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-20 bg-surface border-b border-border">
          <div className="flex items-center gap-3 px-4 lg:px-8 h-14">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src="/brand/medlattice-logo.png" alt="" className="h-7 w-auto lg:hidden" aria-hidden="true" />
            <span className="lg:hidden font-semibold text-brand">MedLattice™</span>
            <span className="inline-flex items-center gap-2 rounded-full bg-accent-soft text-[#066a65] px-3 py-1 text-xs font-semibold tracking-wide uppercase">
              <span aria-hidden="true">◆</span> Demo · Synthetic data
            </span>
            <div className="flex-1" />
            <div className="relative">
              <button
                type="button"
                className="flex items-center gap-2 rounded-md border border-border bg-surface px-3 py-1.5 text-sm hover:bg-canvas"
                aria-haspopup="menu"
                aria-expanded={menuOpen}
                onClick={() => setMenuOpen((open) => !open)}
              >
                <Icons.user />
                <span className="hidden sm:inline">{user?.display_name}</span>
                <span className="text-xs text-muted">({user ? ROLE_LABEL[user.role] : ""})</span>
              </button>
              {menuOpen && (
                <div role="menu" className="absolute right-0 mt-2 w-56 rounded-md border border-border bg-surface shadow-lg py-1">
                  <div className="px-3 py-2 text-xs text-muted">
                    Signed in as <strong className="text-ink">{user?.username}</strong>
                    <br />
                    Role: {user ? ROLE_LABEL[user.role] : ""}
                  </div>
                  <button type="button" role="menuitem" onClick={handleSignOut} className="w-full flex items-center gap-2 px-3 py-2 text-sm text-error hover:bg-error-soft text-left">
                    <Icons.logout /> Sign out
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>
        <main id="main" tabIndex={-1} className="flex-1 px-4 lg:px-8 py-6 max-w-[1200px] w-full mx-auto outline-none">
          {children}
        </main>
      </div>
    </div>
  );
}
