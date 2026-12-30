"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiRequestError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Button, ErrorSummary } from "@/components/ui";

const DEMO_USERS = [
  { role: "Data Engineer", username: "demo_engineer" },
  { role: "Health Data Analyst", username: "demo_analyst" },
  { role: "Technical Reviewer", username: "demo_reviewer" },
];

export default function LoginPage() {
  const { user, ready, signIn } = useAuth();
  const router = useRouter();
  const [username, setUsername] = useState("demo_engineer");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<{ message: string; requestId?: string } | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (ready && user) router.replace("/");
  }, [ready, user, router]);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await signIn(username.trim(), password);
      router.replace("/");
    } catch (err) {
      if (err instanceof ApiRequestError) setError({ message: err.message, requestId: err.requestId });
      else setError({ message: "Sign-in failed. Check that the API is running." });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center px-4 bg-canvas">
      <div className="w-full max-w-md">
        <div className="flex flex-col items-center mb-8">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src="/brand/medlattice-logo.png" alt="MedLattice, healthcare data quality and interoperability platform" className="h-16 w-auto" />
          <p className="mt-4 text-sm text-muted text-center">
            Healthcare data quality, analytics and bounded FHIR R4 interoperability
            <br />
            <span className="font-semibold text-[#066a65]">Demonstration with synthetic records only</span>
          </p>
        </div>
        <form onSubmit={submit} className="rounded-xl border border-border bg-surface p-6 shadow-sm" aria-labelledby="login-title">
          <h1 id="login-title" className="text-xl font-semibold mb-5">Sign in</h1>
          {error && (
            <div className="mb-4">
              <ErrorSummary title="Sign-in unsuccessful" message={error.message} requestId={error.requestId} />
            </div>
          )}
          <label htmlFor="username" className="block text-sm font-medium">Username</label>
          <input
            id="username"
            name="username"
            autoComplete="username"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            className="mt-1 mb-4 w-full rounded-md border border-border bg-surface px-3 py-2 text-sm"
            required
          />
          <label htmlFor="password" className="block text-sm font-medium">Password</label>
          <input
            id="password"
            name="password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="mt-1 mb-6 w-full rounded-md border border-border bg-surface px-3 py-2 text-sm"
            required
            aria-describedby="password-help"
          />
          <p id="password-help" className="text-xs text-muted mb-4 -mt-4">
            Demo passwords are generated locally by <code className="mono">scripts/gen_env.py</code>; there are no default credentials.
          </p>
          <Button type="submit" disabled={busy} className="w-full">
            {busy ? "Signing in…" : "Sign in"}
          </Button>
        </form>
        <div className="mt-6 rounded-lg border border-border bg-surface p-4 text-sm">
          <h2 className="text-sm font-semibold mb-2">Demo identities</h2>
          <ul className="space-y-1 text-muted">
            {DEMO_USERS.map((u) => (
              <li key={u.username}>
                <button type="button" className="text-brand underline" onClick={() => setUsername(u.username)}>
                  {u.role}
                </button>{" "}
                <span className="mono">{u.username}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}
