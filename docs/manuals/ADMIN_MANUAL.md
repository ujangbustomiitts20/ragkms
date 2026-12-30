# Panduan Pengguna Role ADMINISTRATOR — RAG-KMS

**Akun Uji Administrator:** `admin@ragkms.local` / `Admin@RagKms2026!`  
**Tujuan:** Mengelola infrastruktur **Vector Database secara dinamis**, konfigurasi model embedding lokal, akun & izin RBAC, kebijakan privasi on-premise/offline, serta Backup & Recovery terverifikasi.

---

## Bagian 1: Konfigurasi Dinamis Vector Database (Tanpa Edit `.env` / Tanpa Restart)

RAG-KMS menyediakan pengaturan **Vector Database dinamis** langsung dari GUI pada menu **Vector Database**:
- Anda dapat menambah beberapa koneksi Qdrant (**Mode Server HTTP/gRPC + API Key terenkripsi**, **Mode Local Embedded Path**, maupun **In-Memory**).
- Menguji koneksi **sebelum menyimpan** (*Test Koneksi Sebelum Simpan*).
- Mengedit endpoint/API Key atau mengganti **Default Aktif** secara langsung (*hot-reload* cache client otomatis tanpa restart server).
- Mengarahkan tiap Knowledge Base ke koneksi Vector DB tertentu (*Routing Koneksi per KB*).
- Status adapter ditampilkan secara jujur: **Qdrant** berstatus **`IMPLEMENTED`**, sedangkan **pgvector**, **Milvus**, dan **ChromaDB** berstatus **`PLANNED`**.

![Halaman Vector Database Konfigurasi Dinamis](screenshots/16_admin_vector_db_dynamic.png)

### Cara Menambah / Mengubah Koneksi Vector Database Secara Dinamis
1. Login sebagai **Administrator**, buka menu **Vector Database**.
2. Klik tombol biru **+ Tambah Koneksi Vector DB** di pojok kanan atas (atau klik ikon pensil **Edit** pada koneksi yang sudah ada).
3. Isi contoh konfigurasi untuk **Qdrant Server Produksi (Docker / Server Terpisah)**:
   - **Nama Koneksi \*:** `Qdrant Production Cluster`
   - **Adapter Vector DB:** `Qdrant (Implemented & Default)`
   - **Mode Operasi Qdrant:** `Server HTTP/gRPC (Production / Docker)` *(atau pilih `Local Embedded Path` untuk server single-node tanpa container Qdrant)*.
   - **Endpoint URL Qdrant \*:** `http://192.168.1.50:6333` *(atau `http://qdrant:6333` pada jaringan Docker Compose)*.
   - **Qdrant API Key:** *(opsional; dienkripsi otomatis dengan Fernet sebelum disimpan ke PostgreSQL — tidak pernah plain text)*.
   - Centang **Jadikan sebagai koneksi Vector Database default aktif** bila ingin semua KB baru memakai koneksi ini.
4. Klik **Test Koneksi Sebelum Simpan** untuk memastikan Qdrant dapat dijangkau sebelum menyimpan.
5. Klik **Simpan Konfigurasi**.

![Modal Tambah dan Edit Koneksi Vector DB Dinamis](screenshots/17_admin_vector_db_modal.png)

### Routing Koneksi per Knowledge Base, Reindex & Rekonsiliasi
- Pada panel kanan **Routing Koneksi per KB, Reindex & Rekonsiliasi**:
  1. Pilih **Knowledge Base** dan pilih **Target Koneksi Vector DB** yang diinginkan -> klik **Terapkan Koneksi ke KB**.
  2. Klik **Reindex KB dari PostgreSQL** bila Anda baru memindahkan KB ke server Qdrant baru atau mengganti model embedding (seluruh vector akan dibangun ulang secara bersih dari PostgreSQL).
  3. Klik **Rekonsiliasi PG ↔ Qdrant** untuk mendeteksi dan membersihkan *orphan vector* atau ketidaksinkronan.
