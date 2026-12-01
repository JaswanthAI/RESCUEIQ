import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import axe from "axe-core";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi, beforeEach } from "vitest";
import App from "../App";
import { SeverityBadge, VerificationBadge } from "../components/ui/Primitives";
import { SurvivorsPage } from "../pages/SurvivorsPage";
import { RescuePlanningPage } from "../pages/RescuePlanningPage";

function renderWithQuery(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("RESCUEIQ Command Centre UI & Accessibility", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders accessible LoginView and passes axe-core audit with zero violations", async () => {
    const { container } = render(<App />);
    expect(await screen.findByRole("heading", { name: /RESCUEIQ/i })).toBeInTheDocument();
    expect(screen.getByLabelText(/Operator Email/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Password/i)).toBeInTheDocument();

    const results = await axe.run(container);
    expect(results.violations).toEqual([]);
  });

  it("communicates severity and verification with both text and semantic icon (never color alone)", () => {
    const { container } = render(
      <div>
        <SeverityBadge severity="Critical" />
        <VerificationBadge status="pending_verification" />
      </div>,
    );
    expect(screen.getByText("CRITICAL")).toBeInTheDocument();
    expect(screen.getByText("PENDING VERIFICATION")).toBeInTheDocument();
    expect(container.querySelectorAll("svg").length).toBe(2);
  });

  it("renders Human Survival Detection safety terminology and passes axe-core audit", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify([
          {
            id: "surv_1",
            incident_id: "inc_1",
            source_file: "demo.mp4",
            detection_ids: ["det_1"],
            tracking_ids: ["trk_1"],
            group_size: 1,
            is_rooftop: true,
            is_flood_isolated: true,
            surrounded_by_water: true,
            inaccessible_location: true,
            near_damaged_building: false,
            thermal_anomaly_present: false,
            latitude: 29.7604,
            longitude: -95.3698,
            uncertainty_meters: 6.4,
            confidence: 0.87,
            contextual_summary: "Potential survivor detected on rooftop surrounded by water.",
            recommended_response: "Priority human verification.",
            verification_priority: "critical",
            verification_status: "pending_verification",
            visual_evidence_path: null,
            terminology_label: "potential survivor detected",
            created_at: new Date().toISOString(),
          },
        ]),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );

    const { container } = renderWithQuery(<SurvivorsPage incidentId="inc_1" />);
    expect(await screen.findByText(/potential survivor detected/i)).toBeInTheDocument();
    expect(screen.getByText(/Safety Protocol:/i)).toBeInTheDocument();

    const results = await axe.run(container);
    expect(results.violations).toEqual([]);
  });

  it("renders RescuePlanningPage with route safety rule and deterministic risk score", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.includes("/routes")) {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              {
                id: "rte_1",
                origin_label: "AOI",
                destination_label: "Memorial Trauma Center",
                destination_type: "hospital",
                distance_km: 3.4,
                estimated_travel_minutes: 6.2,
                route_geojson: null,
                known_hazards: ["Intersects 1 mapped flood boundary polygon(s)"],
                flood_intersection_count: 1,
                road_closures_detected: 0,
                data_freshness: new Date().toISOString(),
                accessibility_confidence: 0.61,
                operationally_accessible: false,
                verification_status: "pending_verification",
                route_source: "networkx_osmnx_corridor_graph",
                assessed_at: new Date().toISOString(),
              },
            ]),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      return Promise.resolve(
        new Response(
          JSON.stringify([
            {
              id: "risk_1",
              numerical_score: 76.5,
              risk_level: "Critical",
              calculation_method: "deterministic_weighted_multifactor_v1",
              input_evidence: {},
              factor_breakdown: { potential_survivor_evidence: 24.0 },
              confidence: 0.85,
              explanation: "Deterministic score 76.5/100.",
              human_verification_status: "pending_verification",
              assessed_at: new Date().toISOString(),
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      );
    });

    const { container } = renderWithQuery(<RescuePlanningPage incidentId="inc_1" />);
    expect(await screen.findByText(/76\.5 \/ 100/)).toBeInTheDocument();
    expect(await screen.findByText(/NO \(Unverified \/ Hazard Present\)/i)).toBeInTheDocument();

    const results = await axe.run(container);
    expect(results.violations).toEqual([]);
  });
});
