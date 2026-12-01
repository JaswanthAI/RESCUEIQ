"""SQLAlchemy 2 ORM models for all RESCUEIQ relational and geospatial tables."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utc_now() -> datetime:
    return datetime.now(UTC)


class Role(Base):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    permissions: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    users: Mapped[list[User]] = relationship("User", back_populates="role")


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(128), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    firebase_uid: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id"), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    role: Mapped[Role] = relationship("Role", back_populates="users")


class Incident(Base):
    __tablename__ = "incidents"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    disaster_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(32), default="High", nullable=False, index=True)
    center_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    center_lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    aoi_geojson: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    is_demonstration: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    retention_days: Mapped[int] = mapped_column(Integer, default=365, nullable=False)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class EvidenceFile(Base):
    __tablename__ = "evidence_files"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    incident_id: Mapped[str] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    media_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_path: Mapped[str] = mapped_column(String(512), nullable=False)
    processed_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    extracted_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    gnss_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    gnss_lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    altitude_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    camera_roll_deg: Mapped[float | None] = mapped_column(Float, nullable=True)
    camera_pitch_deg: Mapped[float | None] = mapped_column(Float, nullable=True)
    camera_yaw_deg: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_demonstration: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    uploaded_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class SatelliteDataset(Base):
    __tablename__ = "satellite_datasets"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    incident_id: Mapped[str] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dataset_name: Mapped[str] = mapped_column(String(128), nullable=False)
    sensor_type: Mapped[str] = mapped_column(String(64), nullable=False)
    acquisition_start: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    acquisition_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cloud_coverage_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_sar_preferred: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_demonstration_data: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    source_attribution: Mapped[str] = mapped_column(String(255), nullable=False)
    limitations: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    before_image_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    after_image_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    overlay_raster_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    extra_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class ProcessingJob(Base):
    __tablename__ = "processing_jobs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    incident_id: Mapped[str] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    evidence_id: Mapped[str | None] = mapped_column(
        ForeignKey("evidence_files.id", ondelete="SET NULL"), nullable=True
    )
    job_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), default="queued", nullable=False, index=True)
    progress_pct: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
    result_summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class Detection(Base):
    __tablename__ = "detections"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    incident_id: Mapped[str] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    evidence_id: Mapped[str] = mapped_column(
        ForeignKey("evidence_files.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tracking_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    object_class: Mapped[str] = mapped_column(String(64), default="person", nullable=False)
    frame_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    frame_timestamp_sec: Mapped[float | None] = mapped_column(Float, nullable=True)
    bbox_x1: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_y1: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_x2: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_y2: Mapped[float] = mapped_column(Float, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    uncertainty_meters: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_approximate_location: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    detection_method: Mapped[str] = mapped_column(String(128), nullable=False)
    model_version: Mapped[str] = mapped_column(String(128), nullable=False)
    visual_evidence_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    contextual_risk_indicators: Mapped[list[str]] = mapped_column(
        JSON, default=list, nullable=False
    )
    verification_status: Mapped[str] = mapped_column(
        String(32), default="pending_verification", nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class SurvivorCandidate(Base):
    __tablename__ = "survivor_candidates"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    incident_id: Mapped[str] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_file: Mapped[str] = mapped_column(String(255), nullable=False)
    detection_ids: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    tracking_ids: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    group_size: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_rooftop: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_flood_isolated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    surrounded_by_water: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    inaccessible_location: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    near_damaged_building: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    thermal_anomaly_present: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    uncertainty_meters: Mapped[float | None] = mapped_column(Float, nullable=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    contextual_summary: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_response: Mapped[str] = mapped_column(Text, nullable=False)
    verification_priority: Mapped[str] = mapped_column(String(32), default="high", nullable=False)
    verification_status: Mapped[str] = mapped_column(
        String(32), default="pending_verification", nullable=False, index=True
    )
    visual_evidence_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    terminology_label: Mapped[str] = mapped_column(
        String(64), default="potential survivor detected", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class TrackingRecord(Base):
    __tablename__ = "tracking_records"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    incident_id: Mapped[str] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    evidence_id: Mapped[str] = mapped_column(
        ForeignKey("evidence_files.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tracking_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    first_frame: Mapped[int] = mapped_column(Integer, nullable=False)
    last_frame: Mapped[int] = mapped_column(Integer, nullable=False)
    first_timestamp_sec: Mapped[float] = mapped_column(Float, nullable=False)
    last_timestamp_sec: Mapped[float] = mapped_column(Float, nullable=False)
    frame_observations: Mapped[int] = mapped_column(Integer, nullable=False)
    mean_confidence: Mapped[float] = mapped_column(Float, nullable=False)
    trajectory: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class DamageAssessment(Base):
    __tablename__ = "damage_assessments"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    incident_id: Mapped[str] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    structure_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    damage_category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    source_imagery: Mapped[str] = mapped_column(String(255), nullable=False)
    evidence_thumbnail_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(32), default="pending_verification", nullable=False
    )
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    assessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class FloodAssessment(Base):
    __tablename__ = "flood_assessments"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    incident_id: Mapped[str] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    satellite_dataset_id: Mapped[str | None] = mapped_column(
        ForeignKey("satellite_datasets.id", ondelete="SET NULL"), nullable=True
    )
    estimated_area_sq_km: Mapped[float] = mapped_column(Float, nullable=False)
    projected_crs: Mapped[str] = mapped_column(String(64), nullable=False)
    resolution_meters: Mapped[float] = mapped_column(Float, default=10.0, nullable=False)
    uncertainty_pct: Mapped[float] = mapped_column(Float, default=12.0, nullable=False)
    flood_geojson: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    exposed_structures_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    isolated_locations_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    elevation_context: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    assessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class GeospatialFeature(Base):
    __tablename__ = "geospatial_features"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    incident_id: Mapped[str] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    feature_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    geometry_wkt: Mapped[str | None] = mapped_column(Text, nullable=True)
    geojson: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    properties: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class RiskAssessment(Base):
    __tablename__ = "risk_assessments"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    incident_id: Mapped[str] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    numerical_score: Mapped[float] = mapped_column(Float, nullable=False)
    risk_level: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    calculation_method: Mapped[str] = mapped_column(String(128), nullable=False)
    input_evidence: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    factor_breakdown: Mapped[dict[str, float]] = mapped_column(JSON, default=dict, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    human_verification_status: Mapped[str] = mapped_column(
        String(32), default="pending_verification", nullable=False
    )
    assessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class RouteAssessment(Base):
    __tablename__ = "route_assessments"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    incident_id: Mapped[str] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    origin_label: Mapped[str] = mapped_column(String(255), nullable=False)
    destination_label: Mapped[str] = mapped_column(String(255), nullable=False)
    destination_type: Mapped[str] = mapped_column(String(64), nullable=False)
    distance_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    estimated_travel_minutes: Mapped[float | None] = mapped_column(Float, nullable=True)
    route_geojson: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    known_hazards: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    flood_intersection_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    road_closures_detected: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    data_freshness: Mapped[str] = mapped_column(String(128), nullable=False)
    accessibility_confidence: Mapped[float] = mapped_column(Float, nullable=False)
    operationally_accessible: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    verification_status: Mapped[str] = mapped_column(
        String(32), default="pending_verification", nullable=False
    )
    route_source: Mapped[str] = mapped_column(String(128), nullable=False)
    assessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class ResponseResource(Base):
    __tablename__ = "response_resources"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    resource_type: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    quantity_available: Mapped[int] = mapped_column(Integer, nullable=False)
    unit: Mapped[str] = mapped_column(String(64), default="unit", nullable=False)
    base_location: Mapped[str] = mapped_column(String(255), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="available", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class ResourceRecommendationRecord(Base):
    __tablename__ = "resource_recommendations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    incident_id: Mapped[str] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    resource_id: Mapped[str | None] = mapped_column(
        ForeignKey("response_resources.id", ondelete="SET NULL"), nullable=True
    )
    resource_type: Mapped[str] = mapped_column(String(128), nullable=False)
    recommended_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    target_sector: Mapped[str] = mapped_column(String(255), nullable=False)
    target_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    target_lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    priority_rank: Mapped[int] = mapped_column(Integer, nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    approval_status: Mapped[str] = mapped_column(
        String(32), default="pending_verification", nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class AgentExecution(Base):
    __tablename__ = "agent_executions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    execution_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    incident_id: Mapped[str] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    agent_name: Mapped[str] = mapped_column(String(128), nullable=False)
    responsibility: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    dependencies: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    tool_calls: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    input_summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    output_summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    retries: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    validation_failures: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    evidence_references: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    incident_id: Mapped[str | None] = mapped_column(
        ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    actor_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    actor_role: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    target_type: Mapped[str] = mapped_column(String(64), nullable=False)
    target_id: Mapped[str] = mapped_column(String(64), nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, index=True
    )


class VerificationRecord(Base):
    __tablename__ = "verification_records"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    incident_id: Mapped[str] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    verified_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class AlertRecord(Base):
    __tablename__ = "alerts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    incident_id: Mapped[str] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    alert_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    dedup_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    acknowledged: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    acknowledged_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class ReportRecord(Base):
    __tablename__ = "reports"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    incident_id: Mapped[str] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    report_type: Mapped[str] = mapped_column(String(64), nullable=False)
    executive_summary: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    pdf_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    json_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    geojson_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    csv_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


Index("ix_detections_incident_status", Detection.incident_id, Detection.verification_status)
Index(
    "ix_survivors_incident_status",
    SurvivorCandidate.incident_id,
    SurvivorCandidate.verification_status,
)
