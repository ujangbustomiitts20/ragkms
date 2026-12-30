# Laporan Pengujian — RAG-KMS

**Tanggal Eksekusi:** 2026-12-30  
**Lingkungan Uji:** Ubuntu Linux x86_64, Python 3.12.14 (`uv`), Node.js v22.22.1, Next.js 15.5.7, FastAPI 0.115.12, Qdrant Client 1.13.3 (Local Engine), RapidOCR ONNX 1.4.4, Ollama Lokal (`127.0.0.1:11434`, model neural embedding `all-minilm:latest` 384d & `qwen3:1.7b`).

## Ringkasan Hasil Pengujian

| Kategori Pengujian | Tool / Perintah | Hasil | Catatan |
| --- | --- | --- | --- |
| **Database Migration (47 Tabel)** | `alembic upgrade head` (`91e4debaaf3b`) | **PASS** | 43 tabel inti + 3 tabel RAG lanjutan (`kb_glossary_terms`, `retrieval_query_logs`, `retrieval_feedbacks`) + 1 tabel webhook (`webhook_endpoints`). |
| **Backend Linting** | `ruff check app tests scripts` | **PASS** | 0 error. |
| **Frontend Typecheck** | `npm run typecheck` (`tsc --noEmit`) | **PASS** | 0 TypeScript error pada seluruh halaman & komponen v1.3.0. |
| **Frontend Production Build** | `npm run build` (`next build`) | **PASS** | 20/20 routes terkompilasi bersih (termasuk Sidebar RBAC+Badges, ConfirmDialog, Embedding CRUD, Webhooks, Presets/Export, Backup `.tar.gz`). |
| **Full Automated Backend Suite** | `pytest -v` | **PASS (21 passed, 0 skipped)** | Seluruh 21 test otomatis (parser, RapidOCR, 14 chunker, security/RBAC, 18 acceptance criteria, Paket A/B/C, 7 peningkatan RAG, & Gelombang 1–2) lulus 100% dalam 39.33 detik. |
| **Gelombang 1 & 2 UX/Feature Suite** | `pytest tests/test_gelombang_1_2_features.py -v` | **PASS (2/2)** | Embedding Model CRUD + default guard, Signed Webhook HMAC-SHA256 + SSRF guard, Approval `target_name`/`kb_name` + custom Reviewer notes, Document original download, API Key `query_count`/`expires_at` telemetry, Audit CSV export, & Backup `.tar.gz` download. |
| **7 Advanced RAG Upgrades Suite** | `pytest tests/test_rag_advanced_7_upgrades.py -v` | **PASS (7/7)** | 1) Glossary + stemming Indonesia (`perizinan->izin`, `pelayanan->layan`), 2) Cross-reference linker (`Pasal 3 -> Pasal 2`), 3) Near-duplicate Stage 15 + MMR diversity, 4) Table dual-indexing (`Ringkasan Baris Tabel`) + neighbor window `±N`, 5) Temporal/lifecycle filter (`only_active_effective` + `recency_boost`), 6) Observability zero-hit analytics + external `X-API-Key` feedback loop, 7) Real Ollama neural semantic search `all-minilm` (384d) + Qdrant. |
| **Ollama Local Neural Embedding** | `test_real_ollama_local_embedding_integration` + `test_7` | **PASS (Live)** | Terhubung langsung ke Ollama lokal `127.0.0.1:11434`, menghasilkan vektor neural 384d (`all-minilm`), dan dense semantic search menaikkan dokumen relevan ke peringkat #1 meski tanpa overlap kata kunci. |
| **Parser & Format Tests** | `pytest tests/test_parsers_ocr_chunking.py` | **PASS** | PDF digital, PDF scan, PDF campuran, DOCX, XLSX, PPTX, HTML (XSS `<script>` stripped), corrupt PDF, unsupported extension. |
| **Real OCR Tests (RapidOCR)** | `test_real_rapidocr_on_scanned_pdf_and_image` | **PASS** | Teks nyata diekstraksi dari PDF scan & gambar PNG dengan nilai confidence nyata (non-fabrikasi) dan bounding boxes. |
| **Document Intelligence & Export** | `test_document_intelligence_normalization_and_exports` | **PASS** | Penghapusan repeated header & nomor halaman, preservasi Pasal/Ayat/angka, deteksi Perda No/Tahun, export TXT/MD/JSON/JSONL/CSV/HTML. |
| **14 Chunking Strategies** | `test_all_14_chunking_strategies` | **PASS** | Seluruh 14 strategi berjalan sukses; `article_aware` menjaga batas Pasal & relasi Parent-Child. |
| **Security, RBAC & Vector Adapters** | `pytest tests/test_security_rbac_vectors.py` | **PASS (7/7 passed)** | SSRF metadata block, ZIP path traversal block, cloud AI egress lock, secret encryption, RBAC, pre-retrieval KB permission check, Qdrant & pgvector implemented vs milvus/chromadb planned, dynamic vector config, `NOT EVALUATED` -> real IR metrics (`Precision@K`, `Recall@K`, `Hit Rate@K`, `MRR`, `nDCG`), Backup/Verify/Restore, Live Manuals/PDFs, DLQ/AI-assist, dan Ollama `all-minilm`. |
| **18-Step Acceptance Test Suite** | `tests/test_acceptance_18_steps.py` | **PASS** | Seluruh 18 skenario utama lulus penuh (lihat matriks di bawah). |
| **Live User Manual & 5 PDFs** | `test_live_manuals_and_pdf_endpoints` | **PASS** | `/api/v1/manuals`, screenshot PNG + proteksi path traversal, dan 5 file PDF resmi terverifikasi. |
| **Paket A/B/C (DLQ, Reorder, Local Ollama AI Suggestion, pgvector)** | `test_dlq_chunk_reorder_and_local_ai_suggestion` | **PASS** | Dead-Letter Queue, chunk reordering, saran metadata Ollama lokal (human-approved only), dan validasi adapter `pgvector` lulus. |
| **Benchmark PDF 1.000 Halaman** | `python scripts/benchmark_large_pdf.py` | **PASS** | 1.000 halaman diparse (501 ms), dinormalisasi (298 ms, 1.000 no. halaman & header berulang terhapus), struktur 2.000 section/4.000 blok (606 ms), 1.001 chunk (267 ms) -> **total 1.67 detik**, puncak heap Python **8.37 MB** (delta RSS **21.59 MB**). |
| **Live HTTP Smoke Test** | Uvicorn `:8000` + Next.js `:3001` | **PASS** | `/api/v1/system/health`, `/docs`, `/manual`, PDF download, dan seluruh route UI mengembalikan HTTP 200. |

