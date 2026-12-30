# Panduan Pengguna Role OPERATOR — RAG-KMS

**Akun Uji Operator:** `operator@ragkms.local` / `Operator@RagKms2026!`  
**Tujuan:** Mengubah dokumen mentah (PDF digital, PDF hasil scan, Word, Excel, PowerPoint, gambar, ZIP) menjadi potongan pengetahuan (*chunks*) yang bersih, terverifikasi, dan terindeks pada staging Qdrant **100% melalui GUI tanpa command line atau kode**.

---

## Langkah 1: Login & Menggunakan 10-Step Operator Onboarding Wizard

1. Login menggunakan akun **Operator**.
2. Pada halaman **Dashboard**, Anda akan langsung melihat:
   - Ringkasan KPI nyata (*Knowledge Base*, *Total Dokumen*, *Total Chunk*, *Vector Points Qdrant*, *Job Aktif*).
   - **Panduan Operator (10 Langkah)** yang memandu pekerjaan dari awal sampai publikasi.
   - Status kesehatan infrastruktur lokal (*Database*, *Qdrant*, *Storage*, *Offline Mode*) serta telemetri *CPU / RAM / Disk*.

![Dashboard Operator dan 10-Step Wizard](screenshots/02_operator_dashboard_wizard.png)

---

## Langkah 2: Membuat Knowledge Base dari Template

1. Klik menu **Knowledge Base** di sidebar kiri.

![Daftar Knowledge Base](screenshots/03_operator_kb_list.png)

2. Klik **+ Buat Knowledge Base**.
3. Pilih salah satu dari **8 Template** (contoh: klik **Peraturan & Dokumen Hukum** untuk Perda/Perwali).
4. Isi contoh data berikut:
   - **Nama Knowledge Base:** `Peraturan Daerah Kota Nusantara`
   - **Kategori:** `Peraturan`
   - **Deskripsi:** `Kumpulan Perda, Perwali, dan Surat Edaran terkait perizinan usaha dan layanan publik.`
   - **Bahasa Utama:** `Bahasa Indonesia`
   - **Mode Pipeline:** `Semi-Automatic (Human Review)`
   - **Kebijakan Approval:** `Reviewer Approval`
5. *(Opsional)* Klik **Pengaturan Lanjutan** untuk memilih **Model Embedding**, **Koneksi Vector Database (Dinamis)**, serta strategi chunking (`article_aware`, `512` token, overlap `64`).

![Modal Buat Knowledge Base dengan 8 Template dan Pengaturan Lanjutan](screenshots/04_operator_kb_create_modal.png)

6. Klik **Buat Knowledge Base**.

---

## Langkah 3: Memasukkan Data Dokumen (Import Dokumen)

1. Klik menu **Import Dokumen**.
2. Pilih **Knowledge Base Tujuan** (misal `Peraturan Daerah Kota Nusantara`) dan **Jenis Dokumen** (`Peraturan Pemerintah / Hukum`).
3. Anda dapat memasukkan data melalui **3 cara langsung di GUI**:
   - **Drag & Drop / Multiple Upload:** Tarik file seperti `sample_data/perda_perizinan_digital_v1.pdf`, `sample_data/surat_edaran_scan.pdf`, `sample_data/sop_pelayanan_publik.docx`, dan `sample_data/tarif_retribusi.xlsx` ke kotak upload.
   - **Upload Arsip ZIP:** Unggah file `.zip` berisi puluhan/ratusan dokumen sekaligus (otomatis melewati proteksi *ZIP bomb* & *path traversal*).
   - **Import Direktori Lokal (Panel Kanan):** Ketik path direktori yang diizinkan, misalnya `/home/llm/appvectordata/sample_data`, lalu klik **Import dari Direktori Lokal**.
4. Centang **`☑ Langsung jalankan pipeline 24-stage`** lalu klik **Unggah Dokumen**.

![Halaman Import Dokumen](screenshots/05_operator_import_dokumen.png)

> **Catatan Duplikat & Versi Baru:**
> - Jika file yang sama persis diunggah ulang (SHA-256 identik), sistem otomatis menandainya `duplicate` tanpa menggandakan data.
> - Jika Anda mengunggah file revisi dengan **nama file sama** namun isi berubah, sistem otomatis membuat **Versi `v2`**.

---

## Langkah 4: Mengelola Dokumen di Document Library

Buka menu **Document Library** untuk melihat seluruh dokumen yang masuk, melakukan pencarian, filter status/KB, *bulk action* (proses massal / hapus massal), export Intermediate JSON, atau langsung masuk ke **Document Review** & **Chunk Editor**.

![Document Library](screenshots/06_operator_document_library.png)

