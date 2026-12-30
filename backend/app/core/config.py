from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    APP_NAME: str = "RAG Knowledge Management System"
    APP_VERSION: str = "1.0.0"
    APP_ENV: str = "development"
    APP_DEBUG: bool = False
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000
    APP_BASE_URL: str = "http://localhost:8000"
    FRONTEND_URL: str = "http://localhost:3001"
    CORS_ORIGINS: str = "http://localhost:3000,http://localhost:3001,http://127.0.0.1:3000,http://127.0.0.1:3001"

    # Security & Secrets
    SECRET_KEY: str = "dev-only-change-me-rag-kms-secret-key-64-chars-minimum-0123456789"
    ENCRYPTION_KEY: str = "dev-only-change-me-rag-kms-encryption-key-secret"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 480
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Offline / Local-First & Privacy
    OFFLINE_MODE: bool = True
    CLOUD_AI_ENABLED: bool = False
    ALLOW_EXTERNAL_URLS: bool = False
    ALLOWED_LOCAL_IMPORT_DIRS: str = "/home/llm/appvectordata/sample_data,/data/ragkms/imports"
    MAX_UPLOAD_SIZE_MB: int = 250
    MAX_ZIP_EXTRACT_SIZE_MB: int = 500
    MAX_ZIP_FILE_COUNT: int = 500

    # Database
    DATABASE_URL: str = "sqlite:///./data/ragkms.db"

    # Redis & Celery
    REDIS_URL: str = "redis://redis:6379/0"
    CELERY_BROKER_URL: str = "redis://redis:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://redis:6379/1"
    TASK_RUNNER_MODE: Literal["local", "celery"] = "local"
    CELERY_WORKER_CONCURRENCY: int = 2

    # Storage
    STORAGE_BACKEND: Literal["local", "minio"] = "local"
    LOCAL_STORAGE_PATH: str = "./data/storage"
    MINIO_ENDPOINT: str = "minio:9000"
    MINIO_ACCESS_KEY: str = "ragkms_minio"
    MINIO_SECRET_KEY: str = "ragkms_minio_secret"
    MINIO_BUCKET: str = "ragkms-documents"
    MINIO_SECURE: bool = False

    # Vector Database (Qdrant Default)
    QDRANT_MODE: Literal["local", "server", "memory"] = "local"
    QDRANT_URL: str = "http://qdrant:6333"
    QDRANT_API_KEY: str = ""
    QDRANT_LOCAL_PATH: str = "./data/qdrant"

    # Embedding Providers
    DEFAULT_EMBEDDING_PROVIDER: str = "ollama"
    OLLAMA_BASE_URL: str = "http://127.0.0.1:11434"
    DEFAULT_EMBEDDING_MODEL: str = "qwen3:1.7b"
    EMBEDDING_DEVICE: str = "auto"
    EMBEDDING_BATCH_SIZE: int = 16
    LOCAL_MODELS_DIR: str = "./data/models"

    # OCR
    DEFAULT_OCR_ENGINE: str = "rapidocr"
    OCR_DEFAULT_LANGUAGES: str = "id,en"
    OCR_DEFAULT_DPI: int = 200

    # Backup & Temp
    BACKUP_DIR: str = "./data/backups"
    TEMP_DIR: str = "./data/tmp"

    # Rate Limiting
    API_RATE_LIMIT_PER_MINUTE: int = Field(default=120, ge=10)
    RETRIEVAL_RATE_LIMIT_PER_MINUTE: int = Field(default=60, ge=5)

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def allowed_local_import_paths(self) -> list[Path]:
        paths: list[Path] = []
        for raw in self.ALLOWED_LOCAL_IMPORT_DIRS.split(","):
            raw = raw.strip()
            if raw:
                paths.append(Path(raw).resolve())
        return paths

    def ensure_local_dirs(self) -> None:
        for path_str in [
            self.LOCAL_STORAGE_PATH,
            self.QDRANT_LOCAL_PATH,
            self.LOCAL_MODELS_DIR,
            self.BACKUP_DIR,
            self.TEMP_DIR,
        ]:
            Path(path_str).mkdir(parents=True, exist_ok=True)
        if self.DATABASE_URL.startswith("sqlite:///"):
            db_path = self.DATABASE_URL.replace("sqlite:///", "", 1)
            if db_path and db_path != ":memory:":
                Path(db_path).parent.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_local_dirs()
    return settings
