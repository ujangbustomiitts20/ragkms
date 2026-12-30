# Kontrak REST API v1 — RAG-KMS

Base URL: `/api/v1`
Dokumentasi interaktif otomatis tersedia di `/docs` (Swagger UI) dan `/openapi.json`.

## Autentikasi & Otorisasi

1. **JWT Bearer Token** (`Authorization: Bearer <access_token>`) — digunakan oleh Web GUI (Operator, Reviewer, Admin, Developer).
2. **API Key** (`X-API-Key: rk_live_...`) — digunakan oleh aplikasi RAG/LLM eksternal (AI Pemda, AI Kampus, AI Desa, SOC Copilot, AI Internal).
3. Seluruh endpoint Retrieval dan Dokumen memverifikasi **Role & Knowledge Base Permission sebelum eksekusi query**.

## Ringkasan Endpoint

### 1. System & Health
- `GET /api/v1/system/health` — Status kesehatan API, DB, Storage, Qdrant, Ollama, OCR engine, LibreOffice, serta metrik CPU/RAM/Disk/GPU.
- `GET /api/v1/system/stats` — Statistik dashboard nyata (KB, dokumen, chunk, vector, job aktif, quality gate).

### 2. Authentication & Users
- `POST /api/v1/auth/login` — Login email & password -> JWT access & refresh token.
- `POST /api/v1/auth/refresh` — Refresh JWT token.
- `GET /api/v1/auth/me` — Profil pengguna aktif, role, dan izin.
- `GET /api/v1/users` | `POST /api/v1/users` | `PATCH /api/v1/users/{id}` | `DELETE /api/v1/users/{id}` — Manajemen user & role (Admin).
- `GET /api/v1/roles` — Daftar role dan permissions.

### 3. Knowledge Base Management
- `GET /api/v1/knowledge-bases/templates` — 8 template KB bawaan.
- `GET /api/v1/knowledge-bases` — Daftar KB sesuai permission pengguna.
- `POST /api/v1/knowledge-bases` — Buat KB baru (dari template atau custom).
- `GET /api/v1/knowledge-bases/{id}` — Detail KB + statistik dokumen/chunk/vector/publikasi.
- `PATCH /api/v1/knowledge-bases/{id}` — Perbarui konfigurasi KB.
- `DELETE /api/v1/knowledge-bases/{id}` — Soft delete KB.
- `GET /api/v1/knowledge-bases/{id}/permissions` | `PUT /api/v1/knowledge-bases/{id}/permissions` — Kelola permission level KB.
- `POST /api/v1/knowledge-bases/{id}/publish` — Publikasikan versi baru KB (memeriksa Quality Gate & Approval).
- `POST /api/v1/knowledge-bases/{id}/rollback` — Rollback active pointer ke publikasi sebelumnya.
- `GET /api/v1/knowledge-bases/{id}/publications` — Riwayat publikasi KB.

### 4. Document Ingestion & Library
- `POST /api/v1/documents/upload` — Single file upload (multipart/form-data + metadata + kb_id).
- `POST /api/v1/documents/bulk-upload` — Multiple file / folder / ZIP upload.
- `POST /api/v1/documents/import-local` — Import file dari direktori lokal yang diizinkan (`ALLOWED_LOCAL_IMPORT_DIRS`).
- `GET /api/v1/documents` — Daftar dokumen (filter KB, status, tipe, bahasa, search, pagination).
- `GET /api/v1/documents/{id}` — Detail dokumen, versi, metadata, halaman, kualitas.
- `DELETE /api/v1/documents/{id}` — Hapus dokumen beserta seluruh vector terkait pada Qdrant tanpa orphan vector.
- `POST /api/v1/documents/bulk-action` — Bulk process / delete / archive / update metadata.
- `GET /api/v1/documents/{id}/original` — Unduh/stream file asli untuk preview.
- `GET /api/v1/documents/{id}/pages/{page_number}/preview` — Render gambar halaman PDF/dokumen untuk panel preview.
- `GET /api/v1/documents/{id}/content` — Ambil 4 lapisan konten (`raw_extracted`, `normalized`, `reviewed`), Intermediate JSON v1.0, pages, sections, blocks.
- `GET /api/v1/documents/{id}/export?format=txt|md|json|jsonl|csv|html` — Export Intermediate Document Format.

### 5. 24-Stage Pipeline & Processing Center
- `POST /api/v1/documents/{id}/process` — Jalankan pipeline (mode `automatic|manual|semi_automatic`, opsi `start_stage`, `end_stage`, `priority`).
- `POST /api/v1/documents/{id}/retry` — Ulangi job atau stage gagal secara idempotent.
- `POST /api/v1/documents/{id}/reindex` — Bangun ulang embedding & vector dokumen.
- `GET /api/v1/jobs` — Daftar processing jobs + statistik queue.
- `GET /api/v1/jobs/{id}` — Detail job + 24 stages + artifacts + logs.
- `GET /api/v1/jobs/{id}/stream` — Server-Sent Events (SSE) real-time progress.
- `POST /api/v1/jobs/{id}/pause` | `resume` | `cancel` | `retry` | `priority` — Kontrol job.
- `POST /api/v1/jobs/{id}/stages/{stage_number}/retry` — Retry stage tertentu.

### 6. Document Review & OCR Re-run
- `PUT /api/v1/documents/{id}/review` — Simpan hasil edit operator pada layer `reviewed` (tidak pernah menimpa `raw_extracted`), mendukung revisi & restore.
- `POST /api/v1/documents/{id}/pages/{page_number}/re-ocr` — Jalankan OCR ulang untuk halaman tertentu.
- `PATCH /api/v1/documents/{id}/pages/{page_number}` — Tandai halaman tidak relevan atau koreksi teks halaman.
- `GET /api/v1/documents/{id}/revisions` — Riwayat revisi konten.

