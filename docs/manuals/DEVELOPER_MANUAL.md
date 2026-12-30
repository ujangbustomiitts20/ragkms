# Panduan Pengguna Role DEVELOPER / API CONSUMER — RAG-KMS (v1.3)

**Akun Uji Developer:** `developer@ragkms.local` / `Developer@RagKms2026!`  
**Tujuan:** Menguji kualitas retrieval pada Knowledge Base **Published**, mengelola **API Key** berizin dengan telemetri, mendaftarkan **Webhook Publikasi (HMAC-SHA256)**, mengirim **Feedback Loop**, dan mengintegrasikan Knowledge Retrieval API ke aplikasi RAG/LLM eksternal (*AI Pemda*, *AI Kampus*, *AI Desa*, *SOC Copilot*, *AI Internal*).

---

## Batasan Keamanan untuk Developer & API Key

1. **Pre-Retrieval Authorization:** Izin Knowledge Base diperiksa **sebelum** pencarian dieksekusi ke Qdrant/PostgreSQL.
2. **Isolasi Production:** API Key secara default hanya dapat membaca `scope: "published"`. Akses ke `scope: "staging"` memerlukan centang izin khusus `staging:read`, dan akses ke KB di luar `allowed_kb_ids` selalu ditolak **`HTTP 403 Forbidden`**.
3. **Rate Limiting & Masa Berlaku:** Setiap API Key dapat dibatasi jumlah request per menit (`HTTP 429` bila melebihi) dan masa kedaluwarsa (`expires_in_days`).

---

## Langkah 1: Pengujian Lanjutan, Preset Query & Export di Retrieval Playground

1. Login menggunakan akun **Developer** (`developer@ragkms.local`). Sidebar Anda secara ringkas menampilkan menu yang relevan untuk konsumsi & uji retrieval.
2. Buka menu **Retrieval Playground**, pilih KB berstatus `PUBLISHED`, dan atur `Scope: Published`.
3. Anda dapat menguji seluruh kapabilitas RAG v1.2/v1.3 langsung di GUI:
   - **Glossary Expansion** (ekspansi singkatan otomatis + stemming Bahasa Indonesia).
   - **MMR Diversity** (mencegah duplikasi potongan pada top-K).
   - **Expand Neighbors (`±1` / `±2`)** & **Expand Cross-References (`Pasal`)**.
   - **Hanya Dokumen Aktif/Berlaku** (`only_active_effective`) & **Recency Boost**.
   - **Side-by-Side Comparison** (Dense Vector vs Hybrid + Rerank).
4. Gunakan **Simpan Preset** untuk menyimpan daftar query uji standar Anda, dan klik **JSON / CSV** untuk mengunduh hasil retrieval.

![Perbandingan Side-by-Side di Retrieval Playground](screenshots/14_developer_retrieval_compare.png)

> **Catatan Komparabilitas Skor:** Skor mentah dari *Dense Cosine Similarity*, *BM25*, *RRF Hybrid*, dan *Reranker* memiliki skala matematis berbeda. Evaluasi kualitas berdasarkan peringkat dan akurasi sitasi sumber.

---

## Langkah 2: Manajemen API Key (dengan Telemetri) & Salin Kode Integrasi

1. Klik menu **API & Webhooks** di sidebar kiri.
2. Klik **Swagger UI** (`/docs`) atau **OpenAPI JSON** (`/openapi.json`) untuk spesifikasi API interaktif.
3. Buat API Key baru:
   - **Nama Aplikasi Konsumen \*:** `AI Pemda Production`
   - **Batasi ke Knowledge Base:** Pilih `Peraturan Daerah Kota Nusantara` *(disarankan untuk prinsip least-privilege)*.
   - **Rate Limit / Menit:** `60`
   - **Kedaluwarsa (Hari, Opsional):** misal `90`
   - *(Opsional)* Centang `staging:read` hanya untuk environment QA/Testing.
   - Klik **+ Buat API Key** lalu segera salin token `rk_live_...` *(key hanya tampil sekali)*.
