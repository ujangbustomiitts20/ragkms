# Panduan Pengguna Lengkap (User Manual) — RAG-KMS

Selamat datang di pusat dokumentasi pengguna **RAG Knowledge Management System (RAG-KMS)**.  
Manual ini disusun **berdasarkan Role pengguna** dan dilengkapi **screenshot asli aplikasi** serta **contoh nyata memasukkan data** agar langsung dapat diikuti oleh siapa saja tanpa menyentuh command line atau menulis kode.

---

## 1. Pilih Panduan Sesuai Peran (Role) Anda

| Role | Akun Demo Default | Fokus Utama & Menu | Panduan Lengkap |
| --- | --- | --- | --- |
| **Operator** | `operator@ragkms.local`<br/>`Operator@RagKms2026!` | Membuat Knowledge Base, upload/import dokumen (PDF digital/scan, Office, ZIP, lokal), mengisi metadata, memantau pipeline 24-stage, koreksi OCR di Document Review 3 panel, mengelola chunk, dan indexing ke Qdrant. | **[OPERATOR_MANUAL.md](OPERATOR_MANUAL.md)** |
| **Reviewer** | `reviewer@ragkms.local`<br/>`Reviewer@RagKms2026!` | Validasi hasil OCR & chunk, pemeriksaan 4 pilar Data Quality & Quality Gate, membuat/menjalankan Evaluation Dataset, menyetujui/menolak *Approval Workflow*, Publikasi & Rollback Knowledge Base. | **[REVIEWER_MANUAL.md](REVIEWER_MANUAL.md)** |
| **Developer / API Consumer** | `developer@ragkms.local`<br/>`Developer@RagKms2026!` | Pengujian query di Retrieval Playground (Dense, BM25, Hybrid, Side-by-Side), pembuatan & penggunaan API Key terbatas per KB, integrasi cURL, Python, LangChain, LlamaIndex, dan FastAPI RAG. | **[DEVELOPER_MANUAL.md](DEVELOPER_MANUAL.md)** |
| **Administrator** | `admin@ragkms.local`<br/>`Admin@RagKms2026!` | **Konfigurasi dinamis Vector Database (Qdrant)**, routing koneksi per KB, reindex & rekonsiliasi PG ↔ Qdrant, konfigurasi model embedding lokal, manajemen user RBAC, kunci privasi offline/cloud AI, dan Backup/Verify/Restore. | **[ADMIN_MANUAL.md](ADMIN_MANUAL.md)** |

---

## 2. Layar Masuk (Login) — Berlaku untuk Semua Role

1. Buka browser dan akses URL aplikasi:
   - Lokal: `http://localhost:3001`
   - Server On-Premise: `http://<IP-SERVER>`
2. Masukkan **Email** dan **Kata Sandi** sesuai role Anda (atau klik salah satu kartu *Akun Development Seed* di bagian bawah form saat uji coba), lalu klik **Masuk**.

![Layar Login RAG-KMS](screenshots/01_login.png)

> **Catatan:** Di pojok kanan atas setelah login terdapat tombol **`ID | EN`** untuk mengganti bahasa antarmuka kapan saja (default **Bahasa Indonesia**).

---

## 3. Matriks Hak Akses Antar Role

| Aktivitas | Operator | Reviewer | Developer | Administrator |
| --- | :---: | :---: | :---: | :---: |
| Membuat Knowledge Base | Ya | — | — | Ya |
| Upload / Import Dokumen & Metadata | Ya | — | — | Ya |
| Document Review (3 Panel) & Re-OCR | Ya | Ya | — | Ya |
| Chunk Editor & Embed/Index Staging | Ya | — | — | Ya |
| Uji Retrieval Playground | Ya | Ya | Ya (Published) | Ya |
| Data Quality & Evaluation Dataset | Ya | Ya | Baca | Ya |
| Persetujuan Approval & Publikasi / Rollback | — | Ya | — | Ya |
| API Key & Integrasi Retrieval API | — | — | Ya | Ya |
| Konfigurasi Dinamis Vector DB & Embedding | Baca | Baca | Baca | Ya (Penuh) |
| User Management, Settings & Backup/Restore | — | — | — | Ya |

---

## 4. Alur Kolaborasi Antar Role (End-to-End)

```mermaid
flowchart LR
    Admin["Administrator<br/>(Siapkan User, Embedding &amp;<br/>Koneksi Vector DB Dinamis)"] --> Op["Operator<br/>(Buat KB, Upload Dokumen,<br/>OCR Review, Chunk, Embed)"]
    Op --> Rev["Reviewer<br/>(Cek Data Quality, Uji Retrieval,<br/>Approve &amp; Publikasikan v1)"]
    Rev --> Dev["Developer / Sistem Eksternal<br/>(API Key -> Retrieval API<br/>untuk AI Pemda/Kampus/Desa/SOC)"]
```

## 5. Panduan Teknis Pendukung
- [INSTALLATION_OFFLINE.md](INSTALLATION_OFFLINE.md) — Instalasi On-Premise Ubuntu 24.04 + RTX 3060 / CPU Fallback & Mode Offline
- [BACKUP_RECOVERY.md](BACKUP_RECOVERY.md) — Prosedur Backup, Verifikasi SHA-256, Restore & Rebuild Vector DB
- [TROUBLESHOOTING.md](TROUBLESHOOTING.md) — Pemecahan Masalah Umum
