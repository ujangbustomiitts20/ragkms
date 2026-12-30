# Panduan Pengguna Lengkap (User Manual) — RAG-KMS (v1.3)

Selamat datang di pusat dokumentasi pengguna **RAG Knowledge Management System (RAG-KMS)**.  
Manual ini disusun **berdasarkan Role pengguna** dan dilengkapi **screenshot asli aplikasi** serta **contoh nyata memasukkan data** agar langsung dapat diikuti oleh operator non-teknis tanpa menyentuh command line atau menulis kode.

---

## 1. Pilih Panduan Sesuai Peran (Role) Anda

| Role | Akun Demo Default | Fokus Utama & Menu | Panduan Lengkap |
| --- | --- | --- | --- |
| **Operator** | `operator@ragkms.local`<br/>`Operator@RagKms2026!` | Membuat Knowledge Base, upload/import dokumen (PDF digital/scan, Office, Folder, ZIP, lokal), mengisi metadata & **Kamus Glosarium/Sinonim**, memantau pipeline 24-stage & DLQ, koreksi OCR di Document Review 3 panel, mengelola chunk, dan indexing ke Qdrant. | **[OPERATOR_MANUAL.md](OPERATOR_MANUAL.md)** |
| **Reviewer** | `reviewer@ragkms.local`<br/>`Reviewer@RagKms2026!` | Validasi hasil OCR & chunk, pemeriksaan 4 pilar Data Quality, **Retrieval Observability (Zero-Hit & Feedback)**, Evaluation Dataset, menyetujui/menolak *Approval Workflow* **dengan catatan**, Publikasi & Rollback, serta Export Audit CSV. | **[REVIEWER_MANUAL.md](REVIEWER_MANUAL.md)** |
| **Developer / API Consumer** | `developer@ragkms.local`<br/>`Developer@RagKms2026!` | Pengujian di Retrieval Playground (Glossary, MMR, Cross-Reference, Neighbor Window, Filter Dokumen Aktif, Preset & Export), **API Key dengan telemetri & kedaluwarsa**, **Webhook Publikasi (HMAC-SHA256)**, Feedback Loop API, dan snippet siap salin. | **[DEVELOPER_MANUAL.md](DEVELOPER_MANUAL.md)** |
| **Administrator** | `admin@ragkms.local`<br/>`Admin@RagKms2026!` | **Konfigurasi dinamis Vector Database (Qdrant & pgvector)**, routing koneksi per KB, CRUD penuh **Embedding Models** (termasuk **Ollama `all-minilm`** neural lokal), manajemen user & izin KB, jadwal **Backup otomatis + Unduh `.tar.gz` + Restore**. | **[ADMIN_MANUAL.md](ADMIN_MANUAL.md)** |

---

## 2. Layar Masuk (Login) & Navigasi Pintar — Berlaku untuk Semua Role

1. Buka browser dan akses URL aplikasi:
   - Lokal: `http://localhost:3001`
   - Server On-Premise: `http://<IP-SERVER>` (atau `https://<DOMAIN-SERVER>` bila TLS aktif)
2. Masukkan **Email** dan **Kata Sandi** sesuai role Anda (gunakan ikon mata 👁 untuk melihat/menyembunyikan kata sandi, atau klik kartu *Akun Development Seed* saat uji coba), lalu klik **Masuk**.

![Layar Login RAG-KMS](screenshots/01_login.png)

### Kemudahan Navigasi Baru di Seluruh Halaman
- **Sidebar Terkelompok Sesuai Role:** Menu otomatis dikelompokkan menjadi 4 bagian (*Utama*, *Ingestion & Kurasi*, *Vector & Retrieval*, *Tata Kelola & Sistem*) dan hanya menampilkan menu yang sesuai hak akses role Anda.
- **Badge Notifikasi Live di Sidebar:** Angka kuning/merah otomatis muncul pada menu *Document Review* (dokumen perlu review), *Processing Center* (job gagal), dan *Approvals & History* (menunggu persetujuan Reviewer).
- **Global Search Cepat (`Ctrl+K`):** Tekan **`Ctrl+K`** (atau klik kotak pencarian di header atas), ketik judul/nama file, lalu tekan **Enter** untuk langsung memfilter **Document Library**.
- **Dialog Konfirmasi Aman & Tombol `ESC`:** Seluruh aksi penting (hapus dokumen, cabut API Key, restore backup) dilindungi dialog konfirmasi modern yang dapat ditutup dengan tombol **`ESC`**.
- **Switch Bahasa (`ID | EN`):** Klik tombol **`ID | EN`** di pojok kanan atas kapan saja (default **Bahasa Indonesia**).

---

## 3. Matriks Hak Akses Antar Role

| Aktivitas | Operator | Reviewer | Developer | Administrator |
| --- | :---: | :---: | :---: | :---: |
| Membuat & Mengedit Knowledge Base | Ya | — | — | Ya |
| Upload / Import Dokumen, Metadata & Kamus Glosarium | Ya | — | — | Ya |
| Document Review (3 Panel), Re-OCR & Unduh File Asli | Ya | Ya | — | Ya |
| Chunk Editor & Embed/Index Staging | Ya | — | — | Ya |
| Uji Retrieval Playground, Preset & Feedback | Ya | Ya | Ya (Published) | Ya |
| Data Quality, Observability & Evaluation Dataset | Ya | Ya | Baca | Ya |
| Persetujuan Approval (dgn Catatan), Publikasi & Rollback | — | Ya | — | Ya |
| API Key, Webhook Publikasi & Retrieval API | — | — | Ya | Ya |
| Konfigurasi Dinamis Vector DB & CRUD Embedding | Baca / Edit | Baca | Baca | Ya (Penuh) |
| User Management, Settings, Backup `.tar.gz` & Restore | — | — | — | Ya |

---

## 4. Alur Kolaborasi Antar Role (End-to-End)

```mermaid
flowchart LR
    Admin["Administrator<br/>(User, Embedding Ollama/Lokal,<br/>Koneksi Vector DB Dinamis)"] --> Op["Operator<br/>(Buat KB, Upload, Glosarium,<br/>OCR Review, Chunk, Embed)"]
    Op --> Rev["Reviewer<br/>(Cek Quality &amp; Observability,<br/>Uji Retrieval, Approve &amp; Publish)"]
    Rev --> Dev["Developer / Sistem Eksternal<br/>(API Key, Webhook Cache, Feedback Loop<br/>untuk AI Pemda/Kampus/Desa/SOC)"]
```

## 5. Panduan Teknis Pendukung
- [INSTALLATION_OFFLINE.md](INSTALLATION_OFFLINE.md) — Instalasi On-Premise Ubuntu 24.04 + RTX 3060 / CPU Fallback & Mode Offline
- [BACKUP_RECOVERY.md](BACKUP_RECOVERY.md) — Prosedur Backup, Verifikasi SHA-256, Unduh `.tar.gz`, Restore & Rebuild Vector DB
- [TROUBLESHOOTING.md](TROUBLESHOOTING.md) — Pemecahan Masalah Umum
