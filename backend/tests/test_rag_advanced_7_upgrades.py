"""End-to-End Automated Tests for All 7 Advanced RAG Engineering Upgrades:
1. Domain Glossary / Acronym Expansion + Indonesian Light Stemming & Stopword Removal
2. Cross-Reference Linker (Pasal / Peraturan) & Retrieval Reference Expansion
3. Near-Duplicate Document & Chunk Detection (Stage 15 + Chunking) + MMR Diversity Re-Ranking
4. Neighbor Context Window Expansion (±N) + Markdown Table Dual-Indexing (Row Verbalization)
5. Temporal & Lifecycle-Aware Retrieval (only_active_effective, as_of_date, status_peraturan, recency_boost)
6. Retrieval Observability (Query Logs, Zero-Hit Analytics) & External Feedback Loop (JWT + X-API-Key)
7. Real Local Neural Semantic Search End-to-End via Ollama all-minilm (384d) + Qdrant
"""

from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.adapters.chunking import run_chunking_engine, verbalize_markdown_table
from app.adapters.document_intelligence import (
    compute_near_duplicate_similarity,
    extract_cross_references,
)
from app.adapters.embeddings import OllamaEmbeddingAdapter
from app.services.retrieval import _stem_id_light, _tokenize_bm25
from tests.conftest import get_local_hash_model_id, login_headers


def test_1_glossary_crud_expansion_and_indonesian_stemming(client: TestClient) -> None:
    # Unit test Indonesian light stemming & stopword removal
    assert _stem_id_light("perizinan") == "izin"
    assert _stem_id_light("pelayanan") == "layan"
    tokens = _tokenize_bm25("Bagaimana pengajuan perizinan yang berlaku untuk usaha?")
    assert "izin" in tokens
    assert "yang" not in tokens
    assert "untuk" not in tokens

    admin_h = login_headers(client, "admin@ragkms.local", "Admin@RagKms2026!")
    model_id = get_local_hash_model_id(client, admin_h)
    kb = client.post(
        "/api/v1/knowledge-bases",
        headers=admin_h,
        json={
            "name": "KB Glossary & Stemming",
            "template_key": "general",
            "pipeline_mode": "automatic",
            "approval_policy": "automatic",
            "embedding_model_id": model_id,
        },
    ).json()

    # Seeded global glossary terms exist (including PTSP, NIB, Perda)
    g_list = client.get("/api/v1/glossary", headers=admin_h, params={"knowledge_base_id": kb["id"]})
    assert g_list.status_code == 200
    terms = {g["term"] for g in g_list.json()}
    assert {"perda", "ptsp", "nib"}.issubset(terms)

    # Create KB-specific glossary acronym & verify deletion works too
    created = client.post(
        "/api/v1/glossary",
        headers=admin_h,
        json={
            "knowledge_base_id": kb["id"],
            "term": "spbe",
            "expansions": ["Sistem Pemerintahan Berbasis Elektronik", "layanan digital pemda"],
            "category": "teknologi",
        },
    )
    assert created.status_code == 201
    term_id = created.json()["id"]

    # Upload document containing full phrase ("Nomor Induk Berusaha", "Pelayanan Terpadu Satu Pintu", "Sistem Pemerintahan Berbasis Elektronik")
    doc_md = (
        b"# Panduan Layanan Perizinan Berusaha\n\n"
        b"Pelaku usaha wajib memiliki Nomor Induk Berusaha yang diterbitkan melalui "
        b"Pelayanan Terpadu Satu Pintu secara daring melalui Sistem Pemerintahan Berbasis Elektronik.\n"
    )
    up = client.post(
        "/api/v1/documents/upload",
        headers=admin_h,
        data={"knowledge_base_id": kb["id"], "auto_process": "true", "run_sync": "true", "mode": "automatic"},
        files={"file": ("panduan_izin.md", doc_md, "text/markdown")},
    )
    assert up.status_code == 201, up.text

    # Query using ONLY acronyms ("NIB PTSP SPBE") -> Glossary expands & matches document!
    ret = client.post(
        "/api/v1/retrieval/hybrid",
        headers=admin_h,
        json={
            "knowledge_base_id": kb["id"],
            "query": "syarat NIB PTSP SPBE",
            "top_k": 5,
            "scope": "published",
            "use_glossary_expansion": True,
        },
    )
    assert ret.status_code == 200, ret.text
    body = ret.json()
    assert body["expanded_query"] is not None
    assert "nomor induk berusaha" in body["expanded_query"].lower()
    assert "sistem pemerintahan berbasis elektronik" in body["expanded_query"].lower()
    assert len(body["matched_glossary"]) >= 3
    assert len(body["results"]) >= 1

    # Delete custom glossary term
    d_res = client.delete(f"/api/v1/glossary/{term_id}", headers=admin_h)
    assert d_res.status_code == 200 and d_res.json()["deleted"] is True


