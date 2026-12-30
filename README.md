# RAG Knowledge Management System (RAG-KMS)

**RAG-KMS (v1.3.0)** adalah platform web *full-stack production-ready* untuk pengelolaan, pengolahan, kurasi, penjaminan kualitas, dan publikasi dokumen menjadi **Knowledge Base** terstruktur dan terindeks pada *Vector Database* yang siap dikonsumsi oleh berbagai aplikasi **Retrieval-Augmented Generation (RAG)** dan **Large Language Model (LLM)** eksternal.

> **Penting:** RAG-KMS **bukan aplikasi chatbot**. Fokus penuh aplikasi ini adalah *Data Ingestion*, *Document Processing*, *Knowledge Preparation*, *Data Quality*, *Governance*, dan *Vector Database Management*. Aplikasi AI/LLM (*AI Pemda, AI Kampus, AI Desa, SOC Copilot, AI Internal*) bertindak sebagai konsumen eksternal melalui **Knowledge Retrieval API (v1)**.

```text
                  RAG KNOWLEDGE PLATFORM (RAG-KMS v1.3)
                                  │
             Knowledge Retrieval API (v1) + Signed Webhooks
                                  │
        ┌───────────┬─────────────┼─────────────┬───────────┐
        ▼           ▼             ▼             ▼           ▼
    AI Pemda    AI Kampus      AI Desa     SOC Copilot  AI Internal
        │           │             │             │           │
       LLM         LLM           LLM           LLM         LLM
```

![Dashboard Operator & 10-Step Onboarding Wizard](docs/manuals/screenshots/02_operator_dashboard_wizard.png)

---

## Fitur Utama

### 1. 100% Berbasis GUI untuk Operator Non-Teknis
- **17 Menu Fungsional Terkelompok Sesuai Role RBAC** (*Utama*, *Ingestion & Kurasi*, *Vector & Retrieval*, *Tata Kelola & Sistem*) tanpa command line, Python, JSON, SQL, atau akses Qdrant manual.
- **10-Step Operator Onboarding Wizard Otomatis** di Dashboard (mencentang otomatis langkah yang telah selesai berdasarkan data nyata), **Badge Notifikasi Live** di sidebar (*Perlu Review*, *Job Gagal*, *Approval Pending*), **Global Search (`Ctrl+K`)**, dialog konfirmasi aman (`ConfirmDialog` + `ESC`), serta toggle bahasa **Bahasa Indonesia (default) / English**.
- **User Manual Live (`/manual`) & 5 PDF Resmi Siap Cetak** (dilengkapi 21 screenshot asli dan contoh input data per role).

### 2. Multi-Format Ingestion & 24-Stage Idempotent Pipeline
- **Format Lengkap:** PDF (*digital, scan, campuran*), DOCX/DOC, XLSX/XLS, CSV, PPTX/PPT, TXT, Markdown, HTML (sanitasi XSS), JSON, XML, RTF, JPG/JPEG/PNG/TIFF/WEBP, ZIP (*proteksi ZIP bomb & path traversal*), **Upload Seluruh Folder**, **Upload Versi Baru (v2)**, **Import Direktori Lokal**, serta **REST API Ingestion**.
- **24-Stage Pipeline Idempotent:** Mode *Automatic*, *Semi-Automatic*, dan *Manual* dengan checkpoint, retry per stage, **Dead-Letter Queue (DLQ)**, pause/resume, cancel, serta progress real-time (**SSE**).
- **Document Intelligence & Indonesian Regulation Parser:** Mengenali hierarki dokumen dan peraturan Indonesia (*Nama, Nomor, Tahun, BAB, Bagian, Paragraf, Pasal, Ayat, Huruf, Angka, Lampiran*), **Deteksi Near-Duplicate** (Stage 15), serta preservasi 4 lapisan terpisah (**Original Immutable**, **Raw Extracted Immutable**, **Normalized**, **Reviewed**).
- **Selective OCR & Visual 3-Panel Document Review:** OCR hanya untuk halaman scan/campuran menggunakan **RapidOCR (PaddleOCR ONNX)**, PaddleOCR, Tesseract, atau OCRmyPDF (tanpa fabrikasi nilai confidence), overlay **Bounding Box OCR**, navigasi halaman keyboard **`←` / `→`**, unduh file asli, export **6 format** (`TXT/MD/JSON/JSONL/CSV/HTML`), dan **Saran Normalisasi/Metadata AI Lokal (Ollama Diff — wajib disetujui operator)**.

