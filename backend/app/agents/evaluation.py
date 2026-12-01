"""ADK multi-agent evaluation harness using deterministic test fixtures."""

from __future__ import annotations

import time
from typing import Any

from sqlalchemy.orm import Session

from app.agents.orchestrator import run_incident_pipeline
from app.agents.registry import AGENT_DEFINITIONS, ToolPermissionRegistry


async def evaluate_agent_workflow(
    db: Session,
    *,
    incident_id: str,
    actor_id: str,
    actor_role: str,
) -> dict[str, Any]:
    """Evaluate multi-agent DAG execution against deterministic quality & safety criteria."""
    t0 = time.perf_counter()
    result = await run_incident_pipeline(
        incident_id=incident_id,
        actor_id=actor_id,
        actor_role=actor_role,
        include_satellite=True,
        run_live_quality=False,
    )
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    traces = result.get("traces", [])

    executed_ids = {t["agent_id"] for t in traces}
    all_11_present = set(AGENT_DEFINITIONS.keys()) == executed_ids
    failed_agents = [t["agent_id"] for t in traces if t["status"] == "failed"]

    # Verify least-privilege tool isolation explicitly
    permission_blocked = False
    try:
        ToolPermissionRegistry.assert_allowed("agent_07_risk_assessment", "yolo_detector")
    except PermissionError:
        permission_blocked = True

    return {
        "execution_id": result["execution_id"],
        "incident_id": incident_id,
        "latency_ms": elapsed_ms,
        "all_11_agents_accounted": all_11_present,
        "failed_agents": failed_agents,
        "task_completion_rate": round(
            sum(1 for t in traces if t["status"] in {"succeeded", "skipped"}) / max(1, len(traces)),
            3,
        ),
        "tool_permission_enforced": permission_blocked,
        "human_approval_gate_active": result.get("status") == "awaiting_human_approval",
        "llm_tokens_used": 0,
        "estimated_cost_usd": 0.0,
        "note": "Deterministic local evaluation fixture; LLM token usage recorded only when GEMINI_API_KEY is active.",
    }
