"""Structured disaster report generation and multi-format export (PDF, GeoJSON, CSV, JSON)."""

from __future__ import annotations

import csv
import io
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.db_models import ReportRecord
from app.schemas.contracts import IncidentReport, RiskLevel, ValidationStatus
from app.services.geospatial_service import run_geospatial_analysis
from app.services.incident_state import get_incident_snapshot


def _build_pdf(pdf_path: Path, report_payload: dict[str, Any]) -> None:
    """Render an auditable PDF operational report via ReportLab."""
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(pdf_path), pagesize=letter, title="RESCUEIQ Incident Report")
    styles = getSampleStyleSheet()
    story = [
        Paragraph("RESCUEIQ — Disaster Intelligence & Response Report", styles["Title"]),
        Spacer(1, 8),
        Paragraph(
            f"Incident: {report_payload['incident_title']} ({report_payload['incident_id']}) | "
            f"Generated: {report_payload['generated_at']}",
            styles["Normal"],
        ),
        Spacer(1, 10),
        Paragraph("Executive Summary", styles["Heading2"]),
        Paragraph(report_payload["executive_summary"], styles["Normal"]),
        Spacer(1, 10),
        Paragraph("Key Operational Metrics", styles["Heading2"]),
    ]

    table_data = [
        ["Metric", "Value"],
        ["Potential Survivor Candidates", str(report_payload["survivor_candidates_count"])],
        ["Verified Survivors", str(report_payload["verified_survivors_count"])],
        ["Estimated Flood Area (km²)", str(report_payload["flood_area_sq_km"] or "N/A")],
        ["Damage Assessments", str(report_payload["damage_assessments_count"])],
        [
            "Deterministic Risk Score",
            f"{report_payload['risk_score']} ({report_payload['risk_level']})",
        ],
        ["Candidate Rescue Routes", str(report_payload["route_recommendations_count"])],
        ["Resource Recommendations", str(report_payload["resource_recommendations_count"])],
    ]
    tbl = Table(table_data, colWidths=[240, 240])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E40AF")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(tbl)
    story.append(Spacer(1, 12))
    story.append(Paragraph("Uncertainty & Safety Warnings", styles["Heading2"]))
    for w in report_payload.get("uncertainty_warnings", []):
        story.append(Paragraph(f"• {w}", styles["Normal"]))
    doc.build(story)


