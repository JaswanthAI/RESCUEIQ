"""Controlled shared incident state service with audit logging and validated transitions."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.db_models import (
    AuditLog,
    DamageAssessment,
    Detection,
    FloodAssessment,
    Incident,
    ProcessingJob,
    ResourceRecommendationRecord,
    RiskAssessment,
    RouteAssessment,
    SurvivorCandidate,
    VerificationRecord,
)

ALLOWED_VERIFICATION_DECISIONS = {"verified", "rejected", "needs_review", "pending_verification"}
ALLOWED_INCIDENT_STATUSES = {"active", "monitoring", "contained", "resolved", "archived"}


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:12]}"


def record_audit_log(
    db: Session,
    *,
    incident_id: str | None,
    actor_id: str,
    actor_role: str,
    action: str,
    target_type: str,
    target_id: str,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    """Append an immutable audit log entry."""
    entry = AuditLog(
        id=_id("aud"),
        incident_id=incident_id,
        actor_id=actor_id,
        actor_role=actor_role,
        action=action,
        target_type=target_type,
        target_id=target_id,
        details=details or {},
        created_at=datetime.now(UTC),
    )
    db.add(entry)
    db.flush()
    return entry


def update_incident_status(
    db: Session,
    *,
    incident_id: str,
    new_status: str,
    actor_id: str,
    actor_role: str,
) -> Incident:
    """Validate and apply an incident lifecycle transition."""
    if new_status not in ALLOWED_INCIDENT_STATUSES:
        raise ValueError(f"Unsupported incident status '{new_status}'")
    incident = db.query(Incident).filter(Incident.id == incident_id).first()
    if not incident:
        raise ValueError(f"Incident '{incident_id}' not found")
    old_status = incident.status
    incident.status = new_status
    incident.updated_at = datetime.now(UTC)
    record_audit_log(
        db,
        incident_id=incident_id,
        actor_id=actor_id,
        actor_role=actor_role,
        action="incident_status_updated",
        target_type="incident",
        target_id=incident_id,
        details={"old_status": old_status, "new_status": new_status},
    )
    db.commit()
    db.refresh(incident)
    return incident


def apply_human_verification(
    db: Session,
    *,
    incident_id: str,
    entity_type: str,
    entity_id: str,
    decision: str,
    notes: str,
    actor_id: str,
    actor_role: str,
) -> VerificationRecord:
    """Apply an authorized human verification gate decision to detections, risks, routes, or resources."""
    if decision not in ALLOWED_VERIFICATION_DECISIONS:
        raise ValueError(f"Invalid verification decision '{decision}'")

    entity_map = {
        "detection": (Detection, "verification_status"),
        "survivor_candidate": (SurvivorCandidate, "verification_status"),
        "damage_assessment": (DamageAssessment, "verification_status"),
        "risk_assessment": (RiskAssessment, "human_verification_status"),
        "route_assessment": (RouteAssessment, "verification_status"),
        "resource_recommendation": (ResourceRecommendationRecord, "approval_status"),
    }
    if entity_type not in entity_map:
        raise ValueError(f"Unsupported entity_type '{entity_type}'")

    model_cls, attr_name = entity_map[entity_type]
    record = (
        db.query(model_cls)
        .filter(model_cls.id == entity_id, model_cls.incident_id == incident_id)
        .first()
    )
    if not record:
        raise ValueError(f"{entity_type} '{entity_id}' not found in incident '{incident_id}'")

    setattr(record, attr_name, decision)

    if entity_type == "route_assessment" and decision == "verified":
        # Only human verification plus zero blocking hazards permits operational accessibility
        if (
            getattr(record, "flood_intersection_count", 0) == 0
            and getattr(record, "road_closures_detected", 0) == 0
        ):
            record.operationally_accessible = True
        else:
            record.operationally_accessible = False
    elif entity_type == "route_assessment" and decision != "verified":
        record.operationally_accessible = False

    verif = VerificationRecord(
        id=_id("ver"),
        incident_id=incident_id,
        entity_type=entity_type,
        entity_id=entity_id,
        decision=decision,
        notes=notes,
        verified_by=actor_id,
        verified_at=datetime.now(UTC),
    )
    db.add(verif)
    record_audit_log(
        db,
        incident_id=incident_id,
        actor_id=actor_id,
        actor_role=actor_role,
        action="human_verification_recorded",
        target_type=entity_type,
        target_id=entity_id,
        details={"decision": decision, "notes": notes},
    )
    db.commit()
    db.refresh(verif)
    return verif


def get_incident_snapshot(db: Session, incident_id: str) -> dict[str, Any]:
    """Assemble full structured incident intelligence state for dashboard & orchestrator."""
    incident = db.query(Incident).filter(Incident.id == incident_id).first()
    if not incident:
        raise ValueError(f"Incident '{incident_id}' not found")

    survivors = (
        db.query(SurvivorCandidate).filter(SurvivorCandidate.incident_id == incident_id).all()
    )
    detections = db.query(Detection).filter(Detection.incident_id == incident_id).all()
    damages = db.query(DamageAssessment).filter(DamageAssessment.incident_id == incident_id).all()
    floods = db.query(FloodAssessment).filter(FloodAssessment.incident_id == incident_id).all()
    risks = (
        db.query(RiskAssessment)
        .filter(RiskAssessment.incident_id == incident_id)
        .order_by(RiskAssessment.assessed_at.desc())
        .all()
    )
    routes = db.query(RouteAssessment).filter(RouteAssessment.incident_id == incident_id).all()
    recommendations = (
        db.query(ResourceRecommendationRecord)
        .filter(ResourceRecommendationRecord.incident_id == incident_id)
        .order_by(ResourceRecommendationRecord.priority_rank.asc())
        .all()
    )
    jobs = (
        db.query(ProcessingJob)
        .filter(ProcessingJob.incident_id == incident_id)
        .order_by(ProcessingJob.created_at.desc())
        .all()
    )

    return {
        "incident": incident,
        "survivors": survivors,
        "detections": detections,
        "damages": damages,
        "floods": floods,
        "risks": risks,
        "routes": routes,
        "recommendations": recommendations,
        "jobs": jobs,
    }