def test_2_cross_reference_linker_and_retrieval_expansion(client: TestClient) -> None:
    sample_text = (
        "Sanksi administratif diberikan kepada pelanggar sebagaimana dimaksud pada Pasal 2 ayat (1) "
        "dan Pasal 5 berdasarkan UU Nomor 27 Tahun 2022 tentang Pelindungan Data Pribadi."
    )
    xrefs = extract_cross_references(sample_text)
    assert any("Pasal 2" in x for x in xrefs["internal_articles"])
    assert any("Pasal 5" in x for x in xrefs["internal_articles"])
    assert any("27" in x and "2022" in x for x in xrefs["external_regulations"])

    admin_h = login_headers(client, "admin@ragkms.local", "Admin@RagKms2026!")
    model_id = get_local_hash_model_id(client, admin_h)
    kb = client.post(
        "/api/v1/knowledge-bases",
        headers=admin_h,
        json={
            "name": "KB Cross-Ref Hukum",
            "template_key": "legal_regulatory",
            "pipeline_mode": "automatic",
            "approval_policy": "automatic",
            "embedding_model_id": model_id,
        },
    ).json()

    reg_md = (
        b"# PERATURAN DAERAH NOMOR 9 TAHUN 2025\n\n"
        b"## BAB I KETENTUAN UMUM\n\n"
        b"### Pasal 1\n"
        b"Dalam Peraturan Daerah ini yang dimaksud dengan Retribusi adalah pungutan daerah atas jasa layanan.\n\n"
        b"### Pasal 2\n"
        b"Kewajiban pembayaran retribusi kebersihan lingkungan ditetapkan sebesar Rp 25.000 per bulan "
        b"dan wajib disetor melalui rekening kas daerah paling lambat tanggal 10 setiap bulan.\n\n"
        b"### Pasal 3\n"
        b"Pelanggaran terhadap kewajiban pembayaran sebagaimana dimaksud pada Pasal 2 dikenakan "
        b"sanksi denda administratif sebesar dua persen per bulan sesuai UU Nomor 1 Tahun 2022.\n"
    )

    up = client.post(
        "/api/v1/documents/upload",
        headers=admin_h,
        data={"knowledge_base_id": kb["id"], "auto_process": "true", "run_sync": "true", "mode": "automatic"},
        files={"file": ("perda_retribusi.md", reg_md, "text/markdown")},
    )
    assert up.status_code == 201, up.text

    # Query targeting Pasal 3 with expand_references=True -> must auto-attach Pasal 2!
    ret = client.post(
        "/api/v1/retrieval/hybrid",
        headers=admin_h,
        json={
            "knowledge_base_id": kb["id"],
            "query": "sanksi denda administratif dua persen pelanggaran",
            "top_k": 5,
            "scope": "published",
            "expand_references": True,
        },
    )
    assert ret.status_code == 200, ret.text
    results = ret.json()["results"]
    assert len(results) >= 1
    pasal3_hit = next((r for r in results if "Pasal 3" in (r.get("article") or "") or "dua persen" in r["content"]), None)
    assert pasal3_hit is not None
    refs = pasal3_hit.get("referenced_chunks") or []
    assert len(refs) >= 1
    assert any("Pasal 2" in (rf.get("article") or "") and "25.000" in rf.get("content", "") for rf in refs)


