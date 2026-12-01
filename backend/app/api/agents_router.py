"""Multi-agent orchestration, verification gates, alerts, reports/exports, and quality inspector endpoints."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.agents.evaluation import evaluate_agent_workflow
from app.agents.orchestrator import run_incident_pipeline
from app.agents.registry import ToolPermissionRegistry
from app.api.ws import ws_manager
from app.config import get_settings
from app.database import check_postgis_available, get_db
from app.models.db_models import (
    AgentExecution,
    AlertRecord,
    AuditLog,
    ReportRecord,
    User,
    VerificationRecord,
)
from app.security.auth import require_permission
from app.services.geospatial_service import run_geospatial_analysis
from app.services.incident_state import apply_human_verification, get_incident_snapshot
from app.services.quality_inspector_service import run_quality_inspection
from app.services.report_service import export_detections_csv, generate_incident_report

router = APIRouter(tags=["Agents, Verification, Exports & Quality"])


class RunWorkflowRequest(BaseModel):
    include_satellite: bool = True
    run_live_quality: bool = False


class HumanVerificationRequest(BaseModel):
    entity_type: str
    entity_id: str
    decision: str
    notes: str = ""


class ReportRequest(BaseModel):
    report_type: str = "incident_summary"


@router.get("/agents/specs")
def get_agent_specs(
    _user: Annotated[User, Depends(require_permission("incidents:read"))],
) -> list[dict[str, Any]]:
    """Return the 11 specialized ADK agent definitions, dependencies, and tool permissions."""
    return ToolPermissionRegistry.build_adk_agent_specs()


@router.post("/incidents/{incident_id}/agents/run")
async def execute_multi_agent_workflow(
    incident_id: str,
    payload: RunWorkflowRequest,
    user: Annotated[User, Depends(require_permission("agents:run"))],
) -> dict[str, Any]:
    """Execute the complete dependency-aware 11-agent workflow graph."""
    res = await run_incident_pipeline(
        incident_id=incident_id,
        actor_id=user.id,
        actor_role=user.role.name if user.role else "operator",
        include_satellite=payload.include_satellite,
        run_live_quality=payload.run_live_quality,
    )
    await ws_manager.broadcast(
        "agent_workflow_completed",
        {"incident_id": incident_id, "execution_id": res["execution_id"], "status": res["status"]},
    )
    return res


@router.get("/incidents/{incident_id}/agents/traces")
def list_agent_traces(
    incident_id: str,
    _user: Annotated[User, Depends(require_permission("incidents:read"))],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    rows = (
        db.query(AgentExecution)
        .filter(AgentExecution.incident_id == incident_id)
        .order_by(AgentExecution.started_at.desc())
        .limit(100)
        .all()
    )
    return [
        {
            "id": t.id,
            "execution_id": t.execution_id,
            "agent_id": t.agent_id,
            "agent_name": t.agent_name,
            "responsibility": t.responsibility,
            "status": t.status,
            "dependencies": t.dependencies,
            "tool_calls": t.tool_calls,
            "input_summary": t.input_summary,
            "output_summary": t.output_summary,
            "duration_ms": t.duration_ms,
            "retries": t.retries,
            "validation_failures": t.validation_failures,
            "evidence_references": t.evidence_references,
            "confidence": t.confidence,
            "started_at": t.started_at.isoformat(),
            "completed_at": t.completed_at.isoformat() if t.completed_at else None,
        }
        for t in rows
    ]


@router.post("/incidents/{incident_id}/agents/evaluate")
async def run_adk_evaluation(
    incident_id: str,
    user: Annotated[User, Depends(require_permission("agents:run"))],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    return await evaluate_agent_workflow(
        db,
        incident_id=incident_id,
        actor_id=user.id,
        actor_role=user.role.name if user.role else "operator",
    )


@router.post("/incidents/{incident_id}/verify")
async def submit_human_verification(
    incident_id: str,
    payload: HumanVerificationRequest,
    user: Annotated[User, Depends(require_permission("verify:approve"))],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    """Authorized human approval gate for detections, risks, routes, and resource allocations."""
    if payload.entity_type == "resource_recommendation":
        perms = user.role.permissions if user.role else []
        if "resources:approve" not in perms:
            raise HTTPException(status_code=403, detail="Missing permission: resources:approve")
    try:
        verif = apply_human_verification(
            db,
            incident_id=incident_id,
            entity_type=payload.entity_type,
            entity_id=payload.entity_id,
            decision=payload.decision,
            notes=payload.notes,
            actor_id=user.id,
            actor_role=user.role.name if user.role else "operator",
        )
        await ws_manager.broadcast(
            "verification_recorded",
            {
                "incident_id": incident_id,
                "entity_type": payload.entity_type,
                "entity_id": payload.entity_id,
                "decision": payload.decision,
            },
        )
        return {
            "id": verif.id,
            "entity_type": verif.entity_type,
            "entity_id": verif.entity_id,
            "decision": verif.decision,
            "verified_by": verif.verified_by,
            "verified_at": verif.verified_at.isoformat(),
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/incidents/{incident_id}/verifications")
def list_verifications(
    incident_id: str,
    _user: Annotated[User, Depends(require_permission("incidents:read"))],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    rows = (
        db.query(VerificationRecord)
        .filter(VerificationRecord.incident_id == incident_id)
        .order_by(VerificationRecord.verified_at.desc())
        .all()
    )
    return [
        {
            "id": v.id,
            "entity_type": v.entity_type,
            "entity_id": v.entity_id,
            "decision": v.decision,
            "notes": v.notes,
            "verified_by": v.verified_by,
            "verified_at": v.verified_at.isoformat(),
        }
        for v in rows
    ]


@router.get("/incidents/{incident_id}/alerts")
def list_alerts(
    incident_id: str,
    _user: Annotated[User, Depends(require_permission("incidents:read"))],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    rows = (
        db.query(AlertRecord)
        .filter(AlertRecord.incident_id == incident_id)
        .order_by(AlertRecord.created_at.desc())
        .all()
    )
    return [
        {
            "id": a.id,
            "alert_type": a.alert_type,
            "severity": a.severity,
            "title": a.title,
            "message": a.message,
            "acknowledged": a.acknowledged,
            "created_at": a.created_at.isoformat(),
        }
        for a in rows
    ]


@router.post("/alerts/{alert_id}/acknowledge")
def acknowledge_alert(
    alert_id: str,
    user: Annotated[User, Depends(require_permission("incidents:read"))],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    alert = db.query(AlertRecord).filter(AlertRecord.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    alert.acknowledged = True
    alert.acknowledged_by = user.id
    db.commit()
    return {"id": alert.id, "acknowledged": True}


@router.post("/incidents/{incident_id}/reports")
def create_report(
    incident_id: str,
    payload: ReportRequest,
    _user: Annotated[User, Depends(require_permission("reports:export"))],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    try:
        return generate_incident_report(
            db, incident_id=incident_id, report_type=payload.report_type
        ).model_dump()
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/incidents/{incident_id}/reports")
def list_reports(
    incident_id: str,
    _user: Annotated[User, Depends(require_permission("incidents:read"))],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    rows = (
        db.query(ReportRecord)
        .filter(ReportRecord.incident_id == incident_id)
        .order_by(ReportRecord.created_at.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "report_type": r.report_type,
            "executive_summary": r.executive_summary,
            "payload": r.payload,
            "pdf_filename": Path(r.pdf_path).name if r.pdf_path else None,
            "json_filename": Path(r.json_path).name if r.json_path else None,
            "geojson_filename": Path(r.geojson_path).name if r.geojson_path else None,
            "csv_filename": Path(r.csv_path).name if r.csv_path else None,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/incidents/{incident_id}/export/{fmt}")
def export_incident_data(
    incident_id: str,
    fmt: str,
    _user: Annotated[User, Depends(require_permission("reports:export"))],
    db: Annotated[Session, Depends(get_db)],
):
    """Export incident intelligence in geojson, csv, json, or pdf format."""
    fmt_l = fmt.lower()
    if fmt_l == "geojson":
        geo = run_geospatial_analysis(db, incident_id)
        return Response(
            content=json.dumps(geo.geojson_feature_collection, indent=2),
            media_type="application/geo+json",
            headers={"Content-Disposition": f'attachment; filename="{incident_id}.geojson"'},
        )
    if fmt_l == "csv":
        snap = get_incident_snapshot(db, incident_id)
        return Response(
            content=export_detections_csv(snap),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{incident_id}_detections.csv"'},
        )
    if fmt_l == "json":
        rep = generate_incident_report(db, incident_id=incident_id)
        return Response(
            content=Path(rep.json_path).read_text(encoding="utf-8"),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{incident_id}_report.json"'},
        )
    if fmt_l == "pdf":
        rep = generate_incident_report(db, incident_id=incident_id)
        return FileResponse(
            path=rep.pdf_path,
            media_type="application/pdf",
            filename=f"{incident_id}_report.pdf",
        )
    raise HTTPException(
        status_code=400, detail="Unsupported export format; choose geojson, csv, json, or pdf"
    )


@router.get("/incidents/{incident_id}/audit-logs")
def list_audit_logs(
    incident_id: str,
    _user: Annotated[User, Depends(require_permission("incidents:read"))],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    rows = (
        db.query(AuditLog)
        .filter(AuditLog.incident_id == incident_id)
        .order_by(AuditLog.created_at.desc())
        .limit(100)
        .all()
    )
    return [
        {
            "id": a.id,
            "actor_id": a.actor_id,
            "actor_role": a.actor_role,
            "action": a.action,
            "target_type": a.target_type,
            "target_id": a.target_id,
            "details": a.details,
            "created_at": a.created_at.isoformat(),
        }
        for a in rows
    ]


@router.get("/quality-inspector")
def get_quality_inspector_cached(
    _user: Annotated[User, Depends(require_permission("incidents:read"))],
) -> dict[str, Any]:
    settings = get_settings()
    if settings.environment == "production" or not settings.enable_quality_inspector:
        raise HTTPException(status_code=403, detail="Quality Inspector is disabled in production")
    return run_quality_inspection(execute_live=False)


@router.post("/quality-inspector/run")
def run_quality_inspector_live(
    _user: Annotated[User, Depends(require_permission("agents:run"))],
) -> dict[str, Any]:
    settings = get_settings()
    if settings.environment == "production" or not settings.enable_quality_inspector:
        raise HTTPException(status_code=403, detail="Quality Inspector is disabled in production")
    return run_quality_inspection(execute_live=True)


@router.get("/system/status")
def get_system_status(
    _user: Annotated[User, Depends(require_permission("incidents:read"))],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    """Report active integrations honestly without exposing any secrets."""
    settings = get_settings()
    return {
        "app_name": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
        "postgis_active": check_postgis_available(db),
        "gemini_configured": bool(settings.gemini_api_key),
        "vertex_ai_enabled": settings.use_vertex_ai,
        "earth_engine_configured": bool(settings.gee_service_account or settings.gee_project),
        "google_maps_configured": bool(settings.google_maps_api_key),
        "firebase_auth_configured": bool(settings.firebase_project_id),
        "gcs_bucket_configured": bool(settings.gcs_bucket),
        "yolo_model": settings.yolo_model_name,
    }
