"""Backup, Verification & Restore Service (PostgreSQL/SQLite, Storage, Intermediate JSON, Chunks, Config, Qdrant)."""

import hashlib
import json
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.vectordb import reset_qdrant_cache
from app.core.config import get_settings
from app.models.chunks import Chunk
from app.models.documents import Document, DocumentMetadata, DocumentVersion, ExtractedContent
from app.models.governance import SystemSetting
from app.models.knowledge_base import KnowledgeBase


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def create_backup(db: Session, label: str = "manual") -> dict[str, Any]:
    """Create a verified, portable backup snapshot directory containing DB, files, intermediate JSON, chunks & config."""
    settings = get_settings()
    ts = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    backup_id = f"backup_{ts}_{label}"
    dest = Path(settings.BACKUP_DIR).resolve() / backup_id
    dest.mkdir(parents=True, exist_ok=True)

    manifest: dict[str, Any] = {
        "backup_id": backup_id,
        "created_at": datetime.now(UTC).isoformat(),
        "label": label,
        "database_url_scheme": settings.DATABASE_URL.split(":", 1)[0],
        "files": {},
        "counts": {},
    }

    # 1. Database backup (pg_dump for PostgreSQL, file copy for SQLite)
    if settings.DATABASE_URL.startswith("sqlite:///"):
        db_file = Path(settings.DATABASE_URL.replace("sqlite:///", "", 1)).resolve()
        if db_file.exists():
            db_target = dest / "database.sqlite3"
            shutil.copy2(db_file, db_target)
            manifest["files"]["database.sqlite3"] = _sha256_file(db_target)
    elif settings.DATABASE_URL.startswith("postgresql") and shutil.which("pg_dump"):
        dump_target = dest / "database.sql"
        pg_url = settings.DATABASE_URL.replace("postgresql+psycopg://", "postgresql://")
        proc = subprocess.run(["pg_dump", pg_url, "-f", str(dump_target)], capture_output=True, check=False)
        if proc.returncode == 0 and dump_target.exists():
            manifest["files"]["database.sql"] = _sha256_file(dump_target)

    # 2. Portable JSON export of KBs, Documents, Metadata, Extracted Intermediate JSON, Chunks, Settings
    kbs = db.execute(select(KnowledgeBase)).scalars().all()
    docs = db.execute(select(Document)).scalars().all()
    versions = db.execute(select(DocumentVersion)).scalars().all()
    metas = db.execute(select(DocumentMetadata)).scalars().all()
    contents = db.execute(select(ExtractedContent)).scalars().all()
    chunks = db.execute(select(Chunk)).scalars().all()
    sys_settings = db.execute(select(SystemSetting)).scalars().all()

    portable = {
        "knowledge_bases": [
            {"id": k.id, "name": k.name, "slug": k.slug, "collection_name": k.collection_name, "template_key": k.template_key}
            for k in kbs
        ],
        "documents": [
            {"id": d.id, "kb_id": d.knowledge_base_id, "title": d.title, "filename": d.filename, "status": d.status, "checksum": d.latest_checksum}
            for d in docs
        ],
        "document_versions": [
            {"id": v.id, "document_id": v.document_id, "version_number": v.version_number, "storage_key": v.storage_key, "sha256": v.sha256_checksum}
            for v in versions
        ],
        "metadata": [
            {"document_version_id": m.document_version_id, "title": m.document_title, "type": m.document_type, "custom": m.custom_fields_json}
            for m in metas
        ],
        "extracted_contents": [
            {"document_version_id": e.document_version_id, "layer": e.layer, "revision": e.revision_number, "intermediate_json": e.intermediate_json}
            for e in contents
        ],
        "chunks": [
            {"id": c.id, "kb_id": c.knowledge_base_id, "document_id": c.document_id, "chunk_index": c.chunk_index, "content": c.content, "content_hash": c.content_hash}
            for c in chunks
        ],
        "system_settings": [{"key": s.key, "value": s.value_json} for s in sys_settings],
    }
    portable_path = dest / "knowledge_export.json"
    portable_path.write_text(json.dumps(portable, indent=2, ensure_ascii=False), encoding="utf-8")
    manifest["files"]["knowledge_export.json"] = _sha256_file(portable_path)
    manifest["counts"] = {
        "knowledge_bases": len(kbs),
        "documents": len(docs),
        "chunks": len(chunks),
        "extracted_contents": len(contents),
    }

    # 3. Original & processed files archive (Local storage)
    local_storage = Path(settings.LOCAL_STORAGE_PATH).resolve()
    if local_storage.exists() and any(local_storage.iterdir()):
        archive_base = dest / "storage_files"
        zip_path = Path(shutil.make_archive(str(archive_base), "zip", str(local_storage)))
        manifest["files"][zip_path.name] = _sha256_file(zip_path)

    # 4. Qdrant local storage snapshot if running in local mode
    if settings.QDRANT_MODE == "local":
        qpath = Path(settings.QDRANT_LOCAL_PATH).resolve()
        if qpath.exists() and any(qpath.iterdir()):
            q_archive = Path(shutil.make_archive(str(dest / "qdrant_local"), "zip", str(qpath)))
            manifest["files"][q_archive.name] = _sha256_file(q_archive)

    manifest_path = dest / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest


