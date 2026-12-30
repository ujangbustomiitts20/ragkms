# RAG Knowledge Management System (RAG-KMS)

**RAG-KMS** adalah platform *production-ready* untuk pengelolaan, pengolahan, penjaminan kualitas, dan publikasi dokumen menjadi *knowledge base* terstruktur dan terindeks pada *vector database* yang siap dikonsumsi oleh berbagai aplikasi **Retrieval-Augmented Generation (RAG)** dan **Large Language Model (LLM)** eksternal.

> **Penting:** RAG-KMS **bukan aplikasi chatbot**. Aplikasi ini berfokus pada *Data Ingestion*, *Document Processing*, *Knowledge Preparation*, *Data Quality*, dan *Vector Database Management*. Chatbot/LLM (AI Pemda, AI Kampus, AI Desa, SOC Copilot, AI Internal) merupakan konsumen eksternal melalui **Knowledge Retrieval API**.

```
                  RAG KNOWLEDGE PLATFORM (RAG-KMS)
                                │
                    Knowledge Retrieval API (v1)
                                │
       ┌───────────┬────────────┼────────────┬───────────┐
       ▼           ▼            ▼            ▼           ▼
   AI Pemda    AI Kampus     AI Desa    SOC Copilot  AI Internal
       │           │            │            │           │
      LLM         LLM          LLM          LLM         LLM
```

## Fitur Utama

- **100% Berbasis GUI untuk Operator Nonteknis** — Tidak perlu CLI, Python, JSON, SQL, atau akses langsung ke Qdrant. Tersedia **10-Step Operator Onboarding Wizard** dan antarmuka default **Bahasa Indonesia** (dengan dukungan **English**).
- **Multi-User & Multi-Knowledge Base dengan RBAC** — Role Administrator, Operator, Reviewer, dan Developer/API Consumer dengan kontrol akses hingga level Knowledge Base.
- **Ingestion Multi-Format** — PDF (digital, scan, campuran), DOCX/DOC, XLSX/XLS, CSV, PPTX/PPT, TXT, Markdown, HTML, JSON, XML, RTF, JPG/JPEG/PNG/TIFF/WEBP, ZIP, folder upload, bulk import, import direktori lokal yang diizinkan, serta REST API ingestion.
- **24-Stage Configurable & Idempotent Pipeline** — Mendukung mode Automatic, Manual, dan Semi-Automatic dengan checkpoint, retry, cancel, pause/resume, dan live progress (SSE).
- **Document Intelligence & Indonesian Regulation Parser** — Mengenali struktur dokumen (judul, heading, tabel, caption, reading order) dan struktur peraturan Indonesia (Nama, Nomor, Tahun, BAB, Bagian, Paragraf, Pasal, Ayat, Huruf, Angka, Lampiran).
- **Selective OCR** — Deteksi halaman digital vs scan per halaman, OCR dengan RapidOCR (PaddleOCR ONNX), PaddleOCR, Tesseract, atau OCRmyPDF; tanpa fabrikasi skor confidence.
- **Visual Document Review (3 Panel)** — Preview dokumen asli, editor teks/Markdown/struktur/metadata, preservasi 4 versi konten (*Original*, *Raw Extracted*, *Normalized*, *Reviewed*).
- **Configurable Chunking Engine & Visual Chunk Editor** — 14 strategi chunking (termasuk *Article-aware* untuk peraturan dan *Parent-child*), perbandingan strategi, deteksi chunk stale.
- **Embedding & Vector Database Adapters** — Ollama, Sentence Transformers, HuggingFace local, OpenAI-compatible; Qdrant sebagai default production adapter (mendukung alias switching / index generation & rollback); status transparan untuk adapter lain (`pgvector`, `Milvus`, `ChromaDB` berstatus *planned*).
- **Retrieval Playground & Data Quality** — Dense, BM25 lexical, Hybrid (RRF), Parent-Child retrieval, perbandingan side-by-side, Quality Gate sebelum publikasi, evaluasi IR nyata (`Precision@K`, `Recall@K`, `Hit Rate@K`, `MRR`, `nDCG`, atau `NOT EVALUATED` jika belum ada evaluation dataset).
- **Local-First & Offline-Ready** — Dirancang untuk deployment on-premise (Ubuntu 24.04, NVIDIA RTX 3060 12 GB / CPU fallback, PostgreSQL, Qdrant, Redis, MinIO, Ollama), tanpa pengiriman data ke cloud secara default.

## Quick Start

### 1. Konfigurasi Environment

```bash
cp .env.example .env
# Sesuaikan secret key, database credentials, dan endpoint layanan lokal
```

### 2. Menjalankan dengan Docker Compose (Production / On-Premise)

```bash
make setup
make start
make migrate
```

### 3. Menjalankan Mode Pengembangan Lokal (Tanpa Docker)

```bash
# Backend (Python 3.12 + uv)
make backend-setup
make migrate
make backend-dev

# Frontend (Next.js 15 + TypeScript)
make frontend-setup
make frontend-dev
```

