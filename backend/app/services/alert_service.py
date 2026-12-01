"""Deduplicated alert generation and notification service."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.db_models import AlertRecord


def create_deduplicated_alert(
    db: Session,
    *,
    incident_id: str,
    alert_type: str,
    severity: str,
    title: str,
    message: str,
    dedup_scope: str,
) -> AlertRecord | None:
    """Create an alert only if an identical dedup_key does not already exist."""
    raw_key = f"{incident_id}:{alert_type}:{dedup_scope}"
    dedup_key = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()[:48]

    existing = db.query(AlertRecord).filter(AlertRecord.dedup_key == dedup_key).first()
    if existing:
        return None

    alert = AlertRecord(
        id=f"alt_{uuid4().hex[:12]}",
        incident_id=incident_id,
        alert_type=alert_type,
        severity=severity,
        title=title,
        message=message,
        dedup_key=dedup_key,
        acknowledged=False,
        created_at=datetime.now(UTC),
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return alert
