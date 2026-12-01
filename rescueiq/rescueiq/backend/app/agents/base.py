from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from ..schemas import AgentExecutionTrace, utcnow


class Skip(Exception):
    """Raised by an agent when prerequisites are missing (never fabricate)."""

@dataclass
class AgentSpec:
    id: str
    responsibility: str
    depends_on: list[str] = field(default_factory=list)
    allowed_tools: set[str] = field(default_factory=set)
    timeout_s: float = 30.0
    max_retries: int = 1
    fn: Callable[[Ctx], Awaitable[dict]] | None = None

class ToolDenied(Exception): ...

class Ctx:
    """Per-agent execution context: scoped tool access + read-only view of upstream results."""
    def __init__(self, incident_id: str, spec: AgentSpec, upstream: dict, store, tools: dict, execution_id: str):
        self.incident_id, self.spec, self.upstream, self.store = incident_id, spec, upstream, store
        self._tools, self.execution_id, self.tools_called = tools, execution_id, []
    def tool(self, name: str):
        if name not in self.spec.allowed_tools:
            raise ToolDenied(f"{self.spec.id} may not call {name}")
        self.tools_called.append(name)
        return self._tools[name]

async def run_agent(spec: AgentSpec, incident_id: str, upstream: dict, store, tools: dict) -> tuple[dict | None, AgentExecutionTrace]:
    eid = uuid.uuid4().hex[:12]
    start, t0 = utcnow(), time.perf_counter()
    attempts, err, status, out = 0, None, "failed", None
    ctx = Ctx(incident_id, spec, upstream, store, tools, eid)
    for attempts in range(1, spec.max_retries + 2):
        try:
            out = await asyncio.wait_for(spec.fn(ctx), spec.timeout_s)
            status, err = "ok", None
            break
        except Skip as s:
            status, err = "skipped", str(s); break
        except TimeoutError:
            status, err = "timeout", "timeout"
        except ToolDenied as e:
            status, err = "failed", str(e); break   # permission errors are not retried
        except Exception as e:  # structured error handling
            status, err = "failed", f"{type(e).__name__}: {e}"
    tr = AgentExecutionTrace(execution_id=eid, agent_id=spec.id, status=status, started_at=start,
                             duration_ms=(time.perf_counter() - t0) * 1000, attempts=attempts,
                             tools_called=ctx.tools_called, error=err,
                             output_summary=(", ".join(sorted(out.keys())) if out else ""))
    return out, tr
