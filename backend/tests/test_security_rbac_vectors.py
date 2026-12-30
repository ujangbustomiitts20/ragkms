"""Security, RBAC, Pre-Retrieval Permissions, Vector Adapters, Data Quality (NOT EVALUATED vs Real IR), & Backup/Restore Tests."""

import io
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.adapters.embeddings import OllamaEmbeddingAdapter
from app.adapters.vectordb import ADAPTER_CAPABILITIES, PlannedVectorAdapter
from app.core.security import validate_endpoint_url, validate_safe_filename
from tests.conftest import get_local_hash_model_id, login_headers


def test_security_guards_ssrf_zip_traversal_cloud_lock(client: TestClient) -> None:
    admin_h = login_headers(client, "admin@ragkms.local", "Admin@RagKms2026!")

    # 1. SSRF cloud metadata block
    with pytest.raises(ValueError, match="SSRF"):
        validate_endpoint_url("http://169.254.169.254/latest/meta-data/")
    with pytest.raises(ValueError):
        validate_endpoint_url("file:///etc/passwd")

    # 2. Safe filename sanitization
    assert validate_safe_filename("../../etc/passwd") == "passwd"

    # 3. Create KB and test ZIP path traversal blocking
    kb = client.post(
        "/api/v1/knowledge-bases",
        headers=admin_h,
        json={"name": "Security Test KB", "template_key": "general"},
    ).json()

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("../../evil.txt", "malicious traversal payload")
    r_zip = client.post(
        "/api/v1/documents/upload",
        headers=admin_h,
        data={"knowledge_base_id": kb["id"]},
        files={"file": ("evil.zip", buf.getvalue(), "application/zip")},
    )
    assert r_zip.status_code == 400
    assert "traversal" in r_zip.text.lower()

    # 4. Cloud AI egress disabled by default (creating cloud embedding model & testing embed must be blocked)
    cloud_m = client.post(
        "/api/v1/embeddings/models",
        headers=admin_h,
        json={
            "name": "External Cloud Model",
            "provider": "openai_compatible",
            "model_identifier": "text-embedding-3-small",
            "endpoint": "https://api.openai.com/v1",
            "api_key": "sk-secret-not-plaintext",
            "dimension": 1536,
            "is_cloud": True,
        },
    )
    assert cloud_m.status_code == 201
    assert cloud_m.json()["has_api_key"] is True
    assert "sk-secret-not-plaintext" not in cloud_m.text

    blocked = client.post(
        f"/api/v1/embeddings/models/{cloud_m.json()['id']}/test-embed",
        headers=admin_h,
        json={"sample_text": "confidential gov doc"},
    )
    assert blocked.status_code == 400
    assert "dinonaktifkan" in blocked.text.lower()


