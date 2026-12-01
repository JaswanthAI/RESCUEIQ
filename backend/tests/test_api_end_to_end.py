"""End-to-end API, CV video pipeline, 11-agent ADK orchestration, and export tests."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.services.demo_seed import create_synthetic_uav_clip
from tests.conftest import auth_headers


def test_end_to_end_disaster_pipeline(test_app_client: TestClient, tmp_path: Path):
    hdr = auth_headers(test_app_client)

    # 1. Create a fresh incident
    inc_resp = test_app_client.post(
        "/api/v1/incidents",
        headers=hdr,
        json={
            "title": "Test Bayou Flash Flood",
            "disaster_type": "urban_flood",
            "description": "End-to-end integration test incident",
            "severity": "Critical",
            "center_lat": 29.7604,
            "center_lon": -95.3698,
            "is_demonstration": True,
        },
    )
    assert inc_resp.status_code == 201, inc_resp.text
    inc_id = inc_resp.json()["id"]

    # 2. Upload synthetic UAV MP4 clip with GNSS & IMU orientation metadata
    clip = create_synthetic_uav_clip(tmp_path / "uav_test.mp4", frames=6)
    with clip.open("rb") as fh:
        up_resp = test_app_client.post(
            f"/api/v1/incidents/{inc_id}/evidence",
            headers=hdr,
            files={"file": ("uav_test.mp4", fh, "video/mp4")},
            data={
                "gnss_lat": "29.7604",
                "gnss_lon": "-95.3698",
                "altitude_m": "60.0",
                "camera_roll_deg": "0.5",
                "camera_pitch_deg": "-87.0",
                "camera_yaw_deg": "10.0",
                "is_demonstration": "true",
                "process_sync": "true",
            },
        )
    assert up_resp.status_code == 201, up_resp.text
    up_data = up_resp.json()
    assert up_data["job"]["status"] == "completed"
    assert up_data["evidence"]["processed_path"] is not None
    assert Path(up_data["evidence"]["processed_path"]).exists()

    # 3. Verify Human Survival Detection terminology & pending verification
    surv_resp = test_app_client.get(f"/api/v1/incidents/{inc_id}/survivors", headers=hdr)
    assert surv_resp.status_code == 200
    survivors = surv_resp.json()
    assert len(survivors) >= 1
    assert all(s["terminology_label"] == "potential survivor detected" for s in survivors)
    assert all(s["verification_status"] == "pending_verification" for s in survivors)

    # 4. Run full 11-agent ADK workflow
    wf_resp = test_app_client.post(
        f"/api/v1/incidents/{inc_id}/agents/run",
        headers=hdr,
        json={"include_satellite": True, "run_live_quality": False},
    )
    assert wf_resp.status_code == 200, wf_resp.text
    wf = wf_resp.json()
    assert wf["status"] == "awaiting_human_approval"
    assert len(wf["traces"]) == 11

    # 5. Verify route safety invariant: routes never auto-mark operationally_accessible
    routes_resp = test_app_client.get(f"/api/v1/incidents/{inc_id}/routes", headers=hdr)
    assert routes_resp.status_code == 200
    routes = routes_resp.json()
    assert len(routes) >= 1
    assert all(r["operationally_accessible"] is False for r in routes)

    # 6. Refresh survivor candidates after full workflow & apply human verification gate
    survivors_after = test_app_client.get(f"/api/v1/incidents/{inc_id}/survivors", headers=hdr).json()
    assert len(survivors_after) >= 1
    ver_resp = test_app_client.post(
        f"/api/v1/incidents/{inc_id}/verify",
        headers=hdr,
        json={
            "entity_type": "survivor_candidate",
            "entity_id": survivors_after[0]["id"],
            "decision": "verified",
            "notes": "Confirmed visual person detection on rooftop",
        },
    )
    assert ver_resp.status_code == 200, ver_resp.text
    assert ver_resp.json()["decision"] == "verified"

    # 7. Exports: GeoJSON, CSV, JSON, PDF
    geojson_resp = test_app_client.get(f"/api/v1/incidents/{inc_id}/export/geojson", headers=hdr)
    assert geojson_resp.status_code == 200
    gj = json.loads(geojson_resp.text)
    assert gj["type"] == "FeatureCollection"
    assert len(gj["features"]) >= 1

    csv_resp = test_app_client.get(f"/api/v1/incidents/{inc_id}/export/csv", headers=hdr)
    assert csv_resp.status_code == 200
    assert "survivor_candidate" in csv_resp.text

    pdf_resp = test_app_client.get(f"/api/v1/incidents/{inc_id}/export/pdf", headers=hdr)
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF")

    # 8. ADK Evaluation harness
    eval_resp = test_app_client.post(f"/api/v1/incidents/{inc_id}/agents/evaluate", headers=hdr)
    assert eval_resp.status_code == 200
    ev_data = eval_resp.json()
    assert ev_data["all_11_agents_accounted"] is True
    assert ev_data["tool_permission_enforced"] is True

    # 9. Overview reflects real counts
    ov_resp = test_app_client.get("/api/v1/overview", headers=hdr)
    assert ov_resp.status_code == 200
    assert ov_resp.json()["potential_survivors_count"] >= 1
