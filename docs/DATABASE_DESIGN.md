# Desain Database & ERD — RAG-KMS (43 Tabel)

PostgreSQL bertindak sebagai **authoritative source of truth** untuk seluruh entitas bisnis, dokumen, versi, konten ekstraksi 4-lapisan, chunk, metadata, review, kualitas, approval, publikasi, dan pemetaan vector point.

## Konvensi Desain

- **Primary Key:** UUID (`String(36)` / PostgreSQL `UUID` portable)
- **Timestamps:** `created_at`, `updated_at` (UTC timezone-aware)
- **Soft Deletion:** `deleted_at`, `is_deleted` pada entitas utama (`organizations`, `knowledge_bases`, `documents`, `chunks`, `api_keys`)
- **Keamanan Secret:** Tidak ada password/API key/credential koneksi yang disimpan plain text. Password di-hash menggunakan Argon2/PBKDF2-SHA256; API key disimpan sebagai SHA-256 hash + prefix; kredensial eksternal (Qdrant API key, OpenAI API key, MinIO secret) dienkripsi menggunakan Fernet (`encrypted_*`).
- **Constraints & Indexes:** Foreign key eksplisit dengan `ON DELETE CASCADE` / `SET NULL`, unique constraint untuk mencegah duplikasi (`checksum`, `(document_id, version_number)`, `(chunk_id, generation_id)`), dan index pada kolom filter utama.

## Entity-Relationship Diagram (ERD)

```mermaid
erDiagram
    organizations ||--o{ users : "belongs_to"
    organizations ||--o{ knowledge_bases : "owns"
    users ||--o{ user_roles : "assigned"
    roles ||--o{ user_roles : "granted"
    roles ||--o{ permissions : "defines"

    knowledge_bases ||--o{ knowledge_base_permissions : "access"
    knowledge_bases ||--o{ knowledge_base_versions : "versions"
    knowledge_bases ||--o{ documents : "contains"
    knowledge_bases ||--o{ metadata_schemas : "custom_fields"
    knowledge_bases ||--o{ chunking_configurations : "chunk_configs"
    knowledge_bases ||--o{ index_generations : "generations"
    knowledge_bases ||--o{ publications : "publishes"
    knowledge_bases ||--o{ evaluation_datasets : "evaluates"
    knowledge_bases ||--o{ api_keys : "scoped_keys"

    documents ||--o{ document_versions : "versions"
    document_versions ||--o{ document_pages : "pages"
    document_versions ||--o{ document_sections : "sections"
    document_versions ||--o{ document_blocks : "blocks"
    document_versions ||--o{ extracted_contents : "layers"
    document_versions ||--o{ document_metadata : "metadata"
    document_versions ||--o{ document_reviews : "reviews"
    document_versions ||--o{ processing_jobs : "jobs"
    document_versions ||--o{ chunks : "chunks"
    document_versions ||--o{ quality_reports : "quality"

    processing_jobs ||--o{ processing_stages : "stages"
    processing_stages ||--o{ processing_artifacts : "artifacts"
    processing_jobs ||--o{ processing_logs : "logs"
    pipeline_templates ||--o{ processing_jobs : "uses"

    chunks ||--o{ chunk_versions : "revisions"
    chunks ||--o{ chunk_reviews : "reviews"
    chunks ||--o{ embeddings_registry : "embeddings"
    chunks ||--o{ vector_point_mappings : "points"

    embedding_models ||--o{ embedding_configurations : "configs"
    embedding_configurations ||--o{ embeddings_registry : "produces"

    vector_connections ||--o{ vector_collections : "hosts"
    vector_collections ||--o{ index_generations : "stores"
    index_generations ||--o{ vector_point_mappings : "maps"

    evaluation_datasets ||--o{ evaluation_queries : "queries"
    evaluation_queries ||--o{ relevance_judgments : "judgments"
    evaluation_datasets ||--o{ evaluation_results : "runs"

    publications ||--o{ approvals : "approved_by"
```