### 3. Chunking, Embedding, & Dynamic Vector Database Management
- **14 Strategi Chunking + Visual Chunk Editor:** Termasuk *Article-Aware* (peraturan), *Parent-Child*, *Semantic*, dan **Table Dual-Indexing** (`Ringkasan Baris Tabel` otomatis untuk tabel Markdown/Excel); dukung edit, split, merge, reorder (`↑`/`↓`), perbandingan strategi A vs B, dan deteksi otomatis `STALE VECTOR`.
- **CRUD Penuh Model Embedding (Local-First):** Mendukung **Ollama Embedding API** (terverifikasi end-to-end dengan model neural lokal **`all-minilm` 384d**), *Sentence Transformers*, *Hugging Face Local*, *OpenAI-Compatible API* (terkunci bila `CLOUD_AI_ENABLED=false`), serta *Local Offline Hash-Projection* lengkap dengan *SHA-256 Fingerprint* anti-mixing, `device` (`cpu`/`cuda`), dan `query_instruction`/`document_instruction`.
- **Konfigurasi Dinamis Vector Database (Tanpa Edit `.env`/Restart):**
  - **Implemented:** **Qdrant** (default; mode Server HTTP/gRPC, Local Embedded, In-Memory, staging/active index generation, alias switching, deterministic UUIDv5, reindex dari PostgreSQL, & rekonsiliasi) dan **PostgreSQL `pgvector`** (`PgVectorAdapter`).
  - **Planned (Ditandai Jujur):** `Milvus` dan `ChromaDB`.

### 4. Retrieval Engine Lanjutan (v1.2+ Production RAG)
- **Dense, BM25 (Stemming & Stopword Indonesia), Hybrid (RRF), Reranker, & Parent-Child Retrieval.**
- **Kamus Glosarium / Sinonim & Singkatan per KB** (seeder 16 istilah kelembagaan seperti `Perda`, `Perwali`, `PTSP`, `NIB`, `OSS`, `SOP`, `SLA`, `UKT`, `SOC`, `RBAC`) dengan ekspansi query otomatis.
- **Cross-Reference Linker & Expansion:** Melampirkan isi `Pasal` rujukan secara otomatis saat `expand_references=true`.
- **MMR Diversity Re-Ranking (`use_mmr`), Neighbor Context Window (`expand_neighbors: ±N`), & Temporal/Lifecycle Filter** (`only_active_effective`, `as_of_date`, pengecualian status `Dicabut`/kedaluwarsa, `recency_boost`).
- **Retrieval Playground:** Perbandingan side-by-side, tombol feedback **👍/👎**, **Saved Query Presets**, serta **Export Hasil (JSON/CSV)**.

### 5. Data Quality, Observability, Governance, Webhooks & Backup
- **4 Pilar Data Quality + Quality Gate Transparan** (`Document`, `Metadata`, `Chunk`, `Vector`) + **Evaluation Dataset** dengan metrik IR nyata (`Precision@K`, `Recall@K`, `Hit Rate@K`, `MRR`, `nDCG` — tampil jujur **`NOT EVALUATED`** jika belum ada *relevance judgment*).
- **Retrieval Observability & External Feedback Loop:** Mencatat query volume, latency, **Zero-Hit / Missed Queries**, dan menerima rating dari aplikasi RAG eksternal via `POST /api/v1/retrieval/feedback`.
- **Approval Workflow, Publikasi, Rollback & Audit CSV:** Persetujuan Reviewer dengan catatan wajib saat penolakan, **Export Audit Logs CSV**, **API Key** ber-scope & telemetri pemakaian, serta **Signed Webhooks (HMAC-SHA256)** otomatis saat KB dipublikasikan atau di-rollback.
- **Backup Terjadwal (Celery Beat) & Recovery:** Backup terverifikasi SHA-256 (Database, file asli, Intermediate JSON, Chunks, konfigurasi, snapshot Qdrant lokal), **Unduh Arsip `.tar.gz`**, dan **Restore** langsung dari GUI.

---

## Arsitektur & Technology Stack

