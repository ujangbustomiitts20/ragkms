# Changelog — RAG Knowledge Management System (RAG-KMS)

Semua perubahan penting pada proyek ini dicatat mengikuti format *Keep a Changelog*.

## [1.3.0] - 2026-12-30

### Added & Improved — Audit UI/UX & Fitur Produksi (Gelombang 1 & 2)
- **Navigasi & Core UX:**
  - Sidebar terkelompok dalam 4 bagian (*Utama*, *Ingestion & Kurasi*, *Vector & Retrieval*, *Tata Kelola & Sistem*) dengan filter otomatis sesuai role RBAC dan **badge angka live** (*Perlu Review*, *Job Gagal*, *Approval Pending*).
  - Perbaikan Global Search header (`Ctrl+K`) tersinkronisasi penuh ke query URL `/documents?q=`.
  - Penggantian seluruh `confirm()` browser dengan komponen **`ConfirmDialog`** terstandar, `Modal` dengan dukungan `ESC` + klik backdrop + ARIA, **Multi-Toast Stack** dengan tombol tutup, **`Skeleton`**, **`EmptyState`**, dan tombol show/hide password di Login.
  - **10-Step Onboarding Wizard** di Dashboard otomatis mencentang hijau (`✓`) berdasarkan progres statistik nyata.
- **Fitur Produksi Backend & GUI:**
  - **CRUD Penuh Embedding Models** (`PATCH`, `set-default`, `DELETE` + proteksi hapus model default, `device`, `api_key` terenkripsi, `query_instruction`/`document_instruction`, `is_cloud`).
  - **Approval Workflow & Audit Trail:** Menampilkan nama KB/dokumen nyata (`target_name`, `kb_name`), modal **Catatan Keputusan Reviewer** (wajib isi alasan saat menolak), filter Audit Logs & Jobs, serta **Export Audit Logs CSV** (`/api/v1/audit-logs/export`).
  - **API Integration & Signed Webhooks:** Tabel `webhook_endpoints` (`91e4debaaf3b`), dispatch otomatis bertanda tangan **HMAC-SHA256** (`X-RagKms-Signature`) saat KB dipublikasikan/rollback + SSRF guard, tombol **Salin Kode (Copy)** pada 6 snippet (termasuk RAG v1.2+ & Feedback Loop), scope opsional `staging:read`, kedaluwarsa API Key, dan telemetri pemakaian (`query_count`, `avg_latency_ms`).
  - **Dokumen, Import, Review, Retrieval & Backup:** Unduh file asli immutable (`/documents/{id}/download` + per versi), hapus file individual (`×`) & progress bar upload (`0–100%`) di `/import`, navigasi keyboard `←`/`→` di `/review`, **Saved Query Presets** & **Export JSON/CSV** di `/retrieval`, serta **Unduh Arsip Backup (`.tar.gz`)** & pengaturan jadwal backup Celery Beat di `/settings`.
- **User Manuals v1.3 (Live & 5 PDF):**
  - Seluruh 5 panduan Markdown (`USER_MANUAL.md`, `OPERATOR_MANUAL.md`, `REVIEWER_MANUAL.md`, `DEVELOPER_MANUAL.md`, `ADMIN_MANUAL.md`) diperbarui dan seluruh 5 berkas PDF di `docs/manuals/pdf/` digenerate ulang.

## [1.2.0] - 2026-12-30

### Added — 7 Peningkatan Kualitas RAG Production-Grade
1. **Domain Glossary / Kamus Sinonim & Singkatan per KB + Indonesian Light Stemming:**
   - Tabel baru `kb_glossary_terms` (migrasi `dae5532c66c5`) + seeder 16 istilah kelembagaan Indonesia (`perda`, `perwali`, `perbup`, `uu`, `pp`, `ptsp`, `oss`, `nib`, `ktp`, `umkm`, `sop`, `sla`, `ukt`, `krs`, `soc`, `rbac`).
   - API CRUD `/api/v1/glossary` + UI manajemen glosarium di `/metadata`.
   - Ekspansi query otomatis (`use_glossary_expansion=true`) dan normalizer morfologi + stopword Indonesia (`_stem_id_light`, `_tokenize_bm25`).
2. **Cross-Reference Linker & Expansion:**
   - Ekstraksi rujukan internal (`Pasal N`, `ayat (M)`, `dan/atau Pasal`) dan eksternal (`UU/PP/Perda/Perwali/Perbup Nomor X Tahun Y`) pada Document Intelligence & Chunking, plus perbaikan deteksi heading `### Pasal` single-newline.
   - Opsi `expand_references=true` pada Retrieval API & Playground untuk melampirkan `referenced_chunks` secara otomatis.
