"""Explainable emergency resource allocation service subject to human approval."""

from __future__ import annotations

from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.db_models import (
    Incident,
    ResourceRecommendationRecord,
    ResponseResource,
    RiskAssessment,
    SurvivorCandidate,
)
from app.schemas.contracts import GeoPoint, ResourceRecommendation, ValidationStatus


def seed_response_resources_if_empty(db: Session) -> list[ResponseResource]:
    """Seed baseline regional response inventory if empty."""
    existing = db.query(ResponseResource).all()
    if existing:
        return existing

    defaults = [
        ResponseResource(
            id="res_usvr_boat_01",
            resource_type="Swift-Water Rescue Boat Team",
            name="Swift-Water Boat Unit Alpha (Demonstration)",
            quantity_available=6,
            unit="boats",
            base_location="Regional Marine Staging Yard",
            latitude=29.772,
            longitude=-95.348,
            status="available",
        ),
        ResponseResource(
            id="res_heli_sar_02",
            resource_type="Aerial Hoist & SAR Helicopter",
            name="SAR Rotorcraft Unit Bravo (Demonstration)",
            quantity_available=2,
            unit="aircraft",
            base_location="Metro Helipad Sector 2",
            latitude=29.784,
            longitude=-95.382,
            status="available",
        ),
        ResponseResource(
            id="res_usar_03",
            resource_type="Urban Search & Rescue (USAR) Squad",
            name="Heavy USAR Structural Squad Charlie (Demonstration)",
            quantity_available=4,
            unit="squads",
            base_location="Central Fire & Rescue Depot",
            latitude=29.749,
            longitude=-95.361,
            status="available",
        ),
        ResponseResource(
            id="res_ems_04",
            resource_type="Mobile Medical Triage Unit",
            name="EMS Advanced Triage Convoy Delta (Demonstration)",
            quantity_available=5,
            unit="ambulances",
            base_location="Memorial Trauma Staging",
            latitude=29.766,
            longitude=-95.355,
            status="available",
        ),
    ]
    for r in defaults:
        db.add(r)
    db.commit()
    return db.query(ResponseResource).all()


def generate_resource_recommendations(
    db: Session,
    incident_id: str,
) -> list[ResourceRecommendation]:
    """Recommend emergency resources based on survivor distribution, isolation, and risk."""
    incident = db.query(Incident).filter(Incident.id == incident_id).first()
    if not incident:
        raise ValueError(f"Incident '{incident_id}' not found")

    inventory = seed_response_resources_if_empty(db)
    by_type = {r.resource_type: r for r in inventory}

    survivors = (
        db.query(SurvivorCandidate).filter(SurvivorCandidate.incident_id == incident_id).all()
    )
    latest_risk = (
        db.query(RiskAssessment)
        .filter(RiskAssessment.incident_id == incident_id)
        .order_by(RiskAssessment.assessed_at.desc())
        .first()
    )

    rooftop_or_isolated = [
        s for s in survivors if s.is_rooftop or s.is_flood_isolated or s.surrounded_by_water
    ]
    near_damaged = [s for s in survivors if s.near_damaged_building]
    total_potential = sum(s.group_size for s in survivors)
    risk_level = latest_risk.risk_level if latest_risk else incident.severity

    # Replace pending automated recommendations while preserving human-approved/rejected ones
    db.query(ResourceRecommendationRecord).filter(
        ResourceRecommendationRecord.incident_id == incident_id,
        ResourceRecommendationRecord.approval_status == "pending_verification",
    ).delete()

    plan: list[tuple[str, int, str, float | None, float | None, int, str]] = []
    if rooftop_or_isolated:
        anchor = rooftop_or_isolated[0]
        plan.append(
            (
                "Aerial Hoist & SAR Helicopter",
                min(2, max(1, len(rooftop_or_isolated) // 2)),
                "Flood-Isolated / Rooftop Cluster",
                anchor.latitude or incident.center_lat,
                anchor.longitude or incident.center_lon,
                1,
                f"Prioritised for {len(rooftop_or_isolated)} flood-isolated or rooftop potential survivor cluster(s) under {risk_level} risk.",
            )
        )
        plan.append(
            (
                "Swift-Water Rescue Boat Team",
                min(4, max(1, len(rooftop_or_isolated))),
                "Inundated Perimeter Access Zone",
                anchor.latitude or incident.center_lat,
                anchor.longitude or incident.center_lon,
                2,
                f"Recommended for water-surrounded sectors with {total_potential} potential survivor(s) pending verification.",
            )
        )

    if near_damaged or not rooftop_or_isolated:
        anchor = near_damaged[0] if near_damaged else (survivors[0] if survivors else None)
        plan.append(
            (
                "Urban Search & Rescue (USAR) Squad",
                min(3, max(1, len(near_damaged) + 1)),
                "Damaged Structure Assessment Sector",
                (anchor.latitude if anchor else None) or incident.center_lat,
                (anchor.longitude if anchor else None) or incident.center_lon,
                3 if rooftop_or_isolated else 1,
                f"Recommended for structural search support near {len(near_damaged)} damaged building detection(s).",
            )
        )

    plan.append(
        (
            "Mobile Medical Triage Unit",
            min(3, max(1, (total_potential + 3) // 4)),
            "Forward Staging & Trauma Transfer Corridor",
            incident.center_lat,
            incident.center_lon,
            len(plan) + 1,
            f"Standby triage capacity scaled to {total_potential} potential survivor detection(s) and {risk_level} incident severity.",
        )
    )

    outputs: list[ResourceRecommendation] = []
    for rtype, qty, sector, tlat, tlon, rank, rationale in plan:
        inv = by_type.get(rtype)
        bounded_qty = (
            min(qty, inv.quantity_available) if inv and inv.quantity_available > 0 else qty
        )
        rec_id = f"rec_{uuid4().hex[:12]}"
        rec_row = ResourceRecommendationRecord(
            id=rec_id,
            incident_id=incident_id,
            resource_id=inv.id if inv else None,
            resource_type=rtype,
            recommended_quantity=bounded_qty,
            target_sector=sector,
            target_lat=tlat,
            target_lon=tlon,
            priority_rank=rank,
            rationale=rationale,
            approval_status="pending_verification",
        )
        db.add(rec_row)

        outputs.append(
            ResourceRecommendation(
                recommendation_id=rec_id,
                incident_id=incident_id,
                agent_id="agent_09_resource_allocation",
                source_references=[s.id for s in survivors]
                + ([latest_risk.id] if latest_risk else []),
                processing_method="severity_accessibility_demand_matcher_v1",
                model_version="rescueiq-alloc-1.0",
                confidence=0.84 if survivors else 0.65,
                validation_status=ValidationStatus.VALID,
                warnings=["Subject to authorised human approval before dispatch."],
                resource_type=rtype,
                recommended_quantity=bounded_qty,
                target_sector=sector,
                target_coordinates=GeoPoint(
                    latitude=tlat,
                    longitude=tlon,
                    is_approximate=True,
                    coordinate_source="incident_or_detection_anchor",
                )
                if tlat is not None and tlon is not None
                else None,
                priority_rank=rank,
                rationale=rationale,
                requires_human_approval=True,
            )
        )

    db.commit()
    return outputs
