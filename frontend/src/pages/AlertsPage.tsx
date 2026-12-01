import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, Check } from "lucide-react";
import { apiRequest } from "../lib/api";
import type { AlertItem } from "../types/rescueiq";
import { Card, SectionHeader, SeverityBadge } from "../components/ui/Primitives";

export function AlertsPage({ incidentId }: { incidentId: string }) {
  const qc = useQueryClient();
  const { data: alerts = [] } = useQuery({
    queryKey: ["alerts", incidentId],
    queryFn: () => apiRequest<AlertItem[]>(`/incidents/${incidentId}/alerts`),
    enabled: Boolean(incidentId),
  });

  const ackMut = useMutation({
    mutationFn: (alertId: string) => apiRequest(`/alerts/${alertId}/acknowledge`, { method: "POST" }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["alerts", incidentId] });
      void qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });

  return (
    <div className="space-y-4">
      <SectionHeader
        title="Alerts & Deduplicated Notifications"
        subtitle="SHA-256 scoped alert deduplication across survivor detections, flood shifts, and infrastructure damage."
      />

      <div className="space-y-2.5">
        {alerts.length === 0 ? (
          <Card>
            <p className="text-sm text-[var(--color-muted-foreground)]">No alerts recorded for this incident.</p>
          </Card>
        ) : (
          alerts.map((a) => (
            <Card key={a.id} className="flex flex-wrap items-center justify-between gap-3">
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <Bell className="h-4 w-4 text-amber-500" aria-hidden="true" />
                  <SeverityBadge severity={a.severity} />
                  <span className="font-mono-tech text-sm font-semibold">{a.title}</span>
                </div>
                <p className="text-xs text-[var(--color-muted-foreground)]">{a.message}</p>
              </div>
              {a.acknowledged ? (
                <span className="rounded bg-emerald-500/15 px-2.5 py-1 text-xs font-semibold text-emerald-700 dark:text-emerald-300">
                  Acknowledged
                </span>
              ) : (
                <button
                  type="button"
                  onClick={() => ackMut.mutate(a.id)}
                  className="inline-flex items-center gap-1 rounded bg-[var(--color-primary)] px-3 py-1.5 text-xs font-semibold text-white"
                >
                  <Check className="h-3.5 w-3.5" aria-hidden="true" /> Acknowledge
                </button>
              )}
            </Card>
          ))
        )}
      </div>
    </div>
  );
}
