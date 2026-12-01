"""Demo fixture generator producing clearly labelled demonstration incidents and media."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import cv2
import numpy as np
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.db_models import EvidenceFile, Incident
from app.services.geospatial_service import seed_baseline_facilities_if_empty
from app.services.resource_service import seed_response_resources_if_empty
from app.services.vision_service import analyze_uav_evidence


def create_synthetic_uav_clip(
    out_path: Path, width: int = 640, height: int = 360, frames: int = 12
) -> Path:
    """Create a realistic synthetic flood-scene UAV MP4 clip with rooftop & moving figures."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(out_path), fourcc, 4.0, (width, height))
    try:
        for i in range(frames):
            frame = np.zeros((height, width, 3), dtype=np.uint8)
            # Muddy/teal floodwater background
            frame[:, :] = (120, 95, 45)
            # Submerged street / rooftop rectangle
            cv2.rectangle(frame, (120, 90), (340, 260), (140, 145, 150), -1)
            cv2.rectangle(frame, (120, 90), (340, 260), (95, 100, 105), 3)
            # Damaged secondary structure on right
            cv2.rectangle(frame, (410, 150), (570, 290), (110, 110, 120), -1)
            cv2.line(frame, (410, 150), (570, 290), (50, 50, 60), 3)

            # Moving high-visibility potential survivor on rooftop
            px = 200 + i * 3
            py = 165 + (i % 3)
            cv2.circle(frame, (px, py - 14), 6, (25, 165, 255), -1)
            cv2.rectangle(frame, (px - 7, py - 8), (px + 7, py + 12), (20, 130, 255), -1)

            # Second figure near damaged building
            bx = 470
            by = 210 + (i % 2)
            cv2.circle(frame, (bx, by - 12), 5, (0, 190, 255), -1)
            cv2.rectangle(frame, (bx - 6, by - 7), (bx + 6, by + 10), (0, 150, 255), -1)

            writer.write(frame)
    finally:
        writer.release()
    return out_path


def seed_demonstration_incident_if_empty(db: Session) -> Incident:
    """Seed one clearly labelled demonstration disaster incident with verifiable synthetic UAV media."""
    seed_response_resources_if_empty(db)
    existing = db.query(Incident).first()
    if existing:
        return existing

    settings = get_settings()
    inc_id = "inc_demo_bayou_2026"
    incident = Incident(
        id=inc_id,
        title="Coastal Flood Basin Sector 4 (Demonstration Fixture)",
        disaster_type="urban_flood",
        description=(
            "Clearly labelled demonstration disaster scenario with synthetic UAV video and SAR flood raster "
            "for end-to-end verification of RESCUEIQ."
        ),
        status="active",
        severity="Critical",
        center_lat=29.7604,
        center_lon=-95.3698,
        aoi_geojson={
            "type": "Polygon",
            "coordinates": [
                [
                    [-95.392, 29.740],
                    [-95.348, 29.740],
                    [-95.348, 29.780],
                    [-95.392, 29.780],
                    [-95.392, 29.740],
                ]
            ],
        },
        is_demonstration=True,
        created_by="usr_commander_demo",
    )
    db.add(incident)
    db.commit()
    db.refresh(incident)

    seed_baseline_facilities_if_empty(db, incident, is_demonstration=True)

    clip_path = create_synthetic_uav_clip(settings.uploads_dir / f"{inc_id}_demo_uav.mp4")
    ev_id = f"evd_{uuid4().hex[:12]}"
    ev = EvidenceFile(
        id=ev_id,
        incident_id=inc_id,
        filename="demo_uav_rooftop_survey.mp4",
        media_type="uav_video",
        mime_type="video/mp4",
        sha256="demo_synthetic_sha256_" + ev_id[-8:],
        size_bytes=clip_path.stat().st_size,
        storage_path=str(clip_path),
        extracted_metadata={
            "fps": 4.0,
            "frame_count": 12,
            "width": 640,
            "height": 360,
            "is_demonstration": True,
        },
        gnss_lat=29.7609,
        gnss_lon=-95.3702,
        altitude_m=62.0,
        camera_roll_deg=0.5,
        camera_pitch_deg=-86.0,
        camera_yaw_deg=12.0,
        is_demonstration=True,
        uploaded_by="usr_commander_demo",
    )
    db.add(ev)
    db.commit()

    analyze_uav_evidence(db, incident_id=inc_id, evidence_id=ev_id, sample_fps=2.0, max_frames=12)
    return incident