def list_backups() -> list[dict[str, Any]]:
    settings = get_settings()
    root = Path(settings.BACKUP_DIR).resolve()
    if not root.exists():
        return []
    out: list[dict[str, Any]] = []
    for d in sorted(root.iterdir(), reverse=True):
        mpath = d / "manifest.json"
        if d.is_dir() and mpath.exists():
            try:
                out.append(json.loads(mpath.read_text(encoding="utf-8")))
            except Exception:
                pass
    return out


def verify_backup(backup_id: str) -> dict[str, Any]:
    settings = get_settings()
    bdir = (Path(settings.BACKUP_DIR).resolve() / backup_id).resolve()
    bdir.relative_to(Path(settings.BACKUP_DIR).resolve())
    mpath = bdir / "manifest.json"
    if not mpath.exists():
        raise FileNotFoundError(f"Backup '{backup_id}' not found")
    manifest = json.loads(mpath.read_text(encoding="utf-8"))
    results: dict[str, bool] = {}
    all_ok = True
    for fname, expected_sha in manifest.get("files", {}).items():
        fpath = bdir / fname
        ok = fpath.exists() and _sha256_file(fpath) == expected_sha
        results[fname] = ok
        if not ok:
            all_ok = False
    return {"backup_id": backup_id, "verified": all_ok, "files": results, "counts": manifest.get("counts", {})}


def restore_backup(backup_id: str) -> dict[str, Any]:
    """Verify checksums first, then restore local storage, SQLite DB, and Qdrant local files."""
    check = verify_backup(backup_id)
    if not check["verified"]:
        raise ValueError(f"Backup verification failed for '{backup_id}': {check['files']}")

    settings = get_settings()
    bdir = (Path(settings.BACKUP_DIR).resolve() / backup_id).resolve()
    restored: list[str] = []

    # Restore storage files
    storage_zip = bdir / "storage_files.zip"
    if storage_zip.exists():
        target = Path(settings.LOCAL_STORAGE_PATH).resolve()
        target.mkdir(parents=True, exist_ok=True)
        shutil.unpack_archive(str(storage_zip), str(target))
        restored.append("storage_files")

    # Restore Qdrant local files
    qdrant_zip = bdir / "qdrant_local.zip"
    if qdrant_zip.exists() and settings.QDRANT_MODE == "local":
        reset_qdrant_cache()
        qtarget = Path(settings.QDRANT_LOCAL_PATH).resolve()
        if qtarget.exists():
            shutil.rmtree(qtarget)
        qtarget.mkdir(parents=True, exist_ok=True)
        shutil.unpack_archive(str(qdrant_zip), str(qtarget))
        restored.append("qdrant_local")

    # Restore SQLite DB if applicable
    sqlite_backup = bdir / "database.sqlite3"
    if sqlite_backup.exists() and settings.DATABASE_URL.startswith("sqlite:///"):
        db_file = Path(settings.DATABASE_URL.replace("sqlite:///", "", 1)).resolve()
        shutil.copy2(sqlite_backup, db_file)
        restored.append("database.sqlite3")

    return {"backup_id": backup_id, "restored_components": restored, "verified": True}


def package_backup_archive(backup_id: str) -> Path:
    """Create (or reuse) a downloadable .tar.gz bundle of a verified backup directory."""
    settings = get_settings()
    root = Path(settings.BACKUP_DIR).resolve()
    bdir = (root / backup_id).resolve()
    bdir.relative_to(root)
    if not (bdir / "manifest.json").exists():
        raise FileNotFoundError(f"Backup '{backup_id}' not found")
    archive_base = root / f"{backup_id}_bundle"
    tar_path = Path(f"{archive_base}.tar.gz")
    if not tar_path.exists():
        shutil.make_archive(str(archive_base), "gztar", str(bdir))
    return tar_path
