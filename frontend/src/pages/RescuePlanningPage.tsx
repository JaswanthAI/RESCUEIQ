import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Play, Route, X } from "lucide-react";
import { apiRequest } from "../lib/api";
import { useAuth } from "../context/AuthContext";
import type { RiskAssessmentItem, RouteAssessmentItem } from "../types/rescueiq";
import { Card, SectionHeader, SeverityBadge, VerificationBadge } from "../components/ui/Primitives";

export function RescuePlanningPage({ incidentId }: { incidentId: string }) {
  const qc = useQueryClient();
  const { hasPermission } = useAuth();

  const { data: routes = [] } = useQuery({
    queryKey: ["routes", incidentId],
    queryFn: () => apiRequest<RouteAssessmentItem[]>(`/incidents/${incidentId}/routes`),
    enabled: Boolean(incidentId),
  });

  const { data: risks = [] } = useQuery({
    queryKey: ["risk", incidentId],
    queryFn: () => apiRequest<RiskAssessmentItem[]>(`/incidents/${incidentId}/risk`),
    enabled: Boolean(incidentId),
  });

  const assessMut = useMutation({
    mutationFn: () => apiRequest(`/incidents/${incidentId}/routes/assess`, { method: "POST" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["routes", incidentId] }),
  });

  const riskMut = useMutation({
    mutationFn: () => apiRequest(`/incidents/${incidentId}/risk/calculate`, { method: "POST" }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["risk", incidentId] });
      void qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });

  const verifyRouteMut = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: string }) =>
      apiRequest(`/incidents/${incidentId}/verify`, {
        method: "POST",
        body: JSON.stringify({
          entity_type: "route_assessment",
          entity_id: id,
          decision,
          notes: `Route accessibility verification: ${decision}`,
        }),
      }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["routes", incidentId] }),
  });

  const latestRisk = risks[0];

  return (
    <div className="space-y-4">
      <SectionHeader
        title="Intelligent Rescue Route Planning & Deterministic Risk"
        subtitle="Candidate routes intersected with flood hazards plus transparent deterministic disaster risk scoring."
        actions={
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => riskMut.mutate()}
              className="inline-flex items-center gap-1.5 rounded border border-[var(--color-border)] px-3 py-1.5 text-xs font-semibold hover:bg-[var(--color-muted)]"
            >
              <Play className="h-3.5 w-3.5" aria-hidden="true" />
              Recalculate Risk
            </button>
            <button
              type="button"
              onClick={() => assessMut.mutate()}
              className="inline-flex items-center gap-1.5 rounded bg-[var(--color-primary)] px-3 py-1.5 text-xs font-semibold text-white"
            >
              <Route className="h-3.5 w-3.5" aria-hidden="true" />
              Assess Candidate Routes
            </button>
          </div>
        }
      />

      {latestRisk && (
        <Card className="border-l-4 border-l-amber-600">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="text-xs font-semibold uppercase text-[var(--color-muted-foreground)]">
                Deterministic Risk Score ({latestRisk.calculation_method})
              </div>
              <div className="font-mono-tech mt-1 text-2xl font-bold">
                {latestRisk.numerical_score} / 100
              </div>
            </div>
            <div className="flex items-center gap-2">
              <SeverityBadge severity={latestRisk.risk_level} />
              <VerificationBadge status={latestRisk.human_verification_status} />
            </div>
          </div>
          <p className="mt-2 text-xs text-[var(--color-muted-foreground)]">{latestRisk.explanation}</p>
          <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
            {Object.entries(latestRisk.factor_breakdown).map(([k, v]) => (
              <div key={k} className="rounded bg-[var(--color-muted)]/60 p-2 text-xs">
                <div className="text-[10px] uppercase text-[var(--color-muted-foreground)]">
                  {k.replace(/_/g, " ")}
                </div>
                <div className="font-mono-tech font-bold">+{v} pts</div>
              </div>
            ))}
          </div>
        </Card>
      )}

      <div
        role="note"
        className="rounded border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-800 dark:text-amber-200"
      >
        <strong>Route Safety Rule:</strong> Candidate routes are never automatically classified as safe. Operational accessibility remains FALSE unless flood/road hazards are zero and human verification is approved.
      </div>

      <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
        {routes.map((r) => (
          <Card key={r.id} className="space-y-2.5">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <div className="font-mono-tech text-sm font-semibold">{r.destination_label}</div>
                <div className="text-xs text-[var(--color-muted-foreground)]">
                  {r.destination_type.toUpperCase()} • Source: {r.route_source}
                </div>
              </div>
              <VerificationBadge status={r.verification_status} />
            </div>

            <div className="grid grid-cols-3 gap-2 rounded bg-[var(--color-muted)]/50 p-2 text-xs">
              <div>
                <div className="text-[10px] text-[var(--color-muted-foreground)]">Distance</div>
                <div className="font-mono-tech font-semibold">{r.distance_km ?? "N/A"} km</div>
              </div>
              <div>
                <div className="text-[10px] text-[var(--color-muted-foreground)]">Est. Travel</div>
                <div className="font-mono-tech font-semibold">{r.estimated_travel_minutes ?? "N/A"} min</div>
              </div>
              <div>
                <div className="text-[10px] text-[var(--color-muted-foreground)]">Access Conf.</div>
                <div className="font-mono-tech font-semibold">
                  {(r.accessibility_confidence * 100).toFixed(0)}%
                </div>
              </div>
            </div>

            <div className="text-xs">
              <span className="font-semibold">Operationally Accessible:</span>{" "}
              <span className={r.operationally_accessible ? "text-emerald-500 font-bold" : "text-red-500 font-bold"}>
                {r.operationally_accessible ? "YES (Verified Clear)" : "NO (Unverified / Hazard Present)"}
              </span>
            </div>

            <ul className="list-disc pl-4 text-xs text-[var(--color-muted-foreground)]">
              {r.known_hazards.map((hz, i) => (
                <li key={i}>{hz}</li>
              ))}
            </ul>

            {hasPermission("routes:verify") && (
              <div className="flex gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => verifyRouteMut.mutate({ id: r.id, decision: "verified" })}
                  className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2.5 py-1 text-xs font-semibold text-white"
                >
                  <Check className="h-3.5 w-3.5" aria-hidden="true" /> Verify Route
                </button>
                <button
                  type="button"
                  onClick={() => verifyRouteMut.mutate({ id: r.id, decision: "rejected" })}
                  className="inline-flex items-center gap-1 rounded bg-red-600 px-2.5 py-1 text-xs font-semibold text-white"
                >
                  <X className="h-3.5 w-3.5" aria-hidden="true" /> Mark Blocked
                </button>
              </div>
            )}
          </Card>
        ))}
      </div>
    </div>
  );
}
