"""Agent definitions, explicit dependency graph, and least-privilege tool permission registry."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class AgentSpec:
    agent_id: str
    agent_name: str
    responsibility: str
    dependencies: tuple[str, ...]
    allowed_tools: tuple[str, ...]


AGENT_DEFINITIONS: dict[str, AgentSpec] = {
    "agent_01_master_orchestrator": AgentSpec(
        agent_id="agent_01_master_orchestrator",
        agent_name="AGENT 01 — MASTER ORCHESTRATOR",
        responsibility="Validate evidence, construct dependency-aware plan, coordinate agents, and enforce human approval gates.",
        dependencies=(),
        allowed_tools=("validate_evidence", "dispatch_workflow", "request_human_approval"),
    ),
    "agent_02_satellite_intelligence": AgentSpec(
        agent_id="agent_02_satellite_intelligence",
        agent_name="AGENT 02 — SATELLITE INTELLIGENCE AGENT",
        responsibility="Retrieve Earth Engine / SAR / optical imagery, compare dates, extract flood extent, and report dataset limits.",
        dependencies=("agent_01_master_orchestrator",),
        allowed_tools=(
            "earth_engine_query",
            "rasterio_water_segmentation",
            "shapely_flood_polygon",
        ),
    ),
    "agent_03_uav_vision": AgentSpec(
        agent_id="agent_03_uav_vision",
        agent_name="AGENT 03 — UAV VISION AGENT",
        responsibility="Sample UAV frames, run YOLO person detection, execute ByteTrack tracking, and export annotated footage.",
        dependencies=("agent_01_master_orchestrator",),
        allowed_tools=(
            "opencv_frame_sampler",
            "yolo_detector",
            "bytetrack_tracker",
            "video_annotator",
        ),
    ),
    "agent_04_human_survival": AgentSpec(
        agent_id="agent_04_human_survival",
        agent_name="AGENT 04 — HUMAN SURVIVAL INTELLIGENCE AGENT",
        responsibility="Evaluate person tracks, rooftop/flood isolation indicators, suppress duplicates, and assign verification priority.",
        dependencies=("agent_03_uav_vision",),
        allowed_tools=(
            "contextual_segmentation",
            "tracking_deduplicator",
            "gemini_multimodal_context",
        ),
    ),
    "agent_05_damage_assessment": AgentSpec(
        agent_id="agent_05_damage_assessment",
        agent_name="AGENT 05 — DAMAGE ASSESSMENT AGENT",
        responsibility="Analyze aerial/satellite imagery for structural damage indicators and road obstructions with safety disclaimers.",
        dependencies=("agent_02_satellite_intelligence", "agent_03_uav_vision"),
        allowed_tools=("aerial_damage_screening", "flood_exposure_matcher"),
    ),
    "agent_06_geointelligence": AgentSpec(
        agent_id="agent_06_geointelligence",
        agent_name="AGENT 06 — GEOINTELLIGENCE AGENT",
        responsibility="Transform CRSs, compute projected UTM areas, run spatial intersections, and discover nearby facilities.",
        dependencies=(
            "agent_02_satellite_intelligence",
            "agent_04_human_survival",
            "agent_05_damage_assessment",
        ),
        allowed_tools=("pyproj_utm_transform", "geopandas_spatial_intersect", "postgis_query"),
    ),
    "agent_07_risk_assessment": AgentSpec(
        agent_id="agent_07_risk_assessment",
        agent_name="AGENT 07 — RISK ASSESSMENT AGENT",
        responsibility="Execute deterministic multi-factor risk scoring and explain results without modifying numerical scores.",
        dependencies=("agent_06_geointelligence",),
        allowed_tools=("deterministic_risk_engine", "gemini_risk_explainer"),
    ),
    "agent_08_route_planning": AgentSpec(
        agent_id="agent_08_route_planning",
        agent_name="AGENT 08 — ROUTE PLANNING AGENT",
        responsibility="Evaluate candidate hospital/shelter routes via Google Routes API/NetworkX and intersect with flood hazards.",
        dependencies=("agent_06_geointelligence", "agent_07_risk_assessment"),
        allowed_tools=(
            "google_maps_routes_api",
            "networkx_graph_router",
            "hazard_route_intersection",
        ),
    ),
    "agent_09_resource_allocation": AgentSpec(
        agent_id="agent_09_resource_allocation",
        agent_name="AGENT 09 — RESOURCE ALLOCATION AGENT",
        responsibility="Match available rescue inventory against survivor distribution and severity, subject to human approval.",
        dependencies=("agent_06_geointelligence", "agent_07_risk_assessment"),
        allowed_tools=("inventory_matcher", "priority_allocator"),
    ),
    "agent_10_report_generation": AgentSpec(
        agent_id="agent_10_report_generation",
        agent_name="AGENT 10 — REPORT GENERATION AGENT",
        responsibility="Compile validated intelligence outputs into PDF, JSON, GeoJSON, and CSV reports with provenance.",
        dependencies=("agent_08_route_planning", "agent_09_resource_allocation"),
        allowed_tools=("reportlab_pdf_builder", "geojson_csv_exporter"),
    ),
    "agent_11_quality_inspector": AgentSpec(
        agent_id="agent_11_quality_inspector",
        agent_name="AGENT 11 — QUALITY INSPECTOR AGENT",
        responsibility="Inspect actual test, security, performance, and accessibility artifacts and report six-parameter audit.",
        dependencies=("agent_10_report_generation",),
        allowed_tools=("engineering_audit_reader",),
    ),
}


class ToolPermissionRegistry:
    """Enforces least-privilege tool-level access control per specialized agent."""

    @staticmethod
    def assert_allowed(agent_id: str, tool_name: str) -> None:
        spec = AGENT_DEFINITIONS.get(agent_id)
        if not spec:
            raise PermissionError(f"Unknown agent '{agent_id}'")
        if tool_name not in spec.allowed_tools:
            raise PermissionError(
                f"Agent '{agent_id}' is not permitted to invoke tool '{tool_name}'"
            )

    @staticmethod
    def build_adk_agent_specs() -> list[dict[str, Any]]:
        """Build Google ADK LlmAgent/BaseAgent metadata descriptors for inspection & registration."""
        return [
            {
                "agent_id": spec.agent_id,
                "agent_name": spec.agent_name,
                "responsibility": spec.responsibility,
                "dependencies": list(spec.dependencies),
                "allowed_tools": list(spec.allowed_tools),
            }
            for spec in AGENT_DEFINITIONS.values()
        ]
