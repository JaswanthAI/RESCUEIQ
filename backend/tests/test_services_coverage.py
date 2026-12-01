"""Additional service-level tests for ingestion, vision thermal, damage, routes, and quality inspector."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import cv2
import numpy as np
from fastapi.testclient import TestClient

from tests.conftest import auth_headers


def test_satellite_sar_cloud_preference_and_flood_endpoints(test_app_client: TestClient):
    hdr = auth_headers(test_app_client)
    inc_id = "inc_demo_bayou_2026"

    # High cloud cover -> prefers Sentinel-1 SAR
    sat_sar = test_app_client.post(
        f"/api/v1/incidents/{inc_id}/satellite/analyze",
        headers=hdr,
        json={"cloud_coverage_override_pct": 82.0},
    )
    assert sat_sar.status_code == 200, sat_sar.text
    sar_data = sat_sar.json()
    assert sar_data["is_sar_preferred"] is True
    assert "S1_GRD" in sar_data["dataset_name"]
    assert sar_data["is_demonstration_data"] is True

    # Low cloud cover -> optical Sentinel-2
    sat_opt = test_app_client.post(
        f"/api/v1/incidents/{inc_id}/satellite/analyze",
        headers=hdr,
        json={"cloud_coverage_override_pct": 10.0},
    )
    assert sat_opt.status_code == 200
    assert sat_opt.json()["is_sar_preferred"] is False
    assert "S2_SR" in sat_opt.json()["dataset_name"]

    sats = test_app_client.get(f"/api/v1/incidents/{inc_id}/satellite", headers=hdr)
    assert sats.status_code == 200
    assert len(sats.json()) >= 2

    floods = test_app_client.get(f"/api/v1/incidents/{inc_id}/flood", headers=hdr)
    assert floods.status_code == 200
    assert len(floods.json()) >= 2


def test_multi_format_ingestion_thermal_and_invalid_upload(test_app_client: TestClient, tmp_path: Path):
    hdr = auth_headers(test_app_client)
    inc_id = "inc_demo_bayou_2026"

    # 1. Thermal PNG image with hot-spot target
    img = np.zeros((240, 320, 3), dtype=np.uint8)
    cv2.circle(img, (160, 120), 18, (255, 255, 255), -1)
    thermal_path = tmp_path / "thermal.png"
    cv2.imwrite(str(thermal_path), img)
    with thermal_path.open("rb") as fh:
        res_th = test_app_client.post(
            f"/api/v1/incidents/{inc_id}/evidence",
            headers=hdr,
            files={"file": ("thermal.png", fh, "image/png")},
            data={"is_thermal": "true", "gnss_lat": "29.76", "gnss_lon": "-95.37", "altitude_m": "55", "process_sync": "true"},
        )
    assert res_th.status_code == 201, res_th.text
    assert res_th.json()["evidence"]["media_type"] == "thermal_image"

    # 2. GeoJSON upload
    gj_bytes = json.dumps({"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": None, "properties": {}}]}).encode()
    res_gj = test_app_client.post(
        f"/api/v1/incidents/{inc_id}/evidence",
        headers=hdr,
        files={"file": ("roads.geojson", io.BytesIO(gj_bytes), "application/geo+json")},
    )
    assert res_gj.status_code == 201

    # 3. CSV dataset upload
    csv_bytes = b"lat,lon,label\n29.76,-95.37,shelter\n"
    res_csv = test_app_client.post(
        f"/api/v1/incidents/{inc_id}/evidence",
        headers=hdr,
        files={"file": ("shelters.csv", io.BytesIO(csv_bytes), "text/csv")},
    )
    assert res_csv.status_code == 201

    # 4. Shapefile ZIP upload
    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w") as zf:
        zf.writestr("zone.shp", b"dummy")
        zf.writestr("zone.prj", b"EPSG:4326")
    zbuf.seek(0)
    res_zip = test_app_client.post(
        f"/api/v1/incidents/{inc_id}/evidence",
        headers=hdr,
        files={"file": ("zone.zip", zbuf, "application/zip")},
    )
    assert res_zip.status_code == 201

    # 5. Spoofed magic bytes rejected
    res_bad = test_app_client.post(
        f"/api/v1/incidents/{inc_id}/evidence",
        headers=hdr,
        files={"file": ("evil.png", io.BytesIO(b"MZ_NOT_A_PNG_EXECUTABLE"), "image/png")},
    )
    assert res_bad.status_code == 400


def test_intelligence_endpoints_status_audit_and_media(test_app_client: TestClient):
    hdr = auth_headers(test_app_client)
    inc_id = "inc_demo_bayou_2026"

    # Patch incident status & read detail
    assert test_app_client.get(f"/api/v1/incidents/{inc_id}", headers=hdr).status_code == 200
    assert test_app_client.patch(
        f"/api/v1/incidents/{inc_id}/status",
        headers=hdr,
        json={"status": "monitoring"},
    ).status_code == 200
    assert test_app_client.patch(
        f"/api/v1/incidents/{inc_id}/status",
        headers=hdr,
        json={"status": "active"},
    ).status_code == 200

    # Evidence, jobs, detections, tracks, damage, risk, routes, resources, audit logs, reports
    evs = test_app_client.get(f"/api/v1/incidents/{inc_id}/evidence", headers=hdr).json()
    assert len(evs) >= 1
    assert test_app_client.get(f"/api/v1/incidents/{inc_id}/jobs", headers=hdr).status_code == 200
    assert test_app_client.get(f"/api/v1/incidents/{inc_id}/detections", headers=hdr).status_code == 200
    assert test_app_client.get(f"/api/v1/incidents/{inc_id}/tracks", headers=hdr).status_code == 200
    assert test_app_client.post(f"/api/v1/incidents/{inc_id}/damage/analyze", headers=hdr).status_code == 200
    assert test_app_client.get(f"/api/v1/incidents/{inc_id}/damage", headers=hdr).status_code == 200
    assert test_app_client.get(f"/api/v1/incidents/{inc_id}/geointelligence", headers=hdr).status_code == 200
    assert test_app_client.post(f"/api/v1/incidents/{inc_id}/risk/calculate", headers=hdr).status_code == 200
    assert test_app_client.get(f"/api/v1/incidents/{inc_id}/risk", headers=hdr).status_code == 200
    assert test_app_client.post(f"/api/v1/incidents/{inc_id}/routes/assess", headers=hdr).status_code == 200
    assert test_app_client.get(f"/api/v1/incidents/{inc_id}/routes", headers=hdr).status_code == 200
    assert test_app_client.get("/api/v1/resources/inventory", headers=hdr).status_code == 200
    assert test_app_client.get(f"/api/v1/incidents/{inc_id}/audit-logs", headers=hdr).status_code == 200
    assert test_app_client.get(f"/api/v1/incidents/{inc_id}/verifications", headers=hdr).status_code == 200
    assert test_app_client.get(f"/api/v1/incidents/{inc_id}/agents/traces", headers=hdr).status_code == 200
    assert test_app_client.get("/api/v1/agents/specs", headers=hdr).status_code == 200
    assert test_app_client.get("/api/v1/auth/me", headers=hdr).status_code == 200
    assert test_app_client.get("/api/v1/auth/roles", headers=hdr).status_code == 200

    # Georeference API endpoints
    proj = test_app_client.post(
        "/api/v1/georeference/project",
        headers=hdr,
        json={"incident_id": inc_id, "pixel_x": 500, "pixel_y": 300, "gnss_lat": 29.76, "gnss_lon": -95.37, "altitude_m": 60},
    )
    assert proj.status_code == 200
    val = test_app_client.post(
        "/api/v1/georeference/validate",
        headers=hdr,
        json={"samples": [{"predicted_lat": 29.7604, "predicted_lon": -95.3698, "truth_lat": 29.76041, "truth_lon": -95.36981}]},
    )
    assert val.status_code == 200

    # Reports & media artifact retrieval
    rep = test_app_client.post(
        f"/api/v1/incidents/{inc_id}/reports",
        headers=hdr,
        json={"report_type": "incident_summary"},
    )
    assert rep.status_code == 200
    reps = test_app_client.get(f"/api/v1/incidents/{inc_id}/reports", headers=hdr).json()
    assert len(reps) >= 1
    assert test_app_client.get(f"/api/v1/incidents/{inc_id}/export/json", headers=hdr).status_code == 200


def test_resource_approval_gate_and_alert_acknowledge(test_app_client: TestClient):
    hdr = auth_headers(test_app_client)
    inc_id = "inc_demo_bayou_2026"

    recs_resp = test_app_client.post(f"/api/v1/incidents/{inc_id}/resources/recommend", headers=hdr)
    assert recs_resp.status_code == 200
    recs = recs_resp.json()
    assert len(recs) >= 1
    assert all(r["requires_human_approval"] is True for r in recs)

    assert test_app_client.get(f"/api/v1/incidents/{inc_id}/resources", headers=hdr).status_code == 200

    rec_id = recs[0]["recommendation_id"]
    approve = test_app_client.post(
        f"/api/v1/incidents/{inc_id}/verify",
        headers=hdr,
        json={
            "entity_type": "resource_recommendation",
            "entity_id": rec_id,
            "decision": "verified",
            "notes": "Commander approved deployment",
        },
    )
    assert approve.status_code == 200

    alerts = test_app_client.get(f"/api/v1/incidents/{inc_id}/alerts", headers=hdr).json()
    if alerts:
        ack = test_app_client.post(f"/api/v1/alerts/{alerts[0]['id']}/acknowledge", headers=hdr)
        assert ack.status_code == 200
        assert ack.json()["acknowledged"] is True


def test_quality_inspector_and_system_status(test_app_client: TestClient):
    hdr = auth_headers(test_app_client)
    qi = test_app_client.get("/api/v1/quality-inspector", headers=hdr)
    assert qi.status_code == 200
    assert len(qi.json()["parameters"]) == 6

    sys_resp = test_app_client.get("/api/v1/system/status", headers=hdr)
    assert sys_resp.status_code == 200
    assert sys_resp.json()["app_name"] == "RESCUEIQ"