### 7. Chunking Engine & Chunk Editor
- `GET /api/v1/chunking/strategies` — Daftar 14 strategi chunking & parameter defaultnya.
- `POST /api/v1/documents/{id}/chunk` — Jalankan chunking pada dokumen.
- `POST /api/v1/documents/{id}/chunk/compare` — Bandingkan 2 strategi chunking tanpa menimpa chunk aktif.
- `GET /api/v1/documents/{id}/chunks` — Daftar chunk + statistik distribusi token.
- `POST /api/v1/documents/{id}/chunks` — Tambah chunk manual.
- `PATCH /api/v1/chunks/{chunk_id}` — Edit isi/metadata/urutan chunk (menandai vector sebagai `stale`).
- `DELETE /api/v1/chunks/{chunk_id}` — Hapus chunk.
- `POST /api/v1/chunks/merge` — Gabungkan beberapa chunk berurutan.
- `POST /api/v1/chunks/{chunk_id}/split` — Pisahkan chunk pada posisi tertentu.
- `POST /api/v1/documents/{id}/chunks/approve` — Setujui hasil chunking.

### 8. Metadata Management
- `GET /api/v1/metadata/schemas` | `POST /api/v1/metadata/schemas` | `DELETE /api/v1/metadata/schemas/{id}` — Kelola custom metadata schema.
- `PUT /api/v1/documents/{id}/metadata` — Perbarui metadata bawaan + custom dokumen.
- `POST /api/v1/metadata/bulk-update` — Edit metadata massal.

### 9. Embedding Management
- `GET /api/v1/embeddings/models` | `POST /api/v1/embeddings/models` | `PATCH /api/v1/embeddings/models/{id}` | `DELETE /api/v1/embeddings/models/{id}`
- `POST /api/v1/embeddings/models/{id}/test-connection` — Uji koneksi provider embedding.
- `POST /api/v1/embeddings/models/{id}/test-embed` — Uji embedding teks sampel dan tampilkan statistik vektor (dimensi, norm, latency).
- `POST /api/v1/documents/{id}/embed-index` — Hasilkan embedding & simpan ke staging index generation Qdrant.

### 10. Vector Database Management
- `GET /api/v1/vectors/adapters` — Status jujur seluruh adapter (`qdrant`: implemented, `pgvector`/`milvus`/`chromadb`: planned).
- `GET /api/v1/vectors/connections` | `POST /api/v1/vectors/connections` | `POST /api/v1/vectors/connections/{id}/test`
- `GET /api/v1/vectors/collections` | `POST /api/v1/vectors/collections`
- `GET /api/v1/vectors/collections/{name}/points` — Inspeksi point & payload dengan metadata filter.
- `POST /api/v1/vectors/knowledge-bases/{kb_id}/reindex` — Reindex penuh KB dari PostgreSQL.
- `POST /api/v1/vectors/knowledge-bases/{kb_id}/reconcile` — Rekonsiliasi PostgreSQL <-> Qdrant (deteksi & perbaiki orphan/missing/stale vector).

### 11. Retrieval API & Playground
- `POST /api/v1/retrieval/search` — Pencarian dense atau lexical (BM25) dengan pre-retrieval permission check.
- `POST /api/v1/retrieval/hybrid` — Pencarian hybrid (Dense + BM25 + Reciprocal Rank Fusion + optional Reranker + Parent-Child).
- `POST /api/v1/retrieval/compare` — Perbandingan side-by-side (mis. Dense vs Hybrid, strategi A vs B, dengan catatan komparabilitas skor).

Contoh Request `POST /api/v1/retrieval/hybrid`:
```json
{
  "knowledge_base_id": "550e8400-e29b-41d4-a716-446655440000",
  "query": "Bagaimana prosedur pengajuan izin usaha daerah?",
  "top_k": 5,
  "search_type": "hybrid",
  "scope": "published",
  "filters": {
    "document_type": "regulation"
  },
  "include_parent_context": true
}
```

### 12. Data Quality & Evaluation
- `GET /api/v1/quality/knowledge-bases/{kb_id}` — Dashboard kualitas 4 pilar + formula transparan + status quality gate.
- `POST /api/v1/quality/knowledge-bases/{kb_id}/evaluate-quality` — Hitung ulang skor kualitas dokumen/metadata/chunk/vector.
- `GET /api/v1/quality/datasets` | `POST /api/v1/quality/datasets` — Kelola evaluation dataset.
- `POST /api/v1/quality/datasets/{id}/queries` — Tambah query & relevance judgments.
- `POST /api/v1/quality/datasets/{id}/run` — Jalankan evaluasi IR (`Precision@K`, `Recall@K`, `Hit Rate@K`, `MRR`, `nDCG`, atau `NOT EVALUATED`).

### 13. Approval, API Keys, Audit, Settings & Backup
- `GET /api/v1/approvals` | `POST /api/v1/approvals` | `POST /api/v1/approvals/{id}/decide`
- `GET /api/v1/api-keys` | `POST /api/v1/api-keys` | `DELETE /api/v1/api-keys/{id}`
- `GET /api/v1/audit-logs` — Jejak audit & processing history.
- `GET /api/v1/settings` | `PUT /api/v1/settings` — Pengaturan sistem (offline mode, cloud AI lock, locale).
- `GET /api/v1/backups` | `POST /api/v1/backups` | `POST /api/v1/backups/{id}/verify` | `POST /api/v1/backups/{id}/restore`