def export_detections_csv(snapshot: dict[str, Any]) -> str:
    """Serialize potential survivor candidates and detections to CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "record_type",
            "id",
            "incident_id",
            "source_file",
            "label",
            "confidence",
            "latitude",
            "longitude",
            "uncertainty_m",
            "verification_status",
            "indicators",
            "timestamp",
        ]
    )
    for s in snapshot["survivors"]:
        writer.writerow(
            [
                "survivor_candidate",
                s.id,
                s.incident_id,
                s.source_file,
                s.terminology_label,
                s.confidence,
                s.latitude,
                s.longitude,
                s.uncertainty_meters,
                s.verification_status,
                "|".join(s.tracking_ids),
                s.created_at.isoformat(),
            ]
        )
    for d in snapshot["detections"]:
        writer.writerow(
            [
                "detection",
                d.id,
                d.incident_id,
                d.evidence_id,
                d.object_class,
                d.confidence,
                d.latitude,
                d.longitude,
                d.uncertainty_meters,
                d.verification_status,
                "|".join(d.contextual_risk_indicators),
                d.created_at.isoformat(),
            ]
        )
    return buf.getvalue()


def generate_incident_report(
    db: Session,
    *,
    incident_id: str,
    report_type: str = "incident_summary",
) -> IncidentReport:
    """Generate and persist PDF, JSON, GeoJSON, and CSV exports for an incident."""
    settings = get_settings()
    settings.exports_dir.mkdir(parents=True, exist_ok=True)
    snap = get_incident_snapshot(db, incident_id)
    inc = snap["incident"]
    geo_res = run_geospatial_analysis(db, incident_id)

    survivors = snap["survivors"]
    verified_survivors = sum(1 for s in survivors if s.verification_status == "verified")
    flood_area = max(
        (f.estimated_area_sq_km for f in snap["floods"]), default=geo_res.affected_area_sq_km
    )
    latest_risk = snap["risks"][0] if snap["risks"] else None

    warnings = [
        "All potential survivor detections require human verification prior to emergency deployment.",
        "Aerial damage indicators do not certify structural safety.",
        "Candidate rescue routes remain unverified until independent road and flood checks are approved.",
    ]
    if inc.is_demonstration:
        warnings.append("This incident contains clearly labelled demonstration fixtures/imagery.")

    exec_summary = (
        f"Incident '{inc.title}' ({inc.disaster_type}, severity={inc.severity}): "
        f"{len(survivors)} potential survivor candidate(s) identified ({verified_survivors} verified), "
        f"{len(snap['damages'])} damage indicator(s), estimated flood area {flood_area or 0:.2f} km² "
        f"in {geo_res.projected_crs}. "
        + (
            f"Deterministic risk score: {latest_risk.numerical_score}/100 ({latest_risk.risk_level})."
            if latest_risk
            else "Risk assessment not yet run."
        )
    )

    rep_id = f"rep_{uuid4().hex[:12]}"
    now_iso = datetime.now(UTC).isoformat()
    payload = {
        "report_id": rep_id,
        "report_type": report_type,
        "incident_id": inc.id,
        "incident_title": inc.title,
        "disaster_type": inc.disaster_type,
        "generated_at": now_iso,
        "executive_summary": exec_summary,
        "survivor_candidates_count": len(survivors),
        "verified_survivors_count": verified_survivors,
        "flood_area_sq_km": flood_area,
        "projected_crs": geo_res.projected_crs,
        "damage_assessments_count": len(snap["damages"]),
        "risk_score": latest_risk.numerical_score if latest_risk else None,
        "risk_level": latest_risk.risk_level if latest_risk else None,
        "route_recommendations_count": len(snap["routes"]),
        "resource_recommendations_count": len(snap["recommendations"]),
        "uncertainty_warnings": warnings,
    }

    pdf_path = settings.exports_dir / f"{rep_id}.pdf"
    json_path = settings.exports_dir / f"{rep_id}.json"
    geojson_path = settings.exports_dir / f"{rep_id}.geojson"
    csv_path = settings.exports_dir / f"{rep_id}.csv"

    _build_pdf(pdf_path, payload)
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    geojson_path.write_text(
        json.dumps(geo_res.geojson_feature_collection, indent=2), encoding="utf-8"
    )
    csv_path.write_text(export_detections_csv(snap), encoding="utf-8")

    rec = ReportRecord(
        id=rep_id,
        incident_id=incident_id,
        report_type=report_type,
        executive_summary=exec_summary,
        payload=payload,
        pdf_path=str(pdf_path),
        json_path=str(json_path),
        geojson_path=str(geojson_path),
        csv_path=str(csv_path),
    )
    db.add(rec)
    db.commit()

    return IncidentReport(
        report_id=rep_id,
        incident_id=incident_id,
        agent_id="agent_10_report_generation",
        source_references=[s.id for s in survivors] + [d.id for d in snap["damages"]],
        processing_method="structured_provenance_report_builder_v1",
        model_version="rescueiq-report-1.0",
        confidence=0.95,
        validation_status=ValidationStatus.VALID,
        warnings=warnings,
        executive_summary=exec_summary,
        survivor_candidates_count=len(survivors),
        verified_survivors_count=verified_survivors,
        flood_area_sq_km=flood_area,
        damage_assessments_count=len(snap["damages"]),
        risk_score=latest_risk.numerical_score if latest_risk else None,
        risk_level=RiskLevel(latest_risk.risk_level) if latest_risk else None,
        route_recommendations_count=len(snap["routes"]),
        resource_recommendations_count=len(snap["recommendations"]),
        uncertainty_warnings=warnings,
        pdf_path=str(pdf_path),
        json_path=str(json_path),
        geojson_path=str(geojson_path),
        csv_path=str(csv_path),
    )