def test_3_near_duplicate_detection_and_mmr_diversity(client: TestClient) -> None:
    text_a = (
        "Standar operasional prosedur layanan pengaduan masyarakat mencakup penerimaan laporan tertulis maupun daring, "
        "verifikasi dokumen identitas pelapor oleh petugas loket, klasifikasi urgensi masalah berdasarkan kategori layanan, "
        "disposisi otomatis ke bidang teknis terkait di perangkat daerah, pemeriksaan lapangan jika diperlukan oleh tim pemeriksa, "
        "penyelesaian tindak lanjut maksimal tiga hari kerja sejak berkas dinyatakan lengkap, serta notifikasi hasil kepada pelapor."
    )
    text_b = (
        "Standar operasional prosedur layanan pengaduan masyarakat mencakup penerimaan laporan tertulis maupun daring, "
        "verifikasi dokumen identitas pelapor oleh petugas loket, klasifikasi urgensi masalah berdasarkan kategori layanan, "
        "disposisi otomatis ke bidang teknis terkait di perangkat daerah, pemeriksaan lapangan jika diperlukan oleh tim pemeriksa, "
        "penyelesaian tindak lanjut maksimal tiga hari kerja sejak berkas dinyatakan lengkap, serta notifikasi hasil resmi kepada pelapor."
    )
    sim = compute_near_duplicate_similarity(text_a, text_b)
    assert sim >= 0.85

    admin_h = login_headers(client, "admin@ragkms.local", "Admin@RagKms2026!")
    model_id = get_local_hash_model_id(client, admin_h)
    kb = client.post(
        "/api/v1/knowledge-bases",
        headers=admin_h,
        json={
            "name": "KB NearDup & MMR",
            "template_key": "general",
            "pipeline_mode": "automatic",
            "approval_policy": "automatic",
            "embedding_model_id": model_id,
        },
    ).json()

    up1 = client.post(
        "/api/v1/documents/upload",
        headers=admin_h,
        data={"knowledge_base_id": kb["id"], "auto_process": "true", "run_sync": "true", "mode": "automatic"},
        files={"file": ("sop_pengaduan_a.md", f"# SOP Pengaduan Masyarakat\n\n{text_a}\n".encode(), "text/markdown")},
    )
    assert up1.status_code == 201, up1.text

    # Upload near-identical doc (>85% overlap, distinct SHA-256)
    up2 = client.post(
        "/api/v1/documents/upload",
        headers=admin_h,
        data={"knowledge_base_id": kb["id"], "auto_process": "true", "run_sync": "true", "mode": "automatic"},
        files={"file": ("sop_pengaduan_b.md", f"# SOP Pengaduan Masyarakat\n\n{text_b}\n".encode(), "text/markdown")},
    )
    assert up2.status_code == 201, up2.text
    job2_id = up2.json()["job_id"]
    job2 = client.get(f"/api/v1/jobs/{job2_id}", headers=admin_h).json()
    stage15 = next((s for s in job2["stages"] if s["stage_number"] == 15), None)
    assert stage15 is not None
    assert len(stage15["metrics"]["near_duplicates"]) >= 1
    assert any("near-duplicate" in w.lower() for w in (stage15.get("warnings") or []))

    # Upload a third distinct doc on the same topic so MMR selects diverse sources
    doc3 = (
        b"# Kanal Pengaduan & Eskalasi SLA\n\n"
        b"Masyarakat dapat menyampaikan pengaduan melalui portal SP4N LAPOR, call center 112, "
        b"atau loket langsung. Eskalasi otomatis ke Inspektorat berjalan bila melewati batas waktu SLA.\n"
    )
    up3 = client.post(
        "/api/v1/documents/upload",
        headers=admin_h,
        data={"knowledge_base_id": kb["id"], "auto_process": "true", "run_sync": "true", "mode": "automatic"},
        files={"file": ("kanal_pengaduan.md", doc3, "text/markdown")},
    )
    assert up3.status_code == 201

    mmr_ret = client.post(
        "/api/v1/retrieval/hybrid",
        headers=admin_h,
        json={
            "knowledge_base_id": kb["id"],
            "query": "prosedur layanan pengaduan masyarakat SLA",
            "top_k": 3,
            "scope": "published",
            "use_mmr": True,
            "mmr_lambda": 0.6,
        },
    )
    assert mmr_ret.status_code == 200, mmr_ret.text
    body = mmr_ret.json()
    assert body["mmr_applied"] is True
    assert len(body["results"]) >= 2
    assert all(r.get("mmr_score") is not None for r in body["results"])


