"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { AppShell } from "./AppShell";
import { useAuth } from "@/lib/auth";
import { Loading } from "./ui";

/** Wraps authenticated screens: redirects to /login when no session exists. */
export function Protected({ children }: { children: React.ReactNode }) {
  const { user, ready } = useAuth();
  const router = useRouter();
  useEffect(() => {
    if (ready && !user) router.replace("/login");
  }, [ready, user, router]);
  if (!ready || !user) return <Loading label="Opening workspace" />;
  return <AppShell>{children}</AppShell>;
}
