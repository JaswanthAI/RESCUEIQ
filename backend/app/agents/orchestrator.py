"""Dependency-aware 11-agent Google ADK Master Orchestrator for RESCUEIQ."""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.agents.registry import AGENT_DEFINITIONS, ToolPermissionRegistry
from app.config import get_settings
from app.database import SessionLocal
from app.models.db_models import (
    AgentExecution,
    EvidenceFile,
    FloodAssessment,
    Incident,
    SurvivorCandidate,
)
from app.schemas.contracts import AgentExecutionTrace, AgentStatus
from app.security.prompt_guard import wrap_untrusted_evidence_for_llm
from app.services.damage_service import assess_infrastructure_damage
from app.services.geospatial_service import run_geospatial_analysis
from app.services.incident_state import record_audit_log
from app.services.quality_inspector_service import run_quality_inspection
from app.services.report_service import generate_incident_report
from app.services.resource_service import generate_resource_recommendations
from app.services.risk_engine import calculate_deterministic_risk
from app.services.route_service import assess_candidate_rescue_routes
from app.services.satellite_service import run_satellite_flood_analysis
from app.services.vision_service import analyze_uav_evidence, summarize_survivor_intelligence

logger = logging.getLogger("rescueiq.orchestrator")


def _try_build_adk_coordinator():
    """Instantiate a Google ADK Agent descriptor when google-adk is installed."""
    try:
        from google.adk.agents import Agent as AdkAgent

        settings = get_settings()
        return AdkAgent(
            name="rescueiq_master_orchestrator",
            model=settings.gemini_model,
            description="RESCUEIQ Master Orchestrator coordinating 10 specialized disaster intelligence agents.",
            instruction=(
                "Coordinate deterministic and multimodal disaster analysis strictly along the approved DAG. "
                "Never fabricate coordinates, numerical risk scores, or confirm survival/structural safety."
            ),
        )
    except Exception:
        return None


def _persist_trace(db: Session, trace: AgentExecutionTrace) -> None:
    """Persist an auditable agent execution trace row."""
    row = AgentExecution(
        id=trace.trace_id,
        execution_id=trace.execution_id,
        incident_id=trace.incident_id,
        agent_id=trace.agent_id,
        agent_name=trace.agent_name,
        responsibility=trace.responsibility,
        status=trace.status.value,
        dependencies=trace.dependencies,
        tool_calls=trace.tool_calls,
        input_summary=trace.input_summary,
        output_summary=trace.output_summary,
        duration_ms=trace.duration_ms,
        retries=trace.retries,
        validation_failures=trace.validation_failures,
        evidence_references=trace.evidence_references,
        confidence=trace.confidence,
        started_at=trace.started_at,
        completed_at=trace.completed_at,
    )
    db.add(row)
    db.commit()


def _safe_gemini_risk_explanation(risk_payload: dict[str, Any]) -> str | None:
    """Ask Gemini to narrate deterministic risk results without modifying numerical scores."""
    settings = get_settings()
    if not settings.gemini_api_key:
        return None
    try:
        from google import genai

        client = genai.Client(api_key=settings.gemini_api_key)
        prompt = (
            "Provide a concise 2-sentence operational explanation of the deterministic disaster risk result below. "
            "Do NOT change or invent any numbers.\n"
            + wrap_untrusted_evidence_for_llm("deterministic_risk", risk_payload)
        )
        resp = client.models.generate_content(model=settings.gemini_model, contents=prompt)
        return resp.text.strip()[:450] if resp and resp.text else None
    except Exception:
        return None