def test_4_table_dual_indexing_and_neighbor_context_window(client: TestClient) -> None:
    # 1. Unit test Markdown table verbalization & chunk dual-indexing
    md_table = (
        "| Jenis Layanan | Tarif Retribusi | Lama Proses |\n"
        "| --- | --- | --- |\n"
        "| IMB Rumah Tinggal | Rp 500.000 | 5 Hari Kerja |\n"
        "| Izin Reklame Besar | Rp 1.250.000 | 3 Hari Kerja |"
    )
    verb = verbalize_markdown_table(md_table)
    assert "Jenis Layanan: IMB Rumah Tinggal" in verb
    assert "Tarif Retribusi: Rp 500.000" in verb
    assert "Izin Reklame Besar" in verb

    inter = {
        "title": "Daftar Tarif Retribusi",
        "blocks": [
            {
                "block_id": "t1",
                "type": "table",
                "content": md_table,
                "page_start": 1,
                "page_end": 1,
                "section_path": ["Lampiran I"],
                "reading_order": 0,
            }
        ],
    }
    chks = run_chunking_engine(
        intermediate_json=inter,
        plain_text=md_table,
        markdown_text=md_table,
        config={"strategy": "table_aware", "chunk_size": 512},
    )
    assert len(chks) == 1
    assert "Ringkasan Baris Tabel:" in chks[0].content
    assert chks[0].source_reference.get("dual_indexed_table") is True

    # 2. End-to-end neighbor context window (±1)
    admin_h = login_headers(client, "admin@ragkms.local", "Admin@RagKms2026!")
    model_id = get_local_hash_model_id(client, admin_h)
    kb = client.post(
        "/api/v1/knowledge-bases",
        headers=admin_h,
        json={
            "name": "KB Neighbor Window",
            "template_key": "general",
            "pipeline_mode": "automatic",
            "approval_policy": "automatic",
            "embedding_model_id": model_id,
            "chunking_config": {"strategy": "paragraph_based", "chunk_size": 40, "chunk_overlap": 0},
        },
    ).json()

    multi_para = (
        b"# Manual Backup Data\n\n"
        b"Tahap pertama adalah menyiapkan ruang penyimpanan lokal minimal seratus gigabyte dan memastikan koneksi PostgreSQL dalam kondisi sehat sebelum jadwal pencadangan dimulai.\n\n"
        b"Tahap kedua adalah menjalankan utilitas pg_dump dengan format kustom terkompresi serta menghitung checksum SHA-256 untuk verifikasi integritas berkas arsip cadangan.\n\n"
        b"Tahap ketiga adalah memindahkan salinan arsip terenkripsi ke server cadangan terpisah dan melakukan uji pemulihan berkala setiap akhir bulan.\n"
    )
    up = client.post(
        "/api/v1/documents/upload",
        headers=admin_h,
        data={"knowledge_base_id": kb["id"], "auto_process": "true", "run_sync": "true", "mode": "automatic"},
        files={"file": ("manual_backup.md", multi_para, "text/markdown")},
    )
    assert up.status_code == 201, up.text

    ret = client.post(
        "/api/v1/retrieval/hybrid",
        headers=admin_h,
        json={
            "knowledge_base_id": kb["id"],
            "query": "pg_dump checksum SHA-256 integritas arsip",
            "top_k": 3,
            "scope": "published",
            "expand_neighbors": 1,
        },
    )
    assert ret.status_code == 200, ret.text
    hits = ret.json()["results"]
    assert len(hits) >= 1
    top = hits[0]
    assert "pg_dump" in top["content"]
    # Since it's the middle paragraph, it should have neighbor_before and/or neighbor_after
    assert (len(top.get("neighbor_before") or []) + len(top.get("neighbor_after") or [])) >= 1


