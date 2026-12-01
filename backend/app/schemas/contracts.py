"""Typed Pydantic v2 contracts shared across RESCUEIQ agents and services."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(UTC)


def new_id(prefix: str) -> str:
    """Generate a prefixed unique identifier."""
    return f"{prefix}_{uuid4().hex[:12]}"


class VerificationStatus(StrEnum):
    PENDING_VERIFICATION = "pending_verification"
    VERIFIED = "verified"
    REJECTED = "rejected"
    NEEDS_REVIEW = "needs_review"


class ValidationStatus(StrEnum):
    VALID = "valid"
    PARTIAL = "partial"
    FAILED = "failed"
    APPROXIMATE = "approximate"


class RiskLevel(StrEnum):
    CRITICAL = "Critical"
    HIGH = "High"
    MODERATE = "Moderate"
    LOW = "Low"


class AgentStatus(StrEnum):
    IDLE = "idle"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    SKIPPED = "skipped"
    FAILED = "failed"
    AWAITING_APPROVAL = "awaiting_approval"


class BaseContract(BaseModel):
    """Base contract enforcing strict schema metadata and provenance."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    schema_version: str = "1.0.0"
    incident_id: str
    agent_id: str
    execution_id: str = Field(default_factory=lambda: new_id("exec"))
    timestamp: datetime = Field(default_factory=utc_now)
    source_references: list[str] = Field(default_factory=list)
    processing_method: str
    model_version: str
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    validation_status: ValidationStatus = ValidationStatus.VALID
    warnings: list[str] = Field(default_factory=list)


class BoundingBox(BaseModel):
    x1: float
    y1: float
    x2: float
    y2: float


class GeoPoint(BaseModel):
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    altitude_m: float | None = None
    crs: str = "EPSG:4326"
    is_approximate: bool = True
    uncertainty_meters: float | None = Field(default=None, ge=0.0)
    coordinate_source: str = "unavailable"


class IncidentContext(BaseModel):
    incident_id: str
    title: str
    disaster_type: str
    status: str
    severity: str
    center_lat: float | None = None
    center_lon: float | None = None
    aoi_geojson: dict[str, Any] | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)


class EvidenceRecord(BaseModel):
    evidence_id: str
    incident_id: str
    filename: str
    media_type: str
    mime_type: str
    sha256: str
    size_bytes: int
    storage_path: str
    extracted_metadata: dict[str, Any] = Field(default_factory=dict)
    gnss_lat: float | None = None
    gnss_lon: float | None = None
    altitude_m: float | None = None
    camera_roll_deg: float | None = None
    camera_pitch_deg: float | None = None
    camera_yaw_deg: float | None = None
    is_demonstration: bool = False
    uploaded_at: datetime = Field(default_factory=utc_now)


class GeoreferenceResult(BaseContract):
    pixel_x: float
    pixel_y: float
    latitude: float | None = None
    longitude: float | None = None
    utm_epsg: str | None = None
    utm_easting: float | None = None
    utm_northing: float | None = None
    uncertainty_meters: float | None = None
    is_approximate: bool = True
    coordinate_source: str
    measurement_method: str
    mean_error_m: float | None = None
    median_error_m: float | None = None
    rmse_m: float | None = None
    max_error_m: float | None = None
    sample_count: int = 0


class PersonDetection(BaseContract):
    detection_id: str = Field(default_factory=lambda: new_id("det"))
    tracking_id: str | None = None
    source_file: str
    frame_index: int | None = None
    frame_timestamp_sec: float | None = None
    bounding_box: BoundingBox
    detection_method: str
    visual_evidence_path: str | None = None
    coordinates: GeoPoint | None = None
    contextual_risk_indicators: list[str] = Field(default_factory=list)
    verification_status: VerificationStatus = VerificationStatus.PENDING_VERIFICATION
    terminology_label: str = "potential survivor detected"


class SurvivorCandidate(BaseContract):
    survivor_id: str = Field(default_factory=lambda: new_id("surv"))
    detection_ids: list[str] = Field(default_factory=list)
    tracking_ids: list[str] = Field(default_factory=list)
    source_file: str
    group_size: int = Field(default=1, ge=1)
    is_rooftop: bool = False
    is_flood_isolated: bool = False
    surrounded_by_water: bool = False
    inaccessible_location: bool = False
    near_damaged_building: bool = False
    thermal_anomaly_present: bool = False
    coordinates: GeoPoint | None = None
    contextual_summary: str
    recommended_response: str
    verification_priority: str = "high"
    verification_status: VerificationStatus = VerificationStatus.PENDING_VERIFICATION
    terminology_label: str = "potential survivor detected"