- Pada tabel **Collections Aktif**, gunakan dropdown koneksi di kanan atas untuk meninjau koleksi di masing-masing server Qdrant, atau klik **Payload** untuk inspeksi isi vector beserta filter `document_type`.

---

## Bagian 2: Mengelola Model Embedding (Lokal & On-Premise)

1. Klik menu **Embedding Models**.
2. Klik **+ Tambah Model Embedding** untuk menambahkan model baru (mendukung `Ollama Embedding API`, `Sentence Transformers Local`, `Hugging Face Local`, `OpenAI-Compatible API`, dan `Local Offline Hash-Projection`).
3. Contoh penambahan model **Ollama `bge-m3`**:
   - **Nama Konfigurasi:** `Ollama BGE-M3 Indonesia`
   - **Provider:** `Ollama Embedding API`
   - **Model Identifier:** `bge-m3`
   - **Endpoint URL:** `http://127.0.0.1:11434`
   - **Dimensi:** `1024`, **Batch Size:** `16`
4. Klik **Test Koneksi** dan **Test Embedding** untuk memverifikasi dimensi, nilai *L2 norm*, dan latency nyata.

![Halaman Embedding Models](screenshots/18_admin_embedding_models.png)

> **Proteksi Anti-Mixing:** Setiap model memiliki *SHA-256 Fingerprint*. Jika model embedding suatu KB diubah, sistem otomatis membuat *Index Generation* baru agar vektor dengan dimensi/model berbeda tidak pernah tercampur.

---

## Bagian 3: Manajemen Pengguna & RBAC

1. Klik menu **User Management**.
2. Untuk menambah akun baru: isi **Nama Lengkap**, **Email** (mendukung domain lokal seperti `.local`/`.go.id`), **Password (min 8 karakter)**, pilih **Role RBAC** (`operator`, `reviewer`, `developer`, atau `administrator`), lalu klik **+ Tambah User**.
3. Gunakan tombol **Nonaktifkan / Aktifkan** untuk menangguhkan akun tanpa menghilangkan jejak audit, atau ikon tempat sampah untuk soft-delete.

![Halaman User Management dan RBAC](screenshots/19_admin_user_management.png)

---

## Bagian 4: Pengaturan Privasi, Quality Gate & Backup / Recovery

1. Klik menu **Settings**.
2. **Pengaturan Sistem & Privasi:**
   - `offline_mode`: Aktifkan (`Aktif`) untuk operasi on-premise lokal.
   - `cloud_ai_enabled`: Biarkan **`Nonaktif`** agar dokumen tidak pernah terkirim ke provider cloud AI secara tidak sengaja.
   - `quality_gate_min_overall` (`70`), `quality_gate_min_document` (`60`), `quality_gate_min_chunk` (`60`), `quality_gate_min_vector` (`80`): ambang batas Quality Gate sebelum publikasi.
   - Klik **Simpan Pengaturan** setelah melakukan perubahan.
3. **Backup & Recovery:**
   - Klik **Buat Backup Sekarang** untuk memaketkan Database, seluruh file asli, Intermediate JSON, Chunks, konfigurasi, dan snapshot Qdrant lokal.
   - Klik **Verifikasi** untuk memvalidasi integritas seluruh file backup dengan SHA-256.
   - Klik **Restore** untuk memulihkan sistem dari paket backup terverifikasi.

![Halaman Settings Privasi dan Backup Recovery](screenshots/20_admin_settings_backup.png)

---

## Bagian 5: API Key & Audit Trail

- Kelola seluruh API Key konsumen eksternal pada menu **API & Integration** (lihat juga [DEVELOPER_MANUAL.md](DEVELOPER_MANUAL.md)).
- Pantau seluruh jejak aktivitas user (login, upload, edit chunk, ubah koneksi vector DB, approval, publikasi, backup/restore) pada menu **Processing History -> Audit Logs**.
