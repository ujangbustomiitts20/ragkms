# Panduan Pengguna Role OPERATOR — RAG-KMS (v1.3)

**Akun Uji Operator:** `operator@ragkms.local` / `Operator@RagKms2026!`  
**Tujuan:** Mengubah dokumen mentah (PDF digital, PDF hasil scan, Word, Excel, PowerPoint, gambar, folder, ZIP) menjadi potongan pengetahuan (*chunks*) yang bersih, terverifikasi, dan terindeks pada staging Vector Database **100% melalui GUI tanpa command line atau menulis kode**.

---

## Langkah 1: Login & Menggunakan 10-Step Operator Onboarding Wizard Otomatis

1. Login menggunakan akun **Operator** (`operator@ragkms.local`).
2. Pada halaman **Dashboard**, Anda langsung melihat:
   - **5 Kartu KPI Nyata:** *Knowledge Base*, *Total Dokumen*, *Total Chunk*, *Vector Points (Qdrant)*, dan *Job Aktif / Gagal*.
   - **Panduan Operator (10 Langkah) Otomatis:** Setiap langkah yang sudah terpenuhi secara nyata otomatis bertanda **centang hijau (`✓`)** dan progress bar terisi otomatis, sehingga Anda selalu tahu langkah berikutnya.
   - **Badge Live di Sidebar:** Jika ada dokumen `Perlu Review` atau `Job Gagal`, angka penanda otomatis tampil di sidebar kiri.

![Dashboard Operator dan 10-Step Wizard](screenshots/02_operator_dashboard_wizard.png)

---

## Langkah 2: Membuat & Mengatur Knowledge Base dari 8 Template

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
5. *(Opsional)* Klik **Pengaturan Lanjutan** untuk memilih **Model Embedding** (misalnya **`Ollama all-minilm (Neural Embedding 384d)`** untuk pencarian semantik neural lokal), **Koneksi Vector Database**, serta strategi chunking (`article_aware`, `512` token, overlap `64`).

![Modal Buat Knowledge Base dengan 8 Template dan Pengaturan Lanjutan](screenshots/04_operator_kb_create_modal.png)

6. Klik **Buat Knowledge Base**.
   - **Tips:** Kapan saja setelah dibuat, Anda dapat menekan ikon **Edit (Pensil)** untuk mengubah konfigurasi KB, atau tombol **Ajukan Approval** (ikon pesawat kertas) bila dokumen sudah siap ditinjau Reviewer.

---

## Langkah 3: Memasukkan Data Dokumen (Import Dokumen)

1. Klik menu **Import Dokumen**.
2. Pilih **Knowledge Base Tujuan** (misal `Peraturan Daerah Kota Nusantara`) dan **Jenis Dokumen** (`Peraturan Pemerintah / Hukum`).
3. Anda dapat memasukkan data melalui **4 cara langsung di GUI**:
   - **Drag & Drop / Pilih Beberapa File:** Tarik file seperti `sample_data/perda_perizinan_digital_v1.pdf`, `sample_data/surat_edaran_scan.pdf`, `sample_data/sop_pelayanan_publik.docx`, dan `sample_data/tarif_retribusi.xlsx` ke kotak upload.
   - **Upload Seluruh Folder:** Klik tombol **Upload Seluruh Folder** untuk mengunggah satu folder berisi banyak dokumen sekaligus.
   - **Upload Arsip ZIP:** Unggah file `.zip` (otomatis melewati proteksi *ZIP bomb* & *path traversal*).
   - **Import Direktori Lokal (Panel Kanan):** Ketik path direktori server yang diizinkan (misal `/home/llm/appvectordata/sample_data`), lalu klik **Import dari Direktori Lokal**.
4. Periksa daftar antrean berkas sebelum unggah — Anda bisa menghapus berkas tertentu menggunakan ikon **`×`** di sebelah kanan nama berkas.
5. Centang **`☑ Langsung jalankan pipeline 24-stage`** lalu klik **Unggah Dokumen**. Progress bar unggahan (`0%–100%`) akan tampil otomatis.

![Halaman Import Dokumen](screenshots/05_operator_import_dokumen.png)

