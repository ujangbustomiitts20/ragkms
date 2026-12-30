"""Signed HTTP Webhook Dispatcher for KB Publish & Rollback Events (External RAG Cache Invalidation)."""

import hashlib
import hmac
import json
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import decrypt_secret, utcnow, validate_endpoint_url
from app.models.governance import WebhookEndpoint


def sign_webhook_payload(secret: str, body_bytes: bytes) -> str:
    """Compute HMAC-SHA256 hex digest for X-RagKms-Signature header."""
    return "sha256=" + hmac.new(secret.encode("utf-8"), body_bytes, hashlib.sha256).hexdigest()


def deliver_single_webhook(
    db: Session,
    hook: WebhookEndpoint,
    event_type: str,
    payload: dict[str, Any],
    timeout_sec: float = 4.0,
) -> dict[str, Any]:
    """Validate URL (SSRF guard), sign payload, POST event, and persist last delivery status."""
    envelope = {
        "event": event_type,
        "timestamp": utcnow().isoformat(),
        "data": payload,
    }
    body_bytes = json.dumps(envelope, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "X-RagKms-Event": event_type,
        "User-Agent": "RAG-KMS-Webhook/1.3",
    }
    raw_secret = decrypt_secret(hook.encrypted_secret) if hook.encrypted_secret else None
    if raw_secret:
        headers["X-RagKms-Signature"] = sign_webhook_payload(raw_secret, body_bytes)

    hook.last_triggered_at = utcnow()
    try:
        validate_endpoint_url(hook.target_url, allow_private=True)
        resp = httpx.post(hook.target_url, content=body_bytes, headers=headers, timeout=timeout_sec)
        hook.last_status_code = resp.status_code
        hook.last_error = None if resp.status_code < 400 else f"HTTP {resp.status_code}: {resp.text[:200]}"
        db.commit()
        return {
            "webhook_id": hook.id,
            "name": hook.name,
            "delivered": resp.status_code < 400,
            "status_code": resp.status_code,
            "error": hook.last_error,
        }
    except Exception as exc:
        hook.last_status_code = None
        hook.last_error = str(exc)[:300]
        db.commit()
        return {
            "webhook_id": hook.id,
            "name": hook.name,
            "delivered": False,
            "status_code": None,
            "error": hook.last_error,
        }


def dispatch_webhook_event(
    db: Session,
    *,
    event_type: str,
    knowledge_base_id: str,
    payload: dict[str, Any],
) -> list[dict[str, Any]]:
    """Best-effort dispatch to all active webhooks subscribed to this KB (or global) and event."""
    hooks = db.execute(
        select(WebhookEndpoint).where(
            WebhookEndpoint.is_active.is_(True),
            (WebhookEndpoint.knowledge_base_id == knowledge_base_id)
            | (WebhookEndpoint.knowledge_base_id.is_(None)),
        )
    ).scalars().all()
    results: list[dict[str, Any]] = []
    for h in hooks:
        events = list(h.events_json or [])
        if event_type in events or "*" in events:
            results.append(deliver_single_webhook(db, h, event_type, payload))
    return results
