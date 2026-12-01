import { useQuery } from "@tanstack/react-query";
import { Settings } from "lucide-react";
import { apiRequest } from "../lib/api";
import { useAuth } from "../context/AuthContext";
import { useTheme } from "../context/ThemeContext";
import { Card, SectionHeader } from "../components/ui/Primitives";

export function SettingsPage() {
  const { user } = useAuth();
  const { theme, toggleTheme } = useTheme();

  const { data: status } = useQuery({
    queryKey: ["system-status"],
    queryFn: () => apiRequest<Record<string, unknown>>("/system/status"),
  });

  return (
    <div className="space-y-4">
      <SectionHeader
        title="Platform Settings & Integration Status"
        subtitle="Active Google Cloud / AI integrations, theme preferences, and authenticated operator RBAC permissions."
      />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card className="space-y-3">
          <h2 className="font-mono-tech flex items-center gap-2 text-sm font-semibold">
            <Settings className="h-4 w-4 text-[var(--color-secondary)]" aria-hidden="true" />
            Display &amp; Accessibility
          </h2>
          <div className="flex items-center justify-between text-xs">
            <span>Current Theme Mode: <strong className="uppercase">{theme}</strong></span>
            <button
              type="button"
              onClick={toggleTheme}
              className="rounded bg-[var(--color-primary)] px-3 py-1.5 font-semibold text-white"
            >
              Toggle Light / Dark
            </button>
          </div>
          <div className="rounded bg-[var(--color-muted)]/60 p-3 text-xs">
            <div className="font-semibold">Authenticated Operator</div>
            <div className="mt-1 font-mono-tech">{user?.email} ({user?.role})</div>
            <div className="mt-2 flex flex-wrap gap-1">
              {(user?.permissions || []).map((p) => (
                <span key={p} className="font-mono-tech rounded bg-[var(--color-card)] px-1.5 py-0.5 text-[10px]">
                  {p}
                </span>
              ))}
            </div>
          </div>
        </Card>

        <Card className="space-y-2">
          <h2 className="font-mono-tech text-sm font-semibold">Active Ecosystem Integrations</h2>
          {status ? (
            <dl className="grid grid-cols-2 gap-2 text-xs">
              {Object.entries(status).map(([k, v]) => (
                <div key={k} className="rounded border border-[var(--color-border)] p-2">
                  <dt className="text-[10px] uppercase text-[var(--color-muted-foreground)]">
                    {k.replace(/_/g, " ")}
                  </dt>
                  <dd className="font-mono-tech mt-0.5 font-semibold">{String(v)}</dd>
                </div>
              ))}
            </dl>
          ) : (
            <p className="text-xs text-[var(--color-muted-foreground)]">Loading system status...</p>
          )}
        </Card>
      </div>
    </div>
  );
}