class MasterOrchestrator:
    """Hierarchical DAG orchestrator executing the 11 RESCUEIQ agents with timeouts & retries."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.adk_coordinator = _try_build_adk_coordinator()

    async def _run_agent_step(
        self,
        *,
        execution_id: str,
        incident_id: str,
        agent_id: str,
        input_summary: dict[str, Any],
        evidence_refs: list[str],
        coro_factory,
        skip_reason: str | None = None,
    ) -> tuple[AgentExecutionTrace, Any]:
        spec = AGENT_DEFINITIONS[agent_id]
        started = datetime.now(UTC)
        t0 = time.perf_counter()

        if skip_reason:
            trace = AgentExecutionTrace(
                execution_id=execution_id,
                incident_id=incident_id,
                agent_id=spec.agent_id,
                agent_name=spec.agent_name,
                responsibility=spec.responsibility,
                status=AgentStatus.SKIPPED,
                dependencies=list(spec.dependencies),
                tool_calls=[],
                input_summary=input_summary,
                output_summary={"skipped_reason": skip_reason},
                duration_ms=0.0,
                evidence_references=evidence_refs,
                started_at=started,
                completed_at=datetime.now(UTC),
            )
            with SessionLocal() as db:
                _persist_trace(db, trace)
            return trace, None

        retries = 0
        max_retries = self.settings.agent_max_retries
        validation_failures: list[str] = []
        result_obj: Any = None
        tool_calls: list[dict[str, Any]] = []

        while True:
            try:
                result_obj, tool_calls = await asyncio.wait_for(
                    coro_factory(),
                    timeout=float(self.settings.agent_timeout_seconds),
                )
                break
            except Exception as exc:
                validation_failures.append(f"Attempt {retries + 1}: {exc}")
                if retries >= max_retries:
                    duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                    trace = AgentExecutionTrace(
                        execution_id=execution_id,
                        incident_id=incident_id,
                        agent_id=spec.agent_id,
                        agent_name=spec.agent_name,
                        responsibility=spec.responsibility,
                        status=AgentStatus.FAILED,
                        dependencies=list(spec.dependencies),
                        tool_calls=tool_calls,
                        input_summary=input_summary,
                        output_summary={"error": str(exc)},
                        duration_ms=duration_ms,
                        retries=retries,
                        validation_failures=validation_failures,
                        evidence_references=evidence_refs,
                        started_at=started,
                        completed_at=datetime.now(UTC),
                    )
                    with SessionLocal() as db:
                        _persist_trace(db, trace)
                    return trace, None
                retries += 1
                await asyncio.sleep(0.1)

        duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        out_summary = (
            result_obj.get("summary", {}) if isinstance(result_obj, dict) else {"status": "ok"}
        )
        conf = result_obj.get("confidence") if isinstance(result_obj, dict) else None

        trace = AgentExecutionTrace(
            execution_id=execution_id,
            incident_id=incident_id,
            agent_id=spec.agent_id,
            agent_name=spec.agent_name,
            responsibility=spec.responsibility,
            status=AgentStatus.SUCCEEDED,
            dependencies=list(spec.dependencies),
            tool_calls=tool_calls,
            input_summary=input_summary,
            output_summary=out_summary,
            duration_ms=duration_ms,
            retries=retries,
            validation_failures=validation_failures,
            evidence_references=evidence_refs,
            confidence=conf,
            started_at=started,
            completed_at=datetime.now(UTC),
        )
        with SessionLocal() as db:
            _persist_trace(db, trace)
        return trace, result_obj

    async def execute_workflow(
        self,
        *,
        incident_id: str,
        actor_id: str,
        actor_role: str,
        include_satellite: bool = True,
        run_live_quality: bool = False,
    ) -> dict[str, Any]:
        """Run the complete dependency-aware 11-agent RESCUEIQ DAG."""
        execution_id = f"exec_{uuid4().hex[:12]}"
        traces: list[AgentExecutionTrace] = []

        # AGENT 01 — MASTER ORCHESTRATOR (Evidence validation & plan construction)
        async def _agent_01():
            ToolPermissionRegistry.assert_allowed(
                "agent_01_master_orchestrator", "validate_evidence"
            )
            with SessionLocal() as db:
                incident = db.query(Incident).filter(Incident.id == incident_id).first()
                if not incident:
                    raise ValueError(f"Incident '{incident_id}' not found")
                evidences = (
                    db.query(EvidenceFile).filter(EvidenceFile.incident_id == incident_id).all()
                )
                uav_ids = [
                    e.id
                    for e in evidences
                    if e.media_type in {"uav_image", "uav_video", "thermal_image"}
                ]
                plan = {
                    "adk_coordinator_active": self.adk_coordinator is not None,
                    "uav_evidence_count": len(uav_ids),
                    "include_satellite": include_satellite,
                    "uav_evidence_ids": uav_ids,
                }
                record_audit_log(
                    db,
                    incident_id=incident_id,
                    actor_id=actor_id,
                    actor_role=actor_role,
                    action="multi_agent_workflow_started",
                    target_type="incident",
                    target_id=incident_id,
                    details={"execution_id": execution_id, **plan},
                )
                db.commit()
                return (
                    {"plan": plan, "summary": plan, "confidence": 1.0},
                    [{"tool": "validate_evidence", "uav_count": len(uav_ids)}],
                )

        t1, res1 = await self._run_agent_step(
            execution_id=execution_id,
            incident_id=incident_id,
            agent_id="agent_01_master_orchestrator",
            input_summary={"incident_id": incident_id, "include_satellite": include_satellite},
            evidence_refs=[],
            coro_factory=_agent_01,
        )
        traces.append(t1)
        if t1.status == AgentStatus.FAILED or not res1:
            return {
                "execution_id": execution_id,
                "status": "failed",
                "traces": [t.model_dump() for t in traces],
            }

        uav_evidence_ids: list[str] = res1["plan"]["uav_evidence_ids"]

        # PARALLEL STAGE: AGENT 02 (SATELLITE) & AGENT 03 (UAV VISION)
        async def _agent_02():
            ToolPermissionRegistry.assert_allowed(
                "agent_02_satellite_intelligence", "earth_engine_query"
            )
            ToolPermissionRegistry.assert_allowed(
                "agent_02_satellite_intelligence", "rasterio_water_segmentation"
            )

            def _run():
                with SessionLocal() as db:
                    return run_satellite_flood_analysis(db, incident_id=incident_id)

            sat_res = await asyncio.to_thread(_run)
            return (
                {
                    "result": sat_res,
                    "confidence": sat_res.confidence,
                    "summary": {
                        "dataset": sat_res.dataset_name,
                        "flood_area_sq_km": sat_res.estimated_flood_area_sq_km,
                        "is_demonstration_data": sat_res.is_demonstration_data,
                        "sar_preferred": sat_res.is_sar_preferred,
                    },
                },
                [{"tool": "earth_engine_query", "dataset": sat_res.dataset_name}],
            )

        async def _agent_03():
            ToolPermissionRegistry.assert_allowed("agent_03_uav_vision", "yolo_detector")
            ToolPermissionRegistry.assert_allowed("agent_03_uav_vision", "bytetrack_tracker")

            def _run():
                outputs = []
                with SessionLocal() as db:
                    for eid in uav_evidence_ids:
                        outputs.append(
                            analyze_uav_evidence(db, incident_id=incident_id, evidence_id=eid)
                        )
                return outputs

            uav_results = await asyncio.to_thread(_run)
            total_dets = sum(r.detections_count for r in uav_results)
            total_tracks = sum(r.unique_tracks_count for r in uav_results)
            return (
                {
                    "results": uav_results,
                    "confidence": 0.85 if total_dets else 0.7,
                    "summary": {
                        "files_processed": len(uav_results),
                        "detections_count": total_dets,
                        "unique_tracks_count": total_tracks,
                    },
                },
                [
                    {
                        "tool": "yolo_detector",
                        "files": len(uav_evidence_ids),
                        "detections": total_dets,
                    }
                ],
            )

        sat_task = self._run_agent_step(
            execution_id=execution_id,
            incident_id=incident_id,
            agent_id="agent_02_satellite_intelligence",
            input_summary={"incident_id": incident_id},
            evidence_refs=[],
            coro_factory=_agent_02,
            skip_reason=None if include_satellite else "Satellite analysis disabled for run",
        )
        uav_task = self._run_agent_step(
            execution_id=execution_id,
            incident_id=incident_id,
            agent_id="agent_03_uav_vision",
            input_summary={"uav_evidence_ids": uav_evidence_ids},
            evidence_refs=uav_evidence_ids,
            coro_factory=_agent_03,
            skip_reason=None if uav_evidence_ids else "No UAV image or video evidence uploaded",
        )
        (t2, _), (t3, _) = await asyncio.gather(sat_task, uav_task)
        traces.extend([t2, t3])

        # AGENT 04 — HUMAN SURVIVAL INTELLIGENCE (depends on UAV detections or existing candidates)
        async def _agent_04():
            ToolPermissionRegistry.assert_allowed(
                "agent_04_human_survival", "tracking_deduplicator"
            )

            def _run():
                with SessionLocal() as db:
                    return summarize_survivor_intelligence(db, incident_id)

            cands = await asyncio.to_thread(_run)
            isolated = sum(1 for c in cands if c.is_flood_isolated)
            return (
                {
                    "candidates": cands,
                    "confidence": 0.86 if cands else 0.75,
                    "summary": {
                        "potential_survivors": len(cands),
                        "flood_isolated": isolated,
                        "terminology": "potential survivor detected",
                    },
                },
                [{"tool": "tracking_deduplicator", "candidates": len(cands)}],
            )

        t4, _ = await self._run_agent_step(
            execution_id=execution_id,
            incident_id=incident_id,
            agent_id="agent_04_human_survival",
            input_summary={"uav_evidence_ids": uav_evidence_ids},
            evidence_refs=uav_evidence_ids,
            coro_factory=_agent_04,
            skip_reason=None
            if uav_evidence_ids
            else "No UAV detections available for survival synthesis",
        )
        traces.append(t4)

        # AGENT 05 — DAMAGE ASSESSMENT
        async def _agent_05():
            ToolPermissionRegistry.assert_allowed(
                "agent_05_damage_assessment", "aerial_damage_screening"
            )

            def _run():
                with SessionLocal() as db:
                    return assess_infrastructure_damage(db, incident_id)

            dmgs = await asyncio.to_thread(_run)
            return (
                {
                    "damages": dmgs,
                    "confidence": 0.78 if dmgs else 0.7,
                    "summary": {"damage_indicators": len(dmgs)},
                },
                [{"tool": "aerial_damage_screening", "assessments": len(dmgs)}],
            )

        t5, _ = await self._run_agent_step(
            execution_id=execution_id,
            incident_id=incident_id,
            agent_id="agent_05_damage_assessment",
            input_summary={"incident_id": incident_id},
            evidence_refs=uav_evidence_ids,
            coro_factory=_agent_05,
        )
        traces.append(t5)

        # AGENT 06 — GEOINTELLIGENCE
        async def _agent_06():
            ToolPermissionRegistry.assert_allowed(
                "agent_06_geointelligence", "geopandas_spatial_intersect"
            )

            def _run():
                with SessionLocal() as db:
                    return run_geospatial_analysis(db, incident_id)

            geo = await asyncio.to_thread(_run)
            return (
                {
                    "geo": geo,
                    "confidence": geo.confidence,
                    "summary": {
                        "projected_crs": geo.projected_crs,
                        "affected_area_sq_km": geo.affected_area_sq_km,
                        "exposed_roads": geo.exposed_roads_count,
                        "hospitals": len(geo.nearby_hospitals),
                        "shelters": len(geo.nearby_shelters),
                    },
                },
                [{"tool": "geopandas_spatial_intersect", "crs": geo.projected_crs}],
            )

        t6, res6 = await self._run_agent_step(
            execution_id=execution_id,
            incident_id=incident_id,
            agent_id="agent_06_geointelligence",
            input_summary={"incident_id": incident_id},
            evidence_refs=uav_evidence_ids,
            coro_factory=_agent_06,
        )
        traces.append(t6)
        geo_obj = res6["geo"] if res6 else None

        # AGENT 07 — DETERMINISTIC RISK ASSESSMENT
        async def _agent_07():
            ToolPermissionRegistry.assert_allowed(
                "agent_07_risk_assessment", "deterministic_risk_engine"
            )
            from app.models.db_models import DamageAssessment, ResponseResource, RiskAssessment

            def _run():
                with SessionLocal() as db:
                    surv_rows = (
                        db.query(SurvivorCandidate)
                        .filter(SurvivorCandidate.incident_id == incident_id)
                        .all()
                    )
                    dmg_rows = (
                        db.query(DamageAssessment)
                        .filter(DamageAssessment.incident_id == incident_id)
                        .all()
                    )
                    flood_rows = (
                        db.query(FloodAssessment)
                        .filter(FloodAssessment.incident_id == incident_id)
                        .all()
                    )
                    res_rows = (
                        db.query(ResponseResource)
                        .filter(ResponseResource.status == "available")
                        .all()
                    )

                    mean_conf = (
                        sum(s.confidence for s in surv_rows) / len(surv_rows) if surv_rows else 0.75
                    )
                    isolated = sum(
                        1 for s in surv_rows if s.is_flood_isolated or s.surrounded_by_water
                    )
                    major_dmg = sum(
                        1
                        for d in dmg_rows
                        if d.damage_category in {"major", "collapsed", "flood_affected"}
                    )
                    closures = sum(1 for d in dmg_rows if d.damage_category == "road_obstruction")
                    flood_area = max((f.estimated_area_sq_km for f in flood_rows), default=0.0)
                    nearest_km = (
                        geo_obj.nearby_hospitals[0]["distance_km"]
                        if geo_obj and geo_obj.nearby_hospitals
                        else None
                    )
                    avail_units = sum(r.quantity_available for r in res_rows)
                    risk_res = calculate_deterministic_risk(
                        incident_id=incident_id,
                        survivor_count=len(surv_rows),
                        mean_detection_confidence=mean_conf,
                        flood_area_sq_km=flood_area,
                        isolated_survivor_count=isolated,
                        major_or_collapsed_buildings=major_dmg,
                        road_closures_count=closures,
                        exposed_population_estimate=int(flood_area * 420),
                        nearest_facility_km=nearest_km,
                        evidence_age_hours=0.2,
                        available_resource_units=avail_units,
                        source_references=[s.id for s in surv_rows] + [f.id for f in flood_rows],
                    )
                    llm_exp = _safe_gemini_risk_explanation(
                        {
                            "score": risk_res.numerical_score,
                            "level": risk_res.risk_level.value,
                            "factors": risk_res.factor_breakdown,
                        }
                    )
                    explanation = (
                        f"{risk_res.explanation} {llm_exp}".strip()
                        if llm_exp
                        else risk_res.explanation
                    )

                    row = RiskAssessment(
                        id=risk_res.risk_id,
                        incident_id=incident_id,
                        numerical_score=risk_res.numerical_score,
                        risk_level=risk_res.risk_level.value,
                        calculation_method=risk_res.calculation_method,
                        input_evidence=risk_res.input_evidence,
                        factor_breakdown=risk_res.factor_breakdown,
                        confidence=risk_res.confidence or 0.8,
                        explanation=explanation,
                        human_verification_status="pending_verification",
                    )
                    db.add(row)
                    db.commit()
                    return risk_res

            risk_res = await asyncio.to_thread(_run)
            return (
                {
                    "risk": risk_res,
                    "confidence": risk_res.confidence,
                    "summary": {
                        "numerical_score": risk_res.numerical_score,
                        "risk_level": risk_res.risk_level.value,
                        "calculation_method": risk_res.calculation_method,
                    },
                },
                [{"tool": "deterministic_risk_engine", "score": risk_res.numerical_score}],
            )

        t7, _ = await self._run_agent_step(
            execution_id=execution_id,
            incident_id=incident_id,
            agent_id="agent_07_risk_assessment",
            input_summary={"incident_id": incident_id},
            evidence_refs=[],
            coro_factory=_agent_07,
        )
        traces.append(t7)

        # PARALLEL STAGE: AGENT 08 (ROUTE PLANNING) & AGENT 09 (RESOURCE ALLOCATION)
        async def _agent_08():
            ToolPermissionRegistry.assert_allowed(
                "agent_08_route_planning", "networkx_graph_router"
            )
            with SessionLocal() as db:
                routes = await assess_candidate_rescue_routes(db, incident_id)
            return (
                {
                    "routes": routes,
                    "confidence": 0.78,
                    "summary": {
                        "candidate_routes": len(routes),
                        "operationally_accessible": 0,
                        "requires_verification": True,
                    },
                },
                [{"tool": "networkx_graph_router", "routes_evaluated": len(routes)}],
            )

        async def _agent_09():
            ToolPermissionRegistry.assert_allowed(
                "agent_09_resource_allocation", "inventory_matcher"
            )

            def _run():
                with SessionLocal() as db:
                    return generate_resource_recommendations(db, incident_id)

            recs = await asyncio.to_thread(_run)
            return (
                {
                    "recommendations": recs,
                    "confidence": 0.84,
                    "summary": {
                        "recommendations_count": len(recs),
                        "requires_human_approval": True,
                    },
                },
                [{"tool": "inventory_matcher", "recommendations": len(recs)}],
            )

        (t8, _), (t9, _) = await asyncio.gather(
            self._run_agent_step(
                execution_id=execution_id,
                incident_id=incident_id,
                agent_id="agent_08_route_planning",
                input_summary={"incident_id": incident_id},
                evidence_refs=[],
                coro_factory=_agent_08,
            ),
            self._run_agent_step(
                execution_id=execution_id,
                incident_id=incident_id,
                agent_id="agent_09_resource_allocation",
                input_summary={"incident_id": incident_id},
                evidence_refs=[],
                coro_factory=_agent_09,
            ),
        )
        traces.extend([t8, t9])

        # AGENT 10 — REPORT GENERATION
        async def _agent_10():
            ToolPermissionRegistry.assert_allowed(
                "agent_10_report_generation", "reportlab_pdf_builder"
            )

            def _run():
                with SessionLocal() as db:
                    return generate_incident_report(db, incident_id=incident_id)

            rep = await asyncio.to_thread(_run)
            return (
                {
                    "report": rep,
                    "confidence": 0.95,
                    "summary": {
                        "report_id": rep.report_id,
                        "pdf_generated": bool(rep.pdf_path),
                        "geojson_generated": bool(rep.geojson_path),
                        "csv_generated": bool(rep.csv_path),
                    },
                },
                [{"tool": "reportlab_pdf_builder", "report_id": rep.report_id}],
            )

        t10, res10 = await self._run_agent_step(
            execution_id=execution_id,
            incident_id=incident_id,
            agent_id="agent_10_report_generation",
            input_summary={"incident_id": incident_id},
            evidence_refs=[],
            coro_factory=_agent_10,
        )
        traces.append(t10)

        # AGENT 11 — QUALITY INSPECTOR
        async def _agent_11():
            ToolPermissionRegistry.assert_allowed(
                "agent_11_quality_inspector", "engineering_audit_reader"
            )
            audit = await asyncio.to_thread(run_quality_inspection, run_live_quality)
            return (
                {
                    "audit": audit,
                    "confidence": 1.0,
                    "summary": {
                        "parameters_checked": len(audit["parameters"]),
                        "execute_live": run_live_quality,
                    },
                },
                [{"tool": "engineering_audit_reader", "execute_live": run_live_quality}],
            )

        t11, _ = await self._run_agent_step(
            execution_id=execution_id,
            incident_id=incident_id,
            agent_id="agent_11_quality_inspector",
            input_summary={"execute_live": run_live_quality},
            evidence_refs=[],
            coro_factory=_agent_11,
        )
        traces.append(t11)

        with SessionLocal() as db:
            record_audit_log(
                db,
                incident_id=incident_id,
                actor_id=actor_id,
                actor_role=actor_role,
                action="multi_agent_workflow_completed_awaiting_approval",
                target_type="incident",
                target_id=incident_id,
                details={"execution_id": execution_id, "agents_executed": len(traces)},
            )
            db.commit()

        return {
            "execution_id": execution_id,
            "incident_id": incident_id,
            "status": "awaiting_human_approval",
            "report_id": res10["report"].report_id if res10 and "report" in res10 else None,
            "traces": [t.model_dump() for t in traces],
        }


async def run_incident_pipeline(
    *,
    incident_id: str,
    actor_id: str,
    actor_role: str,
    include_satellite: bool = True,
    run_live_quality: bool = False,
) -> dict[str, Any]:
    """Convenience entrypoint to invoke MasterOrchestrator."""
    orchestrator = MasterOrchestrator()
    return await orchestrator.execute_workflow(
        incident_id=incident_id,
        actor_id=actor_id,
        actor_role=actor_role,
        include_satellite=include_satellite,
        run_live_quality=run_live_quality,
    )
