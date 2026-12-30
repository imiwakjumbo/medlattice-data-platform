"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { apiFetch, readToken, storeToken } from "./api";
import type { Role, User } from "./types";

interface AuthState {
  user: User | null;
  ready: boolean;
  signIn: (username: string, password: string) => Promise<User>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);

  const signOut = useCallback(async () => {
    try {
      await apiFetch("/auth/logout", { method: "POST" });
    } catch {
      // the session is discarded locally regardless
    }
    storeToken(null);
    setUser(null);
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      if (!readToken()) {
        setReady(true);
        return;
      }
      try {
        const me = await apiFetch<User>("/auth/me", { onUnauthorized: () => storeToken(null) });
        if (!cancelled) setUser(me);
      } catch {
        storeToken(null);
      } finally {
        if (!cancelled) setReady(true);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const signIn = useCallback(async (username: string, password: string) => {
    const result = await apiFetch<{ token: string; user: User }>("/auth/login", { method: "POST", body: { username, password } });
    storeToken(result.token);
    setUser(result.user);
    return result.user;
  }, []);

  const value = useMemo(() => ({ user, ready, signIn, signOut }), [user, ready, signIn, signOut]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider");
  return context;
}

export function can(role: Role | undefined, capability: string): boolean {
  if (!role) return false;
  const grants: Record<Role, string[]> = {
    data_engineer: ["import", "findings", "review", "publish", "analytics", "fhir", "audit:own"],
    analyst: ["analytics", "fhir"],
    reviewer_admin: ["findings", "review", "analytics", "fhir", "audit"],
  };
  return grants[role].includes(capability);
}
