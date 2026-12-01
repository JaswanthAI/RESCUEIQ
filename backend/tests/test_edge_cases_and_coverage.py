"""Edge-case and branch coverage tests for damage, georef, routes, ingestion, WS, and orchestrator."""

from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np
from fastapi.testclient import TestClient

from app.services.georeferencing_service import evaluate_ground_truth_accuracy, project_pixel_to_ground
from app.services.ingestion_service import _dms_to_decimal
from app.services.quality_inspector_service import _run_tool
from app.services.route_service import _decode_polyline
from tests.conftest import auth_headers


def test_georef_edge_branches():
    # Low altitude AGL fallback
    low = project_pixel_to_ground(
        incident_id="inc_1",
        pixel_x=100,
        pixel_y=100,
        image_width=640,
        image_height=480,
        gnss_lat=29.76,
        gnss_lon=-95.37,
        altitude_m=0.5,
    )
    assert low.is_approximate is True
    assert low.coordinate_source == "gnss_nadir_approximate"

    # Horizon-pointing camera ray clamp (pitch=0 horizon)
    horiz = project_pixel_to_ground(
        incident_id="inc_1",
        pixel_x=320,
        pixel_y=10,
        image_width=640,
        image_height=480,
        gnss_lat=29.76,
        gnss_lon=-95.37,
        altitude_m=60.0,
        roll_deg=0.0,
        pitch_deg=15.0,
        yaw_deg=0.0,
    )
    assert horiz.is_approximate is True

    # Empty ground-truth sample set
    empty_gt = evaluate_ground_truth_accuracy([])
    assert empty_gt["sample_count"] == 0
    assert empty_gt["mean_error_m"] is None


def test_polyline_decoder_and_dms_helper():
    pts = _decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@")
    assert len(pts) == 3
    assert abs(pts[0][1] - 38.5) < 0.01

    assert _dms_to_decimal((29, 45, 36), "N") == 29.76
    assert _dms_to_decimal((95, 22, 12), "W") == -95.37
    assert _dms_to_decimal("bad", "N") is None


def test_damage_image_sectors_route_verification_and_ws(test_app_client: TestClient, tmp_path: Path):
    hdr = auth_headers(test_app_client)
    inc_id = "inc_demo_bayou_2026"

    # Upload an RGB PNG with dense edges (NE/SW) + floodwater (NW) to exercise damage branches
    img = np.zeros((320, 320, 3), dtype=np.uint8)
    img[0:160, 0:160] = (140, 100, 40)  # water-like HSV
    for y in range(10, 150, 8):
        cv2.line(img, (10, y), (150, y), (250, 250, 250), 2)
        cv2.line(img, (170, y), (310, y + 10), (255, 255, 255), 2)
    for y in range(170, 310, 6):
        cv2.line(img, (10, y), (150, y), (255, 255, 255), 2)
        cv2.line(img, (y, 170), (y, 310), (255, 255, 255), 2)
    img_path = tmp_path / "damage_scene.png"
    cv2.imwrite(str(img_path), img)

    with img_path.open("rb") as fh:
        up = test_app_client.post(
            f"/api/v1/incidents/{inc_id}/evidence",
            headers=hdr,
            files={"file": ("damage_scene.png", fh, "image/png")},
            data={"gnss_lat": "29.7604", "gnss_lon": "-95.3698", "altitude_m": "65", "process_sync": "true"},
        )
    assert up.status_code == 201

    dmg = test_app_client.post(f"/api/v1/incidents/{inc_id}/damage/analyze", headers=hdr)
    assert dmg.status_code == 200
    assert len(dmg.json()) >= 1

    # Verify media file serving for thumbnail
    thumb_path = dmg.json()[0].get("evidence_thumbnail_path")
    if thumb_path:
        tname = Path(thumb_path).name
        media_resp = test_app_client.get(f"/api/v1/media/thumbnails/{tname}", headers=hdr)
        assert media_resp.status_code == 200

    # Run orchestrator with include_satellite=False to cover skip branch
    wf_skip = test_app_client.post(
        f"/api/v1/incidents/{inc_id}/agents/run",
        headers=hdr,
        json={"include_satellite": False, "run_live_quality": False},
    )
    assert wf_skip.status_code == 200
    sat_trace = next(t for t in wf_skip.json()["traces"] if t["agent_id"] == "agent_02_satellite_intelligence")
    assert sat_trace["status"] == "skipped"

    # Verify a route with verification gate
    routes = test_app_client.get(f"/api/v1/incidents/{inc_id}/routes", headers=hdr).json()
    if routes:
        r_ver = test_app_client.post(
            f"/api/v1/incidents/{inc_id}/verify",
            headers=hdr,
            json={
                "entity_type": "route_assessment",
                "entity_id": routes[0]["id"],
                "decision": "verified",
                "notes": "Route checked",
            },
        )
        assert r_ver.status_code == 200

    # WebSocket connection smoke check
    with test_app_client.websocket_connect("/ws/events") as ws:
        ws.send_text("ping")


def test_quality_tool_runner():
    res = _run_tool([sys.executable, "--version"], Path.cwd(), timeout=10)
    assert res["executed"] is True
    assert res["returncode"] == 0
    missing = _run_tool(["nonexistent_binary_xyz_123"], Path.cwd(), timeout=5)
    assert missing["executed"] is False
