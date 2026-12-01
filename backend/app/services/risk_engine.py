"""Deterministic multi-factor disaster risk calculation engine.

All numerical risk scores are computed deterministically by code. LLMs may
provide narrative explanation of the computed factors but must never alter the score.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.schemas.contracts import RiskAssessmentResult, RiskLevel, ValidationStatus


@dataclass(frozen=True)
class RiskThresholds:
    """Configurable risk level boundaries."""

    critical_min: float = 75.0
    high_min: float = 50.0
    moderate_min: float = 25.0


def classify_risk_level(score: float, thresholds: RiskThresholds | None = None) -> RiskLevel:
    t = thresholds or RiskThresholds()
    if score >= t.critical_min:
        return RiskLevel.CRITICAL
    if score >= t.high_min:
        return RiskLevel.HIGH
    if score >= t.moderate_min:
        return RiskLevel.MODERATE
    return RiskLevel.LOW


def calculate_deterministic_risk(
    *,
    incident_id: str,
    survivor_count: int,
    mean_detection_confidence: float,
    flood_area_sq_km: float,
    isolated_survivor_count: int,
    major_or_collapsed_buildings: int,
    road_closures_count: int,
    exposed_population_estimate: int,
    nearest_facility_km: float | None,
    evidence_age_hours: float,
    available_resource_units: int,
    source_references: list[str] | None = None,
    thresholds: RiskThresholds | None = None,
) -> RiskAssessmentResult:
    """Calculate transparent, deterministic disaster risk score in [0, 100]."""
    # Factor 1: Potential survivor presence & confidence (max 28 pts)
    survivor_pts = min(28.0, survivor_count * 4.5 * max(0.35, min(1.0, mean_detection_confidence)))

    # Factor 2: Flood isolation severity (max 20 pts)
    isolation_pts = min(20.0, isolated_survivor_count * 5.0 + min(8.0, flood_area_sq_km * 0.4))

    # Factor 3: Building & infrastructure damage (max 16 pts)
    damage_pts = min(16.0, major_or_collapsed_buildings * 2.5)

    # Factor 4: Road accessibility & facility distance (max 14 pts)
    dist_penalty = min(7.0, (nearest_facility_km or 15.0) * 0.35)
    closure_penalty = min(7.0, road_closures_count * 2.0)
    accessibility_pts = dist_penalty + closure_penalty

    # Factor 5: Population exposure (max 10 pts)
    pop_pts = min(10.0, exposed_population_estimate / 500.0)

    # Factor 6: Evidence staleness / urgency (max 6 pts)
    freshness_pts = min(6.0, max(0.0, evidence_age_hours * 0.25))

    # Factor 7: Resource shortfall vs demand (max 6 pts)
    demand = max(1, survivor_count + major_or_collapsed_buildings)
    shortfall_ratio = max(0.0, (demand - available_resource_units) / demand)
    resource_pts = round(6.0 * shortfall_ratio, 2)

    factor_breakdown = {
        "potential_survivor_evidence": round(survivor_pts, 2),
        "flood_exposure_and_isolation": round(isolation_pts, 2),
        "structural_damage_indicators": round(damage_pts, 2),
        "access_and_facility_distance": round(accessibility_pts, 2),
        "population_exposure": round(pop_pts, 2),
        "evidence_age_risk": round(freshness_pts, 2),
        "resource_shortfall": round(resource_pts, 2),
    }

    total_score = round(min(100.0, max(0.0, sum(factor_breakdown.values()))), 2)
    level = classify_risk_level(total_score, thresholds)

    # Confidence reflects completeness and freshness of evidence
    freshness_conf = max(0.3, 1.0 - min(0.6, evidence_age_hours / 48.0))
    det_conf = mean_detection_confidence if survivor_count > 0 else 0.75
    overall_conf = round(max(0.25, min(0.98, 0.5 * freshness_conf + 0.5 * det_conf)), 3)

    input_evidence: dict[str, Any] = {
        "survivor_candidates_count": survivor_count,
        "mean_detection_confidence": round(mean_detection_confidence, 3),
        "flood_area_sq_km": round(flood_area_sq_km, 3),
        "isolated_survivor_count": isolated_survivor_count,
        "major_or_collapsed_buildings": major_or_collapsed_buildings,
        "road_closures_count": road_closures_count,
        "exposed_population_estimate": exposed_population_estimate,
        "nearest_facility_km": nearest_facility_km,
        "evidence_age_hours": round(evidence_age_hours, 2),
        "available_resource_units": available_resource_units,
    }

    top_factors = sorted(factor_breakdown.items(), key=lambda kv: kv[1], reverse=True)[:3]
    top_summary = ", ".join(f"{k}={v}" for k, v in top_factors)
    explanation = (
        f"Deterministic score {total_score}/100 ({level.value}) computed via weighted multi-factor formula. "
        f"Primary drivers: {top_summary}. Pending authorised human verification before operational deployment."
    )

    warnings: list[str] = []
    if nearest_facility_km is None:
        warnings.append(
            "Nearest facility distance unavailable; conservative 15 km penalty applied."
        )
    if survivor_count > 0:
        warnings.append(
            "Potential survivor detections require human verification prior to dispatch."
        )

    return RiskAssessmentResult(
        incident_id=incident_id,
        agent_id="agent_07_risk_assessment",
        source_references=source_references or [],
        processing_method="deterministic_weighted_multifactor_v1",
        model_version="rescueiq-risk-engine-1.0",
        confidence=overall_conf,
        validation_status=ValidationStatus.VALID if not warnings else ValidationStatus.PARTIAL,
        warnings=warnings,
        numerical_score=total_score,
        risk_level=level,
        input_evidence=input_evidence,
        factor_breakdown=factor_breakdown,
        explanation=explanation,
    )