> **Deteksi Duplikat, Near-Duplicate & Versi Baru:**
> - **Duplikat Identik (SHA-256 sama):** Sistem otomatis menandai `duplicate` tanpa menggandakan data.
> - **Near-Duplicate (Kemiripan teks ≥ 85%):** Pada Stage 15, sistem memberi peringatan *near-duplicate* jika dokumen sangat mirip dengan dokumen lain yang sudah ada di KB.
> - **Versi Baru (`v2`):** Jika nama file sama tetapi isi berubah (atau melalui tombol **Upload Versi Baru** di Document Library), sistem membuat versi `v2` tanpa menimpa `v1`.

---

## Langkah 4: Mengelola Dokumen di Document Library

Buka menu **Document Library** (atau tekan **`Ctrl+K`** dari halaman mana saja untuk langsung mencari dokumen berdasarkan judul/nama file).

![Document Library](screenshots/06_operator_document_library.png)

Fungsi tombol aksi di setiap baris dokumen:
- **Badge Versi (`v1`, `v2`):** Klik untuk membuka modal **Riwayat Versi** beserta checksum SHA-256 dan tombol **Unduh** per versi.
- **▶ (Play):** Memulai / menjalankan ulang pipeline 24-stage.
- **⬆ (Upload v2):** Mengunggah file revisi baru secara aman tanpa menggandakan vector.
- **📖 (Document Review):** Membuka editor visual 3 panel.
- **✂ (Chunk Editor):** Membuka editor chunk.
- **⬇ File Asli:** Mengunduh berkas asli (*immutable*) yang pertama kali diunggah.
- **⬇ Export 6 Format:** Membuka pilihan export **TXT, Markdown, JSON, JSONL, CSV, atau HTML**.
- **🗑 (Hapus):** Membuka dialog konfirmasi aman untuk menghapus dokumen beserta seluruh vector terkait (*zero orphan vector*).

---

## Langkah 5: Memantau Pipeline 24-Stage & Dead-Letter Queue (Processing Center)

1. Klik menu **Processing Center**.
2. Klik salah satu job di panel kiri untuk memantau **24 stage secara real-time (SSE)** beserta durasi, peringatan (*warnings*), dan log detail.
3. Pada mode *Semi-Automatic*, pipeline berhenti aman di **Stage 17 (`REVIEW_REQUIRED`)** setelah parsing, OCR selektif, normalisasi, dan deteksi near-duplicate selesai.
4. Jika ada job yang gagal (misalnya PDF korup di Stage 04):
   - Klik **Retry** pada stage gagal, atau
   - Buka tab **Dead-Letter Queue (DLQ)** untuk melihat seluruh job gagal dan menekan **Retry Semua** bila masalah sudah diatasi.

![Processing Center 24-Stage Pipeline](screenshots/07_operator_processing_center.png)

---

## Langkah 6: Koreksi Hasil Ekstraksi & OCR di Document Review (3 Panel)

1. Klik menu **Document Review** lalu pilih dokumen (contoh: `surat_edaran_scan.pdf`).
2. Gunakan **3 panel berdampingan** (tips: gunakan tombol panah keyboard **`←` / `→`** untuk berpindah halaman dengan cepat saat tidak sedang mengetik):
   - **Panel Kiri:** Daftar halaman (`Hal. 1`, tipe `scanned`, skor OCR nyata `rapidocr conf: 98.4%`) dan outline struktur BAB/Pasal.
   - **Panel Tengah:** Preview gambar halaman asli dengan kontrol **Zoom (`-` / `+`)**, panel **Koordinat & Confidence Bounding Box OCR**, tombol **OCR Ulang Halaman Ini**, **Unduh File Asli**, dan **Tandai Tidak Relevan**.
   - **Panel Kanan:** Editor teks pada tab **Reviewed Editor**, **Markdown**, **Raw (Immutable)** *(tidak pernah ditimpa edit operator!)*, **Blocks**, dan **Revisi**.
3. **Alat Bantu Cepat Operator:**
   - Gunakan tombol rapikan spasi / gabung paragraf untuk merapikan hasil OCR dengan 1 klik.
   - *(Opsional)* Klik **Saran Normalisasi AI Lokal (Ollama)** untuk melihat perbandingan *Unified Diff* — perubahan **tidak pernah diterapkan otomatis** tanpa persetujuan Anda.
