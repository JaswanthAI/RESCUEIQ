"""Controlled shared incident state. Agents get a scoped view; writes go via validated functions."""
from __future__ import annotations

import threading
import uuid
from typing import Any

from .schemas import (
    AgentExecutionTrace,
    EvidenceRecord,
    Incident,
    PersonDetection,
    Verification,
)


class StateError(Exception): ...

_ALLOWED = {Verification.UNVERIFIED: {Verification.VERIFIED, Verification.REJECTED},
            Verification.VERIFIED: set(), Verification.REJECTED: set()}

class Store:
    """In-memory reference implementation. Swap for SQLAlchemy/PostGIS repository (see docs/ARCHITECTURE.md)."""
    def __init__(self):
        self._lock = threading.RLock()
        self.incidents: dict[str, Incident] = {}
        self.evidence: dict[str, EvidenceRecord] = {}
        self.detections: dict[str, PersonDetection] = {}
        self.results: dict[str, dict[str, Any]] = {}      # incident_id -> agent_id -> result dict
        self.traces: dict[str, list[AgentExecutionTrace]] = {}
        self.audit: list[dict] = []
        self.idempotency: dict[str, dict] = {}

    def log(self, actor: str, action: str, **kw):
        from .schemas import utcnow
        self.audit.append({"ts": utcnow().isoformat(), "actor": actor, "action": action, **kw})

    def create_incident(self, name: str, hazard: str, actor: str) -> Incident:
        with self._lock:
            inc = Incident(id=uuid.uuid4().hex[:12], name=name, hazard=hazard)
            self.incidents[inc.id] = inc
            self.log(actor, "incident.create", incident_id=inc.id)
            return inc

    def _need(self, iid: str):
        if iid not in self.incidents:
            raise StateError(f"unknown incident {iid}")

    def add_evidence(self, rec: EvidenceRecord, actor: str):
        with self._lock:
            self._need(rec.incident_id); self.evidence[rec.id] = rec
            self.log(actor, "evidence.add", evidence_id=rec.id, sha256=rec.sha256)

    def add_detection(self, det: PersonDetection, actor: str):
        with self._lock:
            self._need(det.incident_id)
            if det.verification != Verification.UNVERIFIED:
                raise StateError("new detections must start unverified")
            self.detections[det.id] = det
            self.log(actor, "detection.add", detection_id=det.id)

    def verify_detection(self, det_id: str, decision: Verification, actor: str, note: str = ""):
        with self._lock:
            d = self.detections.get(det_id)
            if not d: raise StateError("unknown detection")
            if decision not in _ALLOWED[d.verification]:
                raise StateError(f"illegal transition {d.verification.value}->{decision.value}")
            d.verification = decision
            self.log(actor, "detection.verify", detection_id=det_id, decision=decision.value, note=note)

    def put_result(self, iid: str, agent_id: str, result: dict):
        with self._lock:
            self._need(iid); self.results.setdefault(iid, {})[agent_id] = result

store = Store()
