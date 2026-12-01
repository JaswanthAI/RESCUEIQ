"""Deterministic, transparent risk engine. No LLM is involved in the score."""
from __future__ import annotations

import uuid

from .schemas import RiskAssessmentResult, RiskInputs, RiskLevel

METHOD = "weighted-linear-v1"
WEIGHTS = {  # sum = 1.0, configurable
    "survivor_evidence": 0.30, "flood_exposure": 0.15, "isolation": 0.15,
    "building_damage": 0.10, "road_inaccessibility": 0.10, "population": 0.05,
    "facility_distance": 0.05, "evidence_freshness": 0.05, "resource_shortfall": 0.05,
}
THRESHOLDS = [(75, RiskLevel.CRITICAL), (50, RiskLevel.HIGH), (25, RiskLevel.MODERATE)]

def _clip(x: float) -> float:
    return max(0.0, min(1.0, x))

def components(i: RiskInputs) -> tuple[dict[str, float], list[str]]:
    missing: list[str] = []
    c: dict[str, float] = {}
    conf = i.mean_detection_confidence if i.mean_detection_confidence is not None else 0.0
    c["survivor_evidence"] = _clip(min(i.survivor_detections, 10) / 10) * conf if i.survivor_detections else 0.0
    def opt(name, val, fn):
        if val is None:
            missing.append(name); c[name] = 0.0
        else:
            c[name] = _clip(fn(val))
    opt("flood_exposure", i.flood_exposure, lambda v: v)
    c["isolation"] = _clip(min(i.isolation_indicators, 5) / 5)
    opt("building_damage", i.damaged_buildings, lambda v: min(v, 20) / 20)
    opt("road_inaccessibility", i.road_accessibility, lambda v: 1 - v)
    opt("population", i.population_exposed, lambda v: min(v, 5000) / 5000)
    opt("facility_distance", i.distance_to_facility_km, lambda v: min(v, 50) / 50)
    opt("evidence_freshness", i.evidence_age_hours, lambda v: 1 - min(v, 72) / 72)  # fresher = higher urgency
    opt("resource_shortfall", i.resources_available, lambda v: 1 - min(v, 10) / 10)
    return c, missing

def assess(incident_id: str, inputs: RiskInputs, agent_id: str = "risk_assessment",
           execution_id: str | None = None, source_refs: list[str] | None = None) -> RiskAssessmentResult:
    comps, missing = components(inputs)
    score = round(100 * sum(WEIGHTS[k] * v for k, v in comps.items()), 2)
    level = next((lv for t, lv in THRESHOLDS if score >= t), RiskLevel.LOW)
    top = sorted(comps.items(), key=lambda kv: WEIGHTS[kv[0]] * kv[1], reverse=True)[:3]
    expl = (f"Score {score}/100 ({level.value}) via {METHOD}. Largest contributors: "
            + ", ".join(f"{k}={v:.2f}" for k, v in top)
            + ". Missing inputs are scored 0 (not assumed): " + (", ".join(missing) or "none")
            + ". Unverified evidence; human verification required.")
    warns = [f"missing input: {m}" for m in missing]
    return RiskAssessmentResult(
        incident_id=incident_id, agent_id=agent_id, execution_id=execution_id or uuid.uuid4().hex,
        source_refs=source_refs or [], processing_method=METHOD, confidence=inputs.mean_detection_confidence,
        warnings=warns, score=score, level=level, method=METHOD, inputs=inputs,
        components=comps, explanation=expl, missing_inputs=missing)