## Daftar Lengkap 43 Tabel

### A. Identity, Organization & RBAC (5 Tabel)
1. `organizations` — Data organisasi / unit kerja pemilik knowledge base.
2. `users` — Akun pengguna (email unik, `password_hash`, nama, status aktif, locale `id`/`en`).
3. `roles` — Role sistem (`administrator`, `operator`, `reviewer`, `developer`).
4. `permissions` — Daftar izin granular (`kb:read`, `kb:write`, `kb:publish`, `doc:upload`, `doc:review`, `chunk:edit`, `retrieval:query`, `system:admin`, dll.) terkait role.
5. `user_roles` — Relasi many-to-many antara `users` dan `roles`.

### B. Knowledge Base Management (3 Tabel)
6. `knowledge_bases` — Definisi KB (nama, slug, deskripsi, kategori, bahasa, template, parser/OCR/chunking/embedding/vector config, approval_policy, allow_cloud_ai, active_publication_version, active_index_generation_id, status).
7. `knowledge_base_permissions` — Kontrol akses per KB untuk user atau role (`can_read`, `can_upload`, `can_edit`, `can_review`, `can_approve`, `can_publish`, `can_retrieve`, `can_manage`).
8. `knowledge_base_versions` — Snapshot konfigurasi dan riwayat versi Knowledge Base.

### C. Documents & Document Intelligence (7 Tabel)
9. `documents` — Master dokumen dalam KB (judul, filename, document_type, current_version_number, status 17-state, latest_checksum, soft delete).
10. `document_versions` — Versi dokumen immutable (version_number, storage_backend, storage_key, mime_type, file_size, sha256_checksum, page_count, language, is_password_protected, status, parent_version_id).
11. `document_pages` — Informasi per halaman (page_number, page_type `digital|scanned|mixed|empty`, text_layer_quality, needs_ocr, ocr_engine, ocr_confidence nullable, raw_text, ocr_text, bounding_boxes_json, preview_storage_key, is_irrelevant).
12. `document_sections` — Hierarki outline / struktur dokumen (parent_section_id, level, title, section_type e.g. `bab|bagian|paragraf|pasal|ayat|chapter|heading|lampiran`, numbering, page_start, page_end, reading_order).
13. `document_blocks` — Blok konten terstruktur Intermediate Document Format (block_type, content, page_start, page_end, section_path_json, reading_order, source_reference_json, quality_flags_json, table_data_json, image_meta_json).
14. `extracted_contents` — Menyimpan 3 lapisan konten turunan secara terpisah per versi dokumen (`layer`: `raw_extracted`, `normalized`, `reviewed`), termasuk teks, Markdown, Intermediate JSON v1.0, revision_number, dan editor.
15. `document_reviews` — Catatan review operator/reviewer, status persetujuan review dokumen, perubahan yang dicatat.

### D. Metadata Management (2 Tabel)
16. `metadata_schemas` — Definisi custom metadata field per KB atau global (field_key, label, data_type: `string|integer|float|boolean|date|datetime|enum|multi_select|array`, is_required, default_value, validation_rules_json, is_searchable, is_filterable, template_name).
17. `document_metadata` — Menyimpan 25 field metadata bawaan + `custom_fields_json` per versi dokumen.

### E. 24-Stage Processing Pipeline (5 Tabel)
18. `pipeline_templates` — Template pipeline untuk 8 jenis KB (stage config, mode `automatic|manual|semi_automatic`, default parser/OCR/normalization/chunking).
19. `processing_jobs` — Job pemrosesan dokumen/batch (mode, status, priority, current_stage_number, current_stage_name, progress_percent, config_snapshot_json, worker_id, started_at, finished_at, duration_ms, error_detail, retry_count).
20. `processing_stages` — Detail eksekusi masing-masing dari 24 stage (stage_number, stage_key, stage_name, status, progress_percent, started_at, finished_at, duration_ms, warnings_json, error_detail, retry_count, config_snapshot_json, is_checkpoint).
21. `processing_artifacts` — Input/output artifact per stage (artifact_type, storage_key, content_hash, size_bytes, metadata_json).
22. `processing_logs` — Log terstruktur per job/stage (level `INFO|WARNING|ERROR`, message, details_json, timestamp).

