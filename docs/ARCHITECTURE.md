# RESCUEIQ Architecture

## 1. Multi-Agent Execution DAG

RESCUEIQ enforces a strict hierarchical DAG (`backend/app/agents/orchestrator.py`) rather than uncontrolled agent-to-agent chat:

1. `AGENT 01 — MASTER ORCHESTRATOR`: Validates evidence, builds dependency plan, logs audit event.
2. Parallel Execution:
   - `AGENT 02 — SATELLITE INTELLIGENCE`: Queries Earth Engine / Rasterio flood rasters (prefers Sentinel-1 SAR when cloud cover > 25%).
   - `AGENT 03 — UAV VISION`: Samples UAV video frames, runs person detection + ByteTrack tracking, exports annotated `.mp4` and thumbnails.
3. `AGENT 04 — HUMAN SURVIVAL INTELLIGENCE`: Synthesizes deduplicated `SurvivorCandidate` records labelled `"potential survivor detected"`.
4. `AGENT 05 — DAMAGE ASSESSMENT`: Screens imagery and flood zones for structural/road obstruction indicators with non-certification disclaimers.
5. `AGENT 06 — GEOINTELLIGENCE`: Computes projected UTM areas, spatial intersections (`flood ∩ roads/survivors/buildings`), and hospital/shelter proximity.
6. `AGENT 07 — RISK ASSESSMENT`: Runs deterministic weighted multi-factor risk engine (`risk_engine.py`); optional Gemini narrative explanation cannot alter numerical score.
7. Parallel Execution:
   - `AGENT 08 — ROUTE PLANNING`: Queries Google Maps Routes API / NetworkX corridor graph and intersects routes against flood polygons (`operationally_accessible=False` until verified).
   - `AGENT 09 — RESOURCE ALLOCATION`: Ranks response unit allocations subject to Commander approval.
8. `AGENT 10 — REPORT GENERATION`: Generates PDF, JSON, GeoJSON, and CSV artifacts.
9. `AGENT 11 — QUALITY INSPECTOR`: Inspects engineering audit state (`ruff`, `bandit`, `pytest`, coverage).

## 2. Security & Reliability Controls

- **RBAC & JWT/Firebase Auth**: Role permissions (`commander`, `operator`, `analyst`, `viewer`) enforced at every router dependency.
- **Upload Guard**: Extension allowlist, MIME verification, magic-byte signature validation, SHA-256 provenance hashing, path-traversal prevention.
- **Prompt Injection Guard**: Strips control sequences and wraps untrusted metadata in `<UNTRUSTED_EVIDENCE_DATA>` tags.
- **SSRF Guard**: Rejects localhost, private RFC1918, and cloud metadata IPs (`169.254.169.254`) and enforces HTTPS host allowlists.
- **Tool-Level Least Privilege**: `ToolPermissionRegistry` rejects unauthorized tool calls per agent ID.
