"""Full 18-Step End-to-End Acceptance Test Suite (Section 29 of Specification)."""

from pathlib import Path

from fastapi.testclient import TestClient

from tests.conftest import get_local_hash_model_id, login_headers


def test_full_18_acceptance_criteria_end_to_end(
    client: TestClient, sample_dataset: dict[str, str]
) -> None:
    # 1. Operator login (and Reviewer / Admin for approval & key management)
    op_h = login_headers(client, "operator@ragkms.local", "Operator@RagKms2026!")
    rev_h = login_headers(client, "reviewer@ragkms.local", "Reviewer@RagKms2026!")
    admin_h = login_headers(client, "admin@ragkms.local", "Admin@RagKms2026!")
    model_id = get_local_hash_model_id(client, op_h)

    # 2. Operator creates Knowledge Base (Legal & Regulatory template)
    kb_resp = client.post(
        "/api/v1/knowledge-bases",
        headers=op_h,
        json={
            "name": "Peraturan Daerah Kota Nusantara",
            "template_key": "legal_regulatory",
            "pipeline_mode": "semi_automatic",
            "approval_policy": "reviewer",
            "embedding_model_id": model_id,
        },
    )
    assert kb_resp.status_code == 201, kb_resp.text
    kb_id = kb_resp.json()["id"]

    # 3. Upload digital PDF (Perda Perizinan v1)
    digital_bytes = Path(sample_dataset["digital_pdf"]).read_bytes()
    up_digital = client.post(
        "/api/v1/documents/upload",
        headers=op_h,
        data={"knowledge_base_id": kb_id, "document_type": "regulation"},
        files={"file": ("perda_perizinan.pdf", digital_bytes, "application/pdf")},
    )
    assert up_digital.status_code == 201, up_digital.text
    doc_digital_id = up_digital.json()["document_id"]

    # Verify duplicate detection rejects exact same PDF without duplicating
    dup_resp = client.post(
        "/api/v1/documents/upload",
        headers=op_h,
        data={"knowledge_base_id": kb_id},
        files={"file": ("perda_copy.pdf", digital_bytes, "application/pdf")},
    )
    assert dup_resp.status_code == 201
    assert dup_resp.json()["status"] == "duplicate"

    # 4. Upload scanned PDF (Surat Edaran Scan)
    scan_bytes = Path(sample_dataset["scanned_pdf"]).read_bytes()
    up_scan = client.post(
        "/api/v1/documents/upload",
        headers=op_h,
        data={"knowledge_base_id": kb_id},
        files={"file": ("surat_edaran_scan.pdf", scan_bytes, "application/pdf")},
    )
    assert up_scan.status_code == 201
    doc_scan_id = up_scan.json()["document_id"]

    # 5. System performs parsing & selective OCR (pauses at Stage 17 Human Review in semi_automatic mode)
    proc_dig = client.post(
        f"/api/v1/documents/{doc_digital_id}/process",
        headers=op_h,
        json={"mode": "semi_automatic", "run_sync": True},
    )
    assert proc_dig.status_code == 200
    assert proc_dig.json()["result"]["status"] == "REVIEW_REQUIRED"

    proc_scan = client.post(
        f"/api/v1/documents/{doc_scan_id}/process",
        headers=op_h,
        json={"mode": "semi_automatic", "run_sync": True},
    )
    assert proc_scan.status_code == 200
    assert proc_scan.json()["result"]["status"] == "REVIEW_REQUIRED"

    # Verify OCR ran on scanned PDF with real confidence & extracted text
    scan_content = client.get(f"/api/v1/documents/{doc_scan_id}/content", headers=op_h).json()
    assert scan_content["ocr_summary"]["ocr_pages_count"] == 1
    assert scan_content["pages"][0]["ocr_applied"] is True
    assert scan_content["pages"][0]["ocr_confidence"] is not None

    # 6. Operator corrects extracted content in Visual Review (raw_extracted MUST remain untouched!)
    dig_content_before = client.get(f"/api/v1/documents/{doc_digital_id}/content", headers=op_h).json()
    raw_before = dig_content_before["layers"]["raw_extracted"]["plain_text"]
    reviewed_text = dig_content_before["layers"]["normalized"]["plain_text"] + "\n\nCatatan Operator: Terverifikasi."

    rev_save = client.put(
        f"/api/v1/documents/{doc_digital_id}/review",
        headers=op_h,
        json={"plain_text": reviewed_text, "change_note": "Koreksi operator", "approve_review": True},
    )
    assert rev_save.status_code == 200
    dig_content_after = client.get(f"/api/v1/documents/{doc_digital_id}/content", headers=op_h).json()
    assert dig_content_after["layers"]["raw_extracted"]["plain_text"] == raw_before
    assert "Catatan Operator: Terverifikasi." in dig_content_after["layers"]["reviewed"]["plain_text"]

    # Also approve review on scanned document
    scan_norm = scan_content["layers"]["normalized"]["plain_text"]
    client.put(
        f"/api/v1/documents/{doc_scan_id}/review",
        headers=op_h,
        json={"plain_text": scan_norm, "approve_review": True},
    )

    # 7. System generates chunks (article_aware for regulation, recursive for scanned letter)
    ch_dig = client.post(
        f"/api/v1/documents/{doc_digital_id}/chunk",
        headers=op_h,
        json={"config": {"strategy": "article_aware", "chunk_size": 300, "chunk_overlap": 40, "parent_child": True}},
    )
    assert ch_dig.status_code == 200
    dig_chunks = ch_dig.json()["chunks"]
    assert len(dig_chunks) >= 2

    ch_scan = client.post(
        f"/api/v1/documents/{doc_scan_id}/chunk",
        headers=op_h,
        json={"config": {"strategy": "paragraph_based", "chunk_size": 300}},
    )
    assert ch_scan.status_code == 200
    assert len(ch_scan.json()["chunks"]) >= 1

    # 8. Operator edits a chunk (marks stale) & approves chunks
    leaf_chunk = next(c for c in dig_chunks if not c["is_parent"])
    edit_ch = client.patch(
        f"/api/v1/chunks/{leaf_chunk['id']}",
        headers=op_h,
        json={"content": leaf_chunk["content"] + " (Disetujui operator)"},
    )
    assert edit_ch.status_code == 200
    assert edit_ch.json()["is_stale"] is True
    assert client.post(f"/api/v1/documents/{doc_digital_id}/chunks/approve", headers=op_h).status_code == 200
    assert client.post(f"/api/v1/documents/{doc_scan_id}/chunks/approve", headers=op_h).status_code == 200

    # 9 & 10. System generates embeddings and stores vectors in Qdrant
    idx_dig = client.post(f"/api/v1/documents/{doc_digital_id}/embed-index", headers=op_h).json()
    assert idx_dig["indexed_count"] >= 1
    idx_scan = client.post(f"/api/v1/documents/{doc_scan_id}/embed-index", headers=op_h).json()
    assert idx_scan["indexed_count"] >= 1

    # Verify unpublished KB does NOT leak into production retrieval (scope="published")!
    pre_pub_ret = client.post(
        "/api/v1/retrieval/hybrid",
        headers=op_h,
        json={"knowledge_base_id": kb_id, "query": "prosedur pengajuan izin usaha OSS", "scope": "published"},
    ).json()
    assert pre_pub_ret["results"] == []

    # 11. Staging retrieval returns relevant sources with provenance citations
    staging_ret = client.post(
        "/api/v1/retrieval/hybrid",
        headers=op_h,
        json={
            "knowledge_base_id": kb_id,
            "query": "prosedur pengajuan izin usaha portal OSS Daerah",
            "top_k": 5,
            "scope": "staging",
            "include_parent_context": True,
        },
    ).json()
    assert len(staging_ret["results"]) >= 1
    assert staging_ret["results"][0]["document_id"] == doc_digital_id
    assert staging_ret["results"][0]["citation"]["page_start"] >= 1

    # 12. Reviewer approves data
    app_req = client.post(
        "/api/v1/approvals",
        headers=op_h,
        json={"knowledge_base_id": kb_id, "target_type": "knowledge_base", "target_id": kb_id},
    ).json()
    dec = client.post(
        f"/api/v1/approvals/{app_req['id']}/decide",
        headers=rev_h,
        json={"decision": "approved", "notes": "Data & chunk valid"},
    )
    assert dec.status_code == 200
    assert dec.json()["decision"] == "approved"

    # 13. Knowledge Base published (v1)
    pub_v1 = client.post(
        f"/api/v1/knowledge-bases/{kb_id}/publish",
        headers=rev_h,
        json={"notes": "Publikasi perdana Perda Nusantara"},
    )
    assert pub_v1.status_code == 200, pub_v1.text
    assert pub_v1.json()["publication_version"] == 1

    # 14. External application accesses Retrieval API via API Key
    key_data = client.post(
        "/api/v1/api-keys",
        headers=admin_h,
        json={"name": "AI Pemda External App", "scopes": ["retrieval:read"], "allowed_kb_ids": [kb_id]},
    ).json()
    ext_h = {"X-API-Key": key_data["api_key"]}
    ext_ret = client.post(
        "/api/v1/retrieval/hybrid",
        headers=ext_h,
        json={
            "knowledge_base_id": kb_id,
            "query": "berapa lama verifikasi administratif izin usaha?",
            "top_k": 5,
            "scope": "published",
        },
    )
    assert ext_ret.status_code == 200, ext_ret.text
    ext_json = ext_ret.json()
    assert ext_json["publication_version"] == 1
    assert len(ext_json["results"]) >= 1
    assert any("3 hari kerja" in r["content"] for r in ext_json["results"])

    # 15. Document updated to v2 without duplicate vectors (incremental version update + clean re-index)
    v2_bytes = Path(sample_dataset["v2_pdf"]).read_bytes()
    up_v2 = client.post(
        "/api/v1/documents/upload",
        headers=op_h,
        data={"knowledge_base_id": kb_id, "target_document_id": doc_digital_id},
        files={"file": ("perda_perizinan.pdf", v2_bytes, "application/pdf")},
    )
    assert up_v2.status_code == 201
    assert up_v2.json()["status"] == "new_version"
    assert up_v2.json()["version_number"] == 2

    # Process v2 automatically through indexing into new generation, then publish v2
    proc_v2 = client.post(
        f"/api/v1/documents/{doc_digital_id}/process",
        headers=op_h,
        json={"mode": "automatic", "end_stage": 21, "run_sync": True},
    )
    assert proc_v2.status_code == 200
    reconcile_v2 = client.post(f"/api/v1/vectors/knowledge-bases/{kb_id}/reconcile", headers=op_h).json()
    assert reconcile_v2["orphan_points_found"] == 0

    # Publish v2 & verify rollback to v1 works cleanly
    pub_v2 = client.post(f"/api/v1/knowledge-bases/{kb_id}/publish", headers=rev_h, json={"notes": "v2"}).json()
    assert pub_v2["publication_version"] == 2
    rb = client.post(f"/api/v1/knowledge-bases/{kb_id}/rollback", headers=rev_h, json={}).json()
    assert rb["active_publication_version"] == 1

    # 16. Document deleted without orphan vectors
    del_res = client.delete(f"/api/v1/documents/{doc_scan_id}", headers=op_h)
    assert del_res.status_code == 200
    reconcile_after_del = client.post(f"/api/v1/vectors/knowledge-bases/{kb_id}/reconcile", headers=op_h).json()
    assert reconcile_after_del["orphan_points_found"] == 0
    assert reconcile_after_del["is_consistent"] is True

    # 17. Failed processing (corrupt PDF) fails cleanly and retry mechanism works
    corrupt_bytes = Path(sample_dataset["corrupt_pdf"]).read_bytes()
    up_corrupt = client.post(
        "/api/v1/documents/upload",
        headers=op_h,
        data={"knowledge_base_id": kb_id},
        files={"file": ("corrupt.pdf", corrupt_bytes, "application/pdf")},
    ).json()
    fail_proc = client.post(
        f"/api/v1/documents/{up_corrupt['document_id']}/process",
        headers=op_h,
        json={"mode": "automatic", "run_sync": True},
    ).json()
    assert fail_proc["result"]["status"] == "FAILED"
    assert fail_proc["result"]["failed_stage"] == 4

    # Retry job endpoint executes idempotently
    retry_resp = client.post(f"/api/v1/jobs/{fail_proc['job_id']}/retry?run_sync=true", headers=op_h)
    assert retry_resp.status_code == 200
    assert retry_resp.json()["restarted_from_stage"] == 4

    # 18. Offline mode verified
    health = client.get("/api/v1/system/health").json()
    assert health["status"] == "healthy"
    assert health["offline_mode"] is True
    assert health["cloud_ai_enabled"] is False