def test_honest_vector_db_adapters(client: TestClient, tmp_path: Path) -> None:
    admin_h = login_headers(client, "admin@ragkms.local", "Admin@RagKms2026!")
    res = client.get("/api/v1/vectors/adapters", headers=admin_h)
    assert res.status_code == 200
    by_type = {a["adapter_type"]: a for a in res.json()}
    assert by_type["qdrant"]["status"] == "implemented"
    assert by_type["pgvector"]["status"] == "implemented"
    for planned in ("milvus", "chromadb"):
        assert by_type[planned]["status"] == "planned"
        stub = PlannedVectorAdapter(planned)
        assert stub.health_check()["ok"] is False
        with pytest.raises(NotImplementedError):
            stub.list_collections()
    assert len(ADAPTER_CAPABILITIES) == 4

    # pgvector test-params validates DSN cleanly without crashing when Postgres is absent
    pgv_check = client.post(
        "/api/v1/vectors/connections/test-params",
        headers=admin_h,
        json={"adapter_type": "pgvector", "mode": "server", "url": "invalid-dsn"},
    )
    assert pgv_check.status_code == 200 and pgv_check.json()["ok"] is False

    # Dynamic Vector DB Configuration tests (test-params, create, update, set-default, assign to KB, delete)
    custom_qdrant_dir = str(tmp_path / "qdrant_dynamic_2")
    tp = client.post(
        "/api/v1/vectors/connections/test-params",
        headers=admin_h,
        json={"adapter_type": "qdrant", "mode": "local", "local_path": custom_qdrant_dir},
    )
    assert tp.status_code == 200 and tp.json()["ok"] is True

    created = client.post(
        "/api/v1/vectors/connections",
        headers=admin_h,
        json={
            "name": "Qdrant Dynamic Secondary",
            "adapter_type": "qdrant",
            "mode": "local",
            "local_path": custom_qdrant_dir,
            "is_default": False,
        },
    )
    assert created.status_code == 201, created.text
    sec_id = created.json()["id"]

    # Update dynamically without restart
    upd = client.patch(
        f"/api/v1/vectors/connections/{sec_id}",
        headers=admin_h,
        json={"name": "Qdrant Dynamic Renamed", "extra_config": {"timeout_sec": 45}},
    )
    assert upd.status_code == 200
    assert upd.json()["name"] == "Qdrant Dynamic Renamed"

    # Switch default dynamically & verify deletion of active default is blocked
    sw = client.post(f"/api/v1/vectors/connections/{sec_id}/set-default", headers=admin_h)
    assert sw.status_code == 200 and sw.json()["is_default"] is True
    assert client.delete(f"/api/v1/vectors/connections/{sec_id}", headers=admin_h).status_code == 400

    # Planned adapter cannot be set as default
    planned_conn = client.post(
        "/api/v1/vectors/connections",
        headers=admin_h,
        json={"name": "Milvus Planned Profile", "adapter_type": "milvus", "mode": "server", "url": "http://milvus:19530"},
    )
    assert planned_conn.status_code == 201
    assert planned_conn.json()["status"] == "planned"
    assert client.post(f"/api/v1/vectors/connections/{planned_conn.json()['id']}/set-default", headers=admin_h).status_code == 400
    assert client.delete(f"/api/v1/vectors/connections/{planned_conn.json()['id']}", headers=admin_h).status_code == 200


def test_rbac_and_pre_retrieval_kb_permissions(client: TestClient, sample_dataset: dict[str, str]) -> None:
    admin_h = login_headers(client, "admin@ragkms.local", "Admin@RagKms2026!")
    dev_h = login_headers(client, "developer@ragkms.local", "Developer@RagKms2026!")
    model_id = get_local_hash_model_id(client, admin_h)

    # Developer cannot create users or KBs
    assert client.get("/api/v1/users", headers=dev_h).status_code == 403
    assert client.post("/api/v1/knowledge-bases", headers=dev_h, json={"name": "Nope"}).status_code == 403

    kb_a = client.post(
        "/api/v1/knowledge-bases",
        headers=admin_h,
        json={"name": "KB Alpha", "template_key": "general", "embedding_model_id": model_id},
    ).json()
    kb_b = client.post(
        "/api/v1/knowledge-bases",
        headers=admin_h,
        json={"name": "KB Beta", "template_key": "general", "embedding_model_id": model_id},
    ).json()

    # Create API key strictly scoped to KB Alpha ONLY
    key_resp = client.post(
        "/api/v1/api-keys",
        headers=admin_h,
        json={"name": "AI Pemda Scoped", "scopes": ["retrieval:read"], "allowed_kb_ids": [kb_a["id"]]},
    ).json()
    api_h = {"X-API-Key": key_resp["api_key"]}

    # Pre-retrieval permission MUST reject KB Beta with 403
    denied = client.post(
        "/api/v1/retrieval/hybrid",
        headers=api_h,
        json={"knowledge_base_id": kb_b["id"], "query": "test", "scope": "published"},
    )
    assert denied.status_code == 403

    # External API key cannot access staging scope without staging:read
    denied_staging = client.post(
        "/api/v1/retrieval/hybrid",
        headers=api_h,
        json={"knowledge_base_id": kb_a["id"], "query": "test", "scope": "staging"},
    )
    assert denied_staging.status_code == 403


