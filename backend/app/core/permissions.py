import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import UTC
from typing import Any

from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import decode_token, hash_api_key, utcnow
from app.models.governance import ApiKey, AuditLog
from app.models.identity import Role, User, UserRole
from app.models.knowledge_base import KnowledgeBasePermission

bearer_scheme = HTTPBearer(auto_error=False)


class SlidingWindowRateLimiter:
    """In-memory sliding-window rate limiter per principal/IP."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, limit_per_minute: int) -> None:
        now = time.monotonic()
        cutoff = now - 60.0
        q = self._buckets[key]
        while q and q[0] < cutoff:
            q.popleft()
        if len(q) >= limit_per_minute:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded ({limit_per_minute} requests/minute). Please retry later.",
            )
        q.append(now)

    def reset(self) -> None:
        self._buckets.clear()


rate_limiter = SlidingWindowRateLimiter()


@dataclass
class AuthContext:
    user: User | None = None
    api_key: ApiKey | None = None
    roles: list[str] = field(default_factory=list)
    scopes: list[str] = field(default_factory=list)
    allowed_kb_ids: list[str] | None = None  # None means unrestricted by API key

    @property
    def principal_id(self) -> str:
        if self.api_key:
            return f"apikey:{self.api_key.id}"
        if self.user:
            return self.user.id
        return "anonymous"

    @property
    def is_admin(self) -> bool:
        return "administrator" in self.roles

    @property
    def is_operator(self) -> bool:
        return self.is_admin or "operator" in self.roles

    @property
    def is_reviewer(self) -> bool:
        return self.is_admin or "reviewer" in self.roles

    @property
    def is_developer(self) -> bool:
        return self.is_admin or "developer" in self.roles or self.api_key is not None


def get_user_roles(db: Session, user_id: str) -> list[str]:
    rows = db.execute(
        select(Role.name)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == user_id)
    ).scalars().all()
    return list(rows)


def get_auth_context(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    db: Session = Depends(get_db),
) -> AuthContext:
    settings = get_settings()

    # 1. API Key authentication (for external RAG/LLM consumers)
    if x_api_key:
        key_hash = hash_api_key(x_api_key.strip())
        api_key = db.execute(
            select(ApiKey).where(
                ApiKey.key_hash == key_hash,
                ApiKey.is_active.is_(True),
                ApiKey.is_deleted.is_(False),
            )
        ).scalar_one_or_none()
        if not api_key:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or inactive API key")
        if api_key.expires_at:
            exp = api_key.expires_at if api_key.expires_at.tzinfo else api_key.expires_at.replace(tzinfo=UTC)
            if exp < utcnow():
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="API key has expired")

        limit = api_key.rate_limit_per_minute or settings.RETRIEVAL_RATE_LIMIT_PER_MINUTE
        rate_limiter.check(f"apikey:{api_key.id}", limit)
        api_key.last_used_at = utcnow()
        db.commit()

        user = db.get(User, api_key.created_by) if api_key.created_by else None
        return AuthContext(
            user=user,
            api_key=api_key,
            roles=["developer"],
            scopes=list(api_key.scopes_json or ["retrieval:read"]),
            allowed_kb_ids=list(api_key.allowed_kb_ids_json) if api_key.allowed_kb_ids_json else None,
        )

    # 2. JWT Bearer token authentication (for Web GUI)
    token: str | None = credentials.credentials if credentials else None
    if not token:
        # Allow SSE token via query parameter when EventSource cannot set custom headers
        token = request.query_params.get("token")
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required (Bearer token or X-API-Key)",
        )
    try:
        payload = decode_token(token)
        if payload.get("type") != "access":
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type")
        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token subject")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=f"Invalid token: {exc}") from exc

    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive")

    roles = get_user_roles(db, user.id)
    rate_limiter.check(f"user:{user.id}", settings.API_RATE_LIMIT_PER_MINUTE)
    return AuthContext(user=user, roles=roles, scopes=["*"])


def require_roles(*required_roles: str):
    def _checker(auth: AuthContext = Depends(get_auth_context)) -> AuthContext:
        if auth.is_admin:
            return auth
        if any(r in auth.roles for r in required_roles):
            return auth
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Insufficient role. Required one of: {', '.join(required_roles)}",
        )

    return _checker


def check_kb_permission(
    db: Session,
    auth: AuthContext,
    kb_id: str,
    action: str,
) -> bool:
    """
    Pre-retrieval and pre-action Knowledge Base authorization check.
    Actions: read, upload, edit, review, approve, publish, retrieve, manage
    """
    # API Key scope & KB allowlist check (must always be enforced)
    if auth.api_key is not None:
        if auth.allowed_kb_ids is not None and kb_id not in auth.allowed_kb_ids:
            return False
        if action == "retrieve" and (
            "retrieval:read" in auth.scopes or "kb:read" in auth.scopes or "*" in auth.scopes
        ):
            return True
        if action == "read" and ("kb:read" in auth.scopes or "retrieval:read" in auth.scopes or "*" in auth.scopes):
            return True
        if action == "upload" and ("documents:write" in auth.scopes or "*" in auth.scopes):
            return True
        return "*" in auth.scopes

    if auth.is_admin:
        return True

    if not auth.user:
        return False

    # Check explicit KB-level permission overrides (user-specific first, then role-based)
    user_perm = db.execute(
        select(KnowledgeBasePermission).where(
            KnowledgeBasePermission.knowledge_base_id == kb_id,
            KnowledgeBasePermission.user_id == auth.user.id,
        )
    ).scalar_one_or_none()

    perm_attr = f"can_{action}"
    if user_perm is not None:
        return bool(getattr(user_perm, perm_attr, False))

    role_ids = list(
        db.execute(select(Role.id).where(Role.name.in_(auth.roles))).scalars().all()
    )
    if role_ids:
        role_perms = db.execute(
            select(KnowledgeBasePermission).where(
                KnowledgeBasePermission.knowledge_base_id == kb_id,
                KnowledgeBasePermission.role_id.in_(role_ids),
            )
        ).scalars().all()
        if role_perms:
            return any(bool(getattr(rp, perm_attr, False)) for rp in role_perms)

    # Fallback default RBAC matrix when no explicit KB override is configured
    role_defaults: dict[str, set[str]] = {
        "operator": {"read", "upload", "edit", "retrieve"},
        "reviewer": {"read", "review", "approve", "publish", "retrieve"},
        "developer": {"read", "retrieve"},
    }
    for r in auth.roles:
        if action in role_defaults.get(r, set()):
            return True
    return False


def enforce_kb_permission(db: Session, auth: AuthContext, kb_id: str, action: str) -> None:
    if not check_kb_permission(db, auth, kb_id, action):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Permission denied for action '{action}' on knowledge base '{kb_id}'",
        )


def log_audit(
    db: Session,
    *,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    user_id: str | None = None,
    ip_address: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    entry = AuditLog(
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        ip_address=ip_address,
        details_json=details or {},
    )
    db.add(entry)
    return entry
