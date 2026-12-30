# AGENTS.md — Pedoman Pengembangan RAG-KMS

Dokumen ini menjadi pedoman teknis bagi developer dan AI agent yang bekerja pada repositori **RAG Knowledge Management System (RAG-KMS)**.

## Prinsip Inti

1. **Bukan Chatbot:** Jangan menambahkan fitur LLM chat/answer generation pada aplikasi utama. Fokus penuh pada ingestion, document intelligence, review, chunking, embedding, vector DB, quality, approval, publication, dan Retrieval API.
2. **PostgreSQL sebagai Source of Truth:** Dokumen, versi, halaman, blok, konten hasil ekstraksi, chunk, metadata, review, approval, publikasi, dan mapping vector point disimpan secara otoritatif di PostgreSQL. Vector DB (Qdrant) adalah search index yang selalu dapat dibangun ulang.
3. **Immutability of Original & Raw Data:**
   - File asli tidak pernah dimodifikasi.
   - `raw_extracted` tidak pernah ditimpa oleh hasil normalisasi atau edit operator.
   - Simpan 4 lapisan terpisah: `original` (object storage), `raw_extracted`, `normalized`, `reviewed`.
4. **Kejujuran Teknis:**
   - Jangan menampilkan adapter yang belum diimplementasikan (`pgvector`, `milvus`, `chromadb`) seolah-olah aktif; tandai secara eksplisit sebagai `planned` / `not_implemented`.
   - Jangan memfabrikasi skor OCR confidence jika engine tidak mengembalikannya (gunakan `null`).
   - Jangan memfabrikasi metrik evaluasi retrieval (`Precision@K`, `Recall@K`, `MRR`, `nDCG`); tampilkan `NOT EVALUATED` bila belum ada evaluation dataset dan relevance judgment.
   - Jangan menggunakan LLM untuk menulis ulang dokumen secara otomatis.
5. **Keamanan Dokumen Untrusted:**
   - Perlakukan semua dokumen unggahan sebagai input berbahaya (potensi XSS, prompt injection, ZIP bomb, path traversal, macro).
   - Validasi permission Knowledge Base **sebelum** retrieval dijalankan.
   - Nonaktifkan pengiriman dokumen ke cloud AI provider secara default (`CLOUD_AI_ENABLED=false`).
   - Jangan menyimpan secret/API key/password koneksi dalam plain text.
6. **Idempotent Pipeline & Safe Publication:**
   - Retry stage tidak boleh menggandakan dokumen, chunk, atau vector point (gunakan deterministic UUIDv5 untuk Qdrant point ID berdasarkan `kb_id:doc_id:doc_version:chunk_id:generation`).
   - Dokumen yang belum dipublikasikan tidak boleh muncul pada production retrieval (`scope="published"`).

## Struktur Repositori

```
/home/llm/appvectordata/
├── backend/
│   ├── app/
│   │   ├── api/v1/          # FastAPI routers (auth, kb, documents, pipeline, review, chunks, metadata, embeddings, vectors, retrieval, quality, approvals, apikeys, users, settings, backup, system)
│   │   ├── core/            # config, security, database, encryption, logging, rate_limit, permissions
│   │   ├── models/          # SQLAlchemy 2.0 ORM models (43 tabel)
│   │   ├── schemas/         # Pydantic v2 request/response schemas
│   │   ├── services/        # Business logic & orchestrators
│   │   ├── adapters/        # Pluggable adapters (storage, parsers, ocr, chunkers, embeddings, vectordb, rerankers)
│   │   ├── pipeline/        # 24-stage idempotent pipeline engine
│   │   └── workers/         # Celery app & task definitions
│   ├── alembic/             # Database migrations
│   ├── scripts/             # Seed, backup, restore, reindex, dataset generator
│   └── tests/               # Unit, integration, API, security, acceptance tests
├── frontend/
│   ├── src/
│   │   ├── app/             # Next.js App Router pages (16 menu + login)
│   │   ├── components/      # UI primitives (shadcn/ui), layout, wizard, editors
│   │   ├── lib/             # API client, auth store, i18n (id/en), query hooks
│   │   └── types/           # TypeScript domain models
├── infra/
│   └── nginx/               # Nginx reverse proxy config
├── docs/                    # ERD, API contract, sitemap, diagrams, manuals
├── scripts/                 # Operational helper scripts
├── docker-compose.yml       # Production on-premise stack
└── Makefile                 # Standardized operational commands
```

## Konvensi Coding & Pengujian

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2.0, Pydantic v2, Alembic, Ruff, Pytest.
- **Frontend:** Next.js 15 (App Router), React 19, TypeScript strict, Tailwind CSS, TanStack Query v5, Lucide Icons.
- Setiap milestone wajib menjalankan migrasi, unit/integration test, lint, dan build, lalu memperbarui `PROGRESS.md`, `TEST_REPORT.md`, dan `CHANGELOG.md`.
