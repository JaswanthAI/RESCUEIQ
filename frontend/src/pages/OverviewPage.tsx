import { useQuery } from "@tanstack/react-query";
import {
  BarChart,
  Bar,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AlertOctagon, Bot, Flame, PackageCheck, UserCheck, Waves } from "lucide-react";
import { apiRequest } from "../lib/api";
import type { OverviewPayload } from "../types/rescueiq";
import { Card, SectionHeader, SeverityBadge, StatCard } from "../components/ui/Primitives";

export function OverviewPage() {
  const { data, isLoading, error } = useQuery({
    queryKey: ["overview"],
    queryFn: () => apiRequest<OverviewPayload>("/overview"),
    refetchInterval: 15000,
  });

  if (isLoading) return <Card>Loading Command Centre telemetry...</Card>;
  if (error || !data) {
    return (
      <Card>
        <div role="alert" className="text-sm text-red-500">
          Failed to load command overview: {error instanceof Error ? error.message : "Unknown error"}
        </div>
      </Card>
    );
  }

  const sevData = Object.entries(data.severity_distribution).map(([name, count]) => ({ name, count }));
  const verifData = Object.entries(data.verification_distribution).map(([name, count]) => ({
    name: name.replace(/_/g, " "),
    count,
  }));

  return (
    <div className="space-y-4">
      <SectionHeader
        title="Executive Disaster Command Centre"
        subtitle="Evidence-driven situational awareness across active incidents, detections, flood extent, and multi-agent pipelines."
        actions={
          data.has_demonstration_data ? (
            <span className="rounded border border-amber-500/50 bg-amber-500/15 px-2.5 py-1 text-xs font-semibold text-amber-700 dark:text-amber-300">
              Includes Clearly Labelled Demonstration Fixtures
            </span>
          ) : null
        }
      />

      {/* Top KPI Grid */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-6">
        <StatCard
          label="Active Incidents"
          value={data.active_incidents_count}
          hint={`${data.total_incidents_count} total tracked`}
          icon={<Flame className="h-4 w-4" />}
          tone="critical"
        />
        <StatCard
          label="Potential Survivors"
          value={data.potential_survivors_count}
          hint={`${data.raw_detections_count} frame detections`}
          icon={<UserCheck className="h-4 w-4" />}
          tone="warning"
        />
        <StatCard
          label="Flood Extent"
          value={`${data.total_flood_extent_sq_km.toFixed(2)} km²`}
          hint="Projected UTM calculation"
          icon={<Waves className="h-4 w-4" />}
        />
        <StatCard
          label="Latest Risk Score"
          value={data.latest_risk ? `${data.latest_risk.numerical_score}/100` : "Pending"}
          hint={data.latest_risk ? data.latest_risk.risk_level : "Run risk assessment"}
          icon={<AlertOctagon className="h-4 w-4" />}
          tone={data.latest_risk?.risk_level === "Critical" ? "critical" : "warning"}
        />
        <StatCard
          label="Available Units"
          value={data.available_resource_units}
          hint={`${data.resources.length} staging groups`}
          icon={<PackageCheck className="h-4 w-4" />}
          tone="ok"
        />
        <StatCard
          label="Agent Executions"
          value={data.recent_agent_executions.length}
          hint="11-agent ADK DAG traces"
          icon={<Bot className="h-4 w-4" />}
        />
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <h2 className="font-mono-tech mb-2 text-sm font-semibold">Incident Severity Distribution</h2>
          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={sevData}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.25} />
                <XAxis dataKey="name" tick={{ fontSize: 12 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#3B82F6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card>
          <h2 className="font-mono-tech mb-2 text-sm font-semibold">
            Survivor Detection Verification Status
          </h2>
          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={verifData}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.25} />
                <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#D97706" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      {/* Operational Lists */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card>
          <h2 className="font-mono-tech mb-3 text-sm font-semibold">Critical Alerts</h2>
          {data.critical_alerts.length === 0 ? (
            <p className="text-xs text-[var(--color-muted-foreground)]">No active alerts.</p>
          ) : (
            <ul className="space-y-2">
              {data.critical_alerts.slice(0, 6).map((a) => (
                <li key={a.id} className="rounded border border-[var(--color-border)] p-2.5 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <SeverityBadge severity={a.severity} />
                    <span className="text-[10px] text-[var(--color-muted-foreground)]">
                      {new Date(a.created_at).toLocaleTimeString()}
                    </span>
                  </div>
                  <div className="mt-1 font-semibold">{a.title}</div>
                  <p className="mt-0.5 text-[var(--color-muted-foreground)]">{a.message}</p>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card>
          <h2 className="font-mono-tech mb-3 text-sm font-semibold">Processing Pipeline &amp; Jobs</h2>
          {data.processing_jobs.length === 0 ? (
            <p className="text-xs text-[var(--color-muted-foreground)]">No jobs queued yet.</p>
          ) : (
            <ul className="space-y-2">
              {data.processing_jobs.slice(0, 6).map((j) => (
                <li key={j.id} className="rounded border border-[var(--color-border)] p-2.5 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-mono-tech font-semibold">{j.job_type}</span>
                    <span className="uppercase">{j.status}</span>
                  </div>
                  <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded bg-[var(--color-muted)]">
                    <div
                      className="h-full bg-[var(--color-secondary)]"
                      style={{ width: `${j.progress_pct}%` }}
                    />
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card>
          <h2 className="font-mono-tech mb-3 text-sm font-semibold">Recent Intelligence Reports</h2>
          {data.recent_reports.length === 0 ? (
            <p className="text-xs text-[var(--color-muted-foreground)]">
              Run multi-agent analysis or generate a report from Reports &amp; Exports.
            </p>
          ) : (
            <ul className="space-y-2">
              {data.recent_reports.map((r) => (
                <li key={r.id} className="rounded border border-[var(--color-border)] p-2.5 text-xs">
                  <div className="font-mono-tech font-semibold">{r.id}</div>
                  <p className="mt-1 text-[var(--color-muted-foreground)]">{r.executive_summary}</p>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </div>
  );
}
