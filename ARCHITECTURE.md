# Arsitektur Sistem — RAG Knowledge Management System (RAG-KMS)

## 1. Ringkasan Arsitektur

RAG-KMS menggunakan **Modular Monolith + Asynchronous Worker Architecture** dengan **Adapter Pattern** untuk seluruh komponen yang dapat diganti (*storage*, *document parsers*, *OCR engines*, *chunking strategies*, *embedding providers*, *vector databases*, dan *rerankers*).

Prinsip arsitektur utama:
- **Local-First & On-Premise Ready:** Berjalan penuh pada server lokal tanpa internet setelah model dan dependensi disiapkan.
- **Authoritative Relational Store (PostgreSQL):** Menyimpan seluruh state bisnis, dokumen, versi, struktur blok, konten 4-lapisan, chunk, metadata, audit, approval, dan mapping point vector.
- **Rebuildable Search Index (Qdrant):** Vector database berfungsi murni sebagai indeks pencarian. Indeks dapat dibangun ulang kapan saja dari PostgreSQL.
- **Safe Staging & Production Pointer:** Publikasi menggunakan mekanisme `index_generations` + Qdrant collection/alias switching atau active publication pointer sehingga dokumen draft/unapproved tidak pernah bocor ke production retrieval.

---

## 2. Diagram C4 — Context & Container

### C4 Level 1: System Context

```mermaid
flowchart TB
    Operator["Operator Nonteknis<br/>(Upload, Review, Chunk, Publish)"]
    Reviewer["Reviewer<br/>(Validasi OCR, Chunk, Approval)"]
    Admin["Administrator<br/>(RBAC, Model, Vector DB, Backup)"]
    Dev["Developer / Sistem Eksternal<br/>(AI Pemda, AI Kampus, AI Desa, SOC Copilot)"]

    RAGKMS["RAG Knowledge Management System<br/>(RAG-KMS Platform)"]

    Ollama["Ollama / Local Embedding Engine"]
    Qdrant["Qdrant Vector Database"]
    MinIO["MinIO / Local Object Storage"]
    PG["PostgreSQL Database"]

    Operator --> RAGKMS
    Reviewer --> RAGKMS
    Admin --> RAGKMS
    Dev -->|"REST Retrieval API + API Key"| RAGKMS

    RAGKMS --> PG
    RAGKMS --> Qdrant
    RAGKMS --> MinIO
    RAGKMS --> Ollama
```

### C4 Level 2: Container Architecture

```mermaid
flowchart LR
    Browser["Web Browser<br/>(Operator / Reviewer / Admin)"]
    ExtApp["External RAG / LLM Apps"]
    Nginx["Nginx Reverse Proxy<br/>(TLS, Rate Limit, Static)"]

    Frontend["Next.js Web App<br/>(TypeScript, Tailwind, TanStack Query)"]
    Backend["FastAPI API Server<br/>(REST API v1, SSE, RBAC)"]
    Worker["Celery Worker<br/>(24-Stage Pipeline, OCR, Embedding)"]

    PG[("PostgreSQL 16<br/>(43 Authoritative Tables)")]
    Redis[("Redis 7<br/>(Broker, Cache, Rate Limit, SSE)")]
    MinIO[("MinIO / Local FS<br/>(Original Files & Artifacts)")]
    Qdrant[("Qdrant<br/>(Vector Search Index)")]
    Embed["Ollama / SentenceTransformers<br/>(Local Embeddings)"]

    Browser --> Nginx
    ExtApp --> Nginx
    Nginx --> Frontend
    Nginx --> Backend
    Frontend --> Backend
    Backend --> PG
    Backend --> Redis
    Backend --> MinIO
    Backend --> Qdrant
    Backend --> Embed
    Redis --> Worker
    Worker --> PG
    Worker --> MinIO
    Worker --> Qdrant
    Worker --> Embed
```

---

## 3. Arsitektur Modular & Adapter Pattern