### F. Chunking & Chunk Review (4 Tabel)
23. `chunking_configurations` — Konfigurasi strategi chunking (strategy 1–14, chunk_size, chunk_overlap, min/max size, tokenizer, separator, preserve flags, include context flags, version).
24. `chunks` — Chunk aktif/staging milik dokumen (chunk_index, parent_chunk_id, content, content_hash, token_count, char_count, page_start, page_end, section_title, section_path_json, article_ref, source_reference_json, metadata_json, quality_flags_json, status, is_stale, is_approved).
25. `chunk_versions` — Riwayat revisi setiap pengeditan chunk.
26. `chunk_reviews` — Status validasi/review chunk oleh operator/reviewer.

### G. Embedding & Vector Database (7 Tabel)
27. `embedding_models` — Katalog model embedding (provider `ollama|sentence_transformers|huggingface_local|openai_compatible`, model_identifier, model_version, endpoint, dimension, max_input_tokens, batch_size, device, normalize, query_instruction, doc_instruction, distance_metric, encrypted_api_key).
28. `embedding_configurations` — Konfigurasi embedding aktif + `fingerprint` SHA-256 deterministik (mencegah pencampuran embedding tidak kompatibel).
29. `embeddings_registry` — Cache & registry embedding per `(content_hash, embedding_fingerprint)` untuk reuse incremental indexing.
30. `vector_connections` — Koneksi vector DB (`qdrant` aktif, `pgvector|milvus|chromadb` berstatus `planned`, host/url/local_path, encrypted_api_key, status).
31. `vector_collections` — Metadata collection/alias per KB (collection_name, alias_name, vector_dimension, distance_metric, point_count, status).
32. `index_generations` — Generasi indeks (`staging|validating|active|superseded|rolled_back`) dengan embedding_fingerprint & collection_name.
33. `vector_point_mappings` — Pemetaan deterministik PostgreSQL `chunk_id` <-> Qdrant `point_id` UUIDv5 per `index_generation_id`, status sinkronisasi (`synced|stale|deleted|error`).

### H. Data Quality & Retrieval Evaluation (5 Tabel)
34. `quality_reports` — Laporan kualitas transparan (document_score, metadata_score, chunk_score, vector_score, overall_score, formula_json, thresholds_json, checks_json, gate_passed).
35. `evaluation_datasets` — Dataset evaluasi retrieval milik KB.
36. `evaluation_queries` — Daftar query uji pada dataset evaluasi.
37. `relevance_judgments` — Penilaian relevansi nyata (`expected_document_id`, `expected_chunk_id`, `expected_section`, `relevance_grade`).
38. `evaluation_results` — Hasil eksekusi metrik IR (`precision_at_k`, `recall_at_k`, `hit_rate_at_k`, `mrr`, `ndcg`, `avg_latency_ms`, `status`: `evaluated|not_evaluated`).

### I. Governance, Publication, API & System (5 Tabel)
39. `approvals` — Workflow persetujuan (target_type `document|publication`, policy, required_approvals, decision `pending|approved|rejected`, reviewer_id, notes).
40. `publications` — Versi publikasi KB (publication_version, index_generation_id, status `staging|published|rolled_back|archived`, quality_gate_passed, published_by, published_at, notes).
41. `api_keys` — API key untuk integrasi eksternal (name, key_prefix, key_hash, scopes_json, allowed_kb_ids_json, rate_limit_per_minute, expires_at, last_used_at, is_active).
42. `audit_logs` — Jejak audit seluruh aksi penting (user_id, action, resource_type, resource_id, ip_address, details_json, created_at).
43. `system_settings` — Pengaturan sistem (offline_mode, cloud_ai_enabled, default_locale, backup_schedule, retention, resource_limits).
