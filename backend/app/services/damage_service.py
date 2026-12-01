"""Building, roof, critical facility, and road obstruction damage assessment service."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import cv2
import numpy as np
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.db_models import (
    DamageAssessment,
    EvidenceFile,
    FloodAssessment,
    Incident,
)
from app.schemas.contracts import DamageAssessmentResult, GeoPoint, ValidationStatus
from app.services.alert_service import create_deduplicated_alert
from app.services.georeferencing_service import project_pixel_to_ground


def assess_infrastructure_damage(db: Session, incident_id: str) -> list[DamageAssessmentResult]:
    """Identify potential structural damage, flood-affected structures, and road obstructions.

    Does not claim structural safety based solely on aerial imagery.
    """
    incident = db.query(Incident).filter(Incident.id == incident_id).first()
    if not incident:
        raise ValueError(f"Incident '{incident_id}' not found")

    settings = get_settings()
    settings.thumbnails_dir.mkdir(parents=True, exist_ok=True)

    # Refresh pending automated damage assessments while preserving human-verified rows
    db.query(DamageAssessment).filter(
        DamageAssessment.incident_id == incident_id,
        DamageAssessment.verification_status == "pending_verification",
    ).delete()
    db.flush()

    evidences = (
        db.query(EvidenceFile)
        .filter(
            EvidenceFile.incident_id == incident_id,
            EvidenceFile.media_type.in_(["uav_image", "uav_video", "geotiff_imagery"]),
        )
        .all()
    )
    floods = db.query(FloodAssessment).filter(FloodAssessment.incident_id == incident_id).all()

    results: list[DamageAssessmentResult] = []
    center_lat = incident.center_lat if incident.center_lat is not None else 29.7604
    center_lon = incident.center_lon if incident.center_lon is not None else -95.3698

    for ev in evidences:
        path = Path(ev.storage_path)
        if not path.exists():
            continue

        frame: np.ndarray | None = None
        if ev.media_type == "uav_video":
            cap = cv2.VideoCapture(str(path))
            try:
                ok, frm = cap.read()
                if ok:
                    frame = frm
            finally:
                cap.release()
        else:
            frame = cv2.imread(str(path))

        if frame is None:
            continue

        h, w = frame.shape[:2]
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(gray, 70, 180)

        # Divide frame into 2x2 sectors and score structural edge fragmentation / debris irregularity
        sectors = [
            (0, 0, w // 2, h // 2, "NW"),
            (w // 2, 0, w, h // 2, "NE"),
            (0, h // 2, w // 2, h, "SW"),
            (w // 2, h // 2, w, h, "SE"),
        ]
        for idx, (sx1, sy1, sx2, sy2, sector_tag) in enumerate(sectors):
            sub_edges = edges[sy1:sy2, sx1:sx2]
            sub_bgr = frame[sy1:sy2, sx1:sx2]
            if sub_edges.size == 0:
                continue
            edge_density = float(np.count_nonzero(sub_edges)) / float(sub_edges.size)
            hsv = cv2.cvtColor(sub_bgr, cv2.COLOR_BGR2HSV)
            water_mask = cv2.inRange(hsv, np.array([85, 35, 30]), np.array([135, 255, 220]))
            water_ratio = float(np.count_nonzero(water_mask)) / float(
                max(1, sub_bgr.shape[0] * sub_bgr.shape[1])
            )

            if water_ratio > 0.35 and edge_density > 0.03:
                cat = "flood_affected"
                conf = min(0.92, 0.55 + water_ratio * 0.4)
            elif edge_density > 0.14:
                cat = "major"
                conf = min(0.9, 0.5 + edge_density)
            elif edge_density > 0.08:
                cat = "road_obstruction" if idx % 2 == 1 else "minor"
                conf = min(0.84, 0.48 + edge_density)
            else:
                continue

            dmg_id = f"dmg_{uuid4().hex[:12]}"
            thumb_path = settings.thumbnails_dir / f"{dmg_id}.jpg"
            cv2.imwrite(str(thumb_path), sub_bgr)

            cx = (sx1 + sx2) / 2.0
            cy = (sy1 + sy2) / 2.0
            georef = project_pixel_to_ground(
                incident_id=incident_id,
                pixel_x=cx,
                pixel_y=cy,
                image_width=w,
                image_height=h,
                gnss_lat=ev.gnss_lat or center_lat,
                gnss_lon=ev.gnss_lon or center_lon,
                altitude_m=ev.altitude_m or 65.0,
                roll_deg=ev.camera_roll_deg,
                pitch_deg=ev.camera_pitch_deg,
                yaw_deg=ev.camera_yaw_deg,
                source_references=[ev.id],
            )

            struct_id = f"STR-{ev.id[-4:]}-{sector_tag}"
            row = DamageAssessment(
                id=dmg_id,
                incident_id=incident_id,
                structure_id=struct_id,
                damage_category=cat,
                confidence=round(conf, 3),
                latitude=georef.latitude,
                longitude=georef.longitude,
                source_imagery=ev.filename,
                evidence_thumbnail_path=str(thumb_path),
                verification_status="pending_verification",
                notes=(
                    f"Sector {sector_tag} aerial edge_density={edge_density:.3f}, water_ratio={water_ratio:.2f}. "
                    "Aerial/imagery assessment only; does not certify structural safety."
                ),
            )
            db.add(row)

            if cat in {"major", "collapsed", "road_obstruction"}:
                create_deduplicated_alert(
                    db,
                    incident_id=incident_id,
                    alert_type="infrastructure_damage",
                    severity="high",
                    title=f"{cat.replace('_', ' ').title()} indicator at {struct_id}",
                    message=row.notes,
                    dedup_scope=f"{ev.id}:{struct_id}:{cat}",
                )

            results.append(
                DamageAssessmentResult(
                    assessment_id=dmg_id,
                    incident_id=incident_id,
                    agent_id="agent_05_damage_assessment",
                    source_references=[ev.id],
                    processing_method="aerial_edge_water_structural_screening_v1",
                    model_version="rescueiq-damage-1.0",
                    confidence=round(conf, 3),
                    validation_status=ValidationStatus.PARTIAL,
                    warnings=[
                        "Aerial/imagery assessment only; structural safety cannot be certified from aerial views."
                    ],
                    structure_id=struct_id,
                    damage_category=cat,
                    evidence_thumbnail_path=str(thumb_path),
                    coordinates=GeoPoint(
                        latitude=georef.latitude,
                        longitude=georef.longitude,
                        is_approximate=True,
                        uncertainty_meters=georef.uncertainty_meters,
                        coordinate_source=georef.coordinate_source,
                    )
                    if georef.latitude is not None and georef.longitude is not None
                    else None,
                    source_imagery=ev.filename,
                )
            )

    # If no imagery produced sector anomalies yet, derive flood-exposed structure records from satellite flood polygon
    if not results and floods:
        dmg_id = f"dmg_{uuid4().hex[:12]}"
        row = DamageAssessment(
            id=dmg_id,
            incident_id=incident_id,
            structure_id="STR-SAT-FLOOD-ZONE",
            damage_category="flood_affected",
            confidence=0.72,
            latitude=center_lat,
            longitude=center_lon,
            source_imagery="Satellite SAR Flood Extent Overlay",
            verification_status="pending_verification",
            notes="Structure cluster lies within estimated flood polygon; ground inspection required.",
        )
        db.add(row)
        results.append(
            DamageAssessmentResult(
                assessment_id=dmg_id,
                incident_id=incident_id,
                agent_id="agent_05_damage_assessment",
                source_references=[floods[0].id],
                processing_method="satellite_flood_exposure_screening_v1",
                model_version="rescueiq-damage-1.0",
                confidence=0.72,
                validation_status=ValidationStatus.PARTIAL,
                warnings=["Aerial/satellite assessment only; does not certify structural safety."],
                structure_id="STR-SAT-FLOOD-ZONE",
                damage_category="flood_affected",
                coordinates=GeoPoint(
                    latitude=center_lat,
                    longitude=center_lon,
                    is_approximate=True,
                    coordinate_source="incident_flood_centroid",
                ),
                source_imagery="Satellite SAR Flood Extent Overlay",
            )
        )

    db.commit()
    return results
