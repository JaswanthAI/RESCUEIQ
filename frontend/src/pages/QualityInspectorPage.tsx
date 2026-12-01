import { useMutation, useQuery } from "@tanstack/react-query";
import { Play, Wrench } from "lucide-react";
import { apiRequest } from "../lib/api";
import { Card, SectionHeader } from "../components/ui/Primitives";

interface QualityPayload {
  generated_at: string;
  execute_live: boolean;
  parameters: Array<{
    parameter: string;
    status: string;
    evidence: Record<string, unknown>;
  }>;
}

export function QualityInspectorPage() {
  const { data: cached } = useQuery({
    queryKey: ["quality-cached"],
    queryFn: () => apiRequest<QualityPayload>("/quality-inspector"),
  });

  const liveMut = useMutation({
    mutationFn: () => apiRequest<QualityPayload>("/quality-inspector/run", { method: "POST" }),
  });

  const report = liveMut.data || cached;

  return (
    <div className="space-y-4">
      <SectionHeader
        title="Quality Inspector (Development Engineering Audit)"
        subtitle="Executes real local linters, Bandit SAST, and Pytest checks. Reports only observed outputs and marks unrun checks NOT VERIFIED."
        actions={
          <button
            type="button"
            onClick={() => liveMut.mutate()}
            disabled={liveMut.isPending}
            className="inline-flex items-center gap-1.5 rounded bg-[var(--color-primary)] px-3 py-1.5 text-xs font-semibold text-white"
          >
            <Play className="h-3.5 w-3.5" aria-hidden="true" />
            {liveMut.isPending ? "Running Scanners..." : "Run Live Backend Audit"}
          </button>
        }
      />

      {report && (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {report.parameters.map((p) => (
            <Card key={p.parameter} className="space-y-2">
              <div className="flex items-center justify-between">
                <span className="flex items-center gap-1.5 font-mono-tech text-sm font-semibold">
                  <Wrench className="h-4 w-4 text-[var(--color-secondary)]" aria-hidden="true" />
                  {p.parameter}
                </span>
                <span
                  className={`rounded px-2 py-0.5 text-xs font-bold ${
                    p.status === "PASS"
                      ? "bg-emerald-500/20 text-emerald-700 dark:text-emerald-300"
                      : p.status === "FAIL"
                        ? "bg-red-500/20 text-red-700 dark:text-red-300"
                        : "bg-amber-500/20 text-amber-700 dark:text-amber-300"
                  }`}
                >
                  {p.status}
                </span>
              </div>
              <pre className="font-mono-tech max-h-40 overflow-auto rounded bg-[var(--color-muted)] p-2 text-[11px]">
                {JSON.stringify(p.evidence, null, 2)}
              </pre>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