### Perintah Operasional Terdokumentasi

| Perintah | Deskripsi |
| --- | --- |
| `make setup` | Inisialisasi environment, direktori data, dan dependensi |
| `make start` | Menjalankan seluruh stack layanan (Docker Compose) |
| `make stop` | Menghentikan seluruh layanan |
| `make restart` | Memulai ulang seluruh layanan |
| `make migrate` | Menjalankan migrasi database Alembic dan seed awal |
| `make test` | Menjalankan seluruh suite pengujian backend & frontend |
| `make lint` | Menjalankan linter & type checker backend & frontend |
| `make build` | Mem-build produksi frontend & image |
| `make backup` | Membuat backup PostgreSQL, storage dokumen, metadata & Qdrant |
| `make restore BACKUP_DIR=...` | Memulihkan sistem dari direktori backup |
| `make reindex KB_ID=...` | Membangun ulang indeks vector database dari PostgreSQL |

## Akun Default (Development / Seed)

> Segera ganti seluruh kata sandi di lingkungan produksi!

| Email | Password | Role |
| --- | --- | --- |
| `admin@ragkms.local` | `Admin@RagKms2026!` | Administrator |
| `operator@ragkms.local` | `Operator@RagKms2026!` | Operator |
| `reviewer@ragkms.local` | `Reviewer@RagKms2026!` | Reviewer |
| `developer@ragkms.local` | `Developer@RagKms2026!` | Developer |

## Dokumentasi Lengkap

- [ARCHITECTURE.md](ARCHITECTURE.md) — Arsitektur sistem, C4, pipeline, sequence, dan deployment
- [REQUIREMENTS.md](REQUIREMENTS.md) — Spesifikasi kebutuhan fungsional & non-fungsional
- [ROADMAP.md](ROADMAP.md) — Peta jalan pengembangan & milestone
- [PROGRESS.md](PROGRESS.md) — Pelacakan progres implementasi & keterbatasan
- [TEST_REPORT.md](TEST_REPORT.md) — Laporan hasil eksekusi pengujian
- [CHANGELOG.md](CHANGELOG.md) — Catatan perubahan versi
- [AGENTS.md](AGENTS.md) — Panduan arsitektur & aturan pengembangan agent
- [docs/DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md) — ERD dan spesifikasi 43 tabel PostgreSQL
- [docs/API_CONTRACT.md](docs/API_CONTRACT.md) — Kontrak REST API v1 & contoh integrasi
- [docs/UI_SITEMAP.md](docs/UI_SITEMAP.md) — Peta antarmuka 16 menu & 10-step wizard
- [docs/manuals/USER_MANUAL.md](docs/manuals/USER_MANUAL.md) — **Indeks User Manual Lengkap** (dilengkapi 20 screenshot asli & matriks role)
- [docs/manuals/OPERATOR_MANUAL.md](docs/manuals/OPERATOR_MANUAL.md) — Panduan Role **Operator** (dengan screenshot & contoh input data)
- [docs/manuals/REVIEWER_MANUAL.md](docs/manuals/REVIEWER_MANUAL.md) — Panduan Role **Reviewer** (dengan screenshot Quality Gate, Approval & Rollback)
- [docs/manuals/DEVELOPER_MANUAL.md](docs/manuals/DEVELOPER_MANUAL.md) — Panduan Role **Developer / API Consumer** (dengan screenshot Retrieval & API Key)
- [docs/manuals/ADMIN_MANUAL.md](docs/manuals/ADMIN_MANUAL.md) — Panduan Role **Administrator** (dengan screenshot Konfigurasi Dinamis Vector DB, RBAC & Backup)
- **User Manual PDF Siap Cetak:** [RAG-KMS_User_Manual_Lengkap.pdf](docs/manuals/pdf/RAG-KMS_User_Manual_Lengkap.pdf) (29 hal.), [Operator PDF](docs/manuals/pdf/RAG-KMS_Manual_Operator.pdf), [Reviewer PDF](docs/manuals/pdf/RAG-KMS_Manual_Reviewer.pdf), [Developer PDF](docs/manuals/pdf/RAG-KMS_Manual_Developer.pdf), [Administrator PDF](docs/manuals/pdf/RAG-KMS_Manual_Administrator.pdf) — juga tersedia **Live di GUI** pada menu `/manual`.
- [docs/manuals/INSTALLATION_OFFLINE.md](docs/manuals/INSTALLATION_OFFLINE.md) — Panduan Instalasi & Mode Offline
- [docs/manuals/BACKUP_RECOVERY.md](docs/manuals/BACKUP_RECOVERY.md) — Panduan Backup & Pemulihan
- [docs/manuals/TROUBLESHOOTING.md](docs/manuals/TROUBLESHOOTING.md) — Panduan Pemecahan Masalah
# ragkms
# ragkms
# ragkms
