import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CloudRain, Play, Satellite } from "lucide-react";
import { apiRequest } from "../lib/api";
import type { SatelliteDatasetItem } from "../types/rescueiq";
import { Card, SectionHeader } from "../components/ui/Primitives";

export function SatellitePage({ incidentId }: { incidentId: string }) {
  const qc = useQueryClient();
  const [cloudPct, setCloudPct] = useState("68");

  const { data: datasets = [], isLoading } = useQuery({
    queryKey: ["satellite", incidentId],
    queryFn: () => apiRequest<SatelliteDatasetItem[]>(`/incidents/${incidentId}/satellite`),
    enabled: Boolean(incidentId),
  });

  const analyzeMut = useMutation({
    mutationFn: () =>
      apiRequest(`/incidents/${incidentId}/satellite/analyze`, {
        method: "POST",
        body: JSON.stringify({ cloud_coverage_override_pct: Number(cloudPct) }),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["satellite", incidentId] });
      void qc.invalidateQueries({ queryKey: ["flood", incidentId] });
      void qc.invalidateQueries({ queryKey: ["geointel", incidentId] });
      void qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });

  return (
    <div className="space-y-4">
      <SectionHeader
        title="Satellite Intelligence (Google Earth Engine)"
        subtitle="Sentinel-1 SAR & Sentinel-2/Landsat temporal water extraction. Prefers Sentinel-1 SAR automatically when cloud cover > 25%."
        actions={
          <div className="flex items-center gap-2">
            <label htmlFor="sat-cloud" className="text-xs font-medium">
              Optical Cloud %
            </label>
            <input
              id="sat-cloud"
              type="number"
              min={0}
              max={100}
              value={cloudPct}
              onChange={(e) => setCloudPct(e.target.value)}
              className="w-16 rounded border border-[var(--color-border)] bg-[var(--color-background)] px-2 py-1 text-xs"
            />
            <button
              type="button"
              onClick={() => analyzeMut.mutate()}
              disabled={analyzeMut.isPending}
              className="inline-flex items-center gap-1.5 rounded bg-[var(--color-primary)] px-3 py-1.5 text-xs font-semibold text-white"
            >
              <Play className="h-3.5 w-3.5" aria-hidden="true" />
              {analyzeMut.isPending ? "Querying..." : "Run Satellite Analysis"}
            </button>
          </div>
        }
      />

      {isLoading ? (
        <Card>Loading satellite acquisitions...</Card>
      ) : datasets.length === 0 ? (
        <Card>
          <p className="text-sm text-[var(--color-muted-foreground)]">
            No satellite datasets retrieved for this incident yet. Click "Run Satellite Analysis".
          </p>
        </Card>
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {datasets.map((ds) => (
            <Card key={ds.id} className="space-y-2.5">
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Satellite className="h-4 w-4 text-[var(--color-secondary)]" aria-hidden="true" />
                  <div>
                    <div className="font-mono-tech text-sm font-semibold">{ds.dataset_name}</div>
                    <div className="text-xs text-[var(--color-muted-foreground)]">{ds.sensor_type}</div>
                  </div>
                </div>
                <span
                  className={`rounded px-2 py-0.5 text-[11px] font-semibold ${
                    ds.is_demonstration_data
                      ? "bg-amber-500/20 text-amber-700 dark:text-amber-300"
                      : "bg-emerald-500/20 text-emerald-700 dark:text-emerald-300"
                  }`}
                >
                  {ds.is_demonstration_data ? "DEMONSTRATION FIXTURE" : "LIVE EARTH ENGINE"}
                </span>
              </div>

              <div className="grid grid-cols-2 gap-2 rounded bg-[var(--color-muted)]/60 p-2.5 text-xs">
                <div className="flex items-center gap-1.5">
                  <CloudRain className="h-3.5 w-3.5" aria-hidden="true" />
                  Cloud Cover: {ds.cloud_coverage_pct ?? "N/A"}%
                </div>
                <div>SAR Preferred: {ds.is_sar_preferred ? "Yes (Cloud Obstruction)" : "No"}</div>
                <div className="col-span-2 font-mono-tech text-[11px]">
                  Window: {ds.acquisition_start ? new Date(ds.acquisition_start).toLocaleDateString() : "N/A"} →{" "}
                  {ds.acquisition_end ? new Date(ds.acquisition_end).toLocaleDateString() : "N/A"}
                </div>
              </div>

              <div className="text-xs">
                <span className="font-semibold">Attribution:</span> {ds.source_attribution}
              </div>

              {ds.limitations.length > 0 && (
                <div className="text-xs text-[var(--color-muted-foreground)]">
                  <div className="font-semibold text-[var(--color-foreground)]">Dataset Limitations:</div>
                  <ul className="mt-1 list-disc space-y-0.5 pl-4">
                    {ds.limitations.map((lim, i) => (
                      <li key={i}>{lim}</li>
                    ))}
                  </ul>
                </div>
              )}
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
