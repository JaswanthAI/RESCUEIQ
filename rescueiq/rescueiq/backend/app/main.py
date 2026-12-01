from __future__ import annotations

import csv
import io
import uuid

from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field

from . import config, uploads
from .agents.orchestrator import analyze
from .schemas import EvidenceRecord, PersonDetection, Verification
from .state import StateError, store

app = FastAPI(title="RescueIQ API", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_methods=["GET", "POST"],
                   allow_headers=["X-API-Key", "Content-Type"])
RANK = {"viewer": 0, "operator": 1, "admin": 2}

def auth(min_role: str):
    def dep(x_api_key: str = Header(default="")):
        role = config.API_KEYS.get(x_api_key)
        if role is None: raise HTTPException(401, "invalid API key")
        if RANK[role] < RANK[min_role]: raise HTTPException(403, "insufficient role")
        return role
    return dep

class IncidentIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    hazard: str = "flood"

class DetectionIn(BaseModel):
    source_file: str
    bbox_xyxy: tuple[float, float, float, float]
    confidence: float = Field(ge=0, le=1)
    tracking_id: int | None = None
    lat: float | None = None
    lon: float | None = None
    location_uncertainty_m: float | None = None
    frame_timestamp_s: float | None = None
    model_version: str | None = None
    context: dict[str, bool] = {}

class VerifyIn(BaseModel):
    decision: Verification
    note: str = Field(default="", max_length=1000)

@app.get("/api/v1/health")
def health(): return {"status": "ok"}

@app.post("/api/v1/incidents", status_code=201)
def create_incident(b: IncidentIn, role=Depends(auth("operator"))):
    return store.create_incident(b.name, b.hazard, role)

@app.get("/api/v1/incidents")
def list_incidents(role=Depends(auth("viewer"))): return list(store.incidents.values())

@app.post("/api/v1/incidents/{iid}/evidence", status_code=201)
async def upload_evidence(iid: str, file: UploadFile = File(...), role=Depends(auth("operator"))):
    if iid not in store.incidents: raise HTTPException(404, "unknown incident")
    data = await file.read(config.MAX_UPLOAD_BYTES + 1)
    try:
        kind, sha, path = uploads.save(iid, file.filename or "upload", data)
    except uploads.UploadError as e:
        raise HTTPException(422, str(e))
    rec = EvidenceRecord(id=uuid.uuid4().hex[:12], incident_id=iid, filename=file.filename or "upload",
                         sha256=sha, kind=kind, size_bytes=len(data), path=path)
    store.add_evidence(rec, role)
    return rec

@app.post("/api/v1/incidents/{iid}/detections", status_code=201)
def add_detection(iid: str, b: DetectionIn, role=Depends(auth("operator"))):
    det = PersonDetection(id=uuid.uuid4().hex[:12], incident_id=iid, **b.model_dump())
    try: store.add_detection(det, role)
    except StateError as e: raise HTTPException(404, str(e))
    return det

@app.get("/api/v1/incidents/{iid}/detections")
def list_detections(iid: str, role=Depends(auth("viewer"))):
    return [d for d in store.detections.values() if d.incident_id == iid]

@app.post("/api/v1/detections/{did}/verify")
def verify(did: str, b: VerifyIn, role=Depends(auth("operator"))):
    try: store.verify_detection(did, b.decision, role, b.note)
    except StateError as e: raise HTTPException(409, str(e))
    return store.detections[did]

@app.post("/api/v1/incidents/{iid}/analyze")
async def run_analysis(iid: str, role=Depends(auth("operator"))):
    if iid not in store.incidents: raise HTTPException(404, "unknown incident")
    return await analyze(iid, store)

@app.get("/api/v1/incidents/{iid}/traces")
def traces(iid: str, role=Depends(auth("viewer"))):
    return store.traces.get(iid, [])

@app.get("/api/v1/incidents/{iid}/export.geojson")
def export_geojson(iid: str, role=Depends(auth("viewer"))):
    feats = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [d.lon, d.lat]},
              "properties": {"id": d.id, "label": "potential survivor detection", "confidence": d.confidence,
                             "uncertainty_m": d.location_uncertainty_m, "verification": d.verification.value}}
             for d in store.detections.values() if d.incident_id == iid and d.lat is not None and d.lon is not None]
    import json
    return Response(json.dumps({"type": "FeatureCollection", "features": feats}), media_type="application/geo+json")

def _safe_cell(v):  # CSV formula-injection guard
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in "=+-@" else s

@app.get("/api/v1/incidents/{iid}/export.csv")
def export_csv(iid: str, role=Depends(auth("viewer"))):
    buf = io.StringIO(); w = csv.writer(buf)
    w.writerow(["id", "tracking_id", "source_file", "confidence", "lat", "lon", "uncertainty_m", "verification"])
    for d in store.detections.values():
        if d.incident_id == iid:
            w.writerow([_safe_cell(x) for x in (d.id, d.tracking_id, d.source_file, d.confidence, d.lat, d.lon,
                                                  d.location_uncertainty_m, d.verification.value)])
    return Response(buf.getvalue(), media_type="text/csv")

@app.get("/api/v1/audit")
def audit(role=Depends(auth("admin"))): return store.audit[-500:]