```mermaid
flowchart TD
    Core["Pipeline & Service Orchestrator"]

    subgraph StorageAdapters["Storage Adapters"]
        LocalFS["LocalFilesystemStorage"]
        MinIOAd["MinIOS3Storage"]
    end

    subgraph ParserAdapters["Parser & Converter Adapters"]
        PyMuPDF["PyMuPDFParser (PDF)"]
        DocxP["DocxParser"]
        XlsxP["ExcelParser"]
        PptxP["PptxParser"]
        WebP["HtmlXmlParser (BS4)"]
        TextP["TextMarkdownJsonCsvRtfParser"]
        ImgP["ImageParser"]
        DoclingP["DoclingParser (Optional)"]
        LOConv["LibreOfficeConverter (DOC/XLS/PPT)"]
    end

    subgraph OCRAdapters["OCR Adapters"]
        RapidOCR["RapidOCRAdapter (PaddleOCR ONNX)"]
        PaddleOCR["PaddleOCRAdapter"]
        Tesseract["TesseractAdapter"]
        OCRmyPDF["OCRmyPDFAdapter"]
    end

    subgraph ChunkAdapters["Chunking Engine (14 Strategies)"]
        BasicCh["Fixed / Sliding / Recursive / Token / Sentence / Paragraph"]
        StructCh["Heading / Markdown / Structure / Table / Semantic"]
        LegalCh["Article-Aware (BAB/Pasal/Ayat) / Parent-Child / Hybrid"]
    end

    subgraph EmbedAdapters["Embedding Adapters"]
        OllamaEmb["OllamaEmbeddingAdapter"]
        STEmb["SentenceTransformersAdapter"]
        HFEmb["HuggingFaceLocalAdapter"]
        OpenAIEmb["OpenAICompatibleAdapter"]
    end

    subgraph VectorAdapters["Vector DB Adapters"]
        QdrantAd["QdrantAdapter (IMPLEMENTED & TESTED)"]
        PgvAd["PgVectorAdapter (PLANNED)"]
        MilvusAd["MilvusAdapter (PLANNED)"]
        ChromaAd["ChromaDBAdapter (PLANNED)"]
    end

    Core --> StorageAdapters
    Core --> ParserAdapters
    Core --> OCRAdapters
    Core --> ChunkAdapters
    Core --> EmbedAdapters
    Core --> VectorAdapters
```

---

## 4. Diagram 24-Stage Processing Pipeline

```mermaid
flowchart TD
    S01["01. File Validation"] --> S02["02. File Registration"]
    S02 --> S03["03. Document Classification"]
    S03 --> S04["04. Document Parsing"]
    S04 --> S05["05. OCR Detection"]
    S05 -->|"Scan / Mixed / Low Text"| S06["06. OCR Processing"]
    S05 -->|"Digital Clean"| S07["07. Layout Analysis"]
    S06 --> S07
    S07 --> S08["08. Text Extraction"]
    S08 --> S09["09. Table Extraction"]
    S09 --> S10["10. Image & Caption Extraction"]
    S10 --> S11["11. Text Cleaning"]
    S11 --> S12["12. Text Normalization"]
    S12 --> S13["13. Language Detection"]
    S13 --> S14["14. Metadata Extraction"]
    S14 --> S15["15. Duplicate Analysis"]
    S15 --> S16["16. Document Quality Assessment"]
    S16 --> S17["17. Human Review (Checkpoint)"]
    S17 --> S18["18. Chunking"]
    S18 --> S19["19. Chunk Review (Checkpoint)"]
    S19 --> S20["20. Embedding"]
    S20 --> S21["21. Vector Indexing (Staging)"]
    S21 --> S22["22. Retrieval Validation"]
    S22 --> S23["23. Approval"]
    S23 --> S24["24. Knowledge Base Publication"]
```

- **Automatic Mode:** Menjalankan Stage 01–24 secara otomatis (dengan approval policy = `automatic` bila dikonfigurasi).
- **Semi-Automatic Mode:** Berhenti pada checkpoint human-in-the-loop (Stage 17 Human Review dan Stage 19 Chunk Review), lalu berlanjut setelah operator/reviewer menyetujui.
- **Manual Mode:** Setiap tahap/fase dipicu secara eksplisit oleh operator melalui GUI.

---

## 5. Sequence Diagram — Ingestion hingga Publikasi & Retrieval Eksternal

