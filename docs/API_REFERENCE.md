# RESCUEIQ API Reference (`/api/v1`)

Interactive OpenAPI documentation is served automatically at `/docs` and `/openapi.json` when running the FastAPI backend.

## Authentication
- `POST /api/v1/auth/login` — Issue JWT bearer token.
- `GET /api/v1/auth/me` — Active user profile & RBAC permissions.
- `GET /api/v1/auth/roles` — Available roles and permission matrix.

## Command Overview & Incidents
- `GET /api/v1/overview` — Aggregated dashboard metrics from database records.
- `GET /api/v1/incidents` / `POST /api/v1/incidents` — List or create disaster incidents.
- `PATCH /api/v1/incidents/{id}/status` — Validated lifecycle transitions.
- `POST /api/v1/incidents/{id}/evidence` — Multipart evidence ingestion with GNSS/IMU/thermal metadata & magic-byte validation.
- `GET /api/v1/incidents/{id}/jobs` — Processing job status & progress.

## Intelligence & Multi-Agent Workflows
- `POST /api/v1/incidents/{id}/agents/run` — Execute full 11-agent ADK DAG workflow.
- `GET /api/v1/incidents/{id}/agents/traces` — Auditable execution traces.
- `POST /api/v1/incidents/{id}/agents/evaluate` — Deterministic ADK workflow evaluation.
- `GET /api/v1/incidents/{id}/survivors` — Potential survivor candidates.
- `POST /api/v1/incidents/{id}/uav/{evidence_id}/analyze` — Run UAV CV + ByteTrack pipeline.
- `POST /api/v1/incidents/{id}/satellite/analyze` — Run Earth Engine / Rasterio flood extent analysis.
- `POST /api/v1/incidents/{id}/damage/analyze` — Run aerial/flood damage screening.
- `GET /api/v1/incidents/{id}/geointelligence` — Spatial intersections & GeoJSON FeatureCollection.
- `POST /api/v1/georeference/project` & `POST /api/v1/georeference/validate` — Camera projection & ground-truth error metrics.
- `POST /api/v1/incidents/{id}/risk/calculate` — Deterministic risk assessment.
- `POST /api/v1/incidents/{id}/routes/assess` — Candidate rescue route assessment.
- `POST /api/v1/incidents/{id}/resources/recommend` — Explainable resource allocation recommendations.

## Human Approval, Alerts & Exports
- `POST /api/v1/incidents/{id}/verify` — Record authorised human decision (`verified`, `rejected`, `needs_review`).
- `GET /api/v1/incidents/{id}/alerts` & `POST /api/v1/alerts/{alert_id}/acknowledge`
- `POST /api/v1/incidents/{id}/reports` & `GET /api/v1/incidents/{id}/export/{pdf|geojson|csv|json}`
- `GET /api/v1/quality-inspector` & `POST /api/v1/quality-inspector/run` (dev-only)