## Matriks 18 Acceptance Test Utama (Bagian 29)

| # | Kriteria Penerimaan | Status |
| --- | --- | --- |
| 1 | Operator login | PASS |
| 2 | Membuat Knowledge Base (Template Legal & Regulatory) | PASS |
| 3 | Mengunggah PDF digital + deteksi duplikat SHA-256 | PASS |
| 4 | Mengunggah PDF scan | PASS |
| 5 | Sistem melakukan parsing & OCR selektif (RapidOCR confidence nyata) | PASS |
| 6 | Operator mengoreksi hasil ekstraksi (layer `raw_extracted` tetap utuh) | PASS |
| 7 | Sistem menghasilkan chunks (`article_aware` + `paragraph_based`) | PASS |
| 8 | Operator mengedit (menandai `stale`) & menyetujui chunks | PASS |
| 9 | Sistem menghasilkan embedding | PASS |
| 10 | Vector tersimpan pada Qdrant (staging generation + isolasi production) | PASS |
| 11 | Retrieval menghasilkan sumber relevan dengan sitasi & provenance halaman | PASS |
| 12 | Reviewer menyetujui data | PASS |
| 13 | Knowledge Base dipublikasikan (`v1`) | PASS |
| 14 | Aplikasi eksternal mengakses Retrieval API menggunakan API Key | PASS |
| 15 | Dokumen diperbarui (`v2`) tanpa duplikasi vector + atomic carry-forward + rollback ke `v1` | PASS |
| 16 | Dokumen dihapus tanpa orphan vector (terverifikasi lewat rekonsiliasi PG ↔ Qdrant) | PASS |
| 17 | Failed processing (PDF korup) gagal terstruktur & dapat di-retry secara idempotent | PASS |
| 18 | Aplikasi berjalan dalam mode offline (`offline_mode=true`, `cloud_ai_enabled=false`) | PASS |
