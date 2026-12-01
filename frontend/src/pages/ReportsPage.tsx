import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, FileBarChart2, Plus } from "lucide-react";
import { apiRequest, downloadAuthenticatedFile } from "../lib/api";
import { Card, SectionHeader } from "../components/ui/Primitives";

export function ReportsPage({ incidentId }: { incidentId: string }) {
  const qc = useQueryClient();

  const { data: reports = [] } = useQuery({
    queryKey: ["reports", incidentId],
    queryFn: () =>
      apiRequest<
        Array<{
          id: string;
          report_type: string;
          executive_summary: string;
          created_at: string;
        }>
      >(`/incidents/${incidentId}/reports`),
    enabled: Boolean(incidentId),
  });

  const genMut = useMutation({
    mutationFn: () =>
      apiRequest(`/incidents/${incidentId}/reports`, {
        method: "POST",
        body: JSON.stringify({ report_type: "incident_summary" }),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["reports", incidentId] });
      void qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });

  return (
    <div className="space-y-4">
      <SectionHeader
        title="Reports & Evidence-Provenance Exports"
        subtitle="Export incident intelligence in PDF, GeoJSON, CSV, and structured JSON with preserved timestamps and disclaimers."
        actions={
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => genMut.mutate()}
              disabled={genMut.isPending}
              className="inline-flex items-center gap-1.5 rounded bg-[var(--color-primary)] px-3 py-1.5 text-xs font-semibold text-white"
            >
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              {genMut.isPending ? "Generating..." : "Generate Full Report"}
            </button>
            {(["pdf", "geojson", "csv", "json"] as const).map((fmt) => (
              <button
                key={fmt}
                type="button"
                onClick={() =>
                  void downloadAuthenticatedFile(
                    `/incidents/${incidentId}/export/${fmt}`,
                    `${incidentId}.${fmt}`,
                  )
                }
                className="inline-flex items-center gap-1 rounded border border-[var(--color-border)] px-2.5 py-1.5 text-xs font-semibold uppercase hover:bg-[var(--color-muted)]"
              >
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
                {fmt}
              </button>
            ))}
          </div>
        }
      />

      <div className="space-y-3">
        {reports.map((rep) => (
          <Card key={rep.id} className="space-y-2">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 font-mono-tech text-sm font-semibold">
                <FileBarChart2 className="h-4 w-4 text-[var(--color-secondary)]" aria-hidden="true" />
                {rep.id}
              </div>
              <span className="text-xs text-[var(--color-muted-foreground)]">
                {new Date(rep.created_at).toLocaleString()}
              </span>
            </div>
            <p className="text-xs text-[var(--color-muted-foreground)]">{rep.executive_summary}</p>
          </Card>
        ))}
      </div>
    </div>
  );
}
