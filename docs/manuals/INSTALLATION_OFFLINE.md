# Panduan Instalasi On-Premise & Mode Offline — RAG-KMS

Target Hardware Referensi: **Ubuntu 24.04 LTS**, **NVIDIA RTX 3060 12 GB** (atau CPU fallback), **RAM 64 GB**, PostgreSQL 16, Qdrant, Redis, MinIO, Ollama.

## 1. Persiapan Online (Tahap Staging / Download Model & Image)

Pada mesin dengan koneksi internet sebelum dipindahkan ke jaringan air-gapped/offline:

```bash
# 1. Unduh Docker images
docker compose pull
docker compose build

# 2. Simpan seluruh Docker images ke arsip tar untuk transfer offline
docker save -o ragkms-images.tar \
  postgres:16-alpine redis:7-alpine qdrant/qdrant:v1.13.4 \
  minio/minio:RELEASE.2025-02-28T09-55-16Z nginx:1.27-alpine \
  ollama/ollama:0.5.13

# 3. Unduh model embedding Ollama secara lokal
ollama pull nomic-embed-text
ollama pull bge-m3

# 4. (Opsional) Unduh model Sentence Transformers lokal ke ./data/models
python3 -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('BAAI/bge-m3', cache_folder='./data/models')"
```

## 2. Instalasi pada Server On-Premise (Tanpa Internet)

```bash
# 1. Load Docker images
docker load -i ragkms-images.tar

# 2. Salin konfigurasi environment
cp .env.example .env
# Edit .env: pastikan OFFLINE_MODE=true, CLOUD_AI_ENABLED=false,
# dan ganti SECRET_KEY, ENCRYPTION_KEY, POSTGRES_PASSWORD, MINIO_SECRET_KEY!

# 3. Jalankan stack produksi
make start
make migrate
```

## 3. Konfigurasi GPU NVIDIA RTX 3060 12 GB vs CPU Fallback

- Jika NVIDIA Container Toolkit terpasang pada Ubuntu 24.04, jalankan Ollama pada host atau aktifkan `deploy.resources.reservations.devices` untuk GPU dan set `EMBEDDING_DEVICE=cuda` serta `EMBEDDING_BATCH_SIZE=16`.
- Hindari memuat lebih dari satu model GPU besar bersamaan agar VRAM 12 GB tetap stabil.
- Jika server tidak memiliki GPU, set `EMBEDDING_DEVICE=cpu` dan gunakan `CELERY_WORKER_CONCURRENCY=2`; seluruh fungsi parsing, OCR RapidOCR, chunking, embedding Ollama/local, dan Qdrant tetap berjalan normal.
