import React, { useState } from "react";
import { NavLink } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  Bell,
  Bot,
  Compass,
  FileBarChart2,
  Flame,
  Layers,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  PackageCheck,
  Play,
  Route,
  Satellite,
  Settings,
  ShieldCheck,
  Sun,
  UserCheck,
  Video,
  Waves,
  Wrench,
  X,
} from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { useTheme } from "../../context/ThemeContext";
import type { IncidentItem } from "../../types/rescueiq";

export const NAV_ITEMS = [
  { to: "/", label: "Overview", icon: LayoutDashboard },
  { to: "/incidents", label: "Incidents", icon: Flame },
  { to: "/satellite", label: "Satellite Intelligence", icon: Satellite },
  { to: "/uav", label: "UAV Analytics", icon: Video },
  { to: "/survivors", label: "Human Survival Detection", icon: UserCheck },
  { to: "/damage", label: "Damage Assessment", icon: AlertTriangle },
  { to: "/flood", label: "Flood Intelligence", icon: Waves },
  { to: "/geospatial", label: "Geospatial Intelligence", icon: Compass },
  { to: "/rescue-planning", label: "Rescue Planning", icon: Route },
  { to: "/resources", label: "Resource Allocation", icon: PackageCheck },
  { to: "/agents", label: "Agent Intelligence", icon: Bot },
  { to: "/alerts", label: "Alerts", icon: Bell },
  { to: "/reports", label: "Reports & Exports", icon: FileBarChart2 },
  { to: "/quality", label: "Quality Inspector", icon: Wrench },
  { to: "/settings", label: "Settings", icon: Settings },
];

interface CommandShellProps {
  incidents: IncidentItem[];
  selectedIncidentId: string;
  onSelectIncident: (id: string) => void;
  onRunPipeline: () => void;
  pipelineRunning: boolean;
  wsConnected: boolean;
  children: React.ReactNode;
}

export function CommandShell({
  incidents,
  selectedIncidentId,
  onSelectIncident,
  onRunPipeline,
  pipelineRunning,
  wsConnected,
  children,
}: CommandShellProps) {
  const { user, logout, hasPermission } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  return (
    <div className="min-h-screen bg-[var(--color-background)] text-[var(--color-foreground)]">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded focus:bg-[var(--color-primary)] focus:px-3 focus:py-2 focus:text-white"
      >
        Skip to main content
      </a>

      {/* Top Operational Bar */}
      <header className="sticky top-0 z-30 border-b border-[var(--color-border)] bg-[var(--color-card)]/95 backdrop-blur">
        <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-2.5">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileMenuOpen((v) => !v)}
              aria-label="Toggle navigation menu"
              aria-expanded={mobileMenuOpen}
              className="rounded border border-[var(--color-border)] p-1.5 lg:hidden"
            >
              {mobileMenuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>
            <div className="flex items-center gap-2">
              <div className="flex h-8 w-8 items-center justify-center rounded bg-[var(--color-primary)] text-white">
                <ShieldCheck className="h-5 w-5" aria-hidden="true" />
              </div>
              <div>
                <span className="font-mono-tech text-sm font-bold tracking-wider">RESCUEIQ</span>
                <span className="ml-2 hidden rounded bg-[var(--color-muted)] px-1.5 py-0.5 text-[10px] font-semibold uppercase sm:inline-block">
                  11-Agent ADK Command
                </span>
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <label htmlFor="active-incident-select" className="sr-only">
              Active Disaster Incident
            </label>
            <select
              id="active-incident-select"
              value={selectedIncidentId}
              onChange={(e) => onSelectIncident(e.target.value)}
              className="max-w-[260px] rounded border border-[var(--color-border)] bg-[var(--color-background)] px-2.5 py-1.5 text-xs font-medium"
            >
              {incidents.map((inc) => (
                <option key={inc.id} value={inc.id}>
                  {inc.title} ({inc.severity})
                </option>
              ))}
            </select>

            {hasPermission("agents:run") && (
              <button
                type="button"
                disabled={pipelineRunning || !selectedIncidentId}
                onClick={onRunPipeline}
                className="inline-flex items-center gap-1.5 rounded bg-[var(--color-accent)] px-3 py-1.5 text-xs font-semibold text-black transition-opacity hover:opacity-90 disabled:opacity-50"
              >
                <Play className="h-3.5 w-3.5" aria-hidden="true" />
                {pipelineRunning ? "Running 11 Agents..." : "Run Multi-Agent Analysis"}
              </button>
            )}

            <span
              className="inline-flex items-center gap-1 rounded border border-[var(--color-border)] px-2 py-1 text-[11px]"
              title="Real-time WebSocket stream status"
            >
              <Activity
                className={`h-3.5 w-3.5 ${wsConnected ? "text-emerald-500" : "text-slate-400"}`}
                aria-hidden="true"
              />
              {wsConnected ? "Live" : "Polling"}
            </span>

            <button
              type="button"
              onClick={toggleTheme}
              aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
              className="rounded border border-[var(--color-border)] p-1.5 hover:bg-[var(--color-muted)]"
            >
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>

            <div className="hidden items-center gap-2 border-l border-[var(--color-border)] pl-2 sm:flex">
              <div className="text-right text-xs">
                <div className="font-semibold">{user?.full_name}</div>
                <div className="font-mono-tech text-[10px] uppercase text-[var(--color-muted-foreground)]">
                  Role: {user?.role}
                </div>
              </div>
              <button
                type="button"
                onClick={logout}
                aria-label="Sign out"
                className="rounded border border-[var(--color-border)] p-1.5 hover:bg-[var(--color-muted)]"
              >
                <LogOut className="h-4 w-4" />
              </button>
            </div>
          </div>
        </div>
      </header>

      <div className="flex">
        {/* Sidebar Navigation */}
        <aside
          aria-label="Command Centre Sections"
          className={`${
            mobileMenuOpen ? "fixed inset-y-12 left-0 z-40 block" : "hidden"
          } w-64 shrink-0 border-r border-[var(--color-border)] bg-[var(--color-card)] lg:sticky lg:top-12 lg:block lg:h-[calc(100vh-3rem)] lg:overflow-y-auto`}
        >
          <nav className="space-y-0.5 p-2.5">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.to === "/"}
                  onClick={() => setMobileMenuOpen(false)}
                  className={({ isActive }) =>
                    `flex items-center gap-2.5 rounded-md px-3 py-2 text-xs font-medium transition-colors ${
                      isActive
                        ? "bg-[var(--color-primary)] text-white"
                        : "text-[var(--color-foreground)] hover:bg-[var(--color-muted)]"
                    }`
                  }
                >
                  <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>{item.label}</span>
                </NavLink>
              );
            })}
          </nav>

          <div className="m-2.5 rounded border border-[var(--color-border)] bg-[var(--color-muted)]/60 p-2.5 text-[11px] text-[var(--color-muted-foreground)]">
            <div className="flex items-center gap-1.5 font-semibold text-[var(--color-foreground)]">
              <Layers className="h-3.5 w-3.5" aria-hidden="true" />
              Human Verification Gate
            </div>
            <p className="mt-1">
              All survivor detections, routes, and allocations require authorised human approval prior to operational deployment.
            </p>
          </div>
        </aside>

        {/* Main Content */}
        <main id="main-content" className="min-w-0 flex-1 p-4 lg:p-6">
          {children}
        </main>
      </div>
    </div>
  );
}
