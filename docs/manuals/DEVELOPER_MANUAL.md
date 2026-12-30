# Panduan Pengguna Role DEVELOPER / API CONSUMER — RAG-KMS

**Akun Uji Developer:** `developer@ragkms.local` / `Developer@RagKms2026!`  
**Tujuan:** Menguji performa retrieval pada Knowledge Base yang sudah **Published**, menerbitkan/menggunakan **API Key** berizin, dan mengintegrasikan Knowledge Retrieval API ke aplikasi eksternal (*AI Pemda*, *AI Kampus*, *AI Desa*, *SOC Copilot*, *AI Internal*).

---

## Batasan Keamanan yang Berlaku untuk Developer & API Key

1. **Pre-Retrieval Authorization:** Izin Knowledge Base diverifikasi **sebelum** query dijalankan ke Qdrant/PostgreSQL.
2. **Isolasi Production:** API Key secara default hanya dapat membaca `scope: "published"`. Permintaan ke `scope: "staging"` atau ke Knowledge Base di luar `allowed_kb_ids` otomatis ditolak dengan **`HTTP 403 Forbidden`**.
3. **Rate Limiting:** Setiap API Key memiliki batas permintaan per menit (`rate_limit_per_minute`); bila melebihi batas, sistem mengembalikan **`HTTP 429 Too Many Requests`**.

---

## Langkah 1: Menguji & Membandingkan Metode Retrieval (Side-by-Side)

1. Login menggunakan akun **Developer** (`developer@ragkms.local`).
2. Buka menu **Retrieval Playground**.
3. Pilih Knowledge Base berstatus `PUBLISHED` (misal `Peraturan Daerah Kota Nusantara`) dan **Scope Indeks: `Published`**.
4. Centang **`Mode Perbandingan Side-by-Side (Dense vs Hybrid + Rerank)`**.
5. Masukkan contoh query uji:
   ```text
   biaya retribusi izin usaha sektor mikro
   ```
6. Klik **Bandingkan A vs B** untuk membandingkan peringkat dan latency antara **Sisi A (Dense Vector)** dan **Sisi B (Hybrid Dense + BM25 RRF + Rerank)**.

![Perbandingan Side-by-Side di Retrieval Playground](screenshots/14_developer_retrieval_compare.png)

> **Catatan Komparabilitas Skor:** Skor numerik mentah dari *Dense Cosine Similarity*, *BM25*, *RRF Hybrid*, dan *Reranker* memiliki skala matematis berbeda. Evaluasi kualitas berdasarkan urutan peringkat dan ketepatan sitasi sumber.

---

## Langkah 2: Membuat API Key & Menyalin Kode Integrasi

1. Klik menu **API & Integration** di sidebar kiri.
2. Untuk melihat spesifikasi endpoint lengkap dan uji coba langsung, klik tombol **Swagger UI** (`/docs`) atau **OpenAPI JSON** (`/openapi.json`) di kanan atas.
3. Untuk menerbitkan API Key baru bagi aplikasi Anda:
   - **Nama Aplikasi Konsumen \*:** `AI Pemda Production`
   - **Batasi ke Knowledge Base:** Pilih `Peraturan Daerah Kota Nusantara` *(sangat disarankan untuk prinsip least-privilege)*.
   - **Rate Limit / Menit:** `60`
   - Klik **+ Buat API Key** lalu segera salin token `rk_live_...` *(key di-hash HMAC-SHA256 di server dan hanya muncul sekali)*.
4. Di bagian bawah halaman, pilih tab bahasa/framework yang Anda gunakan (**cURL**, **Python**, **LangChain**, **LlamaIndex**, atau **FastAPI RAG**) untuk menyalin contoh kode siap pakai yang otomatis terisi ID Knowledge Base Anda.

![Halaman API and External RAG Integration](screenshots/15_developer_api_integration.png)

---

## Langkah 3: Contoh Integrasi Nyata

### A. cURL — Hybrid Retrieval dengan Metadata Filter
```bash
curl -X POST "http://localhost:8000/api/v1/retrieval/hybrid" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: rk_live_ISI_API_KEY_ANDA" \
  -d '{
    "knowledge_base_id": "<UUID_KNOWLEDGE_BASE>",
    "query": "Bagaimana prosedur pengajuan izin usaha dan lama verifikasinya?",
    "top_k": 5,
    "search_type": "hybrid",
    "scope": "published",
    "filters": {
      "document_type": "regulation"
    },
    "use_reranker": true,
    "include_parent_context": true
  }'
```

### B. Python (`httpx`) — Mengambil Konteks untuk LLM Eksternal
```python
import httpx

RAG_KMS_URL = "http://localhost:8000/api/v1/retrieval/hybrid"
API_KEY = "rk_live_ISI_API_KEY_ANDA"
KB_ID = "<UUID_KNOWLEDGE_BASE>"

resp = httpx.post(
    RAG_KMS_URL,
    headers={"X-API-Key": API_KEY},
    json={
        "knowledge_base_id": KB_ID,
        "query": "Berapa biaya retribusi izin usaha mikro?",
        "top_k": 5,
        "scope": "published",
        "include_parent_context": True,
    },
    timeout=15.0,
)
resp.raise_for_status()
data = resp.json()

for hit in data["results"]:
    cite = hit["citation"]
    print(f"[{hit['rank']}] {cite['document_title']} | Hal. {cite['page_start']} | {cite['article'] or cite['section']}")
    print(f"    Score: {hit['score']} | Pub v{cite['publication_version']}")
    print(f"    Teks : {hit['content'][:200]}...\n")
```

### C. Daftar Endpoint Utama untuk Developer
| Method | Endpoint | Fungsi |
| --- | --- | --- |
| `POST` | `/api/v1/retrieval/search` | Pencarian `dense` atau `bm25` dengan filter metadata |
| `POST` | `/api/v1/retrieval/hybrid` | Pencarian Hybrid (Dense + BM25 + RRF + optional Reranker + Parent-Child) |
| `POST` | `/api/v1/retrieval/compare` | Perbandingan side-by-side dua metode pencarian |
| `GET` | `/api/v1/knowledge-bases` | Daftar Knowledge Base yang diizinkan untuk akun/key |
| `GET` | `/api/v1/system/health` | Status kesehatan API, DB, Storage, Qdrant, dan OCR |
