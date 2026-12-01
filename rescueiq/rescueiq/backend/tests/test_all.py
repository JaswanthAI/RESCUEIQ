import asyncio

import pytest
from fastapi.testclient import TestClient

from app.agents.base import AgentSpec, Ctx, run_agent
from app.agents.impl import build_specs
from app.agents.orchestrator import analyze, validate_graph
from app.detection import suppress_duplicates
from app.geo import area_km2, flood_exposure_fraction
from app.georef import (
    Camera,
    Pose,
    haversine_m,
    pixel_to_ground,
    positional_error_stats,
)
from app.main import app
from app.risk import assess
from app.schemas import RiskInputs, RiskLevel
from app.state import Store

H = {"X-API-Key": "dev-operator"}
c = TestClient(app)

# ---- risk
def test_risk_deterministic_and_levels():
    i = RiskInputs(survivor_detections=10, mean_detection_confidence=1, flood_exposure=1, isolation_indicators=5,
                   damaged_buildings=20, road_accessibility=0, population_exposed=5000,
                   distance_to_facility_km=50, evidence_age_hours=0, resources_available=0)
    a, b = assess("x", i), assess("x", i)
    assert a.score == b.score == 100.0 and a.level == RiskLevel.CRITICAL
    assert assess("x", RiskInputs()).level == RiskLevel.LOW

def test_risk_missing_inputs_flagged_not_invented():
    r = assess("x", RiskInputs(survivor_detections=2, mean_detection_confidence=.9))
    assert "flood_exposure" in r.missing_inputs and r.warnings

# ---- georef
def test_nadir_center_pixel_is_directly_below():
    cam = Camera(1000, 1000, 500, 500); pose = Pose(13.0, 80.0, 100, 0, -90, 0)
    g = pixel_to_ground(cam, pose, 500, 500)
    assert haversine_m(g["lat"], g["lon"], 13.0, 80.0) < 0.01 and abs(g["range_m"] - 100) < 1e-6

def test_nadir_offset_pixel_distance_and_direction():
    cam = Camera(1000, 1000, 500, 500); pose = Pose(13.0, 80.0, 100, 0, -90, 0)  # heading north
    g = pixel_to_ground(cam, pose, 600, 500)   # 100px right => 10 m east at 100 m altitude
    assert abs(haversine_m(13.0, 80.0, g["lat"], g["lon"]) - 10) < 0.05 and g["lon"] > 80.0
    g2 = pixel_to_ground(cam, pose, 500, 400)  # up in image => north
    assert g2["lat"] > 13.0

def test_horizon_ray_returns_none():
    assert pixel_to_ground(Camera(1000, 1000, 500, 500), Pose(13, 80, 100, 0, 0, 0), 500, 500) is None

def test_error_stats_empty_is_not_claimed():
    s = positional_error_stats([]); assert s["mean_m"] is None and s["meets_10m_target"] is None

# ---- geo
SQ = {"type": "Polygon", "coordinates": [[[80, 13], [80.01, 13], [80.01, 13.01], [80, 13.01], [80, 13]]]}
def test_area_projected():
    assert 1.1 < area_km2(SQ) < 1.3     # ~1.08 km x 1.11 km
def test_exposure():
    assert flood_exposure_fraction([(80.005, 13.005), (81, 14)], SQ) == 0.5
    assert flood_exposure_fraction([], SQ) is None

def test_dedupe():
    d = suppress_duplicates([{"bbox": (0, 0, 10, 10), "confidence": .9}, {"bbox": (1, 1, 10, 10), "confidence": .5},
                             {"bbox": (50, 50, 60, 60), "confidence": .4}])
    assert len(d) == 2

# ---- orchestration
def test_graph_valid_and_cycle_rejected():
    validate_graph(build_specs())
    with pytest.raises(ValueError):
        validate_graph([AgentSpec("a", "", ["b"]), AgentSpec("b", "", ["a"])])

def test_tool_permission_enforced():
    async def fn(ctx: Ctx): ctx.tool("risk_engine"); return {}
    out, tr = asyncio.run(run_agent(AgentSpec("x", "", fn=fn), "i", {}, None, {"risk_engine": 1}))
    assert tr.status == "failed" and "may not call" in tr.error

def test_empty_incident_skips_everything():
    s = Store(); inc = s.create_incident("t", "flood", "test")
    r = asyncio.run(analyze(inc.id, s))
    assert set(r["status"].values()) == {"skipped"}

# ---- API end-to-end
def test_auth_and_e2e():
    assert c.get("/api/v1/incidents").status_code == 401
    assert c.post("/api/v1/incidents", json={"name": "x"}, headers={"X-API-Key": "dev-viewer"}).status_code == 403
    iid = c.post("/api/v1/incidents", json={"name": "Flood A"}, headers=H).json()["id"]
    for i in range(3):
        r = c.post(f"/api/v1/incidents/{iid}/detections", headers=H, json={
            "source_file": "v.mp4", "bbox_xyxy": [i * 100, 0, i * 100 + 20, 40], "confidence": .8,
            "lat": 13.0, "lon": 80.0, "context": {"surrounded_by_water": True}})
        assert r.status_code == 201 and r.json()["verification"] == "unverified"
    res = c.post(f"/api/v1/incidents/{iid}/analyze", headers=H).json()
    assert res["status"]["risk"] == "ok" and res["status"]["route"] == "skipped"
    assert res["human_approval_required"] and "Potential survivor" in res["results"]["survivor"]["statement"]
    gj = c.get(f"/api/v1/incidents/{iid}/export.geojson", headers=H).json()
    assert len(gj['features']) == 3 and gj['features'][0]['properties']['label'] == 'potential survivor detection'
    did = c.get(f"/api/v1/incidents/{iid}/detections", headers=H).json()[0]["id"]
    assert c.post(f"/api/v1/detections/{did}/verify", headers=H, json={"decision": "verified"}).status_code == 200
    assert c.post(f"/api/v1/detections/{did}/verify", headers=H, json={"decision": "rejected"}).status_code == 409
    assert c.get("/api/v1/audit", headers={"X-API-Key": "dev-admin"}).status_code == 200

def test_upload_rejects_bad_signature_and_accepts_png(tmp_path, monkeypatch):
    from app import uploads
    monkeypatch.setattr(uploads, "UPLOAD_DIR", str(tmp_path))
    iid = c.post("/api/v1/incidents", json={"name": "u"}, headers=H).json()["id"]
    bad = c.post(f"/api/v1/incidents/{iid}/evidence", headers=H, files={"file": ("a.png", b"MZ\x90\x00notpng")})
    assert bad.status_code == 422
    ok = c.post(f"/api/v1/incidents/{iid}/evidence", headers=H,
                files={"file": ("a.png", b"\x89PNG\r\n\x1a\n" + b"0" * 50)})
    assert ok.status_code == 201 and len(ok.json()["sha256"]) == 64

def test_csv_formula_injection_guard():
    from app.main import _safe_cell
    assert _safe_cell("=cmd()").startswith("'")