def test_quality_not_evaluated_then_real_ir_metrics_and_backup_restore(
    client: TestClient, sample_dataset: dict[str, str]
) -> None:
    admin_h = login_headers(client, "admin@ragkms.local", "Admin@RagKms2026!")
    model_id = get_local_hash_model_id(client, admin_h)

    kb = client.post(
        "/api/v1/knowledge-bases",
        headers=admin_h,
        json={
            "name": "Quality & Backup KB",
            "template_key": "legal_regulatory",
            "pipeline_mode": "automatic",
            "approval_policy": "automatic",
            "embedding_model_id": model_id,
        },
    ).json()

    # Upload & process regulation markdown synchronously
    md_bytes = Path(sample_dataset["regulation_md"]).read_bytes()
    up = client.post(
        "/api/v1/documents/upload",
        headers=admin_h,
        data={"knowledge_base_id": kb["id"], "auto_process": "true", "run_sync": "true", "mode": "automatic"},
        files={"file": ("perwali_keamanan_data.md", md_bytes, "text/markdown")},
    )
    assert up.status_code == 201, up.text
    doc_id = up.json()["document_id"]

    # 1. Quality before evaluation dataset: retrieval_evaluation MUST be NOT_EVALUATED (never fabricated!)
    q_before = client.get(f"/api/v1/quality/knowledge-bases/{kb['id']}", headers=admin_h).json()
    assert q_before["retrieval_evaluation"]["status"] == "NOT_EVALUATED"
    assert q_before["retrieval_evaluation"]["precision_at_k"] is None
    assert q_before["quality_report"]["gate_passed"] is True

    # 2. Empty dataset run MUST also return NOT_EVALUATED
    ds = client.post(
        "/api/v1/quality/datasets",
        headers=admin_h,
        json={"knowledge_base_id": kb["id"], "name": "Eval Set 1"},
    ).json()
    empty_run = client.post(
        f"/api/v1/quality/datasets/{ds['id']}/run",
        headers=admin_h,
        json={"search_type": "hybrid", "top_k": 5, "scope": "published"},
    ).json()
    assert empty_run["status"] == "NOT_EVALUATED"
    assert empty_run["mrr"] is None

    # 3. Add real query & relevance judgment -> run real IR metrics
    q_add = client.post(
        f"/api/v1/quality/datasets/{ds['id']}/queries",
        headers=admin_h,
        json={
            "query_text": "infrastruktur on-premise dan audit trail RBAC",
            "expected_document_id": doc_id,
            "relevance_grade": 2,
        },
    )
    assert q_add.status_code == 201
    real_run = client.post(
        f"/api/v1/quality/datasets/{ds['id']}/run",
        headers=admin_h,
        json={"search_type": "hybrid", "top_k": 5, "scope": "published"},
    ).json()
    assert real_run["status"] == "EVALUATED"
    assert real_run["hit_rate_at_k"] == 1.0
    assert real_run["mrr"] is not None and 0.0 < real_run["mrr"] <= 1.0
    assert real_run["ndcg"] is not None and 0.0 < real_run["ndcg"] <= 1.0

    # 4. Backup, SHA-256 Verify, and Restore
    bkp = client.post("/api/v1/backups?label=test", headers=admin_h)
    assert bkp.status_code == 201, bkp.text
    backup_id = bkp.json()["backup_id"]
    ver = client.post(f"/api/v1/backups/{backup_id}/verify", headers=admin_h).json()
    assert ver["verified"] is True
    rst = client.post(f"/api/v1/backups/{backup_id}/restore", headers=admin_h).json()
    assert rst["verified"] is True


def test_live_manuals_and_pdf_endpoints(client: TestClient) -> None:
    # 1. List available manuals (live markdown + downloadable PDFs)
    r_list = client.get("/api/v1/manuals")
    assert r_list.status_code == 200
    items = {m["slug"]: m for m in r_list.json()}
    for slug in ("complete", "operator", "reviewer", "developer", "administrator"):
        assert slug in items
        assert items[slug]["has_markdown"] is True
        assert items[slug]["has_pdf"] is True
        assert items[slug]["pdf_size_kb"] > 100

    # 2. Fetch live markdown content
    r_md = client.get("/api/v1/manuals/operator")
    assert r_md.status_code == 200
    assert "OPERATOR" in r_md.json()["markdown"].upper()

    # 3. Fetch real screenshot PNG & reject path traversal
    r_img = client.get("/api/v1/manuals/screenshots/01_login.png")
    assert r_img.status_code == 200
    assert r_img.headers["content-type"] == "image/png"
    assert client.get("/api/v1/manuals/screenshots/..%2FUSER_MANUAL.md").status_code in {400, 403, 404}

    # 4. Download real generated PDF
    r_pdf = client.get("/api/v1/manuals/complete/pdf")
    assert r_pdf.status_code == 200
    assert r_pdf.headers["content-type"] == "application/pdf"
    assert r_pdf.content.startswith(b"%PDF")