3. **Near-Duplicate Detection & MMR Diversity Re-Ranking:**
   - Deteksi near-duplicate dokumen (Jaccard 5-shingle `>= 0.85`) pada Stage 15 dan flag `near_duplicate_chunk` pada chunker.
   - Opsi `use_mmr=true` & `mmr_lambda` pada Retrieval API & Playground untuk menjaga keragaman hasil top-K.
4. **Neighbor Context Window (`±N`) & Table Dual-Indexing:**
   - `verbalize_markdown_table()` melampirkan `Ringkasan Baris Tabel:` pada setiap chunk tabel Markdown (dengan metadata `dual_indexed_table: true`) agar pencarian baris/angka akurat.
   - Opsi `expand_neighbors` (`±0..3`) melampirkan `neighbor_before` dan `neighbor_after` dari dokumen sumber.
5. **Temporal & Lifecycle-Aware Retrieval:**
   - Filter `only_active_effective=true`, `as_of_date`, pengecualian status `Dicabut`/`Kedaluwarsa`/`Tidak Berlaku`, dan `recency_boost=true` pada Retrieval API & Playground.
6. **Retrieval Observability, Zero-Hit Analytics & External Feedback Loop:**
   - Tabel baru `retrieval_query_logs` dan `retrieval_feedbacks`.
   - Endpoint `POST /api/v1/retrieval/feedback` (mendukung JWT & `X-API-Key` dari aplikasi RAG eksternal) dan `GET /api/v1/quality/knowledge-bases/{kb_id}/analytics`.
   - Tombol Thumbs-Up/Thumbs-Down di `/retrieval` dan panel **Retrieval Observability & Missed-Query Analytics** di `/quality`.
7. **Real Local Neural Embedding via Ollama (`all-minilm` 384d):**
   - Model `all-minilm:latest` dipasang di Ollama lokal (`127.0.0.1:11434`), di-seed otomatis di `embedding_models`, dan terverifikasi penuh end-to-end dengan Qdrant (`19/19 pytest PASS, 0 skipped`).

## [1.1.0] - 2026-12-30

### Added
- **Paket A — Kelengkapan Fitur GUI Operator/Reviewer/Admin:**
  - Modal **Edit Konfigurasi KB**, modal **Permission Matrix RBAC per KB**, dan tombol 1-klik **Ajukan Approval** pada `/knowledge-bases`.
  - Tombol **Upload Seluruh Folder (`webkitdirectory`)** pada `/import`.
  - Tombol **Upload Versi Baru (v2)**, modal **Riwayat Versi Dokumen**, dan modal **Export 6 Format (`TXT/MD/JSON/JSONL/CSV/HTML`)** pada `/documents`.
  - Overlay/panel **Koordinat & Confidence Bounding Box OCR**, alat bantu rapikan spasi/gabung paragraf, dan modal **Saran Normalisasi AI Lokal (Unified Diff — Wajib Persetujuan Operator)** pada `/review`.
  - **Reorder Chunk (↑/↓)**, **Edit Metadata Chunk**, dan **Preview Halaman Sumber** pada `/chunks`.
  - Panel **Bulk Metadata Editing** dan **Saran Metadata AI Lokal (Verifikasi Operator)** pada `/metadata`.
  - Modal **Edit User / Ubah Role / Reset Password** pada `/users`.
- **Paket B — Production Hardening & Scale:**
  - **Konfigurasi Dinamis Vector Database** (`test-params`, `PATCH`, `set-default`, `DELETE`, routing per KB).
  - **Celery Beat Scheduled Jobs** (`daily-verified-backup`, `nightly-vector-reconciliation`) + layanan `celery-beat` di `docker-compose.yml`.
  - **Dead-Letter Queue (DLQ)** endpoints (`/jobs/dead-letter`, `/jobs/dead-letter/retry-all`) + tab DLQ di `/processing`.
  - **Silent JWT Auto-Refresh** di frontend API client (`api.ts`).
  - Konfigurasi **Nginx HTTPS/TLS 1.2/1.3** (`infra/nginx/nginx.tls.conf`) + generator sertifikat (`scripts/generate_tls_cert.sh`).
  - **Benchmark PDF 1.000 Halaman** (`backend/scripts/benchmark_large_pdf.py`: 1.67 detik total, peak Python heap 8.37 MB).
