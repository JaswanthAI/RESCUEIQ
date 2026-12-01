"""Incident management, overview aggregation, secure multi-source evidence ingestion, and media serving."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any
from uuid import uuid4

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.ws import ws_manager
from app.config import get_settings
from app.database import SessionLocal, get_db
from app.models.db_models import (
    AgentExecution,
    AlertRecord,
    DamageAssessment,
    Detection,
    EvidenceFile,
    FloodAssessment,
    Incident,
    ProcessingJob,
    ReportRecord,
    ResponseResource,
    RiskAssessment,
    SurvivorCandidate,
    User,
)
from app.security.auth import get_current_user, require_permission
from app.security.upload_guard import validate_and_persist_upload
from app.services.incident_state import record_audit_log, update_incident_status
from app.services.ingestion_service import create_evidence_record
from app.services.vision_service import analyze_uav_evidence

router = APIRouter(tags=["Incidents & Ingestion"])


class IncidentCreateRequest(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    disaster_type: str = Field(min_length=2, max_length=64)
    description: str = ""
    severity: str = "High"
    center_lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    center_lon: float | None = Field(default=None, ge=-180.0, le=180.0)
    aoi_geojson: dict[str, Any] | None = None
    is_demonstration: bool = False


class IncidentStatusPatch(BaseModel):
    status: str


def _serialize_incident(inc: Incident) -> dict[str, Any]:
    return {
        "id": inc.id,
        "title": inc.title,
        "disaster_type": inc.disaster_type,
        "description": inc.description,
        "status": inc.status,
        "severity": inc.severity,
        "center_lat": inc.center_lat,
        "center_lon": inc.center_lon,
        "aoi_geojson": inc.aoi_geojson,
        "is_demonstration": inc.is_demonstration,
        "created_at": inc.created_at.isoformat(),
        "updated_at": inc.updated_at.isoformat(),
    }


def _process_uploaded_job(job_id: str, incident_id: str, evidence_id: str, media_type: str) -> None:
    """Background worker executing CV/geospatial processing for newly ingested evidence."""
    with SessionLocal() as db:
        job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
        if not job:
            return
        try:
            job.status = "running"
            job.progress_pct = 25
            db.commit()

            if media_type in {"uav_image", "uav_video", "thermal_image", "geotiff_imagery"}:
                res = analyze_uav_evidence(db, incident_id=incident_id, evidence_id=evidence_id)
                job.result_summary = {
                    "detections_count": res.detections_count,
                    "unique_tracks_count": res.unique_tracks_count,
                    "annotated_media_path": res.annotated_media_path,
                    "duration_ms": res.processing_duration_ms,
                }
            else:
                job.result_summary = {"metadata_indexed": True, "media_type": media_type}

            job.status = "completed"
            job.progress_pct = 100
            job.updated_at = datetime.now(UTC)
            db.commit()
        except Exception as exc:
            job.status = "failed"
            job.error_message = str(exc)
            job.updated_at = datetime.now(UTC)
            db.commit()


@router.get("/overview")
def get_command_overview(
    _user: Annotated[User, Depends(require_permission("incidents:read"))],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    """Return central executive command centre metrics computed strictly from DB records."""
    incidents = db.query(Incident).order_by(Incident.updated_at.desc()).all()
    survivors = db.query(SurvivorCandidate).all()
    detections = db.query(Detection).all()
    floods = db.query(FloodAssessment).all()
    damages = db.query(DamageAssessment).all()
    resources = db.query(ResponseResource).all()
    alerts = db.query(AlertRecord).order_by(AlertRecord.created_at.desc()).limit(20).all()
    agents = db.query(AgentExecution).order_by(AgentExecution.started_at.desc()).limit(30).all()
    jobs = db.query(ProcessingJob).order_by(ProcessingJob.created_at.desc()).limit(20).all()
    reports = db.query(ReportRecord).order_by(ReportRecord.created_at.desc()).limit(10).all()
    risks = db.query(RiskAssessment).order_by(RiskAssessment.assessed_at.desc()).all()

    sev_dist: dict[str, int] = {"Critical": 0, "High": 0, "Moderate": 0, "Low": 0}
    for inc in incidents:
        sev_dist[inc.severity] = sev_dist.get(inc.severity, 0) + 1

    verif_dist: dict[str, int] = {
        "pending_verification": 0,
        "verified": 0,
        "rejected": 0,
        "needs_review": 0,
    }
    for s in survivors:
        verif_dist[s.verification_status] = verif_dist.get(s.verification_status, 0) + 1

    damage_dist: dict[str, int] = {}
    for d in damages:
        damage_dist[d.damage_category] = damage_dist.get(d.damage_category, 0) + 1

    total_flood_sq_km = round(sum(f.estimated_area_sq_km for f in floods), 3)

    return {
        "active_incidents_count": sum(1 for i in incidents if i.status == "active"),
        "total_incidents_count": len(incidents),
        "has_demonstration_data": any(i.is_demonstration for i in incidents),
        "severity_distribution": sev_dist,
        "potential_survivors_count": len(survivors),
        "raw_detections_count": len(detections),
        "verification_distribution": verif_dist,
        "total_flood_extent_sq_km": total_flood_sq_km,
        "damage_statistics": damage_dist,
        "available_resource_units": sum(
            r.quantity_available for r in resources if r.status == "available"
        ),
        "resources": [
            {
                "id": r.id,
                "name": r.name,
                "resource_type": r.resource_type,
                "quantity_available": r.quantity_available,
                "unit": r.unit,
                "status": r.status,
            }
            for r in resources
        ],
        "incidents": [_serialize_incident(i) for i in incidents],
        "critical_alerts": [
            {
                "id": a.id,
                "incident_id": a.incident_id,
                "alert_type": a.alert_type,
                "severity": a.severity,
                "title": a.title,
                "message": a.message,
                "acknowledged": a.acknowledged,
                "created_at": a.created_at.isoformat(),
            }
            for a in alerts
        ],
        "recent_agent_executions": [
            {
                "id": ag.id,
                "execution_id": ag.execution_id,
                "incident_id": ag.incident_id,
                "agent_id": ag.agent_id,
                "agent_name": ag.agent_name,
                "status": ag.status,
                "duration_ms": ag.duration_ms,
                "started_at": ag.started_at.isoformat(),
            }
            for ag in agents
        ],
        "processing_jobs": [
            {
                "id": j.id,
                "incident_id": j.incident_id,
                "job_type": j.job_type,
                "status": j.status,
                "progress_pct": j.progress_pct,
                "error_message": j.error_message,
                "created_at": j.created_at.isoformat(),
            }
            for j in jobs
        ],
        "recent_reports": [
            {
                "id": r.id,
                "incident_id": r.incident_id,
                "report_type": r.report_type,
                "executive_summary": r.executive_summary,
                "created_at": r.created_at.isoformat(),
            }
            for r in reports
        ],
        "latest_risk": {
            "incident_id": risks[0].incident_id,
            "numerical_score": risks[0].numerical_score,
            "risk_level": risks[0].risk_level,
            "human_verification_status": risks[0].human_verification_status,
        }
        if risks
        else None,
    }


@router.get("/incidents")
def list_incidents(
    _user: Annotated[User, Depends(require_permission("incidents:read"))],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    rows = db.query(Incident).order_by(Incident.created_at.desc()).all()
    return [_serialize_incident(r) for r in rows]


@router.post("/incidents", status_code=status.HTTP_201_CREATED)
def create_incident(
    payload: IncidentCreateRequest,
    user: Annotated[User, Depends(require_permission("incidents:write"))],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    inc = Incident(
        id=f"inc_{uuid4().hex[:12]}",
        title=payload.title,
        disaster_type=payload.disaster_type,
        description=payload.description,
        severity=payload.severity,
        center_lat=payload.center_lat,
        center_lon=payload.center_lon,
        aoi_geojson=payload.aoi_geojson,
        is_demonstration=payload.is_demonstration,
        created_by=user.id,
    )
    db.add(inc)
    db.flush()
    record_audit_log(
        db,
        incident_id=inc.id,
        actor_id=user.id,
        actor_role=user.role.name if user.role else "operator",
        action="incident_created",
        target_type="incident",
        target_id=inc.id,
        details={"title": inc.title, "disaster_type": inc.disaster_type},
    )
    db.commit()
    db.refresh(inc)
    return _serialize_incident(inc)


@router.get("/incidents/{incident_id}")
def get_incident(
    incident_id: str,
    _user: Annotated[User, Depends(require_permission("incidents:read"))],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    return _serialize_incident(inc)


@router.patch("/incidents/{incident_id}/status")
def patch_incident_status(
    incident_id: str,
    payload: IncidentStatusPatch,
    user: Annotated[User, Depends(require_permission("incidents:write"))],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    try:
        inc = update_incident_status(
            db,
            incident_id=incident_id,
            new_status=payload.status,
            actor_id=user.id,
            actor_role=user.role.name if user.role else "operator",
        )
        return _serialize_incident(inc)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/incidents/{incident_id}/evidence")
def list_incident_evidence(
    incident_id: str,
    _user: Annotated[User, Depends(require_permission("incidents:read"))],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    rows = (
        db.query(EvidenceFile)
        .filter(EvidenceFile.incident_id == incident_id)
        .order_by(EvidenceFile.uploaded_at.desc())
        .all()
    )
    return [
        {
            "id": e.id,
            "incident_id": e.incident_id,
            "filename": e.filename,
            "media_type": e.media_type,
            "mime_type": e.mime_type,
            "sha256": e.sha256,
            "size_bytes": e.size_bytes,
            "processed_path": e.processed_path,
            "extracted_metadata": e.extracted_metadata,
            "gnss_lat": e.gnss_lat,
            "gnss_lon": e.gnss_lon,
            "altitude_m": e.altitude_m,
            "camera_roll_deg": e.camera_roll_deg,
            "camera_pitch_deg": e.camera_pitch_deg,
            "camera_yaw_deg": e.camera_yaw_deg,
            "is_demonstration": e.is_demonstration,
            "uploaded_at": e.uploaded_at.isoformat(),
        }
        for e in rows
    ]


@router.post("/incidents/{incident_id}/evidence", status_code=status.HTTP_201_CREATED)
async def upload_incident_evidence(
    incident_id: str,
    background_tasks: BackgroundTasks,
    user: Annotated[User, Depends(require_permission("evidence:upload"))],
    db: Annotated[Session, Depends(get_db)],
    file: UploadFile = File(...),
    gnss_lat: float | None = Form(default=None),
    gnss_lon: float | None = Form(default=None),
    altitude_m: float | None = Form(default=None),
    camera_roll_deg: float | None = Form(default=None),
    camera_pitch_deg: float | None = Form(default=None),
    camera_yaw_deg: float | None = Form(default=None),
    is_thermal: bool = Form(default=False),
    is_demonstration: bool = Form(default=False),
    extra_metadata_json: str | None = Form(default=None),
    process_sync: bool = Form(default=False),
) -> dict[str, Any]:
    """Validate, persist, extract metadata, and schedule processing for uploaded disaster evidence."""
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")

    settings = get_settings()
    uploaded = await validate_and_persist_upload(
        file, settings.uploads_dir, settings.max_upload_size_bytes
    )

    extra_meta = None
    if extra_metadata_json:
        try:
            extra_meta = json.loads(extra_metadata_json)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail="Invalid extra_metadata_json") from exc

    ev, job = create_evidence_record(
        db,
        incident_id=incident_id,
        uploaded_info=uploaded,
        user_id=user.id,
        gnss_lat=gnss_lat,
        gnss_lon=gnss_lon,
        altitude_m=altitude_m,
        camera_roll_deg=camera_roll_deg,
        camera_pitch_deg=camera_pitch_deg,
        camera_yaw_deg=camera_yaw_deg,
        is_thermal=is_thermal,
        is_demonstration=is_demonstration,
        extra_metadata=extra_meta,
    )

    record_audit_log(
        db,
        incident_id=incident_id,
        actor_id=user.id,
        actor_role=user.role.name if user.role else "operator",
        action="evidence_uploaded",
        target_type="evidence_file",
        target_id=ev.id,
        details={"filename": ev.filename, "sha256": ev.sha256, "media_type": ev.media_type},
    )
    db.commit()

    if process_sync:
        _process_uploaded_job(job.id, incident_id, ev.id, ev.media_type)
        db.refresh(job)
        db.refresh(ev)
    else:
        background_tasks.add_task(_process_uploaded_job, job.id, incident_id, ev.id, ev.media_type)

    await ws_manager.broadcast(
        "evidence_uploaded",
        {"incident_id": incident_id, "evidence_id": ev.id, "job_id": job.id, "status": job.status},
    )

    return {
        "evidence": {
            "id": ev.id,
            "filename": ev.filename,
            "media_type": ev.media_type,
            "sha256": ev.sha256,
            "size_bytes": ev.size_bytes,
            "extracted_metadata": ev.extracted_metadata,
            "processed_path": ev.processed_path,
        },
        "job": {
            "id": job.id,
            "status": job.status,
            "progress_pct": job.progress_pct,
            "result_summary": job.result_summary,
        },
    }


@router.get("/incidents/{incident_id}/jobs")
def list_incident_jobs(
    incident_id: str,
    _user: Annotated[User, Depends(require_permission("incidents:read"))],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    rows = (
        db.query(ProcessingJob)
        .filter(ProcessingJob.incident_id == incident_id)
        .order_by(ProcessingJob.created_at.desc())
        .all()
    )
    return [
        {
            "id": j.id,
            "incident_id": j.incident_id,
            "evidence_id": j.evidence_id,
            "job_type": j.job_type,
            "status": j.status,
            "progress_pct": j.progress_pct,
            "result_summary": j.result_summary,
            "error_message": j.error_message,
            "created_at": j.created_at.isoformat(),
        }
        for j in rows
    ]


@router.get("/media/{folder}/{filename}")
def fetch_storage_media(
    folder: str,
    filename: str,
    _user: Annotated[User, Depends(get_current_user)],
):
    """Safely serve processed videos, evidence thumbnails, or exported reports within storage_root."""
    settings = get_settings()
    allowed_folders = {
        "thumbnails": settings.thumbnails_dir,
        "processed": settings.processed_dir,
        "exports": settings.exports_dir,
    }
    base_dir = allowed_folders.get(folder)
    if not base_dir:
        raise HTTPException(status_code=404, detail="Invalid media folder")

    safe_name = Path(filename).name
    target = (base_dir / safe_name).resolve()
    if not str(target).startswith(str(base_dir.resolve())) or not target.exists():
        raise HTTPException(status_code=404, detail="Media artifact not found")
    return FileResponse(path=target, filename=safe_name)
