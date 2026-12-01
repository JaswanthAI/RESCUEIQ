import { Suspense, lazy, useEffect, useState } from "react";
import { QueryClient, QueryClientProvider, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { ThemeProvider } from "./context/ThemeContext";
import { apiRequest } from "./lib/api";
import type { IncidentItem } from "./types/rescueiq";
import { ErrorBoundary } from "./components/ui/Primitives";
import { LoginView } from "./components/LoginView";
import { CommandShell } from "./components/layout/CommandShell";

const OverviewPage = lazy(() => import("./pages/OverviewPage").then((m) => ({ default: m.OverviewPage })));
const IncidentsPage = lazy(() => import("./pages/IncidentsPage").then((m) => ({ default: m.IncidentsPage })));
const SatellitePage = lazy(() => import("./pages/SatellitePage").then((m) => ({ default: m.SatellitePage })));
const UavAnalyticsPage = lazy(() => import("./pages/UavAnalyticsPage").then((m) => ({ default: m.UavAnalyticsPage })));
const SurvivorsPage = lazy(() => import("./pages/SurvivorsPage").then((m) => ({ default: m.SurvivorsPage })));
const DamagePage = lazy(() => import("./pages/DamagePage").then((m) => ({ default: m.DamagePage })));
const FloodPage = lazy(() => import("./pages/FloodPage").then((m) => ({ default: m.FloodPage })));
const GeospatialPage = lazy(() => import("./pages/GeospatialPage").then((m) => ({ default: m.GeospatialPage })));
const RescuePlanningPage = lazy(() => import("./pages/RescuePlanningPage").then((m) => ({ default: m.RescuePlanningPage })));
const ResourcesPage = lazy(() => import("./pages/ResourcesPage").then((m) => ({ default: m.ResourcesPage })));
const AgentsPage = lazy(() => import("./pages/AgentsPage").then((m) => ({ default: m.AgentsPage })));
const AlertsPage = lazy(() => import("./pages/AlertsPage").then((m) => ({ default: m.AlertsPage })));
const ReportsPage = lazy(() => import("./pages/ReportsPage").then((m) => ({ default: m.ReportsPage })));
const QualityInspectorPage = lazy(() => import("./pages/QualityInspectorPage").then((m) => ({ default: m.QualityInspectorPage })));
const SettingsPage = lazy(() => import("./pages/SettingsPage").then((m) => ({ default: m.SettingsPage })));

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 10_000,
      retry: 1,
    },
  },
});

function AuthenticatedWorkspace() {
  const { user, loading } = useAuth();
  const qc = useQueryClient();
  const [selectedIncidentId, setSelectedIncidentId] = useState<string>("");
  const [wsConnected, setWsConnected] = useState(false);

  const incidentsQuery = useQuery({
    queryKey: ["incidents"],
    queryFn: () => apiRequest<IncidentItem[]>("/incidents"),
    enabled: Boolean(user),
  });

  const incidents = incidentsQuery.data || [];

  useEffect(() => {
    if (!selectedIncidentId && incidents.length > 0) {
      setSelectedIncidentId(incidents[0].id);
    }
  }, [incidents, selectedIncidentId]);

  useEffect(() => {
    if (!user) return;
    const apiBase = import.meta.env.VITE_API_BASE_URL as string | undefined;
    let wsUrl: string;
    if (apiBase) {
      wsUrl = `${apiBase.replace(/^http/, "ws").replace(/\/+$/, "")}/ws/events`;
    } else {
      const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
      wsUrl = `${proto}//${window.location.host}/ws/events`;
    }
    let ws: WebSocket | null = null;
    try {
      ws = new WebSocket(wsUrl);
      ws.onopen = () => setWsConnected(true);
      ws.onclose = () => setWsConnected(false);
      ws.onmessage = () => {
        void qc.invalidateQueries();
      };
    } catch {
      setWsConnected(false);
    }
    return () => {
      ws?.close();
    };
  }, [user, qc]);

  const runPipelineMut = useMutation({
    mutationFn: () =>
      apiRequest(`/incidents/${selectedIncidentId}/agents/run`, {
        method: "POST",
        body: JSON.stringify({ include_satellite: true, run_live_quality: false }),
      }),
    onSuccess: () => {
      void qc.invalidateQueries();
    },
  });

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center text-sm">
        Initializing RESCUEIQ session...
      </div>
    );
  }

  if (!user) {
    return <LoginView />;
  }

  const activeIncident = incidents.find((i) => i.id === selectedIncidentId) || incidents[0];
  const activeId = activeIncident?.id || "";

  return (
    <CommandShell
      incidents={incidents}
      selectedIncidentId={activeId}
      onSelectIncident={setSelectedIncidentId}
      onRunPipeline={() => runPipelineMut.mutate()}
      pipelineRunning={runPipelineMut.isPending}
      wsConnected={wsConnected}
    >
      <Suspense fallback={<div className="p-4 text-xs">Loading command module...</div>}>
        <Routes>
          <Route path="/" element={<OverviewPage />} />
          <Route
            path="/incidents"
            element={
              <IncidentsPage
                selectedIncidentId={activeId}
                onSelectIncident={setSelectedIncidentId}
              />
            }
          />
          <Route path="/satellite" element={<SatellitePage incidentId={activeId} />} />
          <Route path="/uav" element={<UavAnalyticsPage incidentId={activeId} />} />
          <Route path="/survivors" element={<SurvivorsPage incidentId={activeId} />} />
          <Route path="/damage" element={<DamagePage incidentId={activeId} />} />
          <Route path="/flood" element={<FloodPage incidentId={activeId} />} />
          <Route path="/geospatial" element={<GeospatialPage incident={activeIncident} />} />
          <Route path="/rescue-planning" element={<RescuePlanningPage incidentId={activeId} />} />
          <Route path="/resources" element={<ResourcesPage incidentId={activeId} />} />
          <Route path="/agents" element={<AgentsPage incidentId={activeId} />} />
          <Route path="/alerts" element={<AlertsPage incidentId={activeId} />} />
          <Route path="/reports" element={<ReportsPage incidentId={activeId} />} />
          <Route path="/quality" element={<QualityInspectorPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
    </CommandShell>
  );
}

export function App() {
  return (
    <ErrorBoundary>
      <ThemeProvider>
        <QueryClientProvider client={queryClient}>
          <AuthProvider>
            <BrowserRouter>
              <AuthenticatedWorkspace />
            </BrowserRouter>
          </AuthProvider>
        </QueryClientProvider>
      </ThemeProvider>
    </ErrorBoundary>
  );
}

export default App;
