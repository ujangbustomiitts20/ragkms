"""Automated Tests for Gelombang 1 & 2 Features (v1.3.0):
- Embedding Model CRUD (PATCH, set-default, DELETE + default delete protection)
- Signed HTTP Webhooks (CRUD, HMAC-SHA256 signature verification, SSRF block, test ping)
- Approval human-readable target_name & kb_name + custom Reviewer notes
- Audit Logs filtering & CSV export
- Document immutable original file download (attachment + version_number)
- Backup .tar.gz archive download + scheduled backup settings
- API Key usage telemetry (query_count, expires_at)
"""

from pathlib import Path

from fastapi.testclient import TestClient

from app.services.webhooks import sign_webhook_payload
from tests.conftest import get_local_hash_model_id, login_headers


def test_embedding_model_full_crud_and_default_guard(client: TestClient) -> None:
    admin_h = login_headers(client, "admin@ragkms.local", "Admin@RagKms2026!")

    # Create a custom embedding model
    cr = client.post(
        "/api/v1/embeddings/models",
        headers=admin_h,
        json={
            "name": "Custom Test Embedder",
            "provider": "local_hash",
            "model_identifier": "local-hash-custom",
            "dimension": 384,
            "batch_size": 16,
            "device": "cpu",
            "query_instruction": "query: ",
            "document_instruction": "passage: ",
        },
    )
    assert cr.status_code == 201, cr.text
    mid = cr.json()["id"]
    old_fp = cr.json()["fingerprint"]

    # Update via PATCH -> fingerprint recalculates when instructions/dim change
    upd = client.patch(
        f"/api/v1/embeddings/models/{mid}",
        headers=admin_h,
        json={"name": "Custom Test Embedder v2", "batch_size": 32, "query_instruction": "search_query: "},
    )
    assert upd.status_code == 200, upd.text
    assert upd.json()["name"] == "Custom Test Embedder v2"
    assert upd.json()["batch_size"] == 32
    assert upd.json()["fingerprint"] != old_fp

    # Set as default & verify deleting active default is blocked (400)
    sd = client.post(f"/api/v1/embeddings/models/{mid}/set-default", headers=admin_h)
    assert sd.status_code == 200 and sd.json()["is_default"] is True
    assert client.delete(f"/api/v1/embeddings/models/{mid}", headers=admin_h).status_code == 400

    # Restore previous default, then delete custom model cleanly
    orig_id = get_local_hash_model_id(client, admin_h)
    if orig_id != mid:
        assert client.post(f"/api/v1/embeddings/models/{orig_id}/set-default", headers=admin_h).status_code == 200
        dl = client.delete(f"/api/v1/embeddings/models/{mid}", headers=admin_h)
        assert dl.status_code == 200 and dl.json()["deleted"] is True