```mermaid
sequenceDiagram
    actor Op as Operator
    actor Rev as Reviewer
    participant UI as Next.js GUI
    participant API as FastAPI Backend
    participant Worker as Pipeline Worker
    participant PG as PostgreSQL
    participant Store as Object Storage
    participant Qdrant as Qdrant Vector DB
    participant Ext as External RAG/LLM App

    Op->>UI: Upload Dokumen (PDF/DOCX/Scan)
    UI->>API: POST /api/v1/documents/upload
    API->>Store: Simpan Original File (Immutable)
    API->>PG: Simpan Document + DocumentVersion + Checksum SHA-256
    API-->>UI: 201 Created (Document ID)

    Op->>UI: Mulai Pemrosesan
    UI->>API: POST /api/v1/documents/{id}/process
    API->>Worker: Enqueue ProcessingJob (24 Stages)
    Worker->>Store: Baca Original File
    Worker->>Worker: Parse -> OCR Selective -> Layout -> Normalize -> Quality
    Worker->>PG: Simpan Raw + Normalized + Intermediate JSON + Quality Report
    Worker-->>UI: SSE Real-Time Stage Progress

    Op->>UI: Buka Document Review (3 Panel)
    Op->>API: PUT /api/v1/documents/{id}/review (Simpan Reviewed Content)
    Op->>API: POST /api/v1/documents/{id}/chunk (Jalankan Chunking)
    Op->>API: Edit / Approve Chunks
    Op->>API: POST /api/v1/documents/{id}/embed-index
    Worker->>Qdrant: Upsert Vectors ke Staging Index Generation (Deterministic UUID)
    Worker->>PG: Simpan VectorPointMappings

    Rev->>API: POST /api/v1/approvals (Approve)
    Rev->>API: POST /api/v1/knowledge-bases/{kb_id}/publish
    API->>Qdrant: Activate Index Generation / Alias Pointer
    API->>PG: Update Publication Version & Active Pointer

    Ext->>API: POST /api/v1/retrieval/hybrid (X-API-Key)
    API->>PG: Validasi API Key, Scope & KB Permission (Pre-Retrieval)
    API->>Qdrant: Dense Search (Active Published Generation Only)
    API->>PG: BM25 Lexical Search + Metadata Enrichment
    API->>API: Reciprocal Rank Fusion (RRF) + Provenance Citations
    API-->>Ext: Ranked Chunks + Citations + Publication Version
```

---

## 6. Deployment Architecture (On-Premise Ubuntu 24.04 + RTX 3060 12 GB)

```mermaid
flowchart TB
    subgraph Host["On-Premise Ubuntu 24.04 Server (64 GB RAM, RTX 3060 12 GB)"]
        Nginx["Nginx :80/:443"]
        subgraph AppNet["Docker Internal Network (ragkms-net)"]
            FE["ragkms-frontend :3000"]
            BE["ragkms-backend :8000"]
            WK["ragkms-worker (Celery, concurrency=2)"]
            PG["postgres:16-alpine :5432"]
            RD["redis:7-alpine :6379"]
            QD["qdrant/qdrant :6333/:6334"]
            MO["minio/minio :9000/:9001"]
            OL["ollama/ollama :11434 (GPU RTX 3060 / CPU Fallback)"]
        end
        subgraph Volumes["Persistent Host Volumes"]
            V1["pg_data"]
            V2["qdrant_storage"]
            V3["minio_data"]
            V4["local_models (HF/BGE/RapidOCR/Ollama)"]
            V5["backups"]
        end
    end

    Nginx --> FE
    Nginx --> BE
    BE --> PG & RD & QD & MO & OL
    WK --> PG & RD & QD & MO & OL
    PG --- V1
    QD --- V2
    MO --- V3
    OL --- V4
    WK --- V4
```

### Manajemen Memori & VRAM (RTX 3060 12 GB / 64 GB RAM)
- Streaming parsing halaman-demi-halaman (PyMuPDF page iteration) agar PDF ribuan halaman tidak dimuat penuh ke RAM.
- OCR dijalankan selektif hanya pada halaman tanpa text layer memadai, dengan cache halaman agar OCR yang sudah berhasil tidak diulang.
- Embedding selalu dibatch (`batch_size=16..32`), menghindari pemuatan multi-model GPU bersamaan.
- CPU fallback otomatis jika CUDA tidak tersedia (`EMBEDDING_DEVICE=auto|cpu|cuda`).