def test_5_temporal_lifecycle_filtering_and_recency_boost(client: TestClient) -> None:
    admin_h = login_headers(client, "admin@ragkms.local", "Admin@RagKms2026!")
    model_id = get_local_hash_model_id(client, admin_h)
    kb = client.post(
        "/api/v1/knowledge-bases",
        headers=admin_h,
        json={
            "name": "KB Temporal Lifecycle",
            "template_key": "general",
            "pipeline_mode": "automatic",
            "approval_policy": "automatic",
            "embedding_model_id": model_id,
        },
    ).json()

    # Upload OLD expired regulation
    old_doc = client.post(
        "/api/v1/documents/upload",
        headers=admin_h,
        data={"knowledge_base_id": kb["id"], "auto_process": "true", "run_sync": "true", "mode": "automatic"},
        files={
            "file": (
                "tarif_parkir_2018.md",
                b"# Perda Tarif Parkir 2018\n\nTarif parkir kendaraan roda empat ditetapkan sebesar Rp 2.000 sekali parkir.\n",
                "text/markdown",
            )
        },
    ).json()
    old_doc_id = old_doc["document_id"]
    # Mark old doc as expired & revoked in metadata
    past_exp = (date.today() - timedelta(days=365)).isoformat()
    client.put(
        f"/api/v1/documents/{old_doc_id}/metadata",
        headers=admin_h,
        json={
            "effective_date": "2018-01-01",
            "expiration_date": past_exp,
            "custom_fields": {"status_peraturan": "Dicabut"},
        },
    )

    # Upload ACTIVE current regulation
    new_doc = client.post(
        "/api/v1/documents/upload",
        headers=admin_h,
        data={"knowledge_base_id": kb["id"], "auto_process": "true", "run_sync": "true", "mode": "automatic"},
        files={
            "file": (
                "tarif_parkir_2025.md",
                b"# Perda Tarif Parkir 2025\n\nTarif parkir kendaraan roda empat ditetapkan sebesar Rp 5.000 sekali parkir.\n",
                "text/markdown",
            )
        },
    ).json()
    new_doc_id = new_doc["document_id"]
    future_exp = (date.today() + timedelta(days=730)).isoformat()
    client.put(
        f"/api/v1/documents/{new_doc_id}/metadata",
        headers=admin_h,
        json={
            "effective_date": (date.today() - timedelta(days=30)).isoformat(),
            "expiration_date": future_exp,
            "custom_fields": {"status_peraturan": "Berlaku"},
        },
    )

    # Without temporal filter -> both docs appear
    all_ret = client.post(
        "/api/v1/retrieval/hybrid",
        headers=admin_h,
        json={
            "knowledge_base_id": kb["id"],
            "query": "tarif parkir kendaraan roda empat",
            "top_k": 10,
            "scope": "published",
            "only_active_effective": False,
        },
    ).json()
    all_doc_ids = {r["document_id"] for r in all_ret["results"]}
    assert old_doc_id in all_doc_ids and new_doc_id in all_doc_ids

    # With only_active_effective=True + recency_boost=True -> expired/revoked doc is strictly EXCLUDED!
    active_ret = client.post(
        "/api/v1/retrieval/hybrid",
        headers=admin_h,
        json={
            "knowledge_base_id": kb["id"],
            "query": "tarif parkir kendaraan roda empat",
            "top_k": 10,
            "scope": "published",
            "only_active_effective": True,
            "recency_boost": True,
        },
    ).json()
    active_doc_ids = {r["document_id"] for r in active_ret["results"]}
    assert new_doc_id in active_doc_ids
    assert old_doc_id not in active_doc_ids


