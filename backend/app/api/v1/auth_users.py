"""Authentication (JWT) & User/Role Management Endpoints."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import AuthContext, get_auth_context, get_user_roles, log_audit, require_roles
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    utcnow,
    verify_password,
)
from app.models.identity import Organization, Permission, Role, User, UserRole

router = APIRouter(tags=["Authentication & Users"])


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=6)


class RefreshRequest(BaseModel):
    refresh_token: str


class CreateUserRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    full_name: str = Field(min_length=2, max_length=200)
    password: str = Field(min_length=8, max_length=128)
    roles: list[str] = Field(default_factory=lambda: ["operator"])
    locale: str = "id"
    organization_id: str | None = None


class UpdateUserRequest(BaseModel):
    full_name: str | None = None
    password: str | None = Field(default=None, min_length=8)
    is_active: bool | None = None
    roles: list[str] | None = None
    locale: str | None = None


def _serialize_user(db: Session, u: User) -> dict[str, Any]:
    roles = get_user_roles(db, u.id)
    perms = list(
        db.execute(
            select(Permission.code)
            .join(Role, Role.id == Permission.role_id)
            .where(Role.name.in_(roles))
        ).scalars().all()
    )
    return {
        "id": u.id,
        "email": u.email,
        "full_name": u.full_name,
        "is_active": u.is_active,
        "locale": u.locale,
        "organization_id": u.organization_id,
        "roles": roles,
        "permissions": sorted(set(perms)),
        "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
        "created_at": u.created_at.isoformat() if u.created_at else None,
    }


@router.post("/auth/login")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)) -> dict[str, Any]:
    user = db.execute(
        select(User).where(User.email == payload.email.lower(), User.is_deleted.is_(False))
    ).scalar_one_or_none()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Email atau kata sandi salah.")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Akun pengguna tidak aktif.")

    roles = get_user_roles(db, user.id)
    user.last_login_at = utcnow()
    log_audit(
        db,
        action="auth.login",
        resource_type="user",
        resource_id=user.id,
        user_id=user.id,
        ip_address=request.client.host if request.client else None,
        details={"email": user.email},
    )
    db.commit()

    return {
        "access_token": create_access_token(user.id, roles, extra={"email": user.email}),
        "refresh_token": create_refresh_token(user.id),
        "token_type": "bearer",
        "user": _serialize_user(db, user),
    }


@router.post("/auth/refresh")
def refresh_token(payload: RefreshRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        decoded = decode_token(payload.refresh_token)
        if decoded.get("type") != "refresh":
            raise HTTPException(status_code=401, detail="Invalid refresh token type")
        user_id = decoded.get("sub")
    except Exception as exc:
        raise HTTPException(status_code=401, detail=f"Invalid refresh token: {exc}") from exc

    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User inactive or not found")
    roles = get_user_roles(db, user.id)
    return {
        "access_token": create_access_token(user.id, roles, extra={"email": user.email}),
        "token_type": "bearer",
    }


@router.get("/auth/me")
def me(auth: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)) -> dict[str, Any]:
    if not auth.user:
        return {"principal": auth.principal_id, "roles": auth.roles, "scopes": auth.scopes, "is_api_key": True}
    return _serialize_user(db, auth.user)


@router.get("/roles")
def list_roles(_auth: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    roles = db.execute(select(Role).order_by(Role.name.asc())).scalars().all()
    out = []
    for r in roles:
        perms = db.execute(select(Permission.code).where(Permission.role_id == r.id)).scalars().all()
        out.append({"id": r.id, "name": r.name, "display_name": r.display_name, "description": r.description, "permissions": list(perms)})
    return out


@router.get("/organizations")
def list_organizations(_auth: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    orgs = db.execute(select(Organization).where(Organization.is_deleted.is_(False))).scalars().all()
    return [{"id": o.id, "name": o.name, "slug": o.slug, "description": o.description} for o in orgs]


@router.get("/users")
def list_users(
    _auth: AuthContext = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    users = db.execute(select(User).where(User.is_deleted.is_(False)).order_by(User.created_at.desc())).scalars().all()
    return [_serialize_user(db, u) for u in users]


@router.post("/users", status_code=status.HTTP_201_CREATED)
def create_user(
    payload: CreateUserRequest,
    auth: AuthContext = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    existing = db.execute(select(User).where(User.email == payload.email.lower())).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=409, detail="Email sudah terdaftar.")

    org_id = payload.organization_id
    if not org_id:
        default_org = db.execute(select(Organization).where(Organization.slug == "default-org")).scalar_one_or_none()
        org_id = default_org.id if default_org else None

    user = User(
        organization_id=org_id,
        email=payload.email.lower(),
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        locale=payload.locale,
        is_active=True,
    )
    db.add(user)
    db.flush()

    roles = db.execute(select(Role).where(Role.name.in_(payload.roles))).scalars().all()
    if not roles:
        raise HTTPException(status_code=400, detail="Role tidak valid.")
    for r in roles:
        db.add(UserRole(user_id=user.id, role_id=r.id))

    log_audit(
        db,
        action="user.create",
        resource_type="user",
        resource_id=user.id,
        user_id=auth.user.id if auth.user else None,
        details={"email": user.email, "roles": payload.roles},
    )
    db.commit()
    return _serialize_user(db, user)


@router.patch("/users/{user_id}")
def update_user(
    user_id: str,
    payload: UpdateUserRequest,
    auth: AuthContext = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user = db.get(User, user_id)
    if not user or user.is_deleted:
        raise HTTPException(status_code=404, detail="User not found")
    if payload.full_name is not None:
        user.full_name = payload.full_name
    if payload.password is not None:
        user.password_hash = hash_password(payload.password)
    if payload.is_active is not None:
        user.is_active = payload.is_active
    if payload.locale is not None:
        user.locale = payload.locale
    if payload.roles is not None:
        old_urs = db.execute(select(UserRole).where(UserRole.user_id == user.id)).scalars().all()
        for ur in old_urs:
            db.delete(ur)
        db.flush()
        roles = db.execute(select(Role).where(Role.name.in_(payload.roles))).scalars().all()
        for r in roles:
            db.add(UserRole(user_id=user.id, role_id=r.id))

    log_audit(
        db,
        action="user.update",
        resource_type="user",
        resource_id=user.id,
        user_id=auth.user.id if auth.user else None,
    )
    db.commit()
    return _serialize_user(db, user)


@router.delete("/users/{user_id}")
def delete_user(
    user_id: str,
    auth: AuthContext = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user = db.get(User, user_id)
    if not user or user.is_deleted:
        raise HTTPException(status_code=404, detail="User not found")
    if auth.user and user.id == auth.user.id:
        raise HTTPException(status_code=400, detail="Tidak dapat menghapus akun sendiri.")
    user.is_deleted = True
    user.is_active = False
    user.deleted_at = utcnow()
    log_audit(
        db,
        action="user.delete",
        resource_type="user",
        resource_id=user.id,
        user_id=auth.user.id if auth.user else None,
    )
    db.commit()
    return {"deleted": True, "user_id": user_id}
