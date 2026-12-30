"""Object Storage Adapters: Local Filesystem & MinIO S3-compatible storage."""

from abc import ABC, abstractmethod
from io import BytesIO
from pathlib import Path

from app.core.config import get_settings


class StorageAdapter(ABC):
    backend_name: str = "base"

    @abstractmethod
    def put_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        raise NotImplementedError

    @abstractmethod
    def get_bytes(self, key: str) -> bytes:
        raise NotImplementedError

    @abstractmethod
    def delete(self, key: str) -> bool:
        raise NotImplementedError

    @abstractmethod
    def exists(self, key: str) -> bool:
        raise NotImplementedError

    @abstractmethod
    def health_check(self) -> dict[str, object]:
        raise NotImplementedError


class LocalFilesystemStorage(StorageAdapter):
    backend_name = "local"

    def __init__(self, base_dir: str | Path) -> None:
        self.base_dir = Path(base_dir).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _safe_path(self, key: str) -> Path:
        clean_key = key.lstrip("/").replace("\\", "/")
        if ".." in clean_key.split("/"):
            raise ValueError(f"Path traversal detected in storage key: {key}")
        target = (self.base_dir / clean_key).resolve()
        target.relative_to(self.base_dir)
        return target

    def put_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        target = self._safe_path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return key.lstrip("/")

    def get_bytes(self, key: str) -> bytes:
        target = self._safe_path(key)
        if not target.exists():
            raise FileNotFoundError(f"Storage object not found: {key}")
        return target.read_bytes()

    def delete(self, key: str) -> bool:
        target = self._safe_path(key)
        if target.exists():
            target.unlink()
            return True
        return False

    def exists(self, key: str) -> bool:
        return self._safe_path(key).exists()

    def health_check(self) -> dict[str, object]:
        return {
            "backend": self.backend_name,
            "status": "healthy" if self.base_dir.exists() else "unhealthy",
            "path": str(self.base_dir),
        }


class MinIOStorage(StorageAdapter):
    backend_name = "minio"

    def __init__(
        self,
        endpoint: str,
        access_key: str,
        secret_key: str,
        bucket: str,
        secure: bool = False,
    ) -> None:
        from minio import Minio

        self.bucket = bucket
        self.endpoint = endpoint
        self.client = Minio(
            endpoint,
            access_key=access_key,
            secret_key=secret_key,
            secure=secure,
        )
        self._bucket_checked = False

    def _ensure_bucket(self) -> None:
        if not self._bucket_checked:
            if not self.client.bucket_exists(self.bucket):
                self.client.make_bucket(self.bucket)
            self._bucket_checked = True

    def put_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        self._ensure_bucket()
        clean_key = key.lstrip("/")
        self.client.put_object(
            self.bucket,
            clean_key,
            BytesIO(data),
            length=len(data),
            content_type=content_type,
        )
        return clean_key

    def get_bytes(self, key: str) -> bytes:
        clean_key = key.lstrip("/")
        resp = self.client.get_object(self.bucket, clean_key)
        try:
            return resp.read()
        finally:
            resp.close()
            resp.release_conn()

    def delete(self, key: str) -> bool:
        clean_key = key.lstrip("/")
        self.client.remove_object(self.bucket, clean_key)
        return True

    def exists(self, key: str) -> bool:
        try:
            self.client.stat_object(self.bucket, key.lstrip("/"))
            return True
        except Exception:
            return False

    def health_check(self) -> dict[str, object]:
        try:
            ok = self.client.bucket_exists(self.bucket)
            return {"backend": self.backend_name, "status": "healthy", "endpoint": self.endpoint, "bucket_exists": ok}
        except Exception as exc:
            return {"backend": self.backend_name, "status": "unhealthy", "endpoint": self.endpoint, "error": str(exc)}


_storage_instance: StorageAdapter | None = None


def get_storage_adapter(force_reload: bool = False) -> StorageAdapter:
    global _storage_instance
    if _storage_instance is not None and not force_reload:
        return _storage_instance
    settings = get_settings()
    if settings.STORAGE_BACKEND == "minio":
        _storage_instance = MinIOStorage(
            endpoint=settings.MINIO_ENDPOINT,
            access_key=settings.MINIO_ACCESS_KEY,
            secret_key=settings.MINIO_SECRET_KEY,
            bucket=settings.MINIO_BUCKET,
            secure=settings.MINIO_SECURE,
        )
    else:
        _storage_instance = LocalFilesystemStorage(settings.LOCAL_STORAGE_PATH)
    return _storage_instance
