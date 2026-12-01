"""Centralized configuration for RESCUEIQ backend."""

from __future__ import annotations

import os
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or defaults."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "RESCUEIQ"
    app_version: str = "1.0.0"
    environment: Literal["development", "staging", "production", "test"] = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    # Security & Authentication
    secret_key: str = Field(
        default_factory=lambda: secrets.token_urlsafe(48),
        description="JWT signing key; override via SECRET_KEY in production.",
    )
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 120
    firebase_project_id: str | None = None
    firebase_credentials_path: str | None = None
    allowed_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:4173",
            "http://localhost:3000",
        ]
    )
    rate_limit_per_minute: int = 180

    # Database & Optional Redis
    database_url: str = Field(
        default="sqlite:///./data/rescueiq.db",
        description="PostgreSQL/PostGIS URL in prod; SQLite fallback for local dev/tests.",
    )
    db_pool_size: int = 10
    db_max_overflow: int = 20
    use_postgis: bool = False
    redis_url: str | None = None

    # Storage
    storage_root: Path = Path("./data/storage")
    uploads_dir: Path = Path("./data/storage/uploads")
    processed_dir: Path = Path("./data/storage/processed")
    exports_dir: Path = Path("./data/storage/exports")
    thumbnails_dir: Path = Path("./data/storage/thumbnails")
    max_upload_size_bytes: int = 250 * 1024 * 1024  # 250 MB

    # Google Cloud & AI
    gcp_project_id: str | None = None
    gcp_region: str = "us-central1"
    gcs_bucket: str | None = None
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-2.5-flash"
    gemini_pro_model: str = "gemini-2.5-pro"
    use_vertex_ai: bool = False
    google_maps_api_key: str | None = None
    gee_service_account: str | None = None
    gee_private_key_path: str | None = None
    gee_project: str | None = None

    # Computer Vision
    yolo_model_name: str = "yolov8n.pt"
    cv_confidence_threshold: float = 0.25
    cv_video_sample_fps: float = 2.0
    cv_video_max_frames: int = 300
    cv_max_concurrency: int = 2

    # Orchestration & Safety
    agent_timeout_seconds: int = 60
    agent_max_retries: int = 2
    enable_quality_inspector: bool = True

    def ensure_directories(self) -> None:
        """Create required local storage directories if missing."""
        for directory in (
            self.storage_root,
            self.uploads_dir,
            self.processed_dir,
            self.exports_dir,
            self.thumbnails_dir,
            Path("./data"),
        ):
            directory.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance and ensure storage paths exist."""
    settings = Settings()
    if not settings.gemini_api_key:
        settings.gemini_api_key = os.getenv("GOOGLE_API_KEY")
    settings.ensure_directories()
    return settings
