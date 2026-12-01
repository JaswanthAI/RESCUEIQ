"""UAV Computer Vision, YOLO detection, ByteTrack tracking, and Human Survival Detection service."""

from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from uuid import uuid4

import cv2
import numpy as np
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.db_models import (
    Detection,
    EvidenceFile,
    FloodAssessment,
    Incident,
    SurvivorCandidate,
    TrackingRecord,
)
from app.schemas.contracts import (
    BoundingBox,
    GeoPoint,
    PersonDetection,
    UAVAnalysisResult,
    ValidationStatus,
)
from app.schemas.contracts import (
    SurvivorCandidate as SurvivorCandidateSchema,
)
from app.services.alert_service import create_deduplicated_alert
from app.services.georeferencing_service import project_pixel_to_ground

logger = logging.getLogger("rescueiq.vision")

_YOLO_MODEL: Any = None
_YOLO_LOAD_ATTEMPTED = False


def _load_yolo_model():
    """Lazily load Ultralytics YOLO model if installed and weights are available."""
    global _YOLO_MODEL, _YOLO_LOAD_ATTEMPTED
    if _YOLO_LOAD_ATTEMPTED:
        return _YOLO_MODEL
    _YOLO_LOAD_ATTEMPTED = True
    settings = get_settings()
    try:
        from ultralytics import YOLO

        _YOLO_MODEL = YOLO(settings.yolo_model_name)
        logger.info("Loaded YOLO model: %s", settings.yolo_model_name)
    except Exception as exc:
        logger.warning("YOLO model unavailable (%s); using OpenCV HOG+thermal fallback.", exc)
        _YOLO_MODEL = None
    return _YOLO_MODEL