4. Pada daftar API Key aktif, pantau **Total Query**, **Avg Latency**, **Kedaluwarsa**, dan waktu **Terakhir Dipakai** secara real-time.
5. Pada panel **Contoh Integrasi Eksternal**, pilih salah satu dari 6 tab (**cURL**, **Python**, **LangChain**, **LlamaIndex**, **FastAPI RAG**, atau **Feedback Loop**) lalu klik **Salin Kode**.

![Halaman API and External RAG Integration](screenshots/15_developer_api_integration.png)

---

## Langkah 3: Mendaftarkan Webhook Publikasi Knowledge Base (HMAC-SHA256)

Agar aplikasi eksternal Anda otomatis membersihkan cache atau memperbarui status setiap kali Reviewer mempublikasikan versi baru (`v1 -> v2`) atau melakukan rollback:
1. Pada menu **API & Webhooks**, gulir ke kartu **Webhook Publikasi Knowledge Base (HMAC-SHA256)**.
2. Isi **Nama Webhook** (misal `Cache Invalidate AI Pemda`), **Target Endpoint URL**, **Signing Secret (HMAC)**, dan pilih **Cakupan Knowledge Base** -> klik **+ Tambah Webhook**.
3. Klik **Test Ping** untuk memverifikasi endpoint Anda merespons HTTP `2xx`.
4. Setiap event `kb.published` / `kb.rolled_back` menyertakan header `X-RagKms-Event` dan `X-RagKms-Signature: sha256=<hex_hmac>` agar receiver dapat memverifikasi keaslian payload.

---

## Langkah 4: Contoh Integrasi Lengkap (Retrieval v1.2+ & Feedback Loop)

### A. cURL — Hybrid Retrieval dengan Fitur RAG Lanjutan
```bash
curl -X POST "http://localhost:8000/api/v1/retrieval/hybrid" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: rk_live_ISI_API_KEY_ANDA" \
  -d '{
    "knowledge_base_id": "<UUID_KNOWLEDGE_BASE>",
    "query": "syarat NIB dan izin usaha PTSP",
    "top_k": 5,
    "search_type": "hybrid",
    "scope": "published",
    "use_glossary_expansion": true,
    "use_mmr": true,
    "expand_neighbors": 1,
    "expand_references": true,
    "only_active_effective": true,
    "recency_boost": true,
    "include_parent_context": true
  }'
```

### B. Mengirim Feedback Relevansi dari Aplikasi Eksternal (Feedback Loop)
Setelah user di chatbot/aplikasi eksternal Anda menekan *thumbs-up* atau *thumbs-down*, teruskan ke endpoint berikut menggunakan `query_log_id` yang dikembalikan pada response retrieval:
```bash
curl -X POST "http://localhost:8000/api/v1/retrieval/feedback" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: rk_live_ISI_API_KEY_ANDA" \
  -d '{
    "knowledge_base_id": "<UUID_KNOWLEDGE_BASE>",
    "query_log_id": "<QUERY_LOG_ID_DARI_RESPONSE>",
    "chunk_id": "<CHUNK_ID>",
    "query_text": "syarat NIB dan izin usaha PTSP",
    "rating": "relevant",
    "comment": "Sumber akurat sesuai Perda aktif"
  }'
```

### C. Daftar Endpoint Utama untuk Developer
| Method | Endpoint | Fungsi |
| --- | --- | --- |
| `POST` | `/api/v1/retrieval/search` | Pencarian `dense` / `bm25` / `hybrid` dengan seluruh opsi RAG v1.2+ |
| `POST` | `/api/v1/retrieval/hybrid` | Shorthand Hybrid Search (Dense + BM25 RRF + Glossary + MMR + Cross-Ref + Temporal) |
| `POST` | `/api/v1/retrieval/compare` | Perbandingan side-by-side dua metode pencarian |
| `POST` | `/api/v1/retrieval/feedback` | Mengirim rating `relevant` / `irrelevant` ke analitik Data Quality |
| `GET/POST/DELETE` | `/api/v1/webhooks` | Mengelola Webhook publikasi KB bertanda tangan HMAC-SHA256 |
| `GET` | `/api/v1/knowledge-bases` | Daftar Knowledge Base yang diizinkan untuk akun/API Key |
| `GET` | `/api/v1/system/health` | Status kesehatan API, DB, Storage, Vector DB, dan OCR |