- **Paket C — AI-Assisted Human-Approved Suggestions, `pgvector`, & Live/PDF User Manuals:**
  - Layanan **AI-Assisted Metadata & Normalization Diff** berbasis Ollama lokal (`backend/app/services/ai_assist.py`, tidak pernah auto-overwrite).
  - Implementasi adapter **PostgreSQL `pgvector`** nyata (`PgVectorAdapter` di `backend/app/adapters/vectordb.py`, aktif bila terhubung ke PostgreSQL dengan ekstensi `vector`).
  - **User Manual Live (`/manual`)** + **5 berkas PDF resmi** (29 halaman manual lengkap + 4 PDF per role + 20 screenshot asli).

## [1.0.0] - 2026-12-30

### Added
- **Dokumentasi & Desain Sistem (M0):**
  - `README.md`, `AGENTS.md`, `ARCHITECTURE.md` (C4, pipeline, sequence, deployment diagrams), `REQUIREMENTS.md`, `ROADMAP.md`, `PROGRESS.md`, `TEST_REPORT.md`, `.env.example`.
  - `docs/DATABASE_DESIGN.md` (ERD & 43 tabel), `docs/API_CONTRACT.md`, `docs/UI_SITEMAP.md`.
  - 5 panduan operasional di `docs/manuals/` (`OPERATOR_MANUAL.md`, `ADMIN_MANUAL.md`, `INSTALLATION_OFFLINE.md`, `BACKUP_RECOVERY.md`, `TROUBLESHOOTING.md`).
- **Backend FastAPI & 43 Tabel Database (M1–M4):**
  - 43 model SQLAlchemy 2.0 + migrasi Alembic awal + seeder idempotent.
  - Autentikasi JWT & API Key (HMAC-SHA256), RBAC (Administrator, Operator, Reviewer, Developer), kontrol izin per Knowledge Base (pre-retrieval), enkripsi secret Fernet, proteksi SSRF/ZIP-bomb/path-traversal/XSS, audit trail, rate limiting.
  - Storage adapter (`local` & `minio`), parser multi-format (PDF PyMuPDF, DOCX, XLSX, PPTX, CSV, HTML/XML, TXT/MD/JSON/RTF, gambar, wrapper LibreOffice), OCR selektif (`rapidocr` PaddleOCR ONNX, `paddleocr`, `tesseract`, `ocrmypdf`), Document Intelligence (parser peraturan Indonesia), normalisasi teks, Intermediate JSON v1.0 & export 6 format.
  - 24-stage idempotent pipeline engine (Automatic/Manual/Semi-Automatic) + Celery worker + live SSE streaming.
  - 14 strategi chunking + Visual Chunk Editor APIs, Embedding provider adapters (`ollama`, `sentence_transformers`, `huggingface_local`, `openai_compatible`, `local_hash`) + fingerprint & cache.
  - Qdrant Vector DB adapter (staging/active index generations, atomic sibling carry-forward, alias switching, deterministic UUIDv5, reindex, reconciliation) + stub jujur `planned` untuk `pgvector`, `milvus`, `chromadb`.
  - Retrieval Engine (Dense, BM25, Hybrid RRF, Metadata filters, Reranker, Parent-Child, Side-by-side comparison).
  - Data Quality 4 pilar + Quality Gate + Evaluation Dataset dengan metrik IR nyata (`NOT EVALUATED` jika belum ada relevance judgment).
  - Approval workflow, Publication & Rollback, Backup/Verify/Restore + CLI `backend/scripts/ops.py`.
- **Frontend Next.js 15.5.7 (M5):**
  - Seluruh 16 menu fungsional + 10-Step Operator Onboarding Wizard, default Bahasa Indonesia + English toggle, 3-Panel Visual Document Review, Visual Chunk Editor, Live SSE Processing Center, Retrieval Playground, Data Quality, API Integration snippets (cURL, Python, LangChain, LlamaIndex, FastAPI).
- **Deployment, Sample Dataset & Testing (M6):**
  - `docker-compose.yml`, `backend/Dockerfile`, `frontend/Dockerfile`, `infra/nginx/nginx.conf`, `Makefile`.
  - Generator 12 dokumen uji (`backend/scripts/generate_sample_dataset.py` -> `sample_data/`).
  - Automated tests (unit, parser, RapidOCR, 14 chunkers, security, RBAC, quality, backup/restore, dan 18-step end-to-end acceptance test).