class SatelliteAnalysisResult(BaseContract):
    dataset_name: str
    sensor_type: str
    acquisition_start: datetime | None = None
    acquisition_end: datetime | None = None
    cloud_coverage_pct: float | None = None
    is_sar_preferred: bool = False
    is_demonstration_data: bool = True
    source_attribution: str
    dataset_limitations: list[str] = Field(default_factory=list)
    estimated_flood_area_sq_km: float | None = None
    water_body_change_pct: float | None = None
    flood_polygon_geojson: dict[str, Any] | None = None
    before_image_path: str | None = None
    after_image_path: str | None = None
    overlay_raster_path: str | None = None
    projected_crs: str = "EPSG:3857"


class UAVAnalysisResult(BaseContract):
    evidence_id: str
    source_file: str
    media_kind: str  # image | video | thermal
    frames_sampled: int = 0
    total_frames: int | None = None
    sample_fps: float | None = None
    detections_count: int = 0
    unique_tracks_count: int = 0
    annotated_media_path: str | None = None
    detections: list[PersonDetection] = Field(default_factory=list)
    infrastructure_objects: list[dict[str, Any]] = Field(default_factory=list)
    processing_duration_ms: float = 0.0


class DamageAssessmentResult(BaseContract):
    assessment_id: str = Field(default_factory=lambda: new_id("dmg"))
    structure_id: str | None = None
    damage_category: str  # intact | minor | major | collapsed | flood_affected | road_obstruction
    evidence_thumbnail_path: str | None = None
    coordinates: GeoPoint | None = None
    source_imagery: str
    verification_status: VerificationStatus = VerificationStatus.PENDING_VERIFICATION
    structural_safety_disclaimer: str = (
        "Aerial/imagery assessment only; does not certify structural safety."
    )


class GeoIntelligenceResult(BaseContract):
    affected_area_sq_km: float | None = None
    projected_crs: str
    exposed_buildings_count: int = 0
    exposed_roads_count: int = 0
    isolated_survivors_count: int = 0
    nearby_hospitals: list[dict[str, Any]] = Field(default_factory=list)
    nearby_shelters: list[dict[str, Any]] = Field(default_factory=list)
    spatial_intersections: list[dict[str, Any]] = Field(default_factory=list)
    mean_location_uncertainty_m: float | None = None
    geojson_feature_collection: dict[str, Any] = Field(default_factory=dict)


class RiskAssessmentResult(BaseContract):
    risk_id: str = Field(default_factory=lambda: new_id("risk"))
    numerical_score: float = Field(..., ge=0.0, le=100.0)
    risk_level: RiskLevel
    calculation_method: str = "deterministic_weighted_multifactor_v1"
    input_evidence: dict[str, Any]
    factor_breakdown: dict[str, float]
    explanation: str
    human_verification_status: VerificationStatus = VerificationStatus.PENDING_VERIFICATION


class RouteAssessmentResult(BaseContract):
    route_id: str = Field(default_factory=lambda: new_id("route"))
    origin_label: str
    destination_label: str
    destination_type: str  # hospital | shelter | staging_area
    distance_km: float | None = None
    estimated_travel_minutes: float | None = None
    route_geojson: dict[str, Any] | None = None
    known_hazards: list[str] = Field(default_factory=list)
    flood_intersection_count: int = 0
    road_closures_detected: int = 0
    data_freshness: str
    accessibility_confidence: float = Field(ge=0.0, le=1.0)
    operationally_accessible: bool = False
    verification_status: VerificationStatus = VerificationStatus.PENDING_VERIFICATION
    route_source: str


class ResourceRecommendation(BaseContract):
    recommendation_id: str = Field(default_factory=lambda: new_id("res"))
    resource_type: str
    recommended_quantity: int = Field(ge=1)
    target_sector: str
    target_coordinates: GeoPoint | None = None
    priority_rank: int = Field(ge=1)
    rationale: str
    requires_human_approval: bool = True
    approval_status: VerificationStatus = VerificationStatus.PENDING_VERIFICATION


class IncidentReport(BaseContract):
    report_id: str = Field(default_factory=lambda: new_id("rep"))
    executive_summary: str
    survivor_candidates_count: int
    verified_survivors_count: int
    flood_area_sq_km: float | None = None
    damage_assessments_count: int
    risk_score: float | None = None
    risk_level: RiskLevel | None = None
    route_recommendations_count: int
    resource_recommendations_count: int
    uncertainty_warnings: list[str] = Field(default_factory=list)
    pdf_path: str | None = None
    json_path: str | None = None
    geojson_path: str | None = None
    csv_path: str | None = None


class AgentExecutionTrace(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trace_id: str = Field(default_factory=lambda: new_id("trace"))
    execution_id: str
    incident_id: str
    agent_id: str
    agent_name: str
    responsibility: str
    status: AgentStatus
    dependencies: list[str] = Field(default_factory=list)
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    input_summary: dict[str, Any] = Field(default_factory=dict)
    output_summary: dict[str, Any] = Field(default_factory=dict)
    duration_ms: float = 0.0
    retries: int = 0
    validation_failures: list[str] = Field(default_factory=list)
    evidence_references: list[str] = Field(default_factory=list)
    confidence: float | None = None
    started_at: datetime = Field(default_factory=utc_now)
    completed_at: datetime | None = None
