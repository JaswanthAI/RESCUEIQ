"""RESCUEIQ FastAPI application entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.api.agents_router import router as agents_router
from app.api.auth_router import router as auth_router
from app.api.incidents_router import router as incidents_router
from app.api.intelligence_router import router as intelligence_router
from app.api.ws import ws_manager
from app.config import get_settings
from app.core.logging import configure_logging
from app.database import SessionLocal, init_db
from app.security.auth import seed_default_users_and_roles
from app.security.rate_limit import SecurityHeadersAndRateLimitMiddleware
from app.services.demo_seed import seed_demonstration_incident_if_empty

logger = configure_logging()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize DB schema, RBAC baseline, and demonstration incident on startup."""
    settings = get_settings()
    settings.ensure_directories()
    init_db()
    with SessionLocal() as db:
        seed_default_users_and_roles(db)
        if settings.environment in {"development", "test"}:
            seed_demonstration_incident_if_empty(db)
    logger.info("RESCUEIQ backend initialized (env=%s)", settings.environment)
    yield


def create_app() -> FastAPI:
    """Create configured FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title="RESCUEIQ Disaster Intelligence API",
        version=settings.app_version,
        description="Agentic AI-Powered Disaster Assessment & Emergency Response Platform",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )
    app.add_middleware(
        SecurityHeadersAndRateLimitMiddleware,
        requests_per_minute=settings.rate_limit_per_minute,
    )

    @app.get("/healthz")
    def healthcheck() -> dict[str, str]:
        return {"status": "ok", "service": "rescueiq-backend"}

    app.include_router(auth_router, prefix=settings.api_v1_prefix)
    app.include_router(incidents_router, prefix=settings.api_v1_prefix)
    app.include_router(intelligence_router, prefix=settings.api_v1_prefix)
    app.include_router(agents_router, prefix=settings.api_v1_prefix)

    @app.websocket("/ws/events")
    async def websocket_events(websocket: WebSocket):
        await ws_manager.connect(websocket)
        try:
            while True:
                await websocket.receive_text()
        except WebSocketDisconnect:
            ws_manager.disconnect(websocket)

    return app


app = create_app()