- Ikon **▶ (Play):** Memulai / menjalankan ulang pipeline.
- Ikon **📖 (Buku):** Membuka **Document Review (3 Panel)**.
- Ikon **✂ (Gunting):** Membuka **Chunk Editor**.
- Ikon **⬇ (Unduh):** Export Intermediate Document Format (`JSON`).
- Ikon **🗑 (Hapus):** Menghapus dokumen sekaligus membersihkan seluruh vector terkait di Qdrant (*zero orphan vector*).

---

## Langkah 5: Memantau Pipeline 24-Stage di Processing Center

1. Klik menu **Processing Center**.
2. Klik salah satu job di panel kiri untuk melihat **24 stage secara real-time (SSE)** beserta log eksekusi dan durasi per stage.
3. Pada mode *Semi-Automatic*, job akan berhenti aman di **Stage 17 (`REVIEW_REQUIRED`)** setelah parsing, OCR selektif, dan normalisasi selesai.
4. Jika dokumen gagal pada stage tertentu (misalnya PDF korup di Stage 04), klik tombol **Retry** pada stage gagal atau **Cancel**/**Pause**/**Resume** pada header job.

![Processing Center 24-Stage Pipeline](screenshots/07_operator_processing_center.png)

---

## Langkah 6: Koreksi Hasil Ekstraksi & OCR di Document Review (3 Panel)

1. Klik menu **Document Review** lalu pilih dokumen (contoh: `surat_edaran_scan.pdf` yang merupakan PDF hasil scan).
2. Periksa 3 panel yang tampil berdampingan:
   - **Panel Kiri:** Daftar halaman (`Hal. 1`, tipe `scanned`, skor OCR nyata `rapidocr conf: 98.4%`) dan outline struktur BAB/Pasal.
   - **Panel Tengah:** Gambar halaman asli dokumen dengan kontrol **Zoom (`-` / `+`)**, tombol **OCR Ulang Halaman Ini**, dan **Tandai Tidak Relevan**.
   - **Panel Kanan:** Editor teks pada tab **Reviewed Editor**, tab **Markdown**, tab **Raw (Immutable)** (tidak pernah tertimpa edit operator!), tab **Blocks**, dan tab **Revisi**.
3. Contoh koreksi nyata: perbaiki spasi pada baris pertama `SURAT EDARANWALIKOTANOMOR14TAHUN2026` menjadi `SURAT EDARAN WALIKOTA NOMOR 14 TAHUN 2026`.
4. Isi catatan revisi di kotak bawah (misal `Perbaikan spasi judul hasil OCR`), lalu klik **Simpan & Setujui Review**.

![Document Review Visual 3-Panel Editor](screenshots/08_operator_document_review_3panel.png)

---

## Langkah 7: Memeriksa, Memperbaiki & Mengindeks Chunk di Chunk Editor

1. Klik menu **Chunk Editor** dan pilih `perda_perizinan_digital_v1.pdf`.
2. Pilih strategi chunking (untuk peraturan gunakan **`Article-Aware Chunking (Peraturan)`**, ukuran `512` token, overlap `64`), lalu klik **Jalankan Chunking**.
3. Periksa statistik token di bagian atas (`Total Chunk`, `Avg Token`, `Min/Max`, `Oversized`, `Duplicate`, `Stale Vector`).
4. Anda dapat:
   - Klik **Bandingkan Strategi** untuk membandingkan Strategi A vs B tanpa menimpa data aktif.
   - Klik **Edit** pada chunk untuk memperbaiki redaksi (chunk otomatis berlabel `STALE VECTOR` hingga diindeks ulang).
   - Klik ikon **Split** untuk memisahkan chunk, atau centang ≥2 chunk lalu klik **Gabungkan**.
   - Klik **+ Tambah Chunk** untuk menambah chunk manual.
5. Klik **Setujui Semua**, lalu klik **Embed & Index ke Qdrant**.
6. Setelah seluruh dokumen berstatus `INDEXED`, beri tahu **Reviewer** untuk melakukan validasi akhir & publikasi!

![Chunk Editor Article-Aware](screenshots/09_operator_chunk_editor.png)

---

## Langkah 8: Melengkapi Metadata & Custom Schema

1. Klik menu **Metadata**.
2. Di **Panel Kiri**, lihat atau tambahkan *Custom Metadata Field* (contoh: `status_peraturan` bertipe `enum`).
3. Di **Panel Kanan**, pilih dokumen `perda perizinan digital v1`, lalu masukkan contoh isian:
   - **Nomor Dokumen:** `Nomor 7 Tahun 2026`
   - **Organisasi:** `Pemerintah Kota Nusantara`
   - **Unit / Departemen:** `Bagian Hukum & PTSP`
   - **Penulis:** `Tim Penyusun Perda`
   - **Kategori:** `Peraturan`
   - **Tags:** `perizinan, oss, umkm, retribusi, digital`
4. Klik **Simpan Metadata**.

![Metadata Management](screenshots/10_operator_metadata.png)