4. Contoh koreksi nyata: ubah `SURAT EDARANWALIKOTANOMOR14TAHUN2026` menjadi `SURAT EDARAN WALIKOTA NOMOR 14 TAHUN 2026`, isi catatan revisi, lalu klik **Simpan & Setujui Review**.

![Document Review Visual 3-Panel Editor](screenshots/08_operator_document_review_3panel.png)

---

## Langkah 7: Memeriksa, Memperbaiki & Mengindeks Chunk di Chunk Editor

1. Klik menu **Chunk Editor** dan pilih dokumen (contoh: `perda_perizinan_digital_v1.pdf`).
2. Pilih strategi chunking:
   - Untuk peraturan pemerintah: **`Article-Aware Chunking (Peraturan)`** (menjaga batas BAB, Pasal, Ayat, relasi Parent-Child, dan otomatis mendeteksi **rujukan silang antar Pasal**).
   - Untuk dokumen bertabel (Excel/Markdown): sistem otomatis melakukan **Table Dual-Indexing** — menambahkan **`Ringkasan Baris Tabel`** di bawah tabel agar pencarian nilai/tarif per baris sangat akurat.
3. Klik **Jalankan Chunking**, lalu tinjau statistik (`Total Chunk`, `Avg Token`, `Oversized`, `Duplicate`, `Stale Vector`).
4. Aksi visual yang tersedia:
   - **Bandingkan Strategi (A vs B)** sebelum menerapkan ke indeks.
   - **Edit Chunk & Metadata Chunk** (chunk yang diubah otomatis berlabel `STALE VECTOR` hingga diindeks ulang).
   - **Ubah Urutan Chunk (`↑` / `↓`)**, **Preview Halaman Sumber**, **Split**, **Gabungkan**, atau **+ Tambah Chunk**.
5. Klik **Setujui Semua**, lalu klik **Embed & Index ke Qdrant**.
6. Setelah dokumen berstatus `INDEXED`, buka **Knowledge Base** dan klik **Ajukan Approval** agar **Reviewer** memvalidasi & mempublikasikan.

![Chunk Editor Article-Aware](screenshots/09_operator_chunk_editor.png)

---

## Langkah 8: Melengkapi Metadata, Bulk Edit & Kamus Glosarium / Sinonim

1. Klik menu **Metadata & Glosarium**.
2. **Metadata Dokumen & Tanggal Masa Berlaku (Penting untuk Filter Dokumen Aktif!):**
   - Pilih dokumen di Panel Kanan, lalu isi **Nomor Dokumen** (`Nomor 7 Tahun 2026`), **Organisasi**, **Unit**, **Kategori**, **Tags** (`perizinan, oss, umkm, retribusi, digital`), serta **`Tanggal Berlaku (Effective Date)`** dan **`Tanggal Kedaluwarsa (Expiration Date)`**.
   - Jika peraturan sudah dicabut, ubah custom field `status_peraturan` menjadi `Dicabut` — dokumen tersebut otomatis dikecualikan saat aplikasi eksternal mengaktifkan filter *Hanya Dokumen Aktif*.
   - Gunakan panel **Bulk Metadata Editing** untuk mengubah kategori/tag pada banyak dokumen sekaligus, atau **Saran Metadata AI Lokal** (wajib Anda verifikasi sebelum disimpan).
3. **Kamus Sinonim & Singkatan Domain (Glossary):**
   - Gulir ke bagian **Kamus Sinonim & Singkatan Domain**.
   - Sistem sudah menyertakan 16 singkatan standar Indonesia (`perda`, `perwali`, `ptsp`, `oss`, `nib`, `sop`, `sla`, `ukt`, `krs`, `soc`, `rbac`, dll.).
   - Untuk menambah singkatan khas instansi Anda (misal `spbe` -> `Sistem Pemerintahan Berbasis Elektronik, layanan digital pemda`), isi kotak **Istilah / Singkatan** dan **Sinonim / Kepanjangan (pisahkan koma)** lalu klik **+ Tambah Istilah**.
   - Manfaat: Saat pengguna bertanya singkat *"syarat NIB di PTSP"*, mesin retrieval otomatis memperluas query sehingga menemukan dokumen yang menulis *"Nomor Induk Berusaha"* dan *"Pelayanan Terpadu Satu Pintu"*.

![Metadata Management](screenshots/10_operator_metadata.png)
