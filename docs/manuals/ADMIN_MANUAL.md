# Panduan Pengguna Role ADMINISTRATOR — RAG-KMS (v1.3)

**Akun Uji Administrator:** `admin@ragkms.local` / `Admin@RagKms2026!`  
**Tujuan:** Mengelola infrastruktur **Vector Database secara dinamis**, CRUD penuh **Model Embedding Lokal**, akun & matriks izin **RBAC per KB**, kebijakan privasi on-premise/offline, jadwal **Backup otomatis**, serta **Unduh `.tar.gz`, Verifikasi SHA-256 & Restore**.

---

## Bagian 1: Konfigurasi Dinamis Vector Database (Tanpa Edit `.env` / Tanpa Restart)

RAG-KMS menyediakan pengaturan **Vector Database dinamis** langsung dari menu **Vector Database**:
- **Qdrant** (default) dan **PostgreSQL `pgvector`** berstatus **`IMPLEMENTED`**, sedangkan **Milvus** dan **ChromaDB** ditandai jujur sebagai **`PLANNED`**.
- Anda dapat menambah beberapa profil koneksi (Qdrant Server HTTP/gRPC + API Key terenkripsi Fernet, Qdrant Local Embedded Path, maupun PostgreSQL `pgvector` DSN), melakukan **Test Koneksi Sebelum Simpan**, **Edit**, **Set Default** tanpa restart server, serta **Routing Koneksi per Knowledge Base**.

![Halaman Vector Database Konfigurasi Dinamis](screenshots/16_admin_vector_db_dynamic.png)

### Langkah Menambah / Mengubah Koneksi Vector Database
1. Login sebagai **Administrator**, buka menu **Vector Database**.
2. Klik **+ Tambah Koneksi Vector DB** (atau ikon pensil **Edit** pada profil koneksi yang ada).
3. Contoh konfigurasi **Qdrant Server Produksi (Docker / Server Terpisah)**:
   - **Nama Koneksi \*:** `Qdrant Production Cluster`
   - **Adapter Vector DB:** `Qdrant (Implemented & Default)`
   - **Mode Operasi:** `Server HTTP/gRPC (Production / Docker)`
   - **Endpoint URL \*:** `http://192.168.1.50:6333` *(atau `http://qdrant:6333` di Docker Compose)*.
   - **API Key:** *(opsional; dienkripsi otomatis dengan Fernet — tidak pernah plain text)*.
4. Klik **Test Koneksi Sebelum Simpan**, lalu klik **Simpan Konfigurasi**.

![Modal Tambah dan Edit Koneksi Vector DB Dinamis](screenshots/17_admin_vector_db_modal.png)

### Routing Koneksi per KB, Reindex & Rekonsiliasi
- Pada panel **Routing Koneksi per KB, Reindex & Rekonsiliasi**:
  1. Pilih **Knowledge Base** & **Target Koneksi** -> klik **Terapkan Koneksi ke KB**.
  2. Klik **Reindex KB dari PostgreSQL** saat berpindah server vector DB atau mengganti model embedding (seluruh vector dibangun ulang secara bersih dari source-of-truth PostgreSQL).
  3. Klik **Rekonsiliasi PG ↔ Qdrant** untuk mendeteksi dan membersihkan *orphan vector*.

---

## Bagian 2: CRUD Penuh Model Embedding (Ollama Neural Lokal, Sentence Transformers, OpenAI-Compatible)

1. Klik menu **Embedding Models**.
2. Sistem sudah menyertakan **`Ollama all-minilm (Neural Embedding 384d)`** siap pakai untuk pencarian semantik neural 100% lokal di server Ollama (`http://127.0.0.1:11434`).
3. Untuk menambah model lain (misalnya **`BAAI/bge-m3`** atau **`multilingual-e5-large`**):
   - Klik **+ Tambah Model Embedding**.
   - Isi **Nama**, **Provider**, **Model Identifier**, **Endpoint URL**, **Dimensi**, **Batch Size**, **Device Komputasi (`cpu` / `cuda` / `auto`)**, **API Key (opsional, terenkripsi Fernet)**, serta **`Query Instruction Prefix` / `Document Instruction Prefix`** (contoh untuk keluarga `e5`: `"query: "` dan `"passage: "`).
   - Centang opsi Cloud hanya jika model berjalan di layanan eksternal (otomatis diblokir bila `cloud_ai_enabled=false`).
