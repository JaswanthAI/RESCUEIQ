# RESCUEIQ — Agentic AI-Powered Disaster Intelligence & Emergency Response Platform

RESCUEIQ is an integrated, evidence-driven disaster assessment and emergency response platform built with a hierarchical 11-agent Google Agent Development Kit (ADK) architecture, deterministic geospatial & risk engines, UAV computer vision, satellite flood analysis, and a 15-module React + TypeScript Command Centre.

## Core Capabilities

- **11-Agent Hierarchical ADK Orchestration**: Dependency-aware DAG execution across Master Orchestrator, Satellite Intelligence, UAV Vision, Human Survival Intelligence, Damage Assessment, Geointelligence, Deterministic Risk Assessment, Route Planning, Resource Allocation, Report Generation, and Quality Inspector.
- **Human Survival Detection**: OpenCV + ByteTrack + YOLO-ready pipeline with configurable frame sampling, duplicate track suppression, contextual water/rooftop/debris analysis, `"potential survivor detected"` safety terminology, visual evidence crops, and downloadable annotated MP4 video.
- **Georeferencing & Projected Spatial Analytics**: Pinhole camera calibration, Brown-Conrady distortion correction (`cv2.undistortPoints`), camera-to-ENU ray-ground intersection, `pyproj` WGS84/UTM coordinate transforms, and GeoPandas/Shapely/PostGIS spatial intersections.
- **Satellite & Flood Intelligence**: Google Earth Engine (`Sentinel-1 SAR` preferred when cloud coverage > 25%, `Sentinel-2`, `Landsat`, `SRTM`) + Rasterio raster water-change extraction with explicit `is_demonstration_data` labelling when live credentials are absent.
- **Deterministic Risk Engine & Human Approval Gates**: Numerical risk scoring `[0–100]` executed solely in deterministic Python; routes are never auto-marked operationally accessible; all survivor verifications, route clearances, and resource allocations require authorised human approval.
- **Exports & Reporting**: ReportLab PDF incident reports, RFC 7946 GeoJSON FeatureCollections, CSV detection exports, JSON summaries, and annotated MP4 videos.

## Quick Start (Local Development)

### Backend
```bash
cd backend
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm run dev
```

Open `http://localhost:5173`. Demonstration accounts:
- **Commander**: `commander@rescueiq.local` / `RescueIQ!2026`
- **Analyst**: `analyst@rescueiq.local` / `AnalystIQ!2026`

### Docker Compose (PostgreSQL/PostGIS + Redis + Backend + Frontend)
```bash
docker compose up --build
```

## Documentation
- [Architecture Guide](docs/ARCHITECTURE.md)
- [API Reference](docs/API_REFERENCE.md)
- [Google Cloud & Integration Setup](docs/INTEGRATION_SETUP.md)
