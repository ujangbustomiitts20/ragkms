"""Seed rich live demo data into running RAG-KMS and capture high-res PNG screenshots for all 4 roles."""

import time
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

API_BASE = "http://127.0.0.1:8000/api/v1"
UI_BASE = "http://127.0.0.1:3001"
ROOT_DIR = Path(__file__).resolve().parents[1]
SAMPLE_DIR = ROOT_DIR / "sample_data"
OUT_DIR = ROOT_DIR / "docs" / "manuals" / "screenshots"


def api_login(client: httpx.Client, email: str, password: str) -> dict[str, str]:
    r = client.post(f"{API_BASE}/auth/login", json={"email": email, "password": password})
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def seed_live_demo_data() -> dict[str, str]:
    with httpx.Client(timeout=120.0) as c:
        admin_h = api_login(c, "admin@ragkms.local", "Admin@RagKms2026!")
        op_h = api_login(c, "operator@ragkms.local", "Operator@RagKms2026!")
        rev_h = api_login(c, "reviewer@ragkms.local", "Reviewer@RagKms2026!")

        # Ensure local_hash embedding model is used for fast deterministic demo indexing
        models = c.get(f"{API_BASE}/embeddings/models", headers=admin_h).json()
        hash_model = next(m for m in models if m["provider"] == "local_hash")

        # Add a dynamic secondary Qdrant connection + Planned Milvus profile for Vector DB showcase
        existing_conns = {x["name"] for x in c.get(f"{API_BASE}/vectors/connections", headers=admin_h).json()}
        if "Qdrant Staging Secondary (Local)" not in existing_conns:
            c.post(
                f"{API_BASE}/vectors/connections",
                headers=admin_h,
                json={
                    "name": "Qdrant Staging Secondary (Local)",
                    "adapter_type": "qdrant",
                    "mode": "local",
                    "local_path": "./data/qdrant_staging_secondary",
                    "is_default": False,
                },
            )
        if "Milvus Cluster (Planned)" not in existing_conns:
            c.post(
                f"{API_BASE}/vectors/connections",
                headers=admin_h,
                json={
                    "name": "Milvus Cluster (Planned)",
                    "adapter_type": "milvus",
                    "mode": "server",
                    "url": "http://milvus:19530",
                    "is_default": False,
                },
            )

        # Create 2 Knowledge Bases if not present
        kbs = c.get(f"{API_BASE}/knowledge-bases", headers=admin_h).json()
        kb_perda = next((k for k in kbs if k["name"] == "Peraturan Daerah Kota Nusantara"), None)
        if not kb_perda:
            kb_perda = c.post(
                f"{API_BASE}/knowledge-bases",
                headers=op_h,
                json={
                    "name": "Peraturan Daerah Kota Nusantara",
                    "template_key": "legal_regulatory",
                    "description": "Kumpulan Perda, Perwali, dan Surat Edaran terkait perizinan usaha dan layanan publik.",
                    "pipeline_mode": "semi_automatic",
                    "approval_policy": "reviewer",
                    "embedding_model_id": hash_model["id"],
                },
            ).json()

        if not any(k["name"] == "SOP Pelayanan Publik & Tarif" for k in kbs):
            c.post(
                f"{API_BASE}/knowledge-bases",
                headers=op_h,
                json={
                    "name": "SOP Pelayanan Publik & Tarif",
                    "template_key": "sop_policies",
                    "description": "Standar Operasional Prosedur layanan pengaduan masyarakat dan daftar tarif retribusi.",
                    "pipeline_mode": "semi_automatic",
                    "approval_policy": "reviewer",
                    "embedding_model_id": hash_model["id"],
                },
            )

        kb_id = kb_perda["id"]

        # Create custom metadata schema
        schemas = c.get(f"{API_BASE}/metadata/schemas", headers=admin_h).json()
        if not any(s["field_key"] == "status_peraturan" for s in schemas):
            c.post(
                f"{API_BASE}/metadata/schemas",
                headers=admin_h,
                json={
                    "knowledge_base_id": kb_id,
                    "field_key": "status_peraturan",
                    "label": "Status Keberlakuan Peraturan",
                    "data_type": "enum",
                    "is_required": True,
                    "enum_options": ["Berlaku", "Diubah", "Dicabut"],
                },
            )

        # Upload sample documents
        def ensure_doc(fname: str, mime: str, doc_type: str) -> str:
            fpath = SAMPLE_DIR / fname
            r = c.post(
                f"{API_BASE}/documents/upload",
                headers=op_h,
                data={"knowledge_base_id": kb_id, "document_type": doc_type},
                files={"file": (fname, fpath.read_bytes(), mime)},
            )
            r.raise_for_status()
            return r.json()["document_id"]

        doc_perda_id = ensure_doc("perda_perizinan_digital_v1.pdf", "application/pdf", "regulation")
        doc_scan_id = ensure_doc("surat_edaran_scan.pdf", "application/pdf", "regulation")
        doc_sop_id = ensure_doc("sop_pelayanan_publik.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "sop")
        doc_xlsx_id = ensure_doc("tarif_retribusi.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "general")

        # Update metadata on Perda
        c.put(
            f"{API_BASE}/documents/{doc_perda_id}/metadata",
            headers=op_h,
            json={
                "document_number": "Nomor 7 Tahun 2026",
                "organization": "Pemerintah Kota Nusantara",
                "department": "Bagian Hukum & PTSP",
                "author": "Tim Penyusun Perda",
                "category": "Peraturan",
                "tags": ["perizinan", "oss", "umkm", "retribusi", "digital"],
            },
        )

        # Process, review, chunk, approve, and embed-index documents
        for did, strat in [
            (doc_perda_id, "article_aware"),
            (doc_scan_id, "paragraph_based"),
            (doc_sop_id, "structure_aware"),
            (doc_xlsx_id, "table_aware"),
        ]:
            c.post(f"{API_BASE}/documents/{did}/process", headers=op_h, json={"mode": "semi_automatic", "run_sync": True})
            content = c.get(f"{API_BASE}/documents/{did}/content", headers=op_h).json()
            norm = (content.get("layers", {}).get("normalized") or content.get("layers", {}).get("raw_extracted") or {}).get("plain_text", "")
            if norm:
                c.put(
                    f"{API_BASE}/documents/{did}/review",
                    headers=op_h,
                    json={"plain_text": norm, "change_note": "Terverifikasi oleh operator", "approve_review": True},
                )
            c.post(
                f"{API_BASE}/documents/{did}/chunk",
                headers=op_h,
                json={"config": {"strategy": strat, "chunk_size": 320, "chunk_overlap": 40, "parent_child": strat == "article_aware"}},
            )
            c.post(f"{API_BASE}/documents/{did}/chunks/approve", headers=op_h)
            c.post(f"{API_BASE}/documents/{did}/embed-index", headers=op_h)

        # Create & run Evaluation Dataset so IR metrics show EVALUATED
        datasets = c.get(f"{API_BASE}/quality/datasets?knowledge_base_id={kb_id}", headers=admin_h).json()
        if not datasets:
            ds = c.post(
                f"{API_BASE}/quality/datasets",
                headers=op_h,
                json={"knowledge_base_id": kb_id, "name": "Evaluasi Perda Perizinan 2026"},
            ).json()
            c.post(
                f"{API_BASE}/quality/datasets/{ds['id']}/queries",
                headers=op_h,
                json={"query_text": "prosedur pengajuan izin usaha portal OSS dan verifikasi 3 hari kerja", "expected_document_id": doc_perda_id, "relevance_grade": 2},
            )
            c.post(
                f"{API_BASE}/quality/datasets/{ds['id']}/queries",
                headers=op_h,
                json={"query_text": "batas waktu pelaporan digitalisasi arsip surat edaran", "expected_document_id": doc_scan_id, "relevance_grade": 2},
            )
            c.post(f"{API_BASE}/quality/datasets/{ds['id']}/run", headers=op_h, json={"search_type": "hybrid", "top_k": 5, "scope": "staging"})

        # Approval & Publish v1
        approvals = c.get(f"{API_BASE}/approvals?knowledge_base_id={kb_id}", headers=rev_h).json()
        if not approvals:
            ar = c.post(
                f"{API_BASE}/approvals",
                headers=op_h,
                json={"knowledge_base_id": kb_id, "target_type": "knowledge_base", "target_id": kb_id, "notes": "Mohon review & publikasi Perda Perizinan v1"},
            ).json()
            c.post(f"{API_BASE}/approvals/{ar['id']}/decide", headers=rev_h, json={"decision": "approved", "notes": "Seluruh dokumen & chunk valid."})
            # Also leave 1 pending approval for Reviewer screenshot clarity
            c.post(
                f"{API_BASE}/approvals",
                headers=op_h,
                json={"knowledge_base_id": kb_id, "target_type": "document", "target_id": doc_sop_id, "notes": "Pengajuan persetujuan SOP Pelayanan Publik"},
            )

        kb_now = c.get(f"{API_BASE}/knowledge-bases/{kb_id}", headers=rev_h).json()
        if kb_now["active_publication_version"] == 0:
            c.post(f"{API_BASE}/knowledge-bases/{kb_id}/publish", headers=rev_h, json={"notes": "Publikasi perdana Perda Nusantara v1"})

        # Ensure 1 API Key & 1 Backup exist
        keys = c.get(f"{API_BASE}/api-keys", headers=admin_h).json()
        if not keys:
            c.post(
                f"{API_BASE}/api-keys",
                headers=admin_h,
                json={"name": "AI Pemda Production", "scopes": ["retrieval:read", "kb:read"], "allowed_kb_ids": [kb_id], "rate_limit_per_minute": 60},
            )
        backups = c.get(f"{API_BASE}/backups", headers=admin_h).json()
        if not backups:
            c.post(f"{API_BASE}/backups?label=manual", headers=admin_h)

        return {"kb_id": kb_id, "doc_perda_id": doc_perda_id, "doc_scan_id": doc_scan_id}


def login_ui(page, email: str, password: str) -> None:
    page.goto(UI_BASE, wait_until="networkidle")
    page.evaluate("localStorage.removeItem('ragkms_access_token')")
    page.reload(wait_until="networkidle")
    page.fill('input[type="email"]', email)
    page.fill('input[type="password"]', password)
    page.click('button[type="submit"]')
    page.wait_for_selector("aside", timeout=15000)
    time.sleep(0.8)


def snap(page, filename: str) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / filename
    page.screenshot(path=str(path), full_page=False)
    print(f"Captured: {path.name}")


def main() -> None:
    ids = seed_live_demo_data()
    kb_id = ids["kb_id"]
    doc_perda_id = ids["doc_perda_id"]
    doc_scan_id = ids["doc_scan_id"]

    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path="/usr/bin/google-chrome",
            headless=True,
            args=["--no-sandbox", "--disable-gpu"],
        )
        ctx = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1.5)
        page = ctx.new_page()

        # 01. Login screen
        page.goto(UI_BASE, wait_until="networkidle")
        page.wait_for_selector('input[type="email"]', timeout=15000)
        time.sleep(0.5)
        snap(page, "01_login.png")

        # --- OPERATOR ROLE ---
        login_ui(page, "operator@ragkms.local", "Operator@RagKms2026!")
        snap(page, "02_operator_dashboard_wizard.png")

        page.goto(f"{UI_BASE}/knowledge-bases", wait_until="networkidle")
        time.sleep(0.6)
        snap(page, "03_operator_kb_list.png")

        # Open Create KB modal & expand Advanced Settings
        page.click("text=Buat Knowledge Base")
        time.sleep(0.4)
        page.click("text=Pengaturan Lanjutan")
        time.sleep(0.3)
        snap(page, "04_operator_kb_create_modal.png")
        page.click("text=Batal")

        page.goto(f"{UI_BASE}/import", wait_until="networkidle")
        time.sleep(0.6)
        snap(page, "05_operator_import_dokumen.png")

        page.goto(f"{UI_BASE}/documents", wait_until="networkidle")
        time.sleep(0.6)
        snap(page, "06_operator_document_library.png")

        page.goto(f"{UI_BASE}/processing", wait_until="networkidle")
        time.sleep(0.8)
        first_job = page.locator("div.cursor-pointer").first
        if first_job.count() > 0:
            first_job.click()
            time.sleep(0.8)
        snap(page, "07_operator_processing_center.png")

        # 3-Panel Document Review on Scanned PDF (shows real rendered scan image + OCR confidence!)
        page.goto(f"{UI_BASE}/review?docId={doc_scan_id}", wait_until="networkidle")
        time.sleep(1.2)
        snap(page, "08_operator_document_review_3panel.png")

        # Chunk Editor on Perda (shows Article-Aware Pasal/Ayat + Parent/Child + stats!)
        page.goto(f"{UI_BASE}/chunks?docId={doc_perda_id}", wait_until="networkidle")
        time.sleep(1.0)
        snap(page, "09_operator_chunk_editor.png")

        page.goto(f"{UI_BASE}/metadata", wait_until="networkidle")
        time.sleep(0.6)
        snap(page, "10_operator_metadata.png")

        # --- REVIEWER ROLE ---
        login_ui(page, "reviewer@ragkms.local", "Reviewer@RagKms2026!")

        page.goto(f"{UI_BASE}/history", wait_until="networkidle")
        time.sleep(0.7)
        snap(page, "11_reviewer_approval_workflow.png")

        page.goto(f"{UI_BASE}/quality", wait_until="networkidle")
        time.sleep(0.6)
        page.select_option("select", kb_id)
        time.sleep(1.0)
        snap(page, "12_reviewer_data_quality_eval.png")

        page.goto(f"{UI_BASE}/retrieval", wait_until="networkidle")
        time.sleep(0.6)
        selects = page.locator("select")
        selects.nth(0).select_option(kb_id)
        selects.nth(1).select_option("published")
        page.fill('input[placeholder*="Masukkan query uji"]', "Bagaimana prosedur pengajuan izin usaha dan lama verifikasinya?")
        page.click("text=Uji Retrieval")
        time.sleep(1.2)
        snap(page, "13_reviewer_retrieval_playground.png")

        # --- DEVELOPER ROLE ---
        login_ui(page, "developer@ragkms.local", "Developer@RagKms2026!")

        page.goto(f"{UI_BASE}/retrieval", wait_until="networkidle")
        time.sleep(0.6)
        selects = page.locator("select")
        selects.nth(0).select_option(kb_id)
        selects.nth(1).select_option("published")
        page.fill('input[placeholder*="Masukkan query uji"]', "biaya retribusi izin usaha sektor mikro")
        page.click("text=Mode Perbandingan Side-by-Side")
        page.click("text=Bandingkan A vs B")
        time.sleep(1.2)
        snap(page, "14_developer_retrieval_compare.png")

        page.goto(f"{UI_BASE}/api-integration", wait_until="networkidle")
        time.sleep(0.6)
        snap(page, "15_developer_api_integration.png")

        # --- ADMINISTRATOR ROLE ---
        login_ui(page, "admin@ragkms.local", "Admin@RagKms2026!")

        page.goto(f"{UI_BASE}/vectors", wait_until="networkidle")
        time.sleep(0.8)
        payload_btn = page.locator("button:has-text('Payload')").first
        if payload_btn.count() > 0:
            payload_btn.click()
            time.sleep(0.8)
        snap(page, "16_admin_vector_db_dynamic.png")

        # Open Dynamic Vector DB Config Modal
        page.click("text=Tambah Koneksi Vector DB")
        time.sleep(0.5)
        snap(page, "17_admin_vector_db_modal.png")
        page.click("text=Batal")

        page.goto(f"{UI_BASE}/embeddings", wait_until="networkidle")
        time.sleep(0.6)
        snap(page, "18_admin_embedding_models.png")

        page.goto(f"{UI_BASE}/users", wait_until="networkidle")
        time.sleep(0.6)
        snap(page, "19_admin_user_management.png")

        page.goto(f"{UI_BASE}/settings", wait_until="networkidle")
        time.sleep(0.6)
        snap(page, "20_admin_settings_backup.png")

        browser.close()
    print("All 20 real screenshots captured successfully!")


if __name__ == "__main__":
    main()