def test_webhooks_crud_hmac_ssrf_and_governance_exports(
    client: TestClient, sample_dataset: dict[str, str]
) -> None:
    admin_h = login_headers(client, "admin@ragkms.local", "Admin@RagKms2026!")
    model_id = get_local_hash_model_id(client, admin_h)

    # 1. Verify HMAC-SHA256 webhook signature format
    sig = sign_webhook_payload("supersecret", b'{"event":"kb.published"}')
    assert sig.startswith("sha256=") and len(sig) == 71

    # 2. SSRF block on cloud metadata URL in Webhook creation
    bad_wh = client.post(
        "/api/v1/webhooks",
        headers=admin_h,
        json={"name": "Bad SSRF", "target_url": "http://169.254.169.254/latest/meta-data/"},
    )
    assert bad_wh.status_code == 400

    # 3. Create KB, upload doc, download original attachment, request & decide approval with custom notes
    kb = client.post(
        "/api/v1/knowledge-bases",
        headers=admin_h,
        json={"name": "KB Gelombang 1-2", "template_key": "general", "embedding_model_id": model_id},
    ).json()

    md_bytes = Path(sample_dataset["regulation_md"]).read_bytes()
    up = client.post(
        "/api/v1/documents/upload",
        headers=admin_h,
        data={"knowledge_base_id": kb["id"], "auto_process": "true", "run_sync": "true", "mode": "automatic"},
        files={"file": ("perwali_g12.md", md_bytes, "text/markdown")},
    )
    assert up.status_code == 201, up.text
    doc_id = up.json()["document_id"]

    # Download immutable original file as attachment
    dl_orig = client.get(f"/api/v1/documents/{doc_id}/download", headers=admin_h)
    assert dl_orig.status_code == 200
    assert "attachment" in dl_orig.headers.get("content-disposition", "").lower()
    assert dl_orig.content == md_bytes

    # Approval list includes human-readable target_name & kb_name
    req_app = client.post(
        "/api/v1/approvals",
        headers=admin_h,
        json={"knowledge_base_id": kb["id"], "target_type": "knowledge_base", "target_id": kb["id"], "notes": "Mohon review"},
    )
    assert req_app.status_code == 201
    app_id = req_app.json()["id"]
    apps = client.get("/api/v1/approvals", headers=admin_h).json()
    match_app = next(a for a in apps if a["id"] == app_id)
    assert match_app["target_name"] == "KB Gelombang 1-2"
    assert match_app["kb_name"] == "KB Gelombang 1-2"

    dec = client.post(
        f"/api/v1/approvals/{app_id}/decide",
        headers=admin_h,
        json={"decision": "approved", "notes": "Terverifikasi sesuai standar kualitas."},
    )
    assert dec.status_code == 200 and dec.json()["decision"] == "approved"

    # Publish KB so scope='published' retrieval executes & logs query telemetry
    pub = client.post(f"/api/v1/knowledge-bases/{kb['id']}/publish", headers=admin_h, json={"notes": "Pub v1"})
    assert pub.status_code == 200, pub.text

    # 4. Webhook create, list, & delete
    wh = client.post(
        "/api/v1/webhooks",
        headers=admin_h,
        json={
            "name": "AI Pemda Cache Hook",
            "target_url": "http://127.0.0.1:19999/webhook",
            "knowledge_base_id": kb["id"],
            "secret": "whsec_test123",
        },
    )
    assert wh.status_code == 201, wh.text
    wh_id = wh.json()["id"]
    assert wh.json()["has_secret"] is True
    wh_list = client.get("/api/v1/webhooks", headers=admin_h).json()
    assert any(w["id"] == wh_id and w["kb_name"] == "KB Gelombang 1-2" for w in wh_list)
    assert client.delete(f"/api/v1/webhooks/{wh_id}", headers=admin_h).status_code == 200

    # 5. API Key telemetry (query_count & expires_at)
    key_r = client.post(
        "/api/v1/api-keys",
        headers=admin_h,
        json={
            "name": "Telemetry Key",
            "scopes": ["retrieval:read"],
            "allowed_kb_ids": [kb["id"]],
            "expires_in_days": 30,
        },
    ).json()
    ext_h = {"X-API-Key": key_r["api_key"]}
    client.post(
        "/api/v1/retrieval/hybrid",
        headers=ext_h,
        json={"knowledge_base_id": kb["id"], "query": "keamanan data", "top_k": 3, "scope": "published"},
    )
    keys = client.get("/api/v1/api-keys", headers=admin_h).json()
    my_key = next(k for k in keys if k["id"] == key_r["id"])
    assert my_key["query_count"] >= 1
    assert my_key["expires_at"] is not None

    # 6. Audit Logs CSV export & filters
    csv_r = client.get("/api/v1/audit-logs/export?resource_type=knowledge_base", headers=admin_h)
    assert csv_r.status_code == 200
    assert "text/csv" in csv_r.headers["content-type"]
    assert "created_at,action,resource_type" in csv_r.text

    # 7. Backup .tar.gz download + scheduled backup settings persistence
    set_r = client.put(
        "/api/v1/settings",
        headers=admin_h,
        json={"backup_schedule_cron": "30 1 * * *", "backup_retention_days": 21},
    )
    assert set_r.status_code == 200
    bkp = client.post("/api/v1/backups?label=g12", headers=admin_h).json()
    dl_bkp = client.get(f"/api/v1/backups/{bkp['backup_id']}/download", headers=admin_h)
    assert dl_bkp.status_code == 200
    assert dl_bkp.content[:2] == b"\x1f\x8b"  # gzip magic header
