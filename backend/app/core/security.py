import base64
import hashlib
import hmac
import ipaddress
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import bcrypt
import jwt
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings

API_KEY_PREFIX = "rk_live_"


def utcnow() -> datetime:
    return datetime.now(UTC)


def new_uuid() -> str:
    return str(uuid.uuid4())


def deterministic_uuid(namespace_key: str) -> str:
    """Generate a deterministic UUIDv5 for idempotent vector point IDs."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"ragkms://{namespace_key}"))


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def create_access_token(
    subject: str,
    roles: list[str],
    extra: dict[str, Any] | None = None,
    expires_minutes: int | None = None,
) -> str:
    settings = get_settings()
    exp_delta = timedelta(minutes=expires_minutes or settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)
    now = utcnow()
    payload: dict[str, Any] = {
        "sub": subject,
        "roles": roles,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int((now + exp_delta).timestamp()),
        "jti": new_uuid(),
    }
    if extra:
        payload.update(extra)
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_refresh_token(subject: str) -> str:
    settings = get_settings()
    now = utcnow()
    exp_delta = timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS)
    payload = {
        "sub": subject,
        "type": "refresh",
        "iat": int(now.timestamp()),
        "exp": int((now + exp_delta).timestamp()),
        "jti": new_uuid(),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])


def _get_fernet() -> Fernet:
    settings = get_settings()
    digest = hashlib.sha256(settings.ENCRYPTION_KEY.encode("utf-8")).digest()
    fernet_key = base64.urlsafe_b64encode(digest)
    return Fernet(fernet_key)


def encrypt_secret(plain_text: str | None) -> str | None:
    if not plain_text:
        return None
    return _get_fernet().encrypt(plain_text.encode("utf-8")).decode("utf-8")


def decrypt_secret(cipher_text: str | None) -> str | None:
    if not cipher_text:
        return None
    try:
        return _get_fernet().decrypt(cipher_text.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        return None


def generate_api_key() -> tuple[str, str, str]:
    """Return (raw_key, key_prefix, sha256_hash). Raw key is shown once and never stored."""
    raw_secret = secrets.token_urlsafe(32)
    raw_key = f"{API_KEY_PREFIX}{raw_secret}"
    prefix = raw_key[:16]
    key_hash = hash_api_key(raw_key)
    return raw_key, prefix, key_hash


def hash_api_key(raw_key: str) -> str:
    settings = get_settings()
    return hmac.new(
        settings.SECRET_KEY.encode("utf-8"),
        raw_key.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def validate_safe_filename(filename: str) -> str:
    """Prevent path traversal and strip dangerous characters from uploaded filenames."""
    cleaned = filename.replace("\\", "/").split("/")[-1].strip()
    if not cleaned or cleaned in {".", ".."} or "\x00" in cleaned:
        raise ValueError("Invalid filename")
    return cleaned[:255]


def ensure_within_allowed_dirs(target_path: Path, allowed_dirs: list[Path]) -> Path:
    resolved = target_path.resolve()
    for base in allowed_dirs:
        try:
            resolved.relative_to(base.resolve())
            return resolved
        except ValueError:
            continue
    raise PermissionError(f"Path '{resolved}' is outside allowed local import directories")


def validate_endpoint_url(url: str, *, allow_private: bool = True) -> str:
    """Validate HTTP/HTTPS endpoint URL and guard against SSRF / unsupported schemes."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("Endpoint URL must use http or https scheme")
    if not parsed.hostname:
        raise ValueError("Endpoint URL must include a valid hostname")
    host = parsed.hostname.lower()
    # Always block cloud metadata endpoints (AWS/GCP/Azure link-local metadata)
    blocked_hosts = {"169.254.169.254", "metadata.google.internal", "169.254.170.2"}
    if host in blocked_hosts:
        raise ValueError("Access to cloud metadata endpoint is blocked (SSRF protection)")
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_link_local or ip.is_multicast:
            raise ValueError("Link-local and multicast IP addresses are blocked")
        if not allow_private and (ip.is_private or ip.is_loopback):
            raise ValueError("Private/loopback IP addresses are not permitted for this endpoint")
    except ValueError as exc:
        if "blocked" in str(exc) or "permitted" in str(exc):
            raise
    return url.strip()
