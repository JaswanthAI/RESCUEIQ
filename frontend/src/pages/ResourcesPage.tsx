import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, PackageCheck, Play, X } from "lucide-react";
import { apiRequest } from "../lib/api";
import { useAuth } from "../context/AuthContext";
import type { ResourceRecommendationItem } from "../types/rescueiq";
import { Card, SectionHeader, VerificationBadge } from "../components/ui/Primitives";

export function ResourcesPage({ incidentId }: { incidentId: string }) {
  const qc = useQueryClient();
  const { hasPermission } = useAuth();

  const { data: recs = [] } = useQuery({
    queryKey: ["resources", incidentId],
    queryFn: () => apiRequest<ResourceRecommendationItem[]>(`/incidents/${incidentId}/resources`),
    enabled: Boolean(incidentId),
  });

  const { data: inventory = [] } = useQuery({
    queryKey: ["inventory"],
    queryFn: () =>
      apiRequest<
        Array<{
          id: string;
          resource_type: string;
          name: string;
          quantity_available: number;
          unit: string;
          base_location: string;
          status: string;
        }>
      >("/resources/inventory"),
  });

  const recMut = useMutation({
    mutationFn: () => apiRequest(`/incidents/${incidentId}/resources/recommend`, { method: "POST" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["resources", incidentId] }),
  });

  const approveMut = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: string }) =>
      apiRequest(`/incidents/${incidentId}/verify`, {
        method: "POST",
        body: JSON.stringify({
          entity_type: "resource_recommendation",
          entity_id: id,
          decision,
          notes: `Resource allocation ${decision}`,
        }),
      }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["resources", incidentId] }),
  });

  return (
    <div className="space-y-4">
      <SectionHeader
        title="Emergency Resource Allocation"
        subtitle="Explainable deployment recommendations matched to survivor isolation and incident severity. All allocations require Commander approval."
        actions={
          <button
            type="button"
            onClick={() => recMut.mutate()}
            className="inline-flex items-center gap-1.5 rounded bg-[var(--color-primary)] px-3 py-1.5 text-xs font-semibold text-white"
          >
            <Play className="h-3.5 w-3.5" aria-hidden="true" />
            Generate Recommendations
          </button>
        }
      />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <div className="space-y-3 lg:col-span-7">
          {recs.map((rec) => (
            <Card key={rec.id} className="space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="font-mono-tech text-sm font-semibold">
                  #{rec.priority_rank} {rec.resource_type} (Qty: {rec.recommended_quantity})
                </div>
                <VerificationBadge status={rec.approval_status} />
              </div>
              <div className="text-xs text-[var(--color-muted-foreground)]">
                Target Sector: {rec.target_sector}
              </div>
              <p className="text-xs">{rec.rationale}</p>
              {hasPermission("resources:approve") && (
                <div className="flex gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => approveMut.mutate({ id: rec.id, decision: "verified" })}
                    className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2.5 py-1 text-xs font-semibold text-white"
                  >
                    <Check className="h-3.5 w-3.5" aria-hidden="true" /> Approve Deployment
                  </button>
                  <button
                    type="button"
                    onClick={() => approveMut.mutate({ id: rec.id, decision: "rejected" })}
                    className="inline-flex items-center gap-1 rounded bg-red-600 px-2.5 py-1 text-xs font-semibold text-white"
                  >
                    <X className="h-3.5 w-3.5" aria-hidden="true" /> Reject
                  </button>
                </div>
              )}
            </Card>
          ))}
        </div>

        <Card className="lg:col-span-5">
          <h2 className="font-mono-tech mb-3 flex items-center gap-2 text-sm font-semibold">
            <PackageCheck className="h-4 w-4 text-[var(--color-secondary)]" aria-hidden="true" />
            Available Staging Inventory
          </h2>
          <div className="space-y-2">
            {inventory.map((item) => (
              <div key={item.id} className="rounded border border-[var(--color-border)] p-2.5 text-xs">
                <div className="font-semibold">{item.name}</div>
                <div className="mt-0.5 text-[var(--color-muted-foreground)]">
                  {item.quantity_available} {item.unit} • {item.base_location}
                </div>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
