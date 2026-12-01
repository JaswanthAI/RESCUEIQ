"""Typed Pydantic v2 contracts shared by all agents and APIs."""
from __future__ import annotations

from datetime import UTC, datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator

SCHEMA_VERSION = "1.0"

def utcnow() -> datetime:
    return datetime.now(UTC)

class Verification(str, Enum):
    UNVERIFIED = "unverified"
    VERIFIED = "verified"
    REJECTED = "rejected"

class RiskLevel(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MODERATE = "moderate"
    LOW = "low"

class Envelope(BaseModel):
    """Fields every agent result must carry."""
    schema_version: str = SCHEMA_VERSION
    incident_id: str
    agent_id: str
    execution_id: str
    timestamp: datetime = Field(default_factory=utcnow)
    source_refs: list[str] = []
    processing_method: str
    model_version: str | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    validation_status: Verification = Verification.UNVERIFIED
    warnings: list[str] = []

class Incident(BaseModel):
    id: str
    name: str
    hazard: str = "flood"
    status: str = "open"
    created_at: datetime = Field(default_factory=utcnow)

class EvidenceRecord(BaseModel):
    id: str
    incident_id: str
    filename: str
    sha256: str
    kind: str  # image | video | geojson | csv
    size_bytes: int
    metadata: dict[str, Any] = {}      # never silently discarded
    path: str
    uploaded_at: datetime = Field(default_factory=utcnow)

class PersonDetection(BaseModel):
    """Terminology: a *potential survivor* candidate. Never confirmed survival."""
    id: str
    incident_id: str
    tracking_id: int | None = None
    source_file: str
    frame_timestamp_s: float | None = None
    bbox_xyxy: tuple[float, float, float, float]
    confidence: float = Field(ge=0, le=1)
    lat: float | None = None
    lon: float | None = None
    location_uncertainty_m: float | None = None
    detection_method: str = "yolo"
    model_version: str | None = None
    evidence_ref: str | None = None
    context: dict[str, bool] = {}   # e.g. {"surrounded_by_water": True, "rooftop": True}
    verification: Verification = Verification.UNVERIFIED

    @field_validator("lat")
    @classmethod
    def _lat(cls, v):
        if v is not None and not -90 <= v <= 90:
            raise ValueError("lat out of range")
        return v

    @field_validator("lon")
    @classmethod
    def _lon(cls, v):
        if v is not None and not -180 <= v <= 180:
            raise ValueError("lon out of range")
        return v

class RiskInputs(BaseModel):
    survivor_detections: int = 0
    mean_detection_confidence: float | None = None
    flood_exposure: float | None = Field(default=None, ge=0, le=1)
    isolation_indicators: int = 0
    damaged_buildings: int | None = None
    road_accessibility: float | None = Field(default=None, ge=0, le=1)  # 1 = accessible
    population_exposed: int | None = None
    distance_to_facility_km: float | None = None
    evidence_age_hours: float | None = None
    resources_available: int | None = None

class RiskAssessmentResult(Envelope):
    score: float
    level: RiskLevel
    method: str
    inputs: RiskInputs
    components: dict[str, float]
    explanation: str
    missing_inputs: list[str]

class AgentExecutionTrace(BaseModel):
    execution_id: str
    agent_id: str
    status: str  # ok | failed | skipped | timeout
    started_at: datetime
    duration_ms: float
    attempts: int
    tools_called: list[str] = []
    input_summary: str = ""
    output_summary: str = ""
    error: str | None = None
