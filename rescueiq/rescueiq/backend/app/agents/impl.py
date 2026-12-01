"""Deterministic agent implementations. Each is a pure function over upstream results + tools.
Gemini/ADK enrichment is layered on top in adk_adapter.py and NEVER alters numeric outputs."""
from __future__ import annotations

from .. import risk as risk_engine
from ..schemas import RiskInputs, Verification
from .base import AgentSpec, Ctx, Skip


def _dets(ctx: Ctx):
    return [d for d in ctx.store.detections.values() if d.incident_id == ctx.incident_id]

async def validate_evidence(ctx: Ctx):
    ev = [e for e in ctx.store.evidence.values() if e.incident_id == ctx.incident_id]
    dets = _dets(ctx)
    if not ev and not dets:
        raise Skip("no evidence or detections for incident")
    return {"evidence_count": len(ev), "detection_count": len(dets),
            "has_video": any(e.kind == "video" for e in ev), "has_satellite": any(e.kind == "satellite" for e in ev),
            "has_flood_geojson": any(e.kind == "geojson" for e in ev)}

async def satellite(ctx: Ctx):
    if not ctx.upstream["validate_evidence"]["has_satellite"]:
        raise Skip("no satellite evidence; Earth Engine query not executed (credentials/AOI required)")
    return {"status": "evidence_present", "note": "Run services/earth_engine.py with credentials for flood extent."}

async def uav_vision(ctx: Ctx):
    n = ctx.upstream["validate_evidence"]["detection_count"]
    if n == 0:
        raise Skip("no person detections ingested")
    return {"detections": n}

async def survivor(ctx: Ctx):
    from ..detection import suppress_duplicates
    ds = _dets(ctx)
    ctx.tool("dedupe")
    uniq = suppress_duplicates([{"bbox": d.bbox_xyxy, "confidence": d.confidence, "id": d.id}
                                for d in ds if d.verification != Verification.REJECTED])
    isolated = sum(1 for d in ds if d.context.get("surrounded_by_water") or d.context.get("rooftop"))
    return {"potential_survivor_candidates": len(uniq),
            "mean_confidence": (sum(u["confidence"] for u in uniq) / len(uniq)) if uniq else None,
            "isolation_indicators": isolated,
            "statement": "Potential survivor detections only; not confirmed. Human verification required."}

async def damage(ctx: Ctx):
    raise Skip("no pre/post imagery damage model output available")

async def geo(ctx: Ctx):
    ds = [d for d in _dets(ctx) if d.lat is not None and d.lon is not None]
    out = {"georeferenced": len(ds), "total": len(_dets(ctx)), "flood_exposure": None}
    flood = next((e.metadata.get("geometry") for e in ctx.store.evidence.values()
                  if e.incident_id == ctx.incident_id and e.kind == "geojson" and e.metadata.get("geometry")), None)
    if flood and ds:
        from ..geo import flood_exposure_fraction
        out["flood_exposure"] = flood_exposure_fraction([(d.lon, d.lat) for d in ds], flood)
    return out

async def risk(ctx: Ctx):
    s, g = ctx.upstream["survivor"], ctx.upstream["geo"]
    inputs = RiskInputs(survivor_detections=s["potential_survivor_candidates"],
                        mean_detection_confidence=s["mean_confidence"],
                        flood_exposure=g["flood_exposure"], isolation_indicators=s["isolation_indicators"])
    ctx.tool("risk_engine")
    r = risk_engine.assess(ctx.incident_id, inputs, execution_id=ctx.execution_id)
    return r.model_dump(mode="json")

async def route(ctx: Ctx):
    raise Skip("Google Routes API key + verified road/hazard data required; routes are never auto-classified safe")

async def resources(ctx: Ctx):
    r = ctx.upstream["risk"]
    return {"recommendation": f"Prioritise verification of {ctx.upstream['survivor']['potential_survivor_candidates']} "
                              f"candidate(s); risk level {r['level']}.",
            "requires_human_approval": True, "approved": False}

async def report(ctx: Ctx):
    parts = {k: v for k, v in ctx.upstream.items() if k != "validate_evidence"}
    return {"incident_id": ctx.incident_id, "sections": parts, "approval_required": True, "approved": False,
            "warnings": ["All outputs unverified until an authorised operator approves."]}

def build_specs() -> list[AgentSpec]:
    S = AgentSpec
    return [
        S("validate_evidence", "Identify available evidence and prerequisites", [], set(), fn=validate_evidence),
        S("satellite", "Agent 02 Satellite Intelligence", ["validate_evidence"], {"earth_engine"}, fn=satellite),
        S("uav_vision", "Agent 03 UAV Vision", ["validate_evidence"], {"yolo"}, fn=uav_vision),
        S("survivor", "Agent 04 Human Survival Intelligence", ["uav_vision"], {"dedupe"}, fn=survivor),
        S("damage", "Agent 05 Damage Assessment", ["uav_vision", "satellite"], set(), fn=damage),
        S("geo", "Agent 06 Geointelligence", ["survivor"], {"postgis"}, fn=geo),
        S("risk", "Agent 07 Risk Assessment (deterministic)", ["geo", "survivor"], {"risk_engine"}, fn=risk),
        S("route", "Agent 08 Route Planning", ["risk"], {"routes_api"}, fn=route),
        S("resources", "Agent 09 Resource Allocation", ["risk"], set(), fn=resources),
        S("report", "Agent 10 Report Generation", ["risk", "resources"], set(), fn=report),
    ]
