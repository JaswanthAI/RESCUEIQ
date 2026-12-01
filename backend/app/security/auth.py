"""Authentication, RBAC authorization, and session utilities."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jwt import PyJWTError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.db_models import Role, User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


ROLE_DEFINITIONS: dict[str, dict] = {
    "commander": {
        "description": "Incident Commander with full operational verification and approval authority.",
        "permissions": [
            "incidents:read",
            "incidents:write",
            "evidence:upload",
            "agents:run",
            "verify:approve",
            "resources:approve",
            "routes:verify",
            "reports:export",
            "audit:read",
            "settings:write",
        ],
    },
    "operator": {
        "description": "Emergency Operations Analyst able to ingest data, run pipelines, and review detections.",
        "permissions": [
            "incidents:read",
            "incidents:write",
            "evidence:upload",
            "agents:run",
            "verify:approve",
            "routes:verify",
            "reports:export",
        ],
    },
    "analyst": {
        "description": "Geospatial & AI Intelligence Analyst with read/run/export permissions.",
        "permissions": [
            "incidents:read",
            "evidence:upload",
            "agents:run",
            "reports:export",
        ],
    },
    "viewer": {
        "description": "Read-only observer for command centre situational awareness.",
        "permissions": ["incidents:read", "reports:export"],
    },
}


def hash_password(password: str) -> str:
    """Hash password with bcrypt."""
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify plaintext password against bcrypt hash."""
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(
    user_id: str, role_name: str, expires_delta: timedelta | None = None
) -> str:
    """Mint signed JWT access token."""
    settings = get_settings()
    expire = datetime.now(UTC) + (
        expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    )
    payload = {
        "sub": user_id,
        "role": role_name,
        "exp": expire,
        "iat": datetime.now(UTC),
        "iss": "rescueiq",
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def seed_default_users_and_roles(db: Session) -> None:
    """Ensure baseline RBAC roles and a clearly marked demo commander exist."""
    existing_roles = {r.name: r for r in db.query(Role).all()}
    for name, meta in ROLE_DEFINITIONS.items():
        if name not in existing_roles:
            role = Role(name=name, description=meta["description"], permissions=meta["permissions"])
            db.add(role)
            db.flush()
            existing_roles[name] = role

    if not db.query(User).filter(User.email == "commander@rescueiq.local").first():
        commander = User(
            id="usr_commander_demo",
            email="commander@rescueiq.local",
            full_name="Incident Commander (Demo)",
            hashed_password=hash_password("RescueIQ!2026"),
            role_id=existing_roles["commander"].id,
            is_active=True,
        )
        db.add(commander)

    if not db.query(User).filter(User.email == "analyst@rescueiq.local").first():
        analyst = User(
            id="usr_analyst_demo",
            email="analyst@rescueiq.local",
            full_name="GIS Analyst (Demo)",
            hashed_password=hash_password("AnalystIQ!2026"),
            role_id=existing_roles["analyst"].id,
            is_active=True,
        )
        db.add(analyst)

    db.commit()


def decode_access_token(token: str) -> dict:
    """Decode local JWT or Firebase ID token when Firebase is configured."""
    settings = get_settings()
    try:
        return jwt.decode(
            token,
            settings.secret_key,
            algorithms=[settings.jwt_algorithm],
            issuer="rescueiq",
        )
    except PyJWTError as exc:
        if settings.firebase_project_id:
            try:
                import firebase_admin
                from firebase_admin import auth as fb_auth

                if not firebase_admin._apps:
                    firebase_admin.initialize_app()
                decoded = fb_auth.verify_id_token(token)
                return {
                    "sub": decoded["uid"],
                    "email": decoded.get("email", ""),
                    "role": decoded.get("role", "analyst"),
                    "auth_provider": "firebase",
                }
            except Exception as fb_exc:
                import logging

                logging.getLogger("rescueiq.auth").debug("Firebase verification failed: %s", fb_exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired credentials",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def get_current_user(
    token: Annotated[str | None, Depends(oauth2_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    """Validate bearer JWT and return active User ORM record."""
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_access_token(token)
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token subject"
        )

    user = db.query(User).filter(User.id == user_id, User.is_active.is_(True)).first()
    if not user and payload.get("auth_provider") == "firebase":
        analyst_role = db.query(Role).filter(Role.name == "analyst").first()
        if analyst_role:
            user = User(
                id=str(user_id),
                email=str(payload.get("email") or f"{user_id}@firebase.local"),
                full_name="Firebase Operator",
                hashed_password=hash_password("firebase-managed-account"),
                firebase_uid=str(user_id),
                role_id=analyst_role.id,
                is_active=True,
            )
            db.add(user)
            db.commit()
            db.refresh(user)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive or not found"
        )
    return user


def require_permission(permission: str):
    """Dependency factory enforcing RBAC permission checks."""

    def _checker(user: Annotated[User, Depends(get_current_user)]) -> User:
        perms = user.role.permissions if user.role else []
        if permission not in perms:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permission: {permission}",
            )
        return user

    return _checker