def test_6_retrieval_observability_zero_hit_and_feedback_loop(client: TestClient) -> None:
    admin_h = login_headers(client, "admin@ragkms.local", "Admin@RagKms2026!")
    model_id = get_local_hash_model_id(client, admin_h)
    kb = client.post(
        "/api/v1/knowledge-bases",
        headers=admin_h,
        json={
            "name": "KB Observability & Feedback",
            "template_key": "general",
            "pipeline_mode": "automatic",
            "approval_policy": "automatic",
            "embedding_model_id": model_id,
        },
    ).json()

    up = client.post(
        "/api/v1/documents/upload",
        headers=admin_h,
        data={"knowledge_base_id": kb["id"], "auto_process": "true", "run_sync": "true", "mode": "automatic"},
        files={
            "file": (
                "sop_cuti.md",
                b"# SOP Pengajuan Cuti Pegawai\n\nPegawai mengajukan cuti tahunan minimal tujuh hari sebelum pelaksanaan.\n",
                "text/markdown",
            )
        },
    )
    assert up.status_code == 201

    # Issue an external API Key scoped to this KB
    api_key = client.post(
        "/api/v1/api-keys",
        headers=admin_h,
        json={"name": "External App Feedback Key", "scopes": ["retrieval:read"], "allowed_kb_ids": [kb["id"]]},
    ).json()["api_key"]
    ext_h = {"X-API-Key": api_key}

    # 1. Normal hit query via external API key
    r_hit = client.post(
        "/api/v1/retrieval/hybrid",
        headers=ext_h,
        json={"knowledge_base_id": kb["id"], "query": "pengajuan cuti tahunan pegawai", "top_k": 5, "scope": "published"},
    )
    assert r_hit.status_code == 200
    hit_body = r_hit.json()
    assert hit_body["query_log_id"] is not None
    assert len(hit_body["results"]) >= 1
    chunk_id = hit_body["results"][0]["chunk_id"]

    # 2. Zero-hit lexical query
    r_zero = client.post(
        "/api/v1/retrieval/search",
        headers=ext_h,
        json={
            "knowledge_base_id": kb["id"],
            "query": "xyzzyquantumfluxcapacitor999",
            "search_type": "bm25",
            "top_k": 5,
            "scope": "published",
        },
    )
    assert r_zero.status_code == 200
    assert len(r_zero.json()["results"]) == 0

    # 3. Submit relevant feedback via X-API-Key & irrelevant feedback via JWT
    fb1 = client.post(
        "/api/v1/retrieval/feedback",
        headers=ext_h,
        json={
            "knowledge_base_id": kb["id"],
            "query_log_id": hit_body["query_log_id"],
            "chunk_id": chunk_id,
            "query_text": "pengajuan cuti tahunan pegawai",
            "rating": "relevant",
            "comment": "Tepat menjawab prosedur cuti",
        },
    )
    assert fb1.status_code == 201 and fb1.json()["recorded"] is True

    fb2 = client.post(
        "/api/v1/retrieval/feedback",
        headers=admin_h,
        json={
            "knowledge_base_id": kb["id"],
            "query_text": "xyzzyquantumfluxcapacitor999",
            "rating": "irrelevant",
        },
    )
    assert fb2.status_code == 201

    # 4. Query Observability Analytics dashboard endpoint
    an = client.get(f"/api/v1/quality/knowledge-bases/{kb['id']}/analytics", headers=admin_h)
    assert an.status_code == 200, an.text
    stats = an.json()
    assert stats["total_queries"] >= 2
    assert stats["zero_hit_count"] >= 1
    assert any(m["query"] == "xyzzyquantumfluxcapacitor999" for m in stats["top_missed_queries"])
    assert stats["feedback_summary"]["total"] == 2
    assert stats["feedback_summary"]["relevant"] == 1
    assert stats["feedback_summary"]["irrelevant"] == 1
    assert stats["feedback_summary"]["approval_rate"] == 0.5


