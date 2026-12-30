# Panduan Pemecahan Masalah (Troubleshooting) — RAG-KMS

| Gejala | Kemungkinan Penyebab | Solusi |
| --- | --- | --- |
| Upload `.doc`/`.xls`/`.ppt` berstatus `UNSUPPORTED` | LibreOffice headless belum terpasang di host | Jalankan lewat Docker image produksi (sudah menyertakan `libreoffice-*`) atau pasang `apt install libreoffice-writer libreoffice-calc libreoffice-impress`. |
| Retrieval mengembalikan hasil kosong pada `scope="published"` | Knowledge Base belum pernah dipublikasikan | Pastikan chunk sudah di-index ke Qdrant, Quality Gate lulus, lalu klik **Publikasikan** di menu **Knowledge Base**. |
| Error `Quality Gate belum terpenuhi` saat publikasi | Ada dokumen gagal, chunk stale, atau vector belum tersinkronisasi | Buka menu **Data Quality** untuk melihat daftar issue detail, lakukan **Embed & Index** ulang pada chunk stale, lalu publikasikan ulang. |
| Error `Vector dimension mismatch` | Model embedding KB diubah ke model berdimensi berbeda | Jalankan **Reindex KB dari PostgreSQL** pada menu **Vector Database** agar sistem membuat *Index Generation* baru tanpa mencampur embedding tidak kompatibel. |
| Error `Pengiriman dokumen ke provider embedding cloud dinonaktifkan` | Kebijakan privasi local-first memblokir cloud AI | Gunakan model lokal (Ollama / Sentence Transformers / Local Hash) atau minta Administrator mengaktifkan `CLOUD_AI_ENABLED` dan izin per KB. |
| Job berhenti di Stage 17 atau Stage 19 (`REVIEW_REQUIRED`) | Pipeline berjalan dalam mode `semi_automatic` (checkpoint Human-in-the-Loop) | Buka **Document Review** / **Chunk Editor**, setujui hasil, lalu klik **Resume** di **Processing Center**. |
| API Key mengembalikan `403 Permission denied` | API Key dibatasi hanya untuk KB tertentu atau mencoba mengakses `scope="staging"` | Periksa daftar `allowed_kb_ids` dan `scopes` pada menu **API & Integration**, dan gunakan `scope: "published"`. |
