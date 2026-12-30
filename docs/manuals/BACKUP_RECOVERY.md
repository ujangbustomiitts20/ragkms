# Panduan Backup & Pemulihan (Backup & Recovery) — RAG-KMS

## Cakupan Backup

Setiap paket backup (`data/backups/backup_<YYYYMMDD_HHMMSS>_<label>/`) menyimpan:
1. **Database:** `database.sql` (`pg_dump` untuk PostgreSQL) atau `database.sqlite3`.
2. **Portable Knowledge Export:** `knowledge_export.json` berisi seluruh Knowledge Base, dokumen, versi, metadata, konten ekstraksi Intermediate JSON v1.0, chunk, dan pengaturan sistem.
3. **File Dokumen Asli & Preview:** `storage_files.zip` (atau sinkronisasi bucket MinIO).
4. **Vector Index Snapshot:** `qdrant_local.zip` (mode local) atau Qdrant Snapshot API (mode server).
5. **Manifest Integritas:** `manifest.json` berisi checksum SHA-256 setiap berkas arsip.

## Perintah Backup, Verifikasi, Restore & Rebuild

```bash
# 1. Buat backup manual
make backup

# 2. Verifikasi integritas SHA-256 backup
cd backend && .venv/bin/python scripts/ops.py verify backup_20261230_120000_manual

# 3. Restore dari backup terverifikasi
make restore BACKUP_DIR=backup_20261230_120000_manual

# 4. Bangun ulang Qdrant Vector DB sepenuhnya dari PostgreSQL (Zero Data Loss)
make reindex KB_ID=<KNOWLEDGE_BASE_UUID>
```

## Recovery Checklist
- [ ] Verifikasi `manifest.json` dan checksum SHA-256 lulus (`verified: true`).
- [ ] Hentikan Celery worker sebelum restore database.
- [ ] Restore database & object storage.
- [ ] Jalankan `make migrate` untuk memastikan schema terkini.
- [ ] Jalankan rekonsiliasi PG ↔ Qdrant atau `make reindex KB_ID=...`.
- [ ] Uji `/api/v1/system/health` dan satu query retrieval pada Knowledge Base published.
