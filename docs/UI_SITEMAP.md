# Peta Antarmuka (UI Sitemap) — RAG-KMS

Antarmuka web menggunakan **Bahasa Indonesia sebagai default** dengan sakelar **English (EN)** pada header. Seluruh 16 menu utama terhubung langsung ke REST API v1 tanpa tombol dummy atau data simulasi.

## Navigasi Utama (16 Menu Sidebar)

| No | Menu (ID) | Menu (EN) | Route | Role Utama | Fungsi Nyata |
| --- | --- | --- | --- | --- | --- |
| 1 | Dashboard | Dashboard | `/` | Semua | Ringkasan real-time (KB, dokumen, chunk, vector, job aktif, status layanan) + **10-Step Operator Onboarding Wizard**. |
| 2 | Knowledge Base | Knowledge Bases | `/knowledge-bases` | Admin, Operator, Reviewer | Buat KB dari 8 template, konfigurasi parser/OCR/chunking/embedding/vector DB, permission per KB, approval & publikasi/rollback. |
| 3 | Import Dokumen | Document Import | `/import` | Admin, Operator | Single/multiple drag-and-drop, folder upload, ZIP upload, import direktori lokal yang diizinkan, pengisian metadata awal & template pemrosesan. |
| 4 | Document Library | Document Library | `/documents` | Semua (sesuai KB) | Pencarian global, filter status/format/bahasa/KB, paginasi, bulk action, riwayat versi, hapus dokumen + vector terkait, export intermediate format. |
| 5 | Processing Center | Processing Center | `/processing` | Admin, Operator | Live SSE progress 24 stage, statistik queue, pause/resume/cancel/retry/stage-retry, prioritas, log terstruktur, monitor CPU/RAM/Disk/GPU. |
| 6 | Document Review | Document Review | `/review` | Admin, Operator, Reviewer | Editor visual 3 panel: (Kiri) halaman & outline/pasal, (Tengah) preview dokumen asli + zoom & page nav, (Kanan) editor raw/normalized/reviewed + Markdown + struktur blok + metadata + quality warning + re-OCR per halaman. |
| 7 | Chunk Editor | Chunk Editor | `/chunks` | Admin, Operator, Reviewer | Edit, tambah, hapus, gabung (merge), pisah (split), reorder, edit metadata chunk, bandingkan strategi, lihat statistik token & stale flag, setujui chunking. |
| 8 | Metadata | Metadata | `/metadata` | Admin, Operator | Kelola custom metadata schema (9 tipe data), required/default/filterable, bulk metadata editor. |
| 9 | Embedding Models | Embedding Models | `/embeddings` | Admin, Operator | Konfigurasi Ollama/SentenceTransformers/HF/OpenAI-compatible, test koneksi, test embedding (dimensi/norm/latency), fingerprint & cache. |
| 10 | Vector Database | Vector Database | `/vectors` | Admin, Operator | Status adapter (Qdrant aktif; pgvector/Milvus/ChromaDB planned), koneksi, collections, inspeksi payload + filter, reindex, reconcile, snapshot backup. |
| 11 | Retrieval Playground | Retrieval Playground | `/retrieval` | Semua | Uji query tanpa chatbot: Dense, BM25, Hybrid (RRF), Metadata filter, Parent-Child, side-by-side comparison, skor, latency, citation provenance. |
| 12 | Data Quality | Data Quality | `/quality` | Admin, Operator, Reviewer | Skor 4 pilar (Document, Metadata, Chunk, Vector) + formula transparan, Quality Gate, Evaluation Datasets, Relevance Judgments, metrik IR nyata / `NOT EVALUATED`. |
| 13 | Processing History | Processing History | `/history` | Admin, Operator, Reviewer | Riwayat seluruh job, approval log, dan audit trail sistem. |
| 14 | API & Integration | API & Integration | `/api-integration` | Admin, Developer | Manajemen API Key (scope, KB izin, rate limit), tautan Swagger/OpenAPI, contoh integrasi siap pakai (cURL, Python, LangChain, LlamaIndex, FastAPI RAG). |
| 15 | User Management | User Management | `/users` | Admin | Manajemen pengguna, role RBAC, dan status aktif. |
| 16 | Settings | Settings | `/settings` | Admin | Offline/local-first mode, cloud AI egress lock, bahasa default, backup & restore manual/verifikasi, pengaturan sistem. |

## 10-Step Operator Onboarding Wizard (di Dashboard)

Panduan interaktif bertahap bagi operator pemula (pengaturan teknis kompleks disembunyikan pada *Advanced Settings*):
1. Pilih atau Buat Knowledge Base
2. Upload Dokumen
3. Pilih Template Pemrosesan
4. Lengkapi Metadata
5. Proses Dokumen (24-Stage Pipeline)
6. Review Hasil Ekstraksi
7. Review Chunk
8. Simpan ke Vector Database (Embed & Index)
9. Uji Retrieval di Playground
10. Publikasikan Knowledge Base
