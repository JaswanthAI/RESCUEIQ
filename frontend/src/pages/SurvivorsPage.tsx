import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, HelpCircle, X } from "lucide-react";
import { apiRequest, fetchAuthenticatedMediaUrl } from "../lib/api";
import { useAuth } from "../context/AuthContext";
import type { SurvivorCandidateItem } from "../types/rescueiq";
import { Card, SectionHeader, SeverityBadge, VerificationBadge } from "../components/ui/Primitives";

function EvidenceThumbnail({ path, alt }: { path: string | null; alt: string }) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    let active = true;
    let objUrl: string | null = null;
    void fetchAuthenticatedMediaUrl(path).then((url) => {
      if (active && url) {
        objUrl = url;
        setSrc(url);
      }
    });
    return () => {
      active = false;
      if (objUrl) URL.revokeObjectURL(objUrl);
    };
  }, [path]);

  if (!src) {
    return (
      <div className="flex h-36 w-full items-center justify-center rounded bg-[var(--color-muted)] text-xs text-[var(--color-muted-foreground)]">
        Visual evidence thumbnail unavailable
      </div>
    );
  }
  return <img src={src} alt={alt} className="h-36 w-full rounded object-cover" />;
}

export function SurvivorsPage({ incidentId }: { incidentId: string }) {
  const qc = useQueryClient();
  const { hasPermission } = useAuth();
  const { data: candidates = [], isLoading } = useQuery({
    queryKey: ["survivors", incidentId],
    queryFn: () => apiRequest<SurvivorCandidateItem[]>(`/incidents/${incidentId}/survivors`),
    enabled: Boolean(incidentId),
  });

  const verifyMutation = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: string }) =>
      apiRequest(`/incidents/${incidentId}/verify`, {
        method: "POST",
        body: JSON.stringify({
          entity_type: "survivor_candidate",
          entity_id: id,
          decision,
          notes: `Operator verification decision: ${decision}`,
        }),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["survivors", incidentId] });
      void qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });

  return (
    <div className="space-y-4">
      <SectionHeader
        title="Human Survival Detection"
        subtitle="YOLO + OpenCV + ByteTrack multi-object tracking. Detections are labelled 'potential survivor detected' and require authorised human verification prior to operational dispatch."
      />

      <div
        role="note"
        className="rounded border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-800 dark:text-amber-200"
      >
        <strong>Safety Protocol:</strong> RGB or thermal detection never confirms survival, injury, or medical condition. Every record requires human operator verification.
      </div>

      {isLoading ? (
        <Card>Loading potential survivor detections...</Card>
      ) : candidates.length === 0 ? (
        <Card>
          <p className="text-sm text-[var(--color-muted-foreground)]">
            No potential survivor detections found for this incident yet. Upload UAV imagery/video or run the multi-agent pipeline.
          </p>
        </Card>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {candidates.map((cand) => (
            <Card key={cand.id} className="flex flex-col justify-between gap-3">
              <div className="space-y-2.5">
                <EvidenceThumbnail
                  path={cand.visual_evidence_path}
                  alt={`Potential survivor visual evidence ${cand.id}`}
                />
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono-tech text-xs font-bold uppercase text-amber-600 dark:text-amber-300">
                    {cand.terminology_label}
                  </span>
                  <VerificationBadge status={cand.verification_status} />
                </div>

                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <SeverityBadge severity={cand.verification_priority} />
                  <span className="font-mono-tech">
                    Confidence: {(cand.confidence * 100).toFixed(1)}%
                  </span>
                  <span className="font-mono-tech">Tracks: {cand.tracking_ids.join(", ")}</span>
                </div>

                <p className="text-xs text-[var(--color-muted-foreground)]">{cand.contextual_summary}</p>

                <div className="flex flex-wrap gap-1.5 text-[11px]">
                  {cand.is_rooftop && (
                    <span className="rounded bg-[var(--color-muted)] px-2 py-0.5">Rooftop</span>
                  )}
                  {cand.is_flood_isolated && (
                    <span className="rounded bg-red-500/15 px-2 py-0.5 text-red-700 dark:text-red-300">
                      Flood Isolated
                    </span>
                  )}
                  {cand.surrounded_by_water && (
                    <span className="rounded bg-sky-500/15 px-2 py-0.5 text-sky-700 dark:text-sky-300">
                      Water Surrounded
                    </span>
                  )}
                  {cand.near_damaged_building && (
                    <span className="rounded bg-amber-500/15 px-2 py-0.5 text-amber-800 dark:text-amber-300">
                      Near Damaged Structure
                    </span>
                  )}
                  {cand.thermal_anomaly_present && (
                    <span className="rounded bg-purple-500/15 px-2 py-0.5 text-purple-700 dark:text-purple-300">
                      Thermal Evidence
                    </span>
                  )}
                </div>

                <div className="font-mono-tech rounded bg-[var(--color-muted)]/60 p-2 text-[11px]">
                  Coords:{" "}
                  {cand.latitude !== null && cand.longitude !== null
                    ? `${cand.latitude.toFixed(5)}, ${cand.longitude.toFixed(5)}`
                    : "Unavailable"}
                  {" • "}
                  Uncertainty: {cand.uncertainty_meters ? `±${cand.uncertainty_meters}m` : "Approx"}
                </div>

                <div className="text-xs">
                  <span className="font-semibold">Recommended Response:</span>{" "}
                  {cand.recommended_response}
                </div>
              </div>

              {hasPermission("verify:approve") && (
                <div className="flex flex-wrap gap-2 border-t border-[var(--color-border)] pt-2.5">
                  <button
                    type="button"
                    onClick={() => verifyMutation.mutate({ id: cand.id, decision: "verified" })}
                    className="inline-flex flex-1 items-center justify-center gap-1 rounded bg-emerald-600 px-2.5 py-1.5 text-xs font-semibold text-white hover:opacity-90"
                  >
                    <Check className="h-3.5 w-3.5" aria-hidden="true" /> Verify
                  </button>
                  <button
                    type="button"
                    onClick={() => verifyMutation.mutate({ id: cand.id, decision: "needs_review" })}
                    className="inline-flex flex-1 items-center justify-center gap-1 rounded bg-amber-600 px-2.5 py-1.5 text-xs font-semibold text-white hover:opacity-90"
                  >
                    <HelpCircle className="h-3.5 w-3.5" aria-hidden="true" /> Review
                  </button>
                  <button
                    type="button"
                    onClick={() => verifyMutation.mutate({ id: cand.id, decision: "rejected" })}
                    className="inline-flex flex-1 items-center justify-center gap-1 rounded bg-red-600 px-2.5 py-1.5 text-xs font-semibold text-white hover:opacity-90"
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
