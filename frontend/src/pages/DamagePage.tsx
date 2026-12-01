import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Play, X } from "lucide-react";
import { apiRequest } from "../lib/api";
import { useAuth } from "../context/AuthContext";
import type { DamageAssessmentItem } from "../types/rescueiq";
import { Card, SectionHeader, SeverityBadge, VerificationBadge } from "../components/ui/Primitives";

export function DamagePage({ incidentId }: { incidentId: string }) {
  const qc = useQueryClient();
  const { hasPermission } = useAuth();
  const { data: items = [], isLoading } = useQuery({
    queryKey: ["damage", incidentId],
    queryFn: () => apiRequest<DamageAssessmentItem[]>(`/incidents/${incidentId}/damage`),
    enabled: Boolean(incidentId),
  });

  const runMut = useMutation({
    mutationFn: () => apiRequest(`/incidents/${incidentId}/damage/analyze`, { method: "POST" }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["damage", incidentId] });
      void qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });

  const verifyMut = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: string }) =>
      apiRequest(`/incidents/${incidentId}/verify`, {
        method: "POST",
        body: JSON.stringify({
          entity_type: "damage_assessment",
          entity_id: id,
          decision,
          notes: `Damage verification: ${decision}`,
        }),
      }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["damage", incidentId] }),
  });

  return (
    <div className="space-y-4">
      <SectionHeader
        title="Building & Infrastructure Damage Assessment"
        subtitle="Aerial structural damage screening, flood-exposed facilities, and road obstruction indicators."
        actions={
          <button
            type="button"
            onClick={() => runMut.mutate()}
            disabled={runMut.isPending}
            className="inline-flex items-center gap-1.5 rounded bg-[var(--color-primary)] px-3 py-1.5 text-xs font-semibold text-white"
          >
            <Play className="h-3.5 w-3.5" aria-hidden="true" />
            {runMut.isPending ? "Analyzing..." : "Run Damage Screening"}
          </button>
        }
      />

      <div
        role="note"
        className="rounded border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-800 dark:text-amber-200"
      >
        <strong>Engineering Disclaimer:</strong> Aerial and satellite imagery cannot certify structural safety. Ground engineering inspection is required before re-entry.
      </div>

      {isLoading ? (
        <Card>Loading damage assessments...</Card>
      ) : (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {items.map((item) => (
            <Card key={item.id} className="space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-mono-tech text-sm font-semibold">
                  {item.structure_id || item.id}
                </span>
                <VerificationBadge status={item.verification_status} />
              </div>
              <div className="flex items-center gap-2 text-xs">
                <SeverityBadge
                  severity={
                    item.damage_category === "major" || item.damage_category === "collapsed"
                      ? "Critical"
                      : "High"
                  }
                />
                <span className="uppercase font-semibold">{item.damage_category.replace(/_/g, " ")}</span>
                <span className="font-mono-tech">Conf: {(item.confidence * 100).toFixed(1)}%</span>
              </div>
              <p className="text-xs text-[var(--color-muted-foreground)]">{item.notes}</p>
              <div className="font-mono-tech text-[11px] text-[var(--color-muted-foreground)]">
                Source: {item.source_imagery} • Coords:{" "}
                {item.latitude !== null && item.longitude !== null
                  ? `${item.latitude.toFixed(5)}, ${item.longitude.toFixed(5)}`
                  : "Unavailable"}
              </div>
              {hasPermission("verify:approve") && (
                <div className="flex gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => verifyMut.mutate({ id: item.id, decision: "verified" })}
                    className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2.5 py-1 text-xs font-semibold text-white"
                  >
                    <Check className="h-3.5 w-3.5" aria-hidden="true" /> Verify
                  </button>
                  <button
                    type="button"
                    onClick={() => verifyMut.mutate({ id: item.id, decision: "rejected" })}
                    className="inline-flex items-center gap-1 rounded bg-red-600 px-2.5 py-1 text-xs font-semibold text-white"
                  >
                    <X className="h-3.5 w-3.5" aria-hidden="true" /> Reject
                  </button>
                </div>
              )}
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
