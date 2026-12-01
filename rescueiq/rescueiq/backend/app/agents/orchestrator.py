"""Agent 01 Master Orchestrator: explicit DAG, parallel levels, skip propagation, idempotency."""
from __future__ import annotations

import asyncio
import hashlib
import json

from ..tools import TOOLS
from .base import AgentSpec, run_agent
from .impl import build_specs


def _levels(specs: list[AgentSpec]) -> list[list[AgentSpec]]:
    done, remaining, out = set(), {s.id: s for s in specs}, []
    while remaining:
        lvl = [s for s in remaining.values() if set(s.depends_on) <= done]
        if not lvl:
            raise ValueError("cycle or missing dependency in workflow graph")
        out.append(lvl); done |= {s.id for s in lvl}
        for s in lvl: remaining.pop(s.id)
    return out

def validate_graph(specs): _levels(specs)

async def analyze(incident_id: str, store, specs: list[AgentSpec] | None = None) -> dict:
    specs = specs or build_specs()
    fp = hashlib.sha256(json.dumps({
        "d": sorted((d.id, d.verification.value) for d in store.detections.values() if d.incident_id == incident_id),
        "e": sorted(e.id for e in store.evidence.values() if e.incident_id == incident_id)}).encode()).hexdigest()
    key = f"{incident_id}:{fp}"
    if key in store.idempotency:
        return store.idempotency[key]
    results: dict[str, dict] = {}; status: dict[str, str] = {}; traces = []
    for level in _levels(specs):
        async def one(s: AgentSpec):
            bad = [d for d in s.depends_on if status.get(d) != "ok"]
            if bad:
                from ..schemas import AgentExecutionTrace, utcnow
                return s, None, AgentExecutionTrace(execution_id="-", agent_id=s.id, status="skipped",
                        started_at=utcnow(), duration_ms=0, attempts=0, error=f"upstream not ok: {bad}")
            up = dict(results)  # read-only snapshot of completed upstream results
            out, tr = await run_agent(s, incident_id, up, store, TOOLS)
            return s, out, tr
        for s, out, tr in await asyncio.gather(*(one(s) for s in level)):   # independent tasks in parallel
            status[s.id] = tr.status; traces.append(tr)
            if out is not None:
                results[s.id] = out; store.put_result(incident_id, s.id, out)
    store.traces[incident_id] = traces
    summary = {"incident_id": incident_id, "status": status, "results": results,
               "traces": [t.model_dump(mode="json") for t in traces],
               "human_approval_required": True}
    store.idempotency[key] = summary
    store.log("orchestrator", "workflow.complete", incident_id=incident_id, status=status)
    return summary
