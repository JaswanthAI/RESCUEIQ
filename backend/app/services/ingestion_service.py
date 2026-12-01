"""Multi-source evidence ingestion and metadata extraction service."""

from __future__ import annotations

import csv
import io
import json
import zipfile
from pathlib import Path
from typing import Any
from uuid import uuid4

import cv2
from PIL import ExifTags, Image
from sqlalchemy.orm import Session

from app.models.db_models import EvidenceFile, ProcessingJob
from app.security.prompt_guard import sanitize_metadata_dict


def _dms_to_decimal(dms: Any, ref: str | None) -> float | None:
    try:
        d = float(dms[0])
        m = float(dms[1])
        s = float(dms[2])
        decimal = d + (m / 60.0) + (s / 3600.0)
        if ref in ("S", "W"):
            decimal = -decimal
        return round(decimal, 7)
    except Exception:
        return None


def extract_image_metadata(path: Path) -> dict[str, Any]:
    """Extract resolution, EXIF camera metadata, GNSS coordinates, and altitude without discarding fields."""
    meta: dict[str, Any] = {"camera": {}, "gnss": {}}
    try:
        with Image.open(path) as img:
            meta["width"] = img.width
            meta["height"] = img.height
            meta["format"] = img.format
            meta["mode"] = img.mode
            exif = img.getexif()
            if exif:
                for tag_id, val in exif.items():
                    tag = ExifTags.TAGS.get(tag_id, str(tag_id))
                    if tag == "GPSInfo" and isinstance(val, dict):
                        gps_parsed = {}
                        for g_id, g_val in val.items():
                            g_name = ExifTags.GPSTAGS.get(g_id, str(g_id))
                            gps_parsed[g_name] = str(g_val)
                        lat = _dms_to_decimal(val.get(2), val.get(1))
                        lon = _dms_to_decimal(val.get(4), val.get(3))
                        alt = float(val[6]) if 6 in val else None
                        meta["gnss"] = {
                            "latitude": lat,
                            "longitude": lon,
                            "altitude_m": alt,
                            "raw_gps": gps_parsed,
                        }
                    elif tag in {
                        "Make",
                        "Model",
                        "DateTimeOriginal",
                        "FocalLength",
                        "ExposureTime",
                        "FNumber",
                        "ISOSpeedRatings",
                        "Orientation",
                        "ImageDescription",
                    }:
                        meta["camera"][tag] = str(val)
    except Exception as exc:
        meta["extraction_warning"] = f"Image metadata partial: {exc}"
    return sanitize_metadata_dict(meta)


def extract_video_metadata(path: Path) -> dict[str, Any]:
    """Extract frame rate, frame count, dimensions, and duration via OpenCV."""
    meta: dict[str, Any] = {}
    cap = cv2.VideoCapture(str(path))
    try:
        if cap.isOpened():
            fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
            frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
            height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
            meta = {
                "fps": round(fps, 3),
                "frame_count": frames,
                "width": width,
                "height": height,
                "duration_sec": round(frames / fps, 2) if fps > 0 else None,
            }
        else:
            meta["extraction_warning"] = "Could not open video stream for metadata"
    finally:
        cap.release()
    return sanitize_metadata_dict(meta)


def extract_geospatial_file_metadata(path: Path, media_type: str) -> dict[str, Any]:
    """Extract feature counts, columns, or shapefile components safely."""
    meta: dict[str, Any] = {}
    try:
        if media_type == "geojson":
            data = json.loads(path.read_text(encoding="utf-8"))
            features = data.get("features", []) if isinstance(data, dict) else []
            meta["geojson_type"] = data.get("type") if isinstance(data, dict) else "unknown"
            meta["feature_count"] = len(features)
        elif media_type == "csv_dataset":
            raw = path.read_text(encoding="utf-8", errors="replace")
            reader = csv.DictReader(io.StringIO(raw))
            rows = list(reader)
            meta["columns"] = reader.fieldnames or []
            meta["row_count"] = len(rows)
        elif media_type == "shapefile_archive":
            with zipfile.ZipFile(path, "r") as zf:
                names = zf.namelist()
                meta["archive_entries"] = names[:50]
                meta["has_shp"] = any(n.lower().endswith(".shp") for n in names)
                meta["has_prj"] = any(n.lower().endswith(".prj") for n in names)
    except Exception as exc:
        meta["extraction_warning"] = f"Dataset inspection warning: {exc}"
    return sanitize_metadata_dict(meta)


def create_evidence_record(
    db: Session,
    *,
    incident_id: str,
    uploaded_info: dict[str, Any],
    user_id: str | None,
    gnss_lat: float | None = None,
    gnss_lon: float | None = None,
    altitude_m: float | None = None,
    camera_roll_deg: float | None = None,
    camera_pitch_deg: float | None = None,
    camera_yaw_deg: float | None = None,
    is_thermal: bool = False,
    is_demonstration: bool = False,
    extra_metadata: dict[str, Any] | None = None,
) -> tuple[EvidenceFile, ProcessingJob]:
    """Persist evidence metadata and queue an asynchronous processing job."""
    path = Path(uploaded_info["storage_path"])
    media_type = uploaded_info["media_type"]
    if is_thermal and media_type == "uav_image":
        media_type = "thermal_image"

    if media_type in {"uav_image", "thermal_image", "geotiff_imagery"}:
        extracted = extract_image_metadata(path)
    elif media_type == "uav_video":
        extracted = extract_video_metadata(path)
    else:
        extracted = extract_geospatial_file_metadata(path, media_type)

    if extra_metadata:
        extracted["operator_supplied"] = sanitize_metadata_dict(extra_metadata)

    # Prefer operator-supplied GNSS if EXIF GPS absent, else use EXIF GPS
    exif_gnss = extracted.get("gnss", {}) if isinstance(extracted.get("gnss"), dict) else {}
    resolved_lat = gnss_lat if gnss_lat is not None else exif_gnss.get("latitude")
    resolved_lon = gnss_lon if gnss_lon is not None else exif_gnss.get("longitude")
    resolved_alt = altitude_m if altitude_m is not None else exif_gnss.get("altitude_m")

    evidence = EvidenceFile(
        id=f"evd_{uuid4().hex[:12]}",
        incident_id=incident_id,
        filename=uploaded_info["filename"],
        media_type=media_type,
        mime_type=uploaded_info["mime_type"],
        sha256=uploaded_info["sha256"],
        size_bytes=uploaded_info["size_bytes"],
        storage_path=uploaded_info["storage_path"],
        extracted_metadata=extracted,
        gnss_lat=resolved_lat,
        gnss_lon=resolved_lon,
        altitude_m=resolved_alt,
        camera_roll_deg=camera_roll_deg,
        camera_pitch_deg=camera_pitch_deg,
        camera_yaw_deg=camera_yaw_deg,
        is_demonstration=is_demonstration,
        uploaded_by=user_id,
    )
    db.add(evidence)

    job = ProcessingJob(
        id=f"job_{uuid4().hex[:12]}",
        incident_id=incident_id,
        evidence_id=evidence.id,
        job_type=f"process_{media_type}",
        status="queued",
        progress_pct=0,
        idempotency_key=f"{incident_id}:{evidence.sha256}:{media_type}",
    )
    db.add(job)
    db.commit()
    db.refresh(evidence)
    db.refresh(job)
    return evidence, job
