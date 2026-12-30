# Panduan Pengguna Role REVIEWER — RAG-KMS (v1.3)

**Akun Uji Reviewer:** `reviewer@ragkms.local` / `Reviewer@RagKms2026!`  
**Tujuan:** Menjamin hanya pengetahuan yang akurat, bersih, lolos *Quality Gate*, dan terverifikasi yang dipublikasikan ke aplikasi AI/LLM eksternal — serta melakukan *Rollback* aman dan memantau analitik *missed query* bila diperlukan.

---

## Tugas Utama Reviewer

1. Memeriksa akurasi hasil OCR & ekstraksi pada **Document Review (3 Panel)** (navigasi cepat dengan panah keyboard `←` / `→`).
2. Memeriksa kualitas potongan teks pada **Chunk Editor**.
3. Menguji hasil pencarian pada **Retrieval Playground** (termasuk fitur *Cross-Reference*, *Temporal Filter*, *MMR*, *Feedback*, dan *Export Hasil*).
4. Memvalidasi skor 4 pilar kualitas, **Retrieval Observability (Zero-Hit Analytics)**, dan *Evaluation Dataset* pada **Data Quality**.
5. Memutuskan **Setujui** atau **Tolak (beserta catatan perbaikan)** pada **Approvals & History**, melakukan **Publikasi / Rollback**, dan mengekspor **Audit Logs CSV**.

---

## Langkah 1: Login & Tinjau Permintaan Persetujuan (Approvals & History)

1. Login menggunakan akun **Reviewer** (`reviewer@ragkms.local`).
2. Perhatikan **badge angka kuning** pada menu **Approvals & History** di sidebar kiri — ini menunjukkan jumlah permintaan yang sedang menunggu keputusan Anda.
3. Buka **Approvals & History -> tab Approval Workflow**. Tabel kini menampilkan **Nama Knowledge Base / Dokumen** secara jelas beserta policy dan catatan pengajuan dari Operator.
4. Jangan langsung menyetujui sebelum memeriksa **Data Quality** dan **Retrieval Playground** pada langkah berikut.

![Approval Workflow untuk Reviewer](screenshots/11_reviewer_approval_workflow.png)

---

## Langkah 2: Verifikasi Kualitas 4 Pilar, Observability & Evaluation Dataset (Data Quality)

1. Klik menu **Data Quality** dan pilih Knowledge Base yang akan direview (contoh: `Peraturan Daerah Kota Nusantara`).
2. Periksa **5 Kartu Kualitas** dan **Quality Gate Sebelum Publikasi**:
   - **Formula Transparan:** `0.25 * document_score + 0.20 * metadata_score + 0.30 * chunk_score + 0.25 * vector_score`.
   - Pastikan lencana menunjukkan **`PASSED`** dan tidak ada issue kritis (dokumen gagal, halaman kosong, atau chunk `STALE`).
3. Periksa panel **Retrieval Observability, Missed-Query Analytics & Feedback Loop**:
   - Menampilkan **Total Query**, **Zero-Hit Rate**, **Avg Latency**, **Approval Rate Feedback** (dari tombol Thumbs-Up/Down), serta daftar **Top Missed / Low-Confidence Queries**.
   - Jika ada pertanyaan pengguna yang sering menghasilkan *zero-hit*, minta Operator menambahkan dokumen terkait atau menambahkan singkatan ke **Kamus Glosarium**.
4. Periksa panel **Retrieval Quality Metrics**:
   - Jika belum pernah diuji dengan *relevance judgment*, status secara jujur menampilkan **`NOT EVALUATED`** (tidak pernah difabrikasi).
   - Buat *Evaluation Dataset*, tambahkan query uji + *Expected Document/Section*, lalu klik **Jalankan** untuk melihat metrik IR nyata: **`Precision@K`**, **`Recall@K`**, **`Hit Rate@K`**, **`MRR`**, **`nDCG`**, dan **`Avg Latency`**.

![Dashboard Data Quality dan Retrieval Evaluation](screenshots/12_reviewer_data_quality_eval.png)

---

## Langkah 3: Uji Pencarian Lanjutan di Retrieval Playground

1. Klik menu **Retrieval Playground**.
2. Pilih Knowledge Base, Scope **`Staging`** (sebelum dipublikasikan) atau **`Published`**, dan metode **`Hybrid (Dense + BM25 RRF)`**.
3. Aktifkan opsi validasi sesuai jenis dokumen:
   - **`☑ Glossary / Singkatan Expansion`:** Uji apakah singkatan seperti `NIB`, `PTSP`, `Perda` diperluas secara tepat.
   - **`☑ Expand Cross-References (Pasal)`:** Uji apakah hasil pencarian Pasal yang merujuk pasal lain (*"sebagaimana dimaksud pada Pasal 2"*) otomatis melampirkan isi pasal rujukannya.
   - **`☑ Expand Neighbors (±1 / ±2)`:** Uji konteks paragraf sebelum & sesudah chunk.
   - **`☑ Hanya Dokumen Aktif/Berlaku` & `Recency Boost`:** Pastikan peraturan kedaluwarsa atau berstatus `Dicabut` tidak muncul di hasil.
   - **`☑ MMR Diversity`:** Pastikan hasil top-K beragam dan tidak repetitif.
4. Klik **Uji Retrieval**, lalu:
   - Klik **👍 (Relevan)** atau **👎 (Tidak Relevan)** pada setiap hasil untuk mencatat feedback ke dashboard Data Quality.
   - Klik **Simpan Preset** bila query uji ini ingin dipakai berulang setiap kali ada pembaruan dokumen.
   - Klik **JSON** atau **CSV** di kanan atas kartu hasil untuk mengekspor bukti uji retrieval sebagai dokumentasi QA.

![Retrieval Playground oleh Reviewer](screenshots/13_reviewer_retrieval_playground.png)

---

## Langkah 4: Memutuskan Approval (dengan Catatan) & Publikasi Knowledge Base

1. Kembali ke **Approvals & History -> tab Approval Workflow**.
2. **Jika ditemukan kekurangan:**
   - Klik tombol merah **Tolak**. Modal keputusan akan terbuka — **wajib isi alasan penolakan secara jelas** (misal: *"Halaman 4 hasil OCR terpotong, mohon lakukan Re-OCR dan perbaiki Pasal 5"*), lalu klik **Konfirmasi Tolak**.
3. **Jika seluruh pemeriksaan lolos:**
   - Klik tombol **Setujui**, lengkapi catatan persetujuan Reviewer, lalu klik **Konfirmasi Setujui**.
   - Buka menu **Knowledge Base**, lalu pada kartu Knowledge Base yang sudah disetujui klik **Publikasikan**.
   - Status berubah menjadi **`PUBLISHED`** (misal `Publikasi: v1`), dan **Webhook Publikasi** (bila dikonfigurasi) otomatis memberi tahu aplikasi eksternal.

![Publikasi dan Rollback pada Knowledge Base](screenshots/03_operator_kb_list.png)

---

## Langkah 5: Rollback & Export Audit Logs CSV

- **Rollback Aman:** Jika setelah publikasi `v2` ditemukan kekeliruan, buka **Knowledge Base** -> klik **Riwayat** -> klik **Rollback** untuk langsung mengembalikan pointer produksi ke `v1` tanpa downtime.
- **Export Audit Logs:** Buka **Approvals & History -> tab Audit Logs**, gunakan filter pencarian/resource (misal `knowledge_base` atau `approval`), lalu klik **Export Audit CSV** untuk kebutuhan laporan audit internal.
