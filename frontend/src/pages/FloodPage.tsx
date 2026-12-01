import { useQuery } from "@tanstack/react-query";
import { Waves } from "lucide-react";
import { apiRequest } from "../lib/api";
import type { FloodAssessmentItem } from "../types/rescueiq";
import { Card, SectionHeader, StatCard } from "../components/ui/Primitives";

export function FloodPage({ incidentId }: { incidentId: string }) {
  const { data: floods = [], isLoading } = useQuery({
    queryKey: ["flood", incidentId],
    queryFn: () => apiRequest<FloodAssessmentItem[]>(`/incidents/${incidentId}/flood`),
    enabled: Boolean(incidentId),
  });

  const latest = floods[0];

  return (
    <div className="space-y-4">
      <SectionHeader
        title="Flood Intelligence & Elevation Context"
        subtitle="Projected UTM flood area estimation, resolution metadata, uncertainty bounds, and elevation analysis."
      />

      {isLoading ? (
        <Card>Loading flood assessments...</Card>
      ) : !latest ? (
        <Card>
          <p className="text-sm text-[var(--color-muted-foreground)]">
            No flood extent assessment computed yet. Run Satellite Analysis or the 11-Agent Pipeline.
          </p>
        </Card>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <StatCard
              label="Estimated Flood Area"
              value={`${latest.estimated_area_sq_km.toFixed(3)} km²`}
              hint={`Projected CRS: ${latest.projected_crs}`}
              icon={<Waves className="h-4 w-4" />}
            />
            <StatCard
              label="Dataset Resolution"
              value={`${latest.resolution_meters} m`}
              hint="Nominal pixel spacing"
            />
            <StatCard
              label="Area Uncertainty"
              value={`±${latest.uncertainty_pct}%`}
              hint="SAR/raster segmentation bound"
              tone="warning"
            />
            <StatCard
              label="Elevation Baseline"
              value={`${String(latest.elevation_context.mean_elevation_m ?? "N/A")} m`}
              hint={String(latest.elevation_context.dem_source ?? "DEM")}
            />
          </div>

          <Card>
            <h2 className="font-mono-tech mb-2 text-sm font-semibold">
              Flood Boundary Assessments ({floods.length})
            </h2>
            <div className="space-y-2 text-xs">
              {floods.map((f) => (
                <div key={f.id} className="rounded border border-[var(--color-border)] p-3">
                  <div className="flex flex-wrap justify-between gap-2 font-mono-tech font-semibold">
                    <span>{f.id}</span>
                    <span>
                      {f.estimated_area_sq_km.toFixed(3)} km² ({f.projected_crs})
                    </span>
                  </div>
                  <div className="mt-1 text-[var(--color-muted-foreground)]">
                    Assessed: {new Date(f.assessed_at).toLocaleString()} • Resolution: {f.resolution_meters}m • Uncertainty: ±{f.uncertainty_pct}%
                  </div>
                </div>
              ))}
            </div>
          </Card>
        </>
      )}
    </div>
  );
}