def test_dlq_chunk_reorder_and_local_ai_suggestion(client: TestClient, sample_dataset: dict[str, str]) -> None:
    admin_h = login_headers(client, "admin@ragkms.local", "Admin@RagKms2026!")
    model_id = get_local_hash_model_id(client, admin_h)
    kb = client.post(
        "/api/v1/knowledge-bases",
        headers=admin_h,
        json={"name": "Paket ABC Test KB", "template_key": "general", "embedding_model_id": model_id},
    ).json()

    # Upload & chunk regulation doc
    up = client.post(
        "/api/v1/documents/upload",
        headers=admin_h,
        data={"knowledge_base_id": kb["id"], "auto_process": "true", "run_sync": "true", "mode": "semi_automatic"},
        files={"file": ("perwali.md", Path(sample_dataset["regulation_md"]).read_bytes(), "text/markdown")},
    ).json()
    doc_id = up["document_id"]

    # Chunk & reorder chunks
    ch = client.post(
        f"/api/v1/documents/{doc_id}/chunk",
        headers=admin_h,
        json={"config": {"strategy": "paragraph_based", "chunk_size": 80}},
    ).json()
    chunk_ids = [c["id"] for c in ch["chunks"]]
    if len(chunk_ids) >= 2:
        reversed_ids = list(reversed(chunk_ids))
        rr = client.post(
            f"/api/v1/documents/{doc_id}/chunks/reorder",
            headers=admin_h,
            json={"ordered_chunk_ids": reversed_ids},
        )
        assert rr.status_code == 200 and rr.json()["reordered"] == len(chunk_ids)

    # Corrupt file triggers DLQ entry & DLQ endpoint lists it cleanly
    up_bad = client.post(
        "/api/v1/documents/upload",
        headers=admin_h,
        data={"knowledge_base_id": kb["id"], "auto_process": "true", "run_sync": "true", "mode": "automatic"},
        files={"file": ("bad.pdf", Path(sample_dataset["corrupt_pdf"]).read_bytes(), "application/pdf")},
    ).json()
    assert up_bad["document_id"]
    dlq = client.get("/api/v1/jobs/dead-letter", headers=admin_h)
    assert dlq.status_code == 200 and len(dlq.json()) >= 1

    # Local Ollama AI-assisted metadata suggestion (NEVER auto-saves; returns draft for operator approval)
    sug = client.post(f"/api/v1/documents/{doc_id}/suggest-metadata", headers=admin_h)
    assert sug.status_code == 200
    body = sug.json()
    assert body["provider"] == "ollama_local"
    if body.get("available"):
        assert body["requires_operator_approval"] is True
        assert isinstance(body["suggestions"], dict)


def test_real_ollama_local_embedding_integration() -> None:
    """Verify real local Ollama connection and neural embedding integration using installed all-minilm."""
    adapter = OllamaEmbeddingAdapter(model_identifier="all-minilm", endpoint="http://127.0.0.1:11434")
    conn = adapter.test_connection()
    if not conn.get("ok"):
        pytest.skip(f"Local Ollama service unavailable: {conn}")
    assert conn["ok"] is True
    assert isinstance(conn["available_models"], list)
    assert conn.get("target_model_installed") is True, f"all-minilm not installed in Ollama: {conn['available_models']}"
    res = adapter.embed_texts(
        [
            "Peraturan daerah tentang perizinan berusaha digital melalui PTSP",
            "Resep masakan tradisional nusantara",
        ]
    )
    assert len(res.vectors) == 2
    assert res.dimension == 384
    # Sanity check real neural vector norm & non-identical semantic vectors
    v1, v2 = res.vectors[0], res.vectors[1]
    assert v1 != v2
    assert any(abs(x) > 0.01 for x in v1)
