# Panduan Pengguna Role REVIEWER — RAG-KMS

**Akun Uji Reviewer:** `reviewer@ragkms.local` / `Reviewer@RagKms2026!`  
**Tujuan:** Menjamin hanya pengetahuan yang akurat, bersih, lolos *Quality Gate*, dan terverifikasi yang dipublikasikan ke aplikasi AI/LLM eksternal — serta melakukan *Rollback* aman bila diperlukan.

---

## Tugas Utama Reviewer

1. Memeriksa akurasi hasil OCR & ekstraksi pada **Document Review (3 Panel)**.
2. Memeriksa kualitas potongan teks pada **Chunk Editor**.
3. Menguji hasil pencarian pada **Retrieval Playground**.
4. Memvalidasi skor 4 pilar kualitas & *Evaluation Dataset* pada **Data Quality**.
5. Memutuskan **Setujui** atau **Tolak** pada **Approval Workflow**, lalu melakukan **Publikasi** (atau **Rollback**).

---

## Langkah 1: Login & Tinjau Permintaan Persetujuan (Approval Workflow)

1. Login menggunakan akun **Reviewer** (`reviewer@ragkms.local`).
2. Klik menu **Processing History** di sidebar kiri -> pilih tab **Approval Workflow**.
3. Di tabel terlihat daftar permintaan persetujuan dari Operator beserta status (`PENDING`, `APPROVED`, `REJECTED`).
4. Jangan langsung klik *Setujui* sebelum memeriksa **Document Review**, **Data Quality**, dan **Retrieval Playground** pada langkah berikut.

![Approval Workflow untuk Reviewer](screenshots/11_reviewer_approval_workflow.png)

---

## Langkah 2: Verifikasi Kualitas 4 Pilar & Evaluation Dataset (Data Quality)

1. Klik menu **Data Quality**.
2. Pilih Knowledge Base yang akan direview (contoh: `Peraturan Daerah Kota Nusantara`).
3. Periksa **5 Kartu Kualitas** dan **Quality Gate Sebelum Publikasi**:
   - **Formula Transparan:** `0.25 * document_score + 0.20 * metadata_score + 0.30 * chunk_score + 0.25 * vector_score`.
   - Pastikan lencana menunjukkan **`PASSED`** dan tidak ada issue merah/kuning (seperti dokumen gagal, halaman kosong, atau chunk `STALE`).
4. Periksa panel **Retrieval Quality Metrics**:
   - Jika belum pernah diuji, status secara jujur menampilkan **`NOT EVALUATED`** (sistem tidak pernah mengarang metrik).
   - Untuk menguji secara objektif: buat dataset uji di panel kanan (misal `Evaluasi Perda Perizinan 2026`), tambahkan beberapa query uji beserta *Expected Document* & *Expected Section*, lalu klik **Jalankan**.
   - Periksa metrik nyata: **`Precision@K`**, **`Recall@K`**, **`Hit Rate@K`**, **`MRR`**, **`nDCG`**, dan **`Avg Latency`**.

![Dashboard Data Quality dan Retrieval Evaluation](screenshots/12_reviewer_data_quality_eval.png)

---

## Langkah 3: Uji Pencarian di Retrieval Playground (Verifikasi Sitasi & Provenance)

1. Klik menu **Retrieval Playground**.
2. Pilih Knowledge Base `Peraturan Daerah Kota Nusantara`, Scope **`Staging`** (untuk data yang belum dipublikasikan) atau **`Published`**, dan metode **`Hybrid (Dense + BM25 RRF)`**.
3. Masukkan contoh query nyata, misalnya:
   ```text
   Bagaimana prosedur pengajuan izin usaha dan lama verifikasinya?
   ```
4. Klik **Uji Retrieval** dan pastikan:
   - Dokumen dan pasal yang relevan berada di peringkat teratas (`#1`).
   - Nomor halaman (`Hal. 1`), bagian (`BAB II`), dan pasal (`Pasal 2`) akurat.
   - Klik **Lihat Parent Context** bila *Parent-Child Context* diaktifkan untuk memeriksa konteks utuh satu pasal.

![Retrieval Playground oleh Reviewer](screenshots/13_reviewer_retrieval_playground.png)

---

## Langkah 4: Memutuskan Approval & Publikasi Knowledge Base

1. Jika ditemukan kesalahan teks/OCR atau chunk belum rapi:
   - Kembali ke **Processing History -> Approval Workflow** dan klik **Tolak**, lalu informasikan ke Operator untuk perbaikan.
2. Jika seluruh pemeriksaan lolos:
   - Pada **Processing History -> Approval Workflow**, klik tombol biru **Setujui**.
   - Buka menu **Knowledge Base** di sidebar kiri.
   - Pada kartu `Peraturan Daerah Kota Nusantara`, klik tombol **Publikasikan**.
   - Status Knowledge Base berubah menjadi **`PUBLISHED`** dengan nomor versi publikasi baru (misal `Publikasi: v1`).

![Publikasi dan Rollback pada Knowledge Base](screenshots/03_operator_kb_list.png)

---

## Langkah 5: Melakukan Rollback Jika Diperlukan

Apabila setelah publikasi versi baru (`v2`) ditemukan kekeliruan yang harus segera ditarik dari produksi:
1. Buka menu **Knowledge Base**.
2. Klik **Riwayat** untuk memeriksa daftar versi publikasi sebelumnya (`v1`, `v2`, dst.).
3. Klik tombol **Rollback** pada kartu Knowledge Base. Sistem segera mengembalikan pointer aktif ke versi publikasi sebelumnya secara aman tanpa downtime.
