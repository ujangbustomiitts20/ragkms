# Spesifikasi Kebutuhan — RAG Knowledge Management System (RAG-KMS)

## 1. Tujuan & Ruang Lingkup

RAG-KMS adalah platform manajemen pengetahuan terpusat yang mengubah beragam dokumen mentah menjadi *knowledge base* terkurasi, terverifikasi, dan terindeks untuk konsumsi aplikasi RAG/LLM eksternal melalui REST API berizin.

**Di Luar Ruang Lingkup:**
- Antarmuka chatbot / generasi jawaban LLM untuk pengguna akhir.
- Penulisan ulang otomatis dokumen oleh LLM tanpa persetujuan operator.

## 2. Kebutuhan Fungsional

| ID | Modul | Ringkasan Kebutuhan |
| --- | --- | --- |
| FR-01 | User & RBAC | Multi-user, 4 role (Administrator, Operator, Reviewer, Developer), permission berbasis Knowledge Base, JWT + API Key, Audit Trail. |
| FR-02 | Knowledge Base | Multi-KB, 8 template bawaan (General, Legal/Regulatory, Academic, SOP/Policies, Technical, Scanned, Books/Manuals, Custom), konfigurasi parser/OCR/chunking/embedding/vector DB, statistik, publikasi & rollback. |
| FR-03 | Document Ingestion | 22+ format (PDF digital/scan/campuran, DOCX/DOC, XLSX/XLS, CSV, PPTX/PPT, TXT, MD, HTML, JSON, XML, JPG/JPEG/PNG/TIFF/WEBP, RTF, ZIP), single/multi/drag-drop/folder/ZIP/bulk/local-dir/API, validasi MIME/ukuran/integritas/SHA-256/duplikat/password/ZIP-bomb, file asli immutable. |
| FR-04 | 24-Stage Pipeline | Pipeline idempotent 24 stage, mode Automatic/Manual/Semi-Automatic, log, warning, error, retry, pause/resume/cancel, config snapshot, status lengkap (17 status). |
| FR-05 | Document Intelligence | Struktur dokumen lengkap + parser peraturan Indonesia (Nama, Nomor, Tahun, BAB, Bagian, Paragraf, Pasal, Ayat, Huruf, Angka, Lampiran), provenance halaman & section. |
| FR-06 | Selective OCR | Deteksi halaman text vs scan vs mixed, RapidOCR/PaddleOCR/Tesseract/OCRmyPDF, preprocessing (rotate/deskew/denoise/contrast), confidence nyata tanpa fabrikasi, re-OCR per halaman. |
| FR-07 | Visual Document Review | Editor 3 panel (halaman/outline, preview asli + zoom, editor teks/MD/struktur/metadata/warnings), simpan 4 lapisan (`original`, `raw`, `normalized`, `reviewed`), revisi. |
| FR-08 | Text Normalization | Configurable cleaning (Unicode, whitespace, hyphenation, repeated header/footer, page number, empty/duplicate paragraph, HTML/table/bullet) sambil mempertahankan pasal, ayat, angka, satuan, simbol, referensi silang. |
| FR-09 | Intermediate Format | Format JSON v1.0 & Markdown independen parser, export TXT/MD/JSON/JSONL/CSV/HTML, dapat diproses ulang tanpa parse ulang. |
| FR-10 | Metadata Management | 25 field bawaan + custom schema (String, Integer, Float, Boolean, Date, Datetime, Enum, Multi-select, Array), validasi, template, bulk edit. |
| FR-11 | Chunking Engine & Editor | 14 strategi chunking (termasuk Article-aware & Parent-child), visual Chunk Editor (edit, add, delete, merge, split, reorder, compare, approve), stale vector flagging, statistik distribusi token. |
| FR-12 | Embedding Management | Adapter Ollama, Sentence Transformers, HF Local, OpenAI-compatible; fingerprint config, test connection/embedding, batching, cache, retry, index generation baru jika fingerprint berubah. |
| FR-13 | Vector DB Management | Qdrant default (tested), adapter stub jujur untuk pgvector/Milvus/ChromaDB; deterministic point IDs, payload lengkap, staging/active pointer, reconciliation, backup/restore snapshot. |
| FR-14 | Versioning & Incremental | Document/chunk/config/embedding/KB versioning, reuse embedding chunk yang tidak berubah, hapus chunk usang pada publikasi baru, rollback aman. |
| FR-15 | Retrieval Playground | Uji query tanpa chatbot: Dense, BM25, Hybrid (RRF), Metadata Filter, Parent-Child, optional Reranker, side-by-side comparison, latency, provenance. |
| FR-16 | Data Quality | Evaluasi 4 pilar (Document, Metadata, Chunk, Vector) dengan formula transparan, Evaluation Dataset & Relevance Judgment, IR metrics nyata (`Precision@K`, `Recall@K`, `Hit Rate@K`, `MRR`, `nDCG` atau `NOT EVALUATED`), Quality Gate sebelum publikasi. |
| FR-17 | Processing Center | Live SSE progress, job queue stats, pause/resume/cancel/retry/stage-retry, priority, logs, CPU/RAM/Disk/GPU telemetry. |
| FR-18 | Approval & Publication | Workflow Draft -> Published -> Archived, 4 approval policy, isolasi staging vs published. |
| FR-19 | API & Integration | REST API v1, Swagger/OpenAPI, API keys dengan scope & rate limit, contoh cURL, Python, LangChain, LlamaIndex, FastAPI RAG. |
| FR-20 | UI/UX | 16 menu fungsional + 10-step Operator Wizard, default Bahasa Indonesia + English, responsive, tanpa tombol dummy atau data palsu. |
| FR-21 | Security & Offline | Untrusted doc handling, pre-retrieval permission check, cloud egress disabled by default, encrypted secrets, local-first on-premise Ubuntu 24.04 + RTX 3060 / CPU fallback. |
| FR-22 | Backup & Recovery | Backup manual/terjadwal (DB, files, metadata, intermediate JSON, chunks, Qdrant snapshots), verifikasi, restore, rebuild vector DB dari PostgreSQL. |

## 3. Kebutuhan Non-Fungsional

- **Keandalan:** Pipeline idempotent; kegagalan sinkronisasi PG <-> Storage <-> Qdrant dapat dideteksi dan direkonsiliasi.
- **Performa:** Pemrosesan streaming per halaman dan batch embedding untuk dokumen besar (PDF ribuan halaman).
- **Keamanan:** Password hashing (PBKDF2/bcrypt), enkripsi simetris (Fernet) untuk kredensial eksternal, sanitasi HTML/XSS, proteksi ZIP bomb & path traversal, proteksi SSRF pada konfigurasi endpoint.
- **Keterbukaan & Portabilitas:** Tidak terkunci pada satu vendor AI atau satu vector database.