def test_7_real_ollama_neural_semantic_search_end_to_end(client: TestClient) -> None:
    """Full end-to-end neural embedding & semantic search using real local Ollama all-minilm (384d) + Qdrant."""
    adapter = OllamaEmbeddingAdapter(model_identifier="all-minilm", endpoint="http://127.0.0.1:11434")
    conn = adapter.test_connection()
    assert conn.get("ok") is True and conn.get("target_model_installed") is True, (
        f"Ollama all-minilm harus aktif di 127.0.0.1:11434: {conn}"
    )

    admin_h = login_headers(client, "admin@ragkms.local", "Admin@RagKms2026!")
    models = client.get("/api/v1/embeddings/models", headers=admin_h).json()
    ollama_model = next((m for m in models if m["provider"] == "ollama" and m["model_identifier"] == "all-minilm"), None)
    assert ollama_model is not None, "Seeded Ollama all-minilm model not found"

    # Test API test-embed directly against real Ollama
    te = client.post(
        f"/api/v1/embeddings/models/{ollama_model['id']}/test-embed",
        headers=admin_h,
        json={"sample_text": "Cybersecurity incident response procedure for network intrusion"},
    )
    assert te.status_code == 200, te.text
    assert te.json()["preview"]["dimension"] == 384

    # Create KB pinned to real Ollama all-minilm neural model
    kb = client.post(
        "/api/v1/knowledge-bases",
        headers=admin_h,
        json={
            "name": "KB Neural Semantic (all-minilm)",
            "template_key": "general",
            "pipeline_mode": "automatic",
            "approval_policy": "automatic",
            "embedding_model_id": ollama_model["id"],
        },
    ).json()

    # Upload two semantically distinct English/bilingual docs (zero lexical overlap on query!)
    doc_sec = (
        b"# Network Intrusion Containment Playbook\n\n"
        b"When ransomware or unauthorized lateral movement is detected on an endpoint, "
        b"immediately isolate the host VLAN, revoke compromised Active Directory tokens, "
        b"and preserve volatile memory dumps for digital forensics.\n"
    )
    doc_hr = (
        b"# Annual Employee Vacation Policy\n\n"
        b"Full-time staff members receive twelve days of paid holiday leave per calendar year. "
        b"Requests should be submitted through the human resources portal two weeks ahead.\n"
    )

    u1 = client.post(
        "/api/v1/documents/upload",
        headers=admin_h,
        data={"knowledge_base_id": kb["id"], "auto_process": "true", "run_sync": "true", "mode": "automatic"},
        files={"file": ("soc_playbook.md", doc_sec, "text/markdown")},
    )
    u2 = client.post(
        "/api/v1/documents/upload",
        headers=admin_h,
        data={"knowledge_base_id": kb["id"], "auto_process": "true", "run_sync": "true", "mode": "automatic"},
        files={"file": ("hr_vacation.md", doc_hr, "text/markdown")},
    )
    assert u1.status_code == 201 and u2.status_code == 201

    # Pure DENSE neural semantic query with DIFFERENT wording ("malware cyberattack server quarantine")
    ret = client.post(
        "/api/v1/retrieval/search",
        headers=admin_h,
        json={
            "knowledge_base_id": kb["id"],
            "query": "malware cyberattack server quarantine",
            "search_type": "dense",
            "top_k": 2,
            "scope": "published",
            "use_glossary_expansion": False,
        },
    )
    assert ret.status_code == 200, ret.text
    res = ret.json()
    assert res["embedding_model"] == "all-minilm"
    assert len(res["results"]) == 2
    # Neural embeddings MUST rank SOC playbook #1 ahead of HR vacation policy!
    assert res["results"][0]["filename"] == "soc_playbook.md"
    assert res["results"][0]["score"] > res["results"][1]["score"]