| Lapisan | Teknologi |
| --- | --- |
| **Frontend** | Next.js 15.5.7 (App Router), React 19, TypeScript Strict, Tailwind CSS, TanStack Query v5, Lucide Icons |
| **Backend** | Python 3.12, FastAPI, SQLAlchemy 2.0 (**47 tabel**), Alembic, Pydantic v2, Ruff, Pytest |
| **Database (Source of Truth)** | PostgreSQL 16 (production) / SQLite (dev lokal) |
| **Vector Database** | Qdrant (default), PostgreSQL `pgvector` (`Milvus` & `ChromaDB` berstatus *planned*) |
| **Queue & Scheduler** | Redis + Celery Worker + Celery Beat (scheduled backup & nightly vector reconciliation) |
| **Storage & Proxy** | MinIO / Local Filesystem Adapter, Nginx (HTTP & HTTPS/TLS 1.2/1.3) |
| **Document Intelligence & OCR** | PyMuPDF, Docling, python-docx, openpyxl, python-pptx, BeautifulSoup4, RapidOCR (ONNX), PaddleOCR, Tesseract, LibreOffice Headless |
| **Local AI / Embedding** | Ollama (`all-minilm` 384d, `bge-m3`, `nomic-embed-text`, `qwen3` lokal untuk AI-assist opsional), Sentence Transformers |

---

## Quick Start

### 1. Konfigurasi Environment & Model Neural Lokal (Opsional Ollama)

```bash
cp .env.example .env
# Sesuaikan secret key, kredensial PostgreSQL/MinIO, dan endpoint lokal

# (Opsional, disarankan) Pull model neural embedding lokal di Ollama
ollama pull all-minilm
```

### 2. Menjalankan dengan Docker Compose (Production / On-Premise)

```bash
make setup
make start
make migrate
```

Untuk mengaktifkan **HTTPS/TLS** pada Nginx produksi, lihat `infra/nginx/nginx.tls.conf` dan jalankan `./scripts/generate_tls_cert.sh`.

### 3. Menjalankan Mode Pengembangan Lokal (Tanpa Docker)

```bash
# Backend (FastAPI di :8000)
make backend-setup
make migrate
make backend-dev

# Frontend (Next.js di :3001 / :3000)
make frontend-setup
make frontend-dev
```

### Port Layanan Default

| Layanan | URL Default |
| --- | --- |
| **Web GUI (Next.js)** | `http://localhost:3000` (Docker/Nginx) atau `http://localhost:3001` (lokal) |
| **Backend REST API & Swagger UI** | `http://localhost:8000/docs` (`/api/v1/...`) |
| **Qdrant Vector DB** | `http://localhost:6333/dashboard` |
| **MinIO Console** | `http://localhost:9001` |
| **Ollama Local API** | `http://127.0.0.1:11434` |

---

## Contoh Cepat Konsumsi Knowledge Retrieval API

```bash
curl -X POST "http://localhost:8000/api/v1/retrieval/hybrid" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: rk_live_ISI_API_KEY_ANDA" \
  -d '{
    "knowledge_base_id": "<UUID_KNOWLEDGE_BASE>",
    "query": "Bagaimana syarat NIB dan izin usaha PTSP?",
    "top_k": 5,
    "scope": "published",
    "use_glossary_expansion": true,
    "use_mmr": true,
    "expand_neighbors": 1,
    "expand_references": true,
    "only_active_effective": true,
    "recency_boost": true
  }'
```

---

## Perintah Operasional (`Makefile`)

| Perintah | Deskripsi |
| --- | --- |
| `make setup` | Inisialisasi environment, direktori data, dan dependensi |
| `make start` / `make stop` / `make restart` | Kontrol seluruh stack layanan Docker Compose |
| `make migrate` | Menjalankan migrasi database Alembic (47 tabel) & seeder idempotent |
| `make test` | Menjalankan seluruh suite pengujian backend & frontend |
| `make lint` | Menjalankan `ruff` (backend) & `tsc --noEmit` (frontend) |
| `make build` | Mem-build produksi frontend & image |
| `make backup` | Membuat backup terverifikasi SHA-256 (DB, storage, metadata, Qdrant) |
| `make restore BACKUP_DIR=...` | Memulihkan sistem dari paket backup terverifikasi |
| `make reindex KB_ID=...` | Membangun ulang indeks vector database dari PostgreSQL |

---

## Akun Default (Development / Seed)

> **Peringatan Keamanan:** Segera ganti seluruh kata sandi default sebelum dipakai di lingkungan produksi!

| Email | Password | Role |
| --- | --- | --- |
| `admin@ragkms.local` | `Admin@RagKms2026!` | Administrator |
| `operator@ragkms.local` | `Operator@RagKms2026!` | Operator |
| `reviewer@ragkms.local` | `Reviewer@RagKms2026!` | Reviewer |
| `developer@ragkms.local` | `Developer@RagKms2026!` | Developer |

