import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot, CheckCircle2, Play, ShieldCheck } from "lucide-react";
import { apiRequest } from "../lib/api";
import type { AgentSpecItem, AgentTraceItem } from "../types/rescueiq";
import { Card, SectionHeader } from "../components/ui/Primitives";

export function AgentsPage({ incidentId }: { incidentId: string }) {
  const qc = useQueryClient();

  const { data: specs = [] } = useQuery({
    queryKey: ["agent-specs"],
    queryFn: () => apiRequest<AgentSpecItem[]>("/agents/specs"),
  });

  const { data: traces = [] } = useQuery({
    queryKey: ["agent-traces", incidentId],
    queryFn: () => apiRequest<AgentTraceItem[]>(`/incidents/${incidentId}/agents/traces`),
    enabled: Boolean(incidentId),
  });

  const evalMut = useMutation({
    mutationFn: () =>
      apiRequest<Record<string, unknown>>(`/incidents/${incidentId}/agents/evaluate`, {
        method: "POST",
      }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["agent-traces", incidentId] }),
  });

  return (
    <div className="space-y-4">
      <SectionHeader
        title="AI Agent Intelligence Centre (11-Agent ADK Architecture)"
        subtitle="Hierarchical dependency-aware DAG execution traces, tool permissions, retries, and ADK evaluation. Internal system prompts and secrets are never exposed."
        actions={
          <button
            type="button"
            onClick={() => evalMut.mutate()}
            disabled={evalMut.isPending}
            className="inline-flex items-center gap-1.5 rounded bg-[var(--color-primary)] px-3 py-1.5 text-xs font-semibold text-white"
          >
            <Play className="h-3.5 w-3.5" aria-hidden="true" />
            {evalMut.isPending ? "Evaluating..." : "Run ADK Workflow Evaluation"}
          </button>
        }
      />

      {evalMut.data && (
        <Card className="border-l-4 border-l-emerald-600">
          <div className="flex items-center gap-2 font-mono-tech text-sm font-semibold">
            <ShieldCheck className="h-4 w-4 text-emerald-500" aria-hidden="true" />
            ADK Deterministic Evaluation Result
          </div>
          <pre className="font-mono-tech mt-2 overflow-x-auto rounded bg-[var(--color-muted)] p-2.5 text-[11px]">
            {JSON.stringify(evalMut.data, null, 2)}
          </pre>
        </Card>
      )}

      <Card>
        <h2 className="font-mono-tech mb-3 text-sm font-semibold">
          Specialized Agents &amp; Least-Privilege Tool Registry ({specs.length})
        </h2>
        <div className="grid grid-cols-1 gap-2.5 md:grid-cols-2 xl:grid-cols-3">
          {specs.map((spec) => (
            <div key={spec.agent_id} className="rounded border border-[var(--color-border)] p-3 text-xs">
              <div className="flex items-center gap-1.5 font-mono-tech font-semibold text-[var(--color-primary)]">
                <Bot className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>{spec.agent_name}</span>
              </div>
              <p className="mt-1 text-[var(--color-muted-foreground)]">{spec.responsibility}</p>
              <div className="mt-2 text-[11px]">
                <span className="font-semibold">Depends on:</span>{" "}
                {spec.dependencies.length ? spec.dependencies.join(", ") : "Root"}
              </div>
              <div className="mt-1 flex flex-wrap gap-1">
                {spec.allowed_tools.map((t) => (
                  <span key={t} className="font-mono-tech rounded bg-[var(--color-muted)] px-1.5 py-0.5 text-[10px]">
                    {t}
                  </span>
                ))}
              </div>
            </div>
          ))}
        </div>
      </Card>

      <Card>
        <h2 className="font-mono-tech mb-3 text-sm font-semibold">
          Recent Auditable Execution Traces ({traces.length})
        </h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[var(--color-border)] text-[var(--color-muted-foreground)]">
              <tr>
                <th className="py-2 pr-3">Agent</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2 pr-3">Duration</th>
                <th className="py-2 pr-3">Retries</th>
                <th className="py-2 pr-3">Output Summary</th>
              </tr>
            </thead>
            <tbody>
              {traces.map((tr) => (
                <tr key={tr.id} className="border-b border-[var(--color-border)]/40">
                  <td className="font-mono-tech py-2 pr-3 font-semibold">{tr.agent_name}</td>
                  <td className="py-2 pr-3">
                    <span className="inline-flex items-center gap-1 uppercase">
                      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500" aria-hidden="true" />
                      {tr.status}
                    </span>
                  </td>
                  <td className="font-mono-tech py-2 pr-3">{tr.duration_ms} ms</td>
                  <td className="py-2 pr-3">{tr.retries}</td>
                  <td className="font-mono-tech py-2 text-[11px] text-[var(--color-muted-foreground)]">
                    {JSON.stringify(tr.output_summary)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