4. Pada setiap kartu model, Anda kini dapat langsung melakukan **Test Koneksi**, **Test Embedding**, **Edit Konfigurasi**, **Jadikan Default**, atau **Hapus** (model default aktif dilindungi agar tidak terhapus tidak sengaja).

![Halaman Embedding Models](screenshots/18_admin_embedding_models.png)

> **Proteksi Anti-Mixing:** Setiap perubahan dimensi atau prefix otomatis menghitung ulang *SHA-256 Fingerprint* dan membuat *Index Generation* baru agar vektor berbeda tidak pernah tercampur.

---

## Bagian 3: Manajemen Pengguna, Edit Role & Permission Matrix per KB

1. Klik menu **User Management**.
2. Untuk menambah user baru: isi **Nama Lengkap**, **Email** (mendukung domain lokal `.local`/`.go.id`), **Password (min 8 karakter)**, pilih **Role RBAC** (`operator`, `reviewer`, `developer`, `administrator`), lalu klik **+ Tambah User**.
3. Gunakan tombol **Edit** untuk mengubah nama, role, atau mereset kata sandi pengguna, tombol **Nonaktifkan / Aktifkan** untuk menangguhkan akun, dan dialog konfirmasi hapus aman untuk soft-delete.
4. Untuk pembatasan akses granular pada KB tertentu (misal hanya Operator Bidang Hukum yang boleh mengedit KB Perda): buka menu **Knowledge Base** -> klik ikon **Perisai (Izin Akses KB / RBAC Matrix)** pada kartu KB tersebut.

![Halaman User Management dan RBAC](screenshots/19_admin_user_management.png)

---

## Bagian 4: Pengaturan Privasi, Jadwal Backup Otomatis & Unduh / Restore

1. Klik menu **Settings & Backup**.
2. **Pengaturan Sistem, Privasi & Jadwal Backup (Celery Beat):**
   - `offline_mode`: Aktifkan untuk operasi on-premise tanpa internet.
   - `cloud_ai_enabled`: Biarkan **`Nonaktif`** agar dokumen rahasia tidak pernah keluar ke cloud AI.
   - Ambang batas Quality Gate (`quality_gate_min_overall`, `document`, `chunk`, `vector`).
   - **Kebijakan Backup Terjadwal:** Atur **Jadwal Cron (UTC)** (default `0 2 * * *` / setiap pukul 02:00 UTC) dan **Retensi Arsip Backup (Hari)** (default `14` hari), lalu klik **Simpan Pengaturan**.
3. **Backup & Recovery:**
   - **Buat Backup Sekarang:** Memaketkan Database, file asli, Intermediate JSON, Chunks, konfigurasi, dan snapshot Qdrant lokal.
   - **Unduh (`.tar.gz`):** Mengunduh satu bundel arsip backup terkompresi untuk disimpan di media *offsite* / server cadangan.
   - **Verifikasi:** Memvalidasi integritas SHA-256 seluruh berkas di dalam snapshot backup.
   - **Restore:** Memulihkan sistem dari paket backup terverifikasi melalui dialog konfirmasi aman.

![Halaman Settings Privasi dan Backup Recovery](screenshots/20_admin_settings_backup.png)

---

## Bagian 5: API Key, Webhook Publikasi, Audit CSV & HTTPS/TLS

- Kelola **API Key** (dengan masa berlaku & telemetri) serta **Webhook Publikasi** pada menu **API & Webhooks**.
- Pantau, filter, dan klik **Export Audit CSV** seluruh aktivitas pengguna pada menu **Approvals & History -> Audit Logs**.
- Untuk mengaktifkan enkripsi HTTPS/TLS 1.2/1.3 pada reverse proxy Nginx produksi, gunakan `infra/nginx/nginx.tls.conf` dan script `scripts/generate_tls_cert.sh` (lihat juga [INSTALLATION_OFFLINE.md](INSTALLATION_OFFLINE.md)).