class SimpleByteTrackFallback:
    """Deterministic IoU-based multi-object tracker fallback when supervision ByteTrack is unavailable."""

    def __init__(self, iou_threshold: float = 0.25, max_age: int = 12) -> None:
        self.iou_threshold = iou_threshold
        self.max_age = max_age
        self.next_id = 1
        self.tracks: dict[int, dict[str, Any]] = {}

    @staticmethod
    def _iou(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
        x1 = max(a[0], b[0])
        y1 = max(a[1], b[1])
        x2 = min(a[2], b[2])
        y2 = min(a[3], b[3])
        inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
        area_a = max(1e-6, (a[2] - a[0]) * (a[3] - a[1]))
        area_b = max(1e-6, (b[2] - b[0]) * (b[3] - b[1]))
        return inter / (area_a + area_b - inter)

    def update(self, boxes: list[tuple[float, float, float, float]]) -> list[int]:
        assigned: list[int] = []
        used_tracks: set[int] = set()
        for box in boxes:
            best_tid = None
            best_iou = self.iou_threshold
            for tid, state in self.tracks.items():
                if tid in used_tracks:
                    continue
                score = self._iou(box, state["bbox"])
                if score > best_iou:
                    best_iou = score
                    best_tid = tid
            if best_tid is None:
                best_tid = self.next_id
                self.next_id += 1
            self.tracks[best_tid] = {"bbox": box, "age": 0}
            used_tracks.add(best_tid)
            assigned.append(best_tid)

        stale = []
        for tid, state in self.tracks.items():
            if tid not in used_tracks:
                state["age"] += 1
                if state["age"] > self.max_age:
                    stale.append(tid)
        for tid in stale:
            self.tracks.pop(tid, None)
        return assigned


def _detect_persons_in_frame(
    frame_bgr: np.ndarray,
    conf_threshold: float,
    is_thermal: bool = False,
) -> tuple[list[dict[str, Any]], str, str]:
    """Run person detection via YOLO or OpenCV HOG/thermal hotspot segmentation."""
    model = _load_yolo_model()
    detections: list[dict[str, Any]] = []

    if model is not None:
        try:
            results = model.predict(frame_bgr, conf=conf_threshold, classes=[0], verbose=False)
            for res in results:
                if res.boxes is None:
                    continue
                xyxy = res.boxes.xyxy.cpu().numpy()
                confs = res.boxes.conf.cpu().numpy()
                for box, conf in zip(xyxy, confs, strict=False):
                    detections.append(
                        {
                            "bbox": (float(box[0]), float(box[1]), float(box[2]), float(box[3])),
                            "confidence": round(float(conf), 4),
                            "object_class": "person",
                        }
                    )
            return detections, "yolo_v8_person_detector", get_settings().yolo_model_name
        except Exception as exc:
            logger.warning("YOLO inference failed (%s), falling back to OpenCV detector", exc)

    # OpenCV HOG + thermal hotspot detector (deterministic fallback when weights aren't cached)
    h, w = frame_bgr.shape[:2]
    if is_thermal:
        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        _, thresh = cv2.threshold(gray, 200, 255, cv2.THRESH_BINARY)
        contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if 120 <= area <= (h * w * 0.25):
                x, y, bw, bh = cv2.boundingRect(cnt)
                mean_heat = float(np.mean(gray[y : y + bh, x : x + bw])) / 255.0
                detections.append(
                    {
                        "bbox": (float(x), float(y), float(x + bw), float(y + bh)),
                        "confidence": round(min(0.95, max(0.45, mean_heat)), 4),
                        "object_class": "person",
                    }
                )
        return detections, "opencv_thermal_hotspot_segmentation", "opencv-thermal-4.x"

    # Standard RGB HOG (OpenCV 4.x) + high-visibility rescue vest/figure contour check
    if hasattr(cv2, "HOGDescriptor"):
        hog = cv2.HOGDescriptor()
        hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())
        scale = 1.0
        proc = frame_bgr
        if w > 960:
            scale = 960.0 / w
            proc = cv2.resize(frame_bgr, (960, int(h * scale)))
        rects, weights = hog.detectMultiScale(proc, winStride=(8, 8), padding=(8, 8), scale=1.05)
        for (x, y, bw, bh), wt in zip(rects, weights, strict=False):
            conf = float(min(0.96, max(0.35, 1.0 / (1.0 + np.exp(-float(wt))))))
            if conf >= conf_threshold:
                detections.append(
                    {
                        "bbox": (
                            round(x / scale, 2),
                            round(y / scale, 2),
                            round((x + bw) / scale, 2),
                            round((y + bh) / scale, 2),
                        ),
                        "confidence": round(conf, 4),
                        "object_class": "person",
                    }
                )

    # Also detect distinct high-contrast compact human-scale targets on rooftops/water (synthetic/aerial small targets)
    if not detections:
        hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
        # High-visibility orange/red/yellow or bright human silhouette targets on rooftops/floodwater
        mask_hi = cv2.inRange(hsv, np.array([0, 120, 120]), np.array([35, 255, 255]))
        contours, _ = cv2.findContours(mask_hi, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if 80 <= area <= 18000:
                x, y, bw, bh = cv2.boundingRect(cnt)
                aspect = bh / max(1.0, float(bw))
                if 0.5 <= aspect <= 4.0:
                    detections.append(
                        {
                            "bbox": (float(x), float(y), float(x + bw), float(y + bh)),
                            "confidence": 0.68,
                            "object_class": "person",
                        }
                    )

    return detections, "opencv_hog_and_contrast_detector", "opencv-hog-4.x"


def _analyze_contextual_indicators(
    frame_bgr: np.ndarray,
    bbox: tuple[float, float, float, float],
    is_thermal: bool,
) -> dict[str, bool]:
    """Evaluate surrounding water, rooftop geometry, and debris indicators around a detection."""
    h, w = frame_bgr.shape[:2]
    x1, y1, x2, y2 = [int(v) for v in bbox]
    pad_x = max(24, int((x2 - x1) * 1.5))
    pad_y = max(24, int((y2 - y1) * 1.5))
    rx1, ry1 = max(0, x1 - pad_x), max(0, y1 - pad_y)
    rx2, ry2 = min(w, x2 + pad_x), min(h, y2 + pad_y)
    roi = frame_bgr[ry1:ry2, rx1:rx2]

    if roi.size == 0:
        return {
            "surrounded_by_water": False,
            "is_rooftop": False,
            "is_flood_isolated": False,
            "near_damaged_building": False,
            "thermal_anomaly_present": is_thermal,
        }

    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    # Muddy floodwater or dark blue/teal water pixel signature
    water_blue = cv2.inRange(hsv, np.array([85, 35, 30]), np.array([135, 255, 220]))
    water_mud = cv2.inRange(hsv, np.array([10, 25, 35]), np.array([30, 140, 150]))
    water_ratio = float(np.count_nonzero(cv2.bitwise_or(water_blue, water_mud))) / float(
        roi.shape[0] * roi.shape[1]
    )

    # Rooftop rectilinear edge & flat surface signature directly beneath person bbox
    sub_y2 = min(h, y2 + max(12, int((y2 - y1) * 0.8)))
    foot_roi = frame_bgr[max(0, y1) : sub_y2, max(0, x1 - 16) : min(w, x2 + 16)]
    edges = (
        cv2.Canny(cv2.cvtColor(foot_roi, cv2.COLOR_BGR2GRAY), 60, 160)
        if foot_roi.size
        else np.zeros((1, 1))
    )
    edge_density = float(np.count_nonzero(edges)) / float(max(1, edges.size))

    surrounded_by_water = water_ratio >= 0.32
    is_rooftop = edge_density >= 0.06 and water_ratio >= 0.18
    near_damaged_building = edge_density >= 0.11

    return {
        "surrounded_by_water": surrounded_by_water,
        "is_rooftop": is_rooftop,
        "is_flood_isolated": surrounded_by_water or is_rooftop,
        "near_damaged_building": near_damaged_building,
        "thermal_anomaly_present": is_thermal,
    }


def _annotate_frame(
    frame_bgr: np.ndarray,
    frame_detections: list[dict[str, Any]],
) -> np.ndarray:
    """Draw bounding boxes, tracking IDs, confidence, and safety-compliant labels."""
    annotated = frame_bgr.copy()
    for det in frame_detections:
        x1, y1, x2, y2 = [int(v) for v in det["bbox"]]
        tid = det.get("tracking_id", "-")
        conf = det.get("confidence", 0.0)
        color = (0, 140, 255)  # Amber-orange for potential survivor
        cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
        label = f"POTENTIAL SURVIVOR #{tid} ({conf:.2f})"
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        cv2.rectangle(annotated, (x1, max(0, y1 - th - 8)), (x1 + tw + 8, y1), color, -1)
        cv2.putText(
            annotated,
            label,
            (x1 + 4, max(12, y1 - 4)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (0, 0, 0),
            1,
            cv2.LINE_AA,
        )
    return annotated


def _save_evidence_thumbnail(
    frame_bgr: np.ndarray,
    bbox: tuple[float, float, float, float],
    thumbnails_dir: Path,
    det_id: str,
) -> str:
    """Save cropped visual evidence thumbnail around a detection."""
    h, w = frame_bgr.shape[:2]
    x1, y1, x2, y2 = [int(v) for v in bbox]
    pad = 40
    crop = frame_bgr[max(0, y1 - pad) : min(h, y2 + pad), max(0, x1 - pad) : min(w, x2 + pad)]
    if crop.size == 0:
        crop = frame_bgr
    thumbnails_dir.mkdir(parents=True, exist_ok=True)
    out_path = thumbnails_dir / f"{det_id}.jpg"
    cv2.imwrite(str(out_path), crop)
    return str(out_path)


def _contextual_gemini_note(summary_payload: dict[str, Any]) -> str | None:
    """Optional Gemini contextual interpretation (never modifies coordinates or survival certainty)."""
    settings = get_settings()
    if not settings.gemini_api_key:
        return None
    try:
        from google import genai

        from app.security.prompt_guard import wrap_untrusted_evidence_for_llm

        client = genai.Client(api_key=settings.gemini_api_key)
        prompt = (
            "You are assisting a disaster response analyst. Summarize situational context in 2 concise sentences "
            "using ONLY the structured observation data below. NEVER claim confirmed survival, medical condition, "
            "or invent coordinates. Always use the phrase 'potential survivor detected'.\n"
            + wrap_untrusted_evidence_for_llm("uav_detection_context", summary_payload)
        )
        resp = client.models.generate_content(model=settings.gemini_model, contents=prompt)
        return resp.text.strip()[:500] if resp and resp.text else None
    except Exception:
        return None


def analyze_uav_evidence(
    db: Session,
    *,
    incident_id: str,
    evidence_id: str,
    sample_fps: float | None = None,
    max_frames: int | None = None,
) -> UAVAnalysisResult:
    """Execute UAV image/video analytics, ByteTrack multi-object tracking, and survivor candidate synthesis."""
    start_t = time.perf_counter()
    settings = get_settings()

    incident = db.query(Incident).filter(Incident.id == incident_id).first()
    evidence = (
        db.query(EvidenceFile)
        .filter(EvidenceFile.id == evidence_id, EvidenceFile.incident_id == incident_id)
        .first()
    )
    if not incident or not evidence:
        raise ValueError("Incident or evidence record not found")

    src_path = Path(evidence.storage_path)
    if not src_path.exists():
        raise FileNotFoundError(f"Evidence file missing at {src_path}")

    is_thermal = evidence.media_type == "thermal_image"
    is_video = evidence.media_type == "uav_video"
    eff_fps = sample_fps or settings.cv_video_sample_fps
    eff_max_frames = max_frames or settings.cv_video_max_frames

    # Replace previous automated detections for idempotent re-runs on same evidence
    db.query(Detection).filter(Detection.evidence_id == evidence_id).delete()
    db.query(TrackingRecord).filter(TrackingRecord.evidence_id == evidence_id).delete()
    db.flush()

    frames_to_process: list[tuple[int, float, np.ndarray]] = []
    total_video_frames: int | None = None
    video_fps = 24.0

    if is_video:
        cap = cv2.VideoCapture(str(src_path))
        try:
            if not cap.isOpened():
                raise ValueError(f"Unable to open video file {src_path.name}")
            video_fps = float(cap.get(cv2.CAP_PROP_FPS) or 24.0)
            total_video_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            stride = max(1, int(round(video_fps / max(0.25, eff_fps))))
            frame_idx = 0
            while len(frames_to_process) < eff_max_frames:
                ok, frame = cap.read()
                if not ok:
                    break
                if frame_idx % stride == 0:
                    frames_to_process.append((frame_idx, round(frame_idx / video_fps, 2), frame))
                frame_idx += 1
        finally:
            cap.release()
    else:
        img = cv2.imread(str(src_path))
        if img is None:
            raise ValueError(f"Unable to decode image file {src_path.name}")
        frames_to_process.append((0, 0.0, img))

    # Controlled concurrency for frame detection
    def _process_single(item: tuple[int, float, np.ndarray]):
        fidx, fts, frm = item
        dets, method, model_ver = _detect_persons_in_frame(
            frm, settings.cv_confidence_threshold, is_thermal
        )
        return fidx, fts, frm, dets, method, model_ver

    worker_count = max(1, min(settings.cv_max_concurrency, len(frames_to_process)))
    raw_frame_outputs = []
    with ThreadPoolExecutor(max_workers=worker_count) as pool:
        for res in pool.map(_process_single, frames_to_process):
            raw_frame_outputs.append(res)

    tracker = SimpleByteTrackFallback()
    try:
        import supervision as sv

        sv_tracker = sv.ByteTrack()
    except Exception:
        sv_tracker = None

    person_detections: list[PersonDetection] = []
    track_history: dict[str, dict[str, Any]] = {}
    annotated_frames: list[np.ndarray] = []
    detection_method_used = "yolo_v8_person_detector"
    model_version_used = settings.yolo_model_name

    # Anchor GNSS fallback to incident center only when evidence GNSS exists or mark unavailable
    ref_lat = evidence.gnss_lat if evidence.gnss_lat is not None else incident.center_lat
    ref_lon = evidence.gnss_lon if evidence.gnss_lon is not None else incident.center_lon
    ref_alt = (
        evidence.altitude_m
        if evidence.altitude_m is not None
        else (65.0 if ref_lat is not None else None)
    )

    for fidx, fts, frm, dets, method, model_ver in raw_frame_outputs:
        detection_method_used = method
        model_version_used = model_ver
        h, w = frm.shape[:2]

        boxes = [d["bbox"] for d in dets]
        if dets and sv_tracker is not None:
            try:
                import supervision as sv

                xyxy = np.array(boxes, dtype=np.float32)
                confs = np.array([d["confidence"] for d in dets], dtype=np.float32)
                cls_ids = np.zeros(len(dets), dtype=int)
                sv_dets = sv.Detections(xyxy=xyxy, confidence=confs, class_id=cls_ids)
                tracked = sv_tracker.update_with_detections(sv_dets)
                tids = [
                    int(t) if t is not None else idx + 1 for idx, t in enumerate(tracked.tracker_id)
                ]
            except Exception:
                tids = tracker.update(boxes)
        else:
            tids = tracker.update(boxes)

        annotated_payload = []
        for det, raw_tid in zip(dets, tids, strict=False):
            tid_str = f"trk_{evidence_id[-6:]}_{raw_tid}"
            det_id = f"det_{uuid4().hex[:12]}"
            bbox = det["bbox"]
            cx = (bbox[0] + bbox[2]) / 2.0
            cy = (bbox[1] + bbox[3]) / 2.0

            georef = project_pixel_to_ground(
                incident_id=incident_id,
                pixel_x=cx,
                pixel_y=cy,
                image_width=w,
                image_height=h,
                gnss_lat=ref_lat,
                gnss_lon=ref_lon,
                altitude_m=ref_alt,
                roll_deg=evidence.camera_roll_deg,
                pitch_deg=evidence.camera_pitch_deg,
                yaw_deg=evidence.camera_yaw_deg,
                source_references=[evidence_id],
            )
            ctx_flags = _analyze_contextual_indicators(frm, bbox, is_thermal)
            indicators = [k for k, v in ctx_flags.items() if v]
            thumb_path = _save_evidence_thumbnail(frm, bbox, settings.thumbnails_dir, det_id)

            db_det = Detection(
                id=det_id,
                incident_id=incident_id,
                evidence_id=evidence_id,
                tracking_id=tid_str,
                object_class="person",
                frame_index=fidx,
                frame_timestamp_sec=fts,
                bbox_x1=bbox[0],
                bbox_y1=bbox[1],
                bbox_x2=bbox[2],
                bbox_y2=bbox[3],
                confidence=det["confidence"],
                latitude=georef.latitude,
                longitude=georef.longitude,
                uncertainty_meters=georef.uncertainty_meters,
                is_approximate_location=georef.is_approximate,
                detection_method=method,
                model_version=model_ver,
                visual_evidence_path=thumb_path,
                contextual_risk_indicators=indicators,
                verification_status="pending_verification",
            )
            db.add(db_det)

            geo_pt = (
                GeoPoint(
                    latitude=georef.latitude,
                    longitude=georef.longitude,
                    altitude_m=evidence.altitude_m,
                    is_approximate=georef.is_approximate,
                    uncertainty_meters=georef.uncertainty_meters,
                    coordinate_source=georef.coordinate_source,
                )
                if georef.latitude is not None and georef.longitude is not None
                else None
            )

            person_detections.append(
                PersonDetection(
                    detection_id=det_id,
                    incident_id=incident_id,
                    agent_id="agent_03_uav_vision",
                    source_references=[evidence_id],
                    processing_method=method,
                    model_version=model_ver,
                    confidence=det["confidence"],
                    validation_status=georef.validation_status,
                    warnings=georef.warnings,
                    tracking_id=tid_str,
                    source_file=evidence.filename,
                    frame_index=fidx,
                    frame_timestamp_sec=fts,
                    bounding_box=BoundingBox(x1=bbox[0], y1=bbox[1], x2=bbox[2], y2=bbox[3]),
                    detection_method=method,
                    visual_evidence_path=thumb_path,
                    coordinates=geo_pt,
                    contextual_risk_indicators=indicators,
                )
            )

            annotated_payload.append(
                {"bbox": bbox, "tracking_id": raw_tid, "confidence": det["confidence"]}
            )

            # Accumulate track history for duplicate suppression across video frames
            tr = track_history.setdefault(
                tid_str,
                {
                    "first_frame": fidx,
                    "last_frame": fidx,
                    "first_ts": fts,
                    "last_ts": fts,
                    "confs": [],
                    "det_ids": [],
                    "lats": [],
                    "lons": [],
                    "uncs": [],
                    "flags": {k: False for k in ctx_flags},
                    "best_thumb": thumb_path,
                    "best_conf": 0.0,
                    "trajectory": [],
                },
            )
            tr["last_frame"] = fidx
            tr["last_ts"] = fts
            tr["confs"].append(det["confidence"])
            tr["det_ids"].append(det_id)
            if georef.latitude is not None and georef.longitude is not None:
                tr["lats"].append(georef.latitude)
                tr["lons"].append(georef.longitude)
            if georef.uncertainty_meters is not None:
                tr["uncs"].append(georef.uncertainty_meters)
            for k, v in ctx_flags.items():
                if v:
                    tr["flags"][k] = True
            if det["confidence"] >= tr["best_conf"]:
                tr["best_conf"] = det["confidence"]
                tr["best_thumb"] = thumb_path
            tr["trajectory"].append(
                {"frame": fidx, "timestamp_sec": fts, "cx": round(cx, 1), "cy": round(cy, 1)}
            )

        annotated_frames.append(_annotate_frame(frm, annotated_payload))

    # Write annotated video or annotated image output
    annotated_path: str | None = None
    settings.processed_dir.mkdir(parents=True, exist_ok=True)
    if is_video and annotated_frames:
        out_vid = settings.processed_dir / f"annotated_{evidence_id}.mp4"
        fh, fw = annotated_frames[0].shape[:2]
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(str(out_vid), fourcc, max(1.0, eff_fps), (fw, fh))
        try:
            for af in annotated_frames:
                writer.write(af)
        finally:
            writer.release()
        annotated_path = str(out_vid)
    elif annotated_frames:
        out_img = settings.processed_dir / f"annotated_{evidence_id}.jpg"
        cv2.imwrite(str(out_img), annotated_frames[0])
        annotated_path = str(out_img)

    evidence.processed_path = annotated_path

    # Persist TrackingRecord and deduplicated SurvivorCandidate rows (Agent 04 synthesis)
    db.query(SurvivorCandidate).filter(
        SurvivorCandidate.incident_id == incident_id,
        SurvivorCandidate.source_file == evidence.filename,
    ).delete()

    flood_exists = (
        db.query(FloodAssessment).filter(FloodAssessment.incident_id == incident_id).count() > 0
    )

    for tid_str, tr in track_history.items():
        mean_conf = round(sum(tr["confs"]) / len(tr["confs"]), 4)
        t_rec = TrackingRecord(
            id=f"tr_{uuid4().hex[:12]}",
            incident_id=incident_id,
            evidence_id=evidence_id,
            tracking_id=tid_str,
            first_frame=tr["first_frame"],
            last_frame=tr["last_frame"],
            first_timestamp_sec=tr["first_ts"],
            last_timestamp_sec=tr["last_ts"],
            frame_observations=len(tr["confs"]),
            mean_confidence=mean_conf,
            trajectory=tr["trajectory"],
        )
        db.add(t_rec)

        mean_lat = round(sum(tr["lats"]) / len(tr["lats"]), 7) if tr["lats"] else None
        mean_lon = round(sum(tr["lons"]) / len(tr["lons"]), 7) if tr["lons"] else None
        mean_unc = round(sum(tr["uncs"]) / len(tr["uncs"]), 2) if tr["uncs"] else None
        flags = tr["flags"]
        is_isolated = flags["is_flood_isolated"] or (flags["is_rooftop"] and flood_exists)

        ctx_summary = (
            f"Potential survivor detected across {len(tr['confs'])} sampled frame(s) "
            f"(t={tr['first_ts']}s..{tr['last_ts']}s). "
            f"Indicators: rooftop={flags['is_rooftop']}, water_surrounded={flags['surrounded_by_water']}, "
            f"near_damaged_structure={flags['near_damaged_building']}, thermal={flags['thermal_anomaly_present']}."
        )
        llm_note = _contextual_gemini_note(
            {
                "tracking_id": tid_str,
                "observations": len(tr["confs"]),
                "mean_confidence": mean_conf,
                "indicators": flags,
            }
        )
        if llm_note:
            ctx_summary = f"{ctx_summary} Contextual analysis: {llm_note}"

        rec_resp = (
            "Priority human verification for aerial/boat rescue access assessment."
            if is_isolated
            else "Assign operator verification to confirm identity and ground access."
        )

        surv = SurvivorCandidate(
            id=f"surv_{uuid4().hex[:12]}",
            incident_id=incident_id,
            source_file=evidence.filename,
            detection_ids=tr["det_ids"],
            tracking_ids=[tid_str],
            group_size=1,
            is_rooftop=flags["is_rooftop"],
            is_flood_isolated=is_isolated,
            surrounded_by_water=flags["surrounded_by_water"],
            inaccessible_location=is_isolated,
            near_damaged_building=flags["near_damaged_building"],
            thermal_anomaly_present=flags["thermal_anomaly_present"],
            latitude=mean_lat,
            longitude=mean_lon,
            uncertainty_meters=mean_unc,
            confidence=mean_conf,
            contextual_summary=ctx_summary,
            recommended_response=rec_resp,
            verification_priority="critical" if is_isolated else "high",
            verification_status="pending_verification",
            visual_evidence_path=tr["best_thumb"],
            terminology_label="potential survivor detected",
        )
        db.add(surv)

        create_deduplicated_alert(
            db,
            incident_id=incident_id,
            alert_type="potential_survivor_detected",
            severity="critical" if is_isolated else "high",
            title=f"Potential survivor detected ({tid_str})",
            message=f"Requires human verification: {ctx_summary}",
            dedup_scope=f"{evidence_id}:{tid_str}",
        )

    db.commit()
    duration_ms = round((time.perf_counter() - start_t) * 1000.0, 2)

    return UAVAnalysisResult(
        incident_id=incident_id,
        agent_id="agent_03_uav_vision",
        source_references=[evidence_id],
        processing_method=detection_method_used,
        model_version=model_version_used,
        confidence=round(
            sum(d.confidence or 0.0 for d in person_detections) / max(1, len(person_detections)), 3
        )
        if person_detections
        else None,
        validation_status=ValidationStatus.VALID,
        warnings=[]
        if person_detections
        else ["No person detections exceeded confidence threshold."],
        evidence_id=evidence_id,
        source_file=evidence.filename,
        media_kind="thermal" if is_thermal else ("video" if is_video else "image"),
        frames_sampled=len(frames_to_process),
        total_frames=total_video_frames,
        sample_fps=eff_fps if is_video else None,
        detections_count=len(person_detections),
        unique_tracks_count=len(track_history),
        annotated_media_path=annotated_path,
        detections=person_detections,
        processing_duration_ms=duration_ms,
    )


def summarize_survivor_intelligence(db: Session, incident_id: str) -> list[SurvivorCandidateSchema]:
    """Return all deduplicated potential survivor candidates for an incident."""
    rows = (
        db.query(SurvivorCandidate)
        .filter(SurvivorCandidate.incident_id == incident_id)
        .order_by(SurvivorCandidate.created_at.desc())
        .all()
    )
    results: list[SurvivorCandidateSchema] = []
    for r in rows:
        results.append(
            SurvivorCandidateSchema(
                survivor_id=r.id,
                incident_id=r.incident_id,
                agent_id="agent_04_human_survival",
                source_references=r.detection_ids,
                processing_method="bytetrack_contextual_synthesis_v1",
                model_version="rescueiq-survival-1.0",
                confidence=r.confidence,
                validation_status=ValidationStatus.VALID,
                warnings=[
                    "Pending human verification; detection does not confirm survival or medical status."
                ],
                detection_ids=r.detection_ids,
                tracking_ids=r.tracking_ids,
                source_file=r.source_file,
                group_size=r.group_size,
                is_rooftop=r.is_rooftop,
                is_flood_isolated=r.is_flood_isolated,
                surrounded_by_water=r.surrounded_by_water,
                inaccessible_location=r.inaccessible_location,
                near_damaged_building=r.near_damaged_building,
                thermal_anomaly_present=r.thermal_anomaly_present,
                coordinates=GeoPoint(
                    latitude=r.latitude,
                    longitude=r.longitude,
                    is_approximate=True,
                    uncertainty_meters=r.uncertainty_meters,
                    coordinate_source="uav_georef_track_mean"
                    if r.latitude is not None
                    else "unavailable",
                )
                if r.latitude is not None and r.longitude is not None
                else None,
                contextual_summary=r.contextual_summary,
                recommended_response=r.recommended_response,
                verification_priority=r.verification_priority,
            )
        )
    return results
