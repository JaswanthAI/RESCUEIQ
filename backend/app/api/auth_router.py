"""Authentication and RBAC profile endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.db_models import Role, User
from app.security.auth import (
    create_access_token,
    get_current_user,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=1, max_length=255)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105
    user: dict


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Annotated[Session, Depends(get_db)]) -> TokenResponse:
    """Authenticate operator/commander/analyst and issue JWT access token."""
    user = db.query(User).filter(User.email == payload.email, User.is_active.is_(True)).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    role_name = user.role.name if user.role else "viewer"
    perms = user.role.permissions if user.role else []
    token = create_access_token(user_id=user.id, role_name=role_name)
    return TokenResponse(
        access_token=token,
        user={
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": role_name,
            "permissions": perms,
        },
    )


@router.get("/me")
def get_profile(user: Annotated[User, Depends(get_current_user)]) -> dict:
    """Return authenticated user profile and RBAC permissions."""
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role.name if user.role else "viewer",
        "permissions": user.role.permissions if user.role else [],
    }


@router.get("/roles")
def list_roles(
    _user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict]:
    """List RBAC roles and permissions."""
    roles = db.query(Role).all()
    return [
        {"id": r.id, "name": r.name, "description": r.description, "permissions": r.permissions}
        for r in roles
    ]
