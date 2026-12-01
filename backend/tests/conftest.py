"""Shared Pytest fixtures using an isolated temporary SQLite DB and storage directory."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

# Configure isolated test paths BEFORE any app.* module is imported during pytest collection
_TEST_TMP_DIR = Path(tempfile.mkdtemp(prefix="rescueiq_pytest_"))
os.environ["ENVIRONMENT"] = "test"
os.environ["DATABASE_URL"] = f"sqlite:///{(_TEST_TMP_DIR / 'test_rescueiq.db').as_posix()}"
os.environ["STORAGE_ROOT"] = str(_TEST_TMP_DIR / "storage")
os.environ["UPLOADS_DIR"] = str(_TEST_TMP_DIR / "storage" / "uploads")
os.environ["PROCESSED_DIR"] = str(_TEST_TMP_DIR / "storage" / "processed")
os.environ["EXPORTS_DIR"] = str(_TEST_TMP_DIR / "storage" / "exports")
os.environ["THUMBNAILS_DIR"] = str(_TEST_TMP_DIR / "storage" / "thumbnails")
os.environ["SECRET_KEY"] = "test-secret-key-for-pytest-only-9876543210"

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="session")
def test_app_client():
    from app.config import get_settings

    get_settings.cache_clear()

    from app.main import create_app

    app = create_app()
    with TestClient(app) as client:
        yield client


def auth_headers(
    client: TestClient,
    email: str = "commander@rescueiq.local",
    password: str = "RescueIQ!2026",
) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
