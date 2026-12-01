# RescueIQ — Agentic Disaster Assessment & Response (foundation build)

A working **foundation** of the RescueIQ spec: FastAPI backend, deterministic risk engine, UAV georeferencing,
geospatial helpers, a dependency-aware multi-agent workflow, human-verification state machine, secure uploads,
GeoJSON/CSV export and a minimal React/TypeScript UI.

## Run
```bash
cd backend && pip install -r requirements-dev.txt && pytest --cov=app
RESCUEIQ_ADMIN_KEY=a RESCUEIQ_OPERATOR_KEY=b RESCUEIQ_VIEWER_KEY=c uvicorn app.main:app --port 8080
cd frontend && npm install && npm run dev      # enter operator key in the UI
```
Defaults for local dev: keys `dev-admin` / `dev-operator` / `dev-viewer`. **Change them for any real deployment.**
Docker: `docker compose up --build` (keys required via env).

## What is implemented and verified (see "Verification" below)
- Pydantic v2 contracts with schema version / agent / execution / provenance fields (`schemas.py`)
- Deterministic weighted risk engine; missing inputs scored 0 and flagged, never invented (`risk.py`)
- Pixel→ground georeferencing (pinhole + radial distortion, roll/pitch/yaw, uncertainty) and measured error stats
  that refuse to claim the 10 m target without samples (`georef.py`)
- Projected-CRS (auto-UTM) area/distance/buffer, flood exposure (`geo.py`)
- Duplicate-detection suppression; YOLO + ByteTrack wrappers (lazy, optional) (`detection.py`)
- Workflow DAG: parallel levels, skip-propagation, timeouts, bounded retries, tool allow-lists, idempotency,
  execution traces (`agents/`)
- Verification state machine (unverified → verified/rejected only), audit log, role-based API keys
- Upload size limit + file-signature check + SHA-256 + random storage name; CSV formula-injection guard

## NOT implemented / NOT verified (be honest in any submission)
- **YOLO/ByteTrack inference, annotated video export**: wrappers written, never run (needs `requirements-cv.txt`, weights, sample footage).
- **Google Earth Engine, Maps/Routes API, Gemini, Google ADK**: not integrated. `adk_adapter.py` is a stub; needs credentials. Satellite, damage and route agents therefore *skip* with an explicit reason rather than fabricate output.
- **PostgreSQL/PostGIS, Alembic, Redis/Celery, WebSockets**: state is in-memory (`state.py`); replace with a SQLAlchemy repository.
- **Firebase Auth/App Check**: API-key roles are a placeholder.
- Frontend is a minimal UI (incidents, detections, verify, run analysis, traces). Map, charts, theming, PDF/video export, Playwright/axe/Lighthouse/k6 are absent. Frontend type-check/build was run once (see below); no UI tests.
- Segmentation, thermal analysis, camera calibration from checkerboards, building-damage model: absent.
- Agents 01–10 are deterministic Python; Agent 11 (Quality Inspector) is not built.

## Verification (actually executed in the build environment)
- `pytest`: 15 passed; backend line coverage 90% overall (detection.py YOLO paths and adk_adapter uncovered). The 90% target is met only in the aggregate figure, measured once.
- `ruff`: clean. `bandit -r app`: no findings. `pip-audit`, Semgrep, Gitleaks, Trivy: not run.
- Georeferencing validated against synthetic geometry only — **no ground-truth flight data, so no real positional accuracy is claimed.**

## Roadmap order
1. DB layer (PostGIS) → 2. run YOLO/ByteTrack on real footage + annotated video → 3. Earth Engine Sentinel-1 flood
extent → 4. Routes API + hazard intersection (never auto-"safe") → 5. ADK/Gemini explainer on top of deterministic outputs
→ 6. map UI, PDF reports, Quality Inspector, full test/scan suite.