---

## Ringkasan Verifikasi Kualitas (`v1.3.0`)

- **Automated Backend Suite:** **21/21 PASS (0 skipped)** termasuk 18 *Acceptance Criteria* end-to-end, real RapidOCR pada PDF scan & gambar, seluruh 14 strategi chunking, 7 peningkatan RAG, real Ollama neural semantic search (`all-minilm` 384d + Qdrant), Signed Webhooks, RBAC & SSRF/ZIP-bomb security tests.
- **Benchmark PDF 1.000 Halaman:** Total waktu pemrosesan **1,67 detik** (parse 501 ms, normalisasi 298 ms, struktur 606 ms, chunking 267 ms) dengan puncak heap Python hanya **8,37 MB**.
- **Frontend Build:** `tsc --noEmit` & `next build` lulus **0 error** pada seluruh **20/20** route.

---

## Dokumentasi Lengkap

### Arsitektur & Spesifikasi
- [ARCHITECTURE.md](ARCHITECTURE.md) — Arsitektur sistem, C4, pipeline 24-stage, sequence, dan deployment
- [REQUIREMENTS.md](REQUIREMENTS.md) — Spesifikasi kebutuhan fungsional & non-fungsional
- [ROADMAP.md](ROADMAP.md) — Peta jalan pengembangan & milestone
- [PROGRESS.md](PROGRESS.md) — Progres implementasi terkini (M0–M8) & keterbatasan jujur
- [TEST_REPORT.md](TEST_REPORT.md) — Laporan pengujian lengkap (21/21 PASS + benchmark 1.000 halaman)
- [CHANGELOG.md](CHANGELOG.md) — Catatan rilis `v1.0.0` hingga `v1.3.0`
- [AGENTS.md](AGENTS.md) — Pedoman arsitektur & konvensi pengembangan
- [docs/DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md) — ERD dan spesifikasi skema database (47 tabel di migrasi terkini)
- [docs/API_CONTRACT.md](docs/API_CONTRACT.md) — Kontrak REST API v1 & contoh integrasi
- [docs/UI_SITEMAP.md](docs/UI_SITEMAP.md) — Peta antarmuka menu & 10-step wizard

### User Manual Berdasarkan Role (Live `/manual` & PDF Siap Cetak)
- [docs/manuals/USER_MANUAL.md](docs/manuals/USER_MANUAL.md) — **Indeks User Manual Lengkap** (dilengkapi 21 screenshot asli & matriks role)
- [docs/manuals/OPERATOR_MANUAL.md](docs/manuals/OPERATOR_MANUAL.md) — Panduan Role **Operator**
- [docs/manuals/REVIEWER_MANUAL.md](docs/manuals/REVIEWER_MANUAL.md) — Panduan Role **Reviewer**
- [docs/manuals/DEVELOPER_MANUAL.md](docs/manuals/DEVELOPER_MANUAL.md) — Panduan Role **Developer / API Consumer**
- [docs/manuals/ADMIN_MANUAL.md](docs/manuals/ADMIN_MANUAL.md) — Panduan Role **Administrator**
- **Unduh PDF Resmi:**
  - [RAG-KMS_User_Manual_Lengkap.pdf](docs/manuals/pdf/RAG-KMS_User_Manual_Lengkap.pdf)
  - [RAG-KMS_Manual_Operator.pdf](docs/manuals/pdf/RAG-KMS_Manual_Operator.pdf)
  - [RAG-KMS_Manual_Reviewer.pdf](docs/manuals/pdf/RAG-KMS_Manual_Reviewer.pdf)
  - [RAG-KMS_Manual_Developer.pdf](docs/manuals/pdf/RAG-KMS_Manual_Developer.pdf)
  - [RAG-KMS_Manual_Administrator.pdf](docs/manuals/pdf/RAG-KMS_Manual_Administrator.pdf)

### Panduan Operasional
- [docs/manuals/INSTALLATION_OFFLINE.md](docs/manuals/INSTALLATION_OFFLINE.md) — Instalasi On-Premise & Mode Offline
- [docs/manuals/BACKUP_RECOVERY.md](docs/manuals/BACKUP_RECOVERY.md) — Prosedur Backup, Verifikasi SHA-256, Restore & Reindex
- [docs/manuals/TROUBLESHOOTING.md](docs/manuals/TROUBLESHOOTING.md) — Pemecahan Masalah Umum
