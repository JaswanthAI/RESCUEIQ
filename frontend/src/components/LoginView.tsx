import React, { useState } from "react";
import { ShieldCheck, Lock } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { ApiError } from "../lib/api";
import { Card } from "./ui/Primitives";

export function LoginView() {
  const { login } = useAuth();
  const [email, setEmail] = useState("commander@rescueiq.local");
  const [password, setPassword] = useState("RescueIQ!2026");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(email, password);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Authentication failed");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="flex min-h-screen items-center justify-center bg-[var(--color-background)] p-4">
      <Card className="w-full max-w-md p-6">
        <div className="mb-5 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-[var(--color-primary)] text-white">
            <ShieldCheck className="h-6 w-6" aria-hidden="true" />
          </div>
          <div>
            <h1 className="font-mono-tech text-xl font-bold tracking-tight">RESCUEIQ</h1>
            <p className="text-xs text-[var(--color-muted-foreground)]">
              Agentic Disaster Intelligence &amp; Emergency Response
            </p>
          </div>
        </div>

        {error && (
          <div
            role="alert"
            className="mb-4 rounded border border-red-500/50 bg-red-500/10 p-3 text-sm text-red-600 dark:text-red-300"
          >
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="login-email" className="mb-1 block text-xs font-semibold uppercase tracking-wide">
              Operator Email
            </label>
            <input
              id="login-email"
              type="email"
              required
              autoComplete="username"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full rounded border border-[var(--color-border)] bg-[var(--color-background)] px-3 py-2 text-sm"
            />
          </div>

          <div>
            <label htmlFor="login-password" className="mb-1 block text-xs font-semibold uppercase tracking-wide">
              Password
            </label>
            <input
              id="login-password"
              type="password"
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded border border-[var(--color-border)] bg-[var(--color-background)] px-3 py-2 text-sm"
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="flex w-full items-center justify-center gap-2 rounded bg-[var(--color-primary)] px-4 py-2.5 text-sm font-semibold text-white transition-opacity hover:opacity-90 disabled:opacity-60"
          >
            <Lock className="h-4 w-4" aria-hidden="true" />
            {submitting ? "Signing in..." : "Sign In to Command Centre"}
          </button>
        </form>

        <div className="mt-5 rounded border border-[var(--color-border)] bg-[var(--color-muted)]/60 p-3 text-xs text-[var(--color-muted-foreground)]">
          <div className="font-semibold text-[var(--color-foreground)]">Demonstration Accounts</div>
          <div className="mt-1 font-mono-tech">Commander: commander@rescueiq.local / RescueIQ!2026</div>
          <div className="font-mono-tech">Analyst: analyst@rescueiq.local / AnalystIQ!2026</div>
        </div>
      </Card>
    </main>
  );
}
