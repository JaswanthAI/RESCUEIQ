"""Intelligence endpoints: Survival Detection, Satellite, Flood, Damage, Geointelligence, Risk, Routes & Resources."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.db_models import (
    DamageAssessment,
    Detection,
    EvidenceFile,
    FloodAssessment,
    Incident,
    ResourceRecommendationRecord,
    ResponseResource,
    RiskAssessment,
    RouteAssessment,
    SatelliteDataset,
    SurvivorCandidate,
    TrackingRecord,
    User,
)
from app.security.auth import require_permission
from app.services.damage_service import assess_infrastructure_damage
from app.services.georeferencing_service import (
    evaluate_ground_truth_accuracy,
    project_pixel_to_ground,
)
from app.services.geospatial_service import run_geospatial_analysis
from app.services.resource_service import (
    generate_resource_recommendations,
    seed_response_resources_if_empty,
)
from app.services.risk_engine import calculate_deterministic_risk
from app.services.route_service import assess_candidate_rescue_routes
from app.services.satellite_service import run_satellite_flood_analysis
from app.services.vision_service import analyze_uav_evidence

router = APIRouter(tags=["Disaster Intelligence"])


class SatelliteAnalyzeRequest(BaseModel):
    cloud_coverage_override_pct: float | None = Field(default=None, ge=0.0, le=100.0)


class GeorefProjectRequest(BaseModel):
    incident_id: str
    pixel_x: float
    pixel_y: float
    image_width: int = Field(default=1920, gt=0)
    image_height: int = Field(default=1080, gt=0)
    gnss_lat: float | None = None
    gnss_lon: float | None = None
    altitude_m: float | None = None
    terrain_elevation_m: float = 0.0
    roll_deg: float | None = None
    pitch_deg: float | None = None
    yaw_deg: float | None = None


class GeorefValidateRequest(BaseModel):
    samples: list[dict[str, float]]


@router.get("/incidents/{incident_id}/survivors")
def list_survivors(
    incident_id: str,
    _user: Annotated[User, Depends(require_permission("incidents:read"))],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    rows = (
        db.query(SurvivorCandidate)
        .filter(SurvivorCandidate.incident_id == incident_id)
        .order_by(SurvivorCandidate.created_at.desc())
        .all()
    )
    return [
        {
            "id": s.id,
            "incident_id": s.incident_id,
            "source_file": s.source_file,
            "detection_ids": s.detection_ids,
            "tracking_ids": s.tracking_ids,
            "group_size": s.group_size,
            "is_rooftop": s.is_rooftop,
            "is_flood_isolated": s.is_flood_isolated,
            "surrounded_by_water": s.surrounded_by_water,
            "inaccessible_location": s.inaccessible_location,
            "near_damaged_building": s.near_damaged_building,
            "thermal_anomaly_present": s.thermal_anomaly_present,
            "latitude": s.latitude,
            "longitude": s.longitude,
            "uncertainty_meters": s.uncertainty_meters,
            "confidence": s.confidence,
            "contextual_summary": s.contextual_summary,
            "recommended_response": s.recommended_response,
            "verification_priority": s.verification_priority,
            "verification_status": s.verification_status,
            "visual_evidence_path": s.visual_evidence_path,
            "terminology_label": s.terminology_label,
            "created_at": s.created_at.isoformat(),
        }
        for s in rows
    ]


@router.get("/incidents/{incident_id}/detections")
def list_detections(
    incident_id: str,
    _user: Annotated[User, Depends(require_permission("incidents:read"))],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    rows = (
        db.query(Detection)
        .filter(Detection.incident_id == incident_id)
        .order_by(Detection.created_at.desc())
        .all()
    )
    return [
        {
            "id": d.id,
            "evidence_id": d.evidence_id,
            "tracking_id": d.tracking_id,
            "object_class": d.object_class,
            "frame_index": d.frame_index,
            "frame_timestamp_sec": d.frame_timestamp_sec,
            "bbox": [d.bbox_x1, d.bbox_y1, d.bbox_x2, d.bbox_y2],
            "confidence": d.confidence,
            "latitude": d.latitude,
            "longitude": d.longitude,
            "uncertainty_meters": d.uncertainty_meters,
            "is_approximate_location": d.is_approximate_location,
            "detection_method": d.detection_method,
            "model_version": d.model_version,
            "visual_evidence_path": d.visual_evidence_path,
            "contextual_risk_indicators": d.contextual_risk_indicators,
            "verification_status": d.verification_status,
            "created_at": d.created_at.isoformat(),
        }
        for d in rows
    ]


@router.get("/incidents/{incident_id}/tracks")
def list_tracks(
    incident_id: str,
    _user: Annotated[User, Depends(require_permission("incidents:read"))],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    rows = db.query(TrackingRecord).filter(TrackingRecord.incident_id == incident_id).all()
    return [
        {
            "id": t.id,
            "evidence_id": t.evidence_id,
            "tracking_id": t.tracking_id,
            "first_frame": t.first_frame,
            "last_frame": t.last_frame,
            "first_timestamp_sec": t.first_timestamp_sec,
            "last_timestamp_sec": t.last_timestamp_sec,
            "frame_observations": t.frame_observations,
            "mean_confidence": t.mean_confidence,
            "trajectory": t.trajectory,
        }
        for t in rows
    ]


@router.post("/incidents/{incident_id}/uav/{evidence_id}/analyze")
def run_uav_analysis(
    incident_id: str,
    evidence_id: str,
    _user: Annotated[User, Depends(require_permission("agents:run"))],
    db: Annotated[Session, Depends(get_db)],
    sample_fps: float = 2.0,
    max_frames: int = 300,
) -> dict[str, Any]:
    ev = (
        db.query(EvidenceFile)
        .filter(EvidenceFile.id == evidence_id, EvidenceFile.incident_id == incident_id)
        .first()
    )
    if not ev:
        raise HTTPException(status_code=404, detail="Evidence file not found")
    res = analyze_uav_evidence(
        db,
        incident_id=incident_id,
        evidence_id=evidence_id,
        sample_fps=sample_fps,
        max_frames=max_frames,
    )
    return res.model_dump()


@router.post("/incidents/{incident_id}/satellite/analyze")
def run_satellite_analysis(
    incident_id: str,
    payload: SatelliteAnalyzeRequest,
    _user: Annotated[User, Depends(require_permission("agents:run"))],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    try:
        res = run_satellite_flood_analysis(
            db,
            incident_id=incident_id,
            cloud_coverage_override_pct=payload.cloud_coverage_override_pct,
        )
        return res.model_dump()
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/incidents/{incident_id}/satellite")
def list_satellite_datasets(
    incident_id: str,
    _user: Annotated[User, Depends(require_permission("incidents:read"))],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    rows = (
        db.query(SatelliteDataset)
        .filter(SatelliteDataset.incident_id == incident_id)
        .order_by(SatelliteDataset.created_at.desc())
        .all()
    )
    return [
        {
            "id": s.id,
            "dataset_name": s.dataset_name,
            "sensor_type": s.sensor_type,
            "acquisition_start": s.acquisition_start.isoformat() if s.acquisition_start else None,
            "acquisition_end": s.acquisition_end.isoformat() if s.acquisition_end else None,
            "cloud_coverage_pct": s.cloud_coverage_pct,
            "is_sar_preferred": s.is_sar_preferred,
            "is_demonstration_data": s.is_demonstration_data,
            "source_attribution": s.source_attribution,
            "limitations": s.limitations,
            "before_image_path": s.before_image_path,
            "after_image_path": s.after_image_path,
            "overlay_raster_path": s.overlay_raster_path,
            "created_at": s.created_at.isoformat(),
        }
        for s in rows
    ]


@router.get("/incidents/{incident_id}/flood")
def list_flood_assessments(
    incident_id: str,
    _user: Annotated[User, Depends(require_permission("incidents:read"))],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    rows = (
        db.query(FloodAssessment)
        .filter(FloodAssessment.incident_id == incident_id)
        .order_by(FloodAssessment.assessed_at.desc())
        .all()
    )
    return [
        {
            "id": f.id,
            "satellite_dataset_id": f.satellite_dataset_id,
            "estimated_area_sq_km": f.estimated_area_sq_km,
            "projected_crs": f.projected_crs,
            "resolution_meters": f.resolution_meters,
            "uncertainty_pct": f.uncertainty_pct,
            "flood_geojson": f.flood_geojson,
            "exposed_structures_count": f.exposed_structures_count,
            "isolated_locations_count": f.isolated_locations_count,
            "elevation_context": f.elevation_context,
            "assessed_at": f.assessed_at.isoformat(),
        }
        for f in rows
    ]


@router.post("/incidents/{incident_id}/damage/analyze")
def run_damage_analysis(
    incident_id: str,
    _user: Annotated[User, Depends(require_permission("agents:run"))],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    try:
        return [d.model_dump() for d in assess_infrastructure_damage(db, incident_id)]
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/incidents/{incident_id}/damage")
def list_damage_assessments(
    incident_id: str,
    _user: Annotated[User, Depends(require_permission("incidents:read"))],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    rows = (
        db.query(DamageAssessment)
        .filter(DamageAssessment.incident_id == incident_id)
        .order_by(DamageAssessment.assessed_at.desc())
        .all()
    )
    return [
        {
            "id": d.id,
            "structure_id": d.structure_id,
            "damage_category": d.damage_category,
            "confidence": d.confidence,
            "latitude": d.latitude,
            "longitude": d.longitude,
            "source_imagery": d.source_imagery,
            "evidence_thumbnail_path": d.evidence_thumbnail_path,
            "verification_status": d.verification_status,
            "notes": d.notes,
            "assessed_at": d.assessed_at.isoformat(),
        }
        for d in rows
    ]


@router.get("/incidents/{incident_id}/geointelligence")
def get_geointelligence(
    incident_id: str,
    _user: Annotated[User, Depends(require_permission("incidents:read"))],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    try:
        return run_geospatial_analysis(db, incident_id).model_dump()
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/georeference/project")
def georeference_pixel(
    payload: GeorefProjectRequest,
    _user: Annotated[User, Depends(require_permission("incidents:read"))],
) -> dict[str, Any]:
    return project_pixel_to_ground(**payload.model_dump()).model_dump()


@router.post("/georeference/validate")
def validate_georef_accuracy(
    payload: GeorefValidateRequest,
    _user: Annotated[User, Depends(require_permission("incidents:read"))],
) -> dict[str, Any]:
    return evaluate_ground_truth_accuracy(payload.samples)


@router.post("/incidents/{incident_id}/risk/calculate")
def compute_risk_now(
    incident_id: str,
    _user: Annotated[User, Depends(require_permission("agents:run"))],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    geo = run_geospatial_analysis(db, incident_id)
    surv_rows = (
        db.query(SurvivorCandidate).filter(SurvivorCandidate.incident_id == incident_id).all()
    )
    dmg_rows = db.query(DamageAssessment).filter(DamageAssessment.incident_id == incident_id).all()
    flood_rows = db.query(FloodAssessment).filter(FloodAssessment.incident_id == incident_id).all()
    res_rows = db.query(ResponseResource).filter(ResponseResource.status == "available").all()

    mean_conf = sum(s.confidence for s in surv_rows) / len(surv_rows) if surv_rows else 0.75
    isolated = sum(1 for s in surv_rows if s.is_flood_isolated or s.surrounded_by_water)
    major_dmg = sum(
        1 for d in dmg_rows if d.damage_category in {"major", "collapsed", "flood_affected"}
    )
    closures = sum(1 for d in dmg_rows if d.damage_category == "road_obstruction")
    flood_area = max((f.estimated_area_sq_km for f in flood_rows), default=0.0)
    nearest_km = geo.nearby_hospitals[0]["distance_km"] if geo.nearby_hospitals else None
    avail_units = sum(r.quantity_available for r in res_rows)

    res = calculate_deterministic_risk(
        incident_id=incident_id,
        survivor_count=len(surv_rows),
        mean_detection_confidence=mean_conf,
        flood_area_sq_km=flood_area,
        isolated_survivor_count=isolated,
        major_or_collapsed_buildings=major_dmg,
        road_closures_count=closures,
        exposed_population_estimate=int(flood_area * 420),
        nearest_facility_km=nearest_km,
        evidence_age_hours=0.2,
        available_resource_units=avail_units,
    )
    row = RiskAssessment(
        id=res.risk_id,
        incident_id=incident_id,
        numerical_score=res.numerical_score,
        risk_level=res.risk_level.value,
        calculation_method=res.calculation_method,
        input_evidence=res.input_evidence,
        factor_breakdown=res.factor_breakdown,
        confidence=res.confidence or 0.8,
        explanation=res.explanation,
        human_verification_status="pending_verification",
    )
    db.add(row)
    db.commit()
    return res.model_dump()


@router.get("/incidents/{incident_id}/risk")
def list_risk_assessments(
    incident_id: str,
    _user: Annotated[User, Depends(require_permission("incidents:read"))],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    rows = (
        db.query(RiskAssessment)
        .filter(RiskAssessment.incident_id == incident_id)
        .order_by(RiskAssessment.assessed_at.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "numerical_score": r.numerical_score,
            "risk_level": r.risk_level,
            "calculation_method": r.calculation_method,
            "input_evidence": r.input_evidence,
            "factor_breakdown": r.factor_breakdown,
            "confidence": r.confidence,
            "explanation": r.explanation,
            "human_verification_status": r.human_verification_status,
            "assessed_at": r.assessed_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/incidents/{incident_id}/routes/assess")
async def assess_routes_now(
    incident_id: str,
    _user: Annotated[User, Depends(require_permission("agents:run"))],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    try:
        routes = await assess_candidate_rescue_routes(db, incident_id)
        return [r.model_dump() for r in routes]
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/incidents/{incident_id}/routes")
def list_routes(
    incident_id: str,
    _user: Annotated[User, Depends(require_permission("incidents:read"))],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    rows = (
        db.query(RouteAssessment)
        .filter(RouteAssessment.incident_id == incident_id)
        .order_by(RouteAssessment.assessed_at.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "origin_label": r.origin_label,
            "destination_label": r.destination_label,
            "destination_type": r.destination_type,
            "distance_km": r.distance_km,
            "estimated_travel_minutes": r.estimated_travel_minutes,
            "route_geojson": r.route_geojson,
            "known_hazards": r.known_hazards,
            "flood_intersection_count": r.flood_intersection_count,
            "road_closures_detected": r.road_closures_detected,
            "data_freshness": r.data_freshness,
            "accessibility_confidence": r.accessibility_confidence,
            "operationally_accessible": r.operationally_accessible,
            "verification_status": r.verification_status,
            "route_source": r.route_source,
            "assessed_at": r.assessed_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/incidents/{incident_id}/resources/recommend")
def recommend_resources_now(
    incident_id: str,
    _user: Annotated[User, Depends(require_permission("agents:run"))],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    try:
        recs = generate_resource_recommendations(db, incident_id)
        return [r.model_dump() for r in recs]
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/incidents/{incident_id}/resources")
def list_resource_recommendations(
    incident_id: str,
    _user: Annotated[User, Depends(require_permission("incidents:read"))],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    rows = (
        db.query(ResourceRecommendationRecord)
        .filter(ResourceRecommendationRecord.incident_id == incident_id)
        .order_by(ResourceRecommendationRecord.priority_rank.asc())
        .all()
    )
    return [
        {
            "id": r.id,
            "resource_id": r.resource_id,
            "resource_type": r.resource_type,
            "recommended_quantity": r.recommended_quantity,
            "target_sector": r.target_sector,
            "target_lat": r.target_lat,
            "target_lon": r.target_lon,
            "priority_rank": r.priority_rank,
            "rationale": r.rationale,
            "approval_status": r.approval_status,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/resources/inventory")
def list_inventory(
    _user: Annotated[User, Depends(require_permission("incidents:read"))],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    rows = seed_response_resources_if_empty(db)
    return [
        {
            "id": r.id,
            "resource_type": r.resource_type,
            "name": r.name,
            "quantity_available": r.quantity_available,
            "unit": r.unit,
            "base_location": r.base_location,
            "latitude": r.latitude,
            "longitude": r.longitude,
            "status": r.status,
        }
        for r in rows
    ]
