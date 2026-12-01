# Google Cloud & Ecosystem Integration Setup Guide

1. **Copy `.env.example` to `.env`** and populate only the integrations you wish to activate.
2. **Gemini / Google ADK**:
   - Set `GEMINI_API_KEY` (or configure `USE_VERTEX_AI=true` + `GCP_PROJECT_ID` + Application Default Credentials).
3. **Google Earth Engine**:
   - Configure `GEE_PROJECT`, `GEE_SERVICE_ACCOUNT`, and `GEE_PRIVATE_KEY_PATH` (or local `earthengine authenticate`).
   - When unconfigured, RESCUEIQ automatically uses clearly labelled demonstration GeoTIFF rasters (`is_demonstration_data=true`).
4. **Google Maps Platform**:
   - Enable the **Routes API** in Google Cloud Console and set `GOOGLE_MAPS_API_KEY`.
   - When unconfigured, RESCUEIQ computes candidate road paths using local NetworkX corridor graphs with hazard penalties.
5. **PostgreSQL + PostGIS**:
   - Set `DATABASE_URL=postgresql+psycopg://user:pass@host:5432/rescueiq` and run `alembic upgrade head`.
6. **Cloud Run & Cloud Build Deployment**:
   - Store secrets in Secret Manager (`rescueiq-jwt-secret`, `rescueiq-gemini-key`, `rescueiq-db-url`).
   - Submit build via `gcloud builds submit --config cloudbuild.yaml .`.
