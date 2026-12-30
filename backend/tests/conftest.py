"""Pytest fixtures providing isolated DB, Storage, Qdrant local store, sample dataset, and FastAPI TestClient."""

import os
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from scripts.generate_sample_dataset import generate_all


@pytest.fixture(scope="session")
def sample_dataset(tmp_path_factory: pytest.TempPathFactory) -> dict[str, str]:
    out = tmp_path_factory.mktemp("sample_data")
    return generate_all(out)


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    db_file = tmp_path / "test_ragkms.db"
    storage_dir = tmp_path / "storage"
    qdrant_dir = tmp_path / "qdrant"
    backup_dir = tmp_path / "backups"
    tmp_dir = tmp_path / "tmp"

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("LOCAL_STORAGE_PATH", str(storage_dir))
    monkeypatch.setenv("QDRANT_MODE", "local")
    monkeypatch.setenv("QDRANT_LOCAL_PATH", str(qdrant_dir))
    monkeypatch.setenv("BACKUP_DIR", str(backup_dir))
    monkeypatch.setenv("TEMP_DIR", str(tmp_dir))
    monkeypatch.setenv("TASK_RUNNER_MODE", "local")
    monkeypatch.setenv("OFFLINE_MODE", "true")
    monkeypatch.setenv("CLOUD_AI_ENABLED", "false")
    monkeypatch.setenv("ALLOWED_LOCAL_IMPORT_DIRS", str(tmp_path))

    # Reset singletons cleanly
    from app.adapters.storage import get_storage_adapter
    from app.adapters.vectordb import reset_qdrant_cache
    from app.core.config import get_settings
    from app.core.database import Base, reset_engine
    from app.core.permissions import rate_limiter

    get_settings.cache_clear()
    reset_qdrant_cache()
    rate_limiter.reset()
    settings = get_settings()
    settings.ensure_local_dirs()

    new_engine = reset_engine(settings.DATABASE_URL)
    import app.models  # noqa: F401

    Base.metadata.create_all(bind=new_engine)
    get_storage_adapter(force_reload=True)

    from app.main import create_app

    app = create_app()
    with TestClient(app) as tc:
        yield tc

    reset_qdrant_cache()
    get_settings.cache_clear()


def login_headers(client: TestClient, email: str, password: str) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def get_local_hash_model_id(client: TestClient, headers: dict[str, str]) -> str:
    resp = client.get("/api/v1/embeddings/models", headers=headers)
    assert resp.status_code == 200
    for m in resp.json():
        if m["provider"] == "local_hash":
            return m["id"]
    raise AssertionError("local_hash embedding model not seeded")


assert os.name == "posix"
