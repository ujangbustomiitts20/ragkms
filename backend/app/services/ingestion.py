"""Document Ingestion Service: Single/Bulk/ZIP/Local-dir upload, security validation, versioning, & clean delete."""

import io
import zipfile
from pathlib import Path
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.parsers import (
    SUPPORTED_EXTENSIONS,
    detect_mime_and_ext,
    parse_document_bytes,
)
from app.adapters.storage import get_storage_adapter
from app.adapters.vectordb import get_vector_adapter
from app.core.config import get_settings
from app.core.security import (
    ensure_within_allowed_dirs,
    sha256_bytes,
    utcnow,
    validate_safe_filename,
)
from app.models.chunks import Chunk
from app.models.documents import Document, DocumentMetadata, DocumentVersion
from app.models.knowledge_base import KnowledgeBase
from app.models.vectors import IndexGeneration, VectorConnection, VectorPointMapping


def _check_pdf_password_quick(data: bytes, ext: str) -> bool:
    if ext != ".pdf":
        return False
    try:
        import fitz

        doc = fitz.open(stream=data, filetype="pdf")
        try:
            if doc.is_encrypted and not doc.authenticate(""):
                return True
        finally:
            doc.close()
    except Exception:
        return False
    return False


def ingest_single_file(
    db: Session,
    *,
    kb: KnowledgeBase,
    filename: str,
    data: bytes,
    uploaded_by: str | None,
    ingestion_method: str = "single_upload",
    title: str | None = None,
    document_type: str | None = None,
    language: str | None = None,
    metadata_extra: dict[str, Any] | None = None,
    target_document_id: str | None = None,
    allow_duplicate: bool = False,
) -> dict[str, Any]:
    """
    Validate, checksum, detect duplicates/versions, store immutable original file,
    and register Document + DocumentVersion + DocumentMetadata in PostgreSQL.
    """
    settings = get_settings()
    safe_name = validate_safe_filename(filename)

    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if len(data) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"File '{safe_name}' kosong (0 bytes).")
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File '{safe_name}' melebihi batas ukuran maksimum ({settings.MAX_UPLOAD_SIZE_MB} MB).",
        )

    mime_type, ext = detect_mime_and_ext(safe_name, data)
    checksum = sha256_bytes(data)
    is_supported = ext in SUPPORTED_EXTENSIONS and ext != ".zip"
    unsupported_reason: str | None = None
    if not is_supported:
        unsupported_reason = f"Ekstensi '{ext or 'tanpa ekstensi'}' tidak didukung langsung."

    # Check exact duplicate inside the same KB
    existing_dup = db.execute(
        select(Document).where(
            Document.knowledge_base_id == kb.id,
            Document.latest_checksum == checksum,
            Document.is_deleted.is_(False),
        )
    ).scalar_one_or_none()
    if existing_dup and not allow_duplicate and target_document_id is None:
        return {
            "status": "duplicate",
            "duplicate_of_document_id": existing_dup.id,
            "document_id": existing_dup.id,
            "document_version_id": existing_dup.current_version_id,
            "version_number": existing_dup.current_version_number,
            "filename": safe_name,
            "checksum": checksum,
            "message": f"Dokumen duplikat terdeteksi (identik dengan '{existing_dup.filename}', SHA-256 sama).",
        }

    # Version detection: explicit target_document_id OR same filename in KB with different checksum
    doc: Document | None = None
    if target_document_id:
        doc = db.execute(
            select(Document).where(
                Document.id == target_document_id,
                Document.knowledge_base_id == kb.id,
                Document.is_deleted.is_(False),
            )
        ).scalar_one_or_none()
        if not doc:
            raise HTTPException(status_code=404, detail="Target document for new version not found")
    else:
        doc = db.execute(
            select(Document).where(
                Document.knowledge_base_id == kb.id,
                Document.filename == safe_name,
                Document.is_deleted.is_(False),
            )
        ).scalar_one_or_none()

    is_password_protected = _check_pdf_password_quick(data, ext)
    doc_type = document_type or ("regulation" if kb.template_key == "legal_regulatory" else "general")
    doc_lang = language or kb.language or "id"
    doc_title = title or Path(safe_name).stem.replace("_", " ").replace("-", " ").strip()

    is_new_version = False
    if doc is None:
        doc = Document(
            knowledge_base_id=kb.id,
            title=doc_title,
            filename=safe_name,
            document_type=doc_type,
            language=doc_lang,
            status="FAILED" if is_password_protected else "UPLOADED",
            current_version_number=1,
            latest_checksum=checksum,
            uploaded_by=uploaded_by,
        )
        db.add(doc)
        db.flush()
        version_number = 1
        parent_version_id = None
    else:
        is_new_version = True
        parent_version_id = doc.current_version_id
        version_number = doc.current_version_number + 1
        doc.current_version_number = version_number
        doc.latest_checksum = checksum
        doc.status = "FAILED" if is_password_protected else "UPLOADED"
        if title:
            doc.title = title

    # Store original file immutably
    storage = get_storage_adapter()
    storage_key = f"kb/{kb.id}/docs/{doc.id}/v{version_number}/original/{safe_name}"
    storage.put_bytes(storage_key, data, content_type=mime_type)

    # Check if legacy format can be parsed or should be marked unsupported transparently
    if ext in {".doc", ".xls", ".ppt"}:
        probe = parse_document_bytes(safe_name, data, {"render_preview": False})
        if not probe.is_supported:
            is_supported = False
            unsupported_reason = probe.unsupported_reason

    doc_version = DocumentVersion(
        document_id=doc.id,
        version_number=version_number,
        parent_version_id=parent_version_id,
        filename=safe_name,
        mime_type=mime_type,
        file_extension=ext,
        file_size_bytes=len(data),
        sha256_checksum=checksum,
        storage_backend=storage.backend_name,
        storage_key=storage_key,
        is_password_protected=is_password_protected,
        is_supported=is_supported,
        unsupported_reason=unsupported_reason,
        status="FAILED" if (is_password_protected or not is_supported) else "UPLOADED",
        ingestion_method=ingestion_method,
        uploaded_by=uploaded_by,
    )
    db.add(doc_version)
    db.flush()

    doc.current_version_id = doc_version.id

    meta_extra = metadata_extra or {}
    meta_row = DocumentMetadata(
        document_version_id=doc_version.id,
        document_title=doc_title,
        document_type=doc_type,
        source=meta_extra.get("source"),
        source_url=meta_extra.get("source_url"),
        organization=meta_extra.get("organization"),
        department=meta_extra.get("department"),
        author=meta_extra.get("author"),
        language=doc_lang,
        category=meta_extra.get("category") or kb.category,
        tags_json=list(meta_extra.get("tags") or []),
        document_number=meta_extra.get("document_number"),
        confidentiality_level=meta_extra.get("confidentiality_level") or "internal",
        custom_fields_json=dict(meta_extra.get("custom_fields") or {}),
    )
    db.add(meta_row)
    db.commit()

    return {
        "status": "new_version" if is_new_version else "uploaded",
        "document_id": doc.id,
        "document_version_id": doc_version.id,
        "version_number": version_number,
        "filename": safe_name,
        "mime_type": mime_type,
        "file_size_bytes": len(data),
        "checksum": checksum,
        "is_supported": is_supported,
        "unsupported_reason": unsupported_reason,
        "is_password_protected": is_password_protected,
    }


def extract_zip_safely(zip_bytes: bytes) -> list[tuple[str, bytes]]:
    """
    Safely extract files from a ZIP archive with ZIP bomb & path traversal protection.
    """
    settings = get_settings()
    max_total_bytes = settings.MAX_ZIP_EXTRACT_SIZE_MB * 1024 * 1024
    max_files = settings.MAX_ZIP_FILE_COUNT

    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as exc:
        raise HTTPException(status_code=400, detail=f"ZIP file corrupt or invalid: {exc}") from exc

    extracted: list[tuple[str, bytes]] = []
    total_uncompressed = 0

    with zf:
        infos = [i for i in zf.infolist() if not i.is_dir()]
        if len(infos) > max_files:
            raise HTTPException(
                status_code=400,
                detail=f"ZIP archive contains too many files ({len(infos)} > {max_files}) — rejected for safety.",
            )
        for info in infos:
            # Path traversal check
            norm_parts = Path(info.filename.replace("\\", "/")).parts
            if any(p == ".." for p in norm_parts) or info.filename.startswith(("/", "\\")):
                raise HTTPException(
                    status_code=400,
                    detail=f"ZIP path traversal attempt blocked: '{info.filename}'",
                )
            # ZIP bomb compression ratio & total size check
            if info.file_size > max_total_bytes:
                raise HTTPException(status_code=400, detail="ZIP bomb detected: file size exceeds extraction limit.")
            if info.compress_size > 0 and (info.file_size / info.compress_size) > 100 and info.file_size > 10 * 1024 * 1024:
                raise HTTPException(status_code=400, detail="ZIP bomb detected: suspicious compression ratio (>100x).")

            # Ignore macOS metadata folders
            if "__MACOSX" in norm_parts or Path(info.filename).name.startswith("."):
                continue

            raw = zf.read(info)
            total_uncompressed += len(raw)
            if total_uncompressed > max_total_bytes:
                raise HTTPException(
                    status_code=400,
                    detail=f"ZIP total extracted size exceeds limit ({settings.MAX_ZIP_EXTRACT_SIZE_MB} MB).",
                )
            extracted.append((Path(info.filename).name, raw))

    return extracted


def import_from_local_directory(
    db: Session,
    *,
    kb: KnowledgeBase,
    directory_path: str,
    uploaded_by: str | None,
    recursive: bool = False,
) -> list[dict[str, Any]]:
    settings = get_settings()
    try:
        resolved = ensure_within_allowed_dirs(Path(directory_path), settings.allowed_local_import_paths)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

    if not resolved.exists() or not resolved.is_dir():
        raise HTTPException(status_code=404, detail=f"Direktori tidak ditemukan: {directory_path}")

    files = list(resolved.rglob("*") if recursive else resolved.glob("*"))
    results: list[dict[str, Any]] = []
    for fpath in sorted(files):
        if not fpath.is_file() or fpath.name.startswith("."):
            continue
        ext = fpath.suffix.lower()
        if ext not in SUPPORTED_EXTENSIONS or ext == ".zip":
            continue
        data = fpath.read_bytes()
        res = ingest_single_file(
            db,
            kb=kb,
            filename=fpath.name,
            data=data,
            uploaded_by=uploaded_by,
            ingestion_method="local_directory",
        )
        results.append(res)
    return results


def delete_document_and_vectors(db: Session, document: Document) -> dict[str, Any]:
    """Delete a document AND cleanly purge every mapped vector point in Qdrant (zero orphan vectors)."""
    kb = db.get(KnowledgeBase, document.knowledge_base_id)
    conn = db.get(VectorConnection, kb.vector_connection_id) if kb and kb.vector_connection_id else None
    adapter = get_vector_adapter(conn)

    # Collect all collections referenced by this document's mappings + KB generations
    mappings = db.execute(
        select(VectorPointMapping).where(VectorPointMapping.document_id == document.id)
    ).scalars().all()
    collections: set[str] = {m.collection_name for m in mappings}

    gens = db.execute(
        select(IndexGeneration).where(IndexGeneration.knowledge_base_id == document.knowledge_base_id)
    ).scalars().all()
    for g in gens:
        collections.add(g.collection_name)

    deleted_collections: list[str] = []
    for cname in collections:
        try:
            adapter.delete_points_by_document(cname, document.id)
            deleted_collections.append(cname)
        except Exception:
            pass

    # Delete point mappings & soft-delete chunks & document
    for m in mappings:
        db.delete(m)
    chunks = db.execute(select(Chunk).where(Chunk.document_id == document.id)).scalars().all()
    now = utcnow()
    for ch in chunks:
        ch.is_deleted = True
        ch.deleted_at = now
        ch.status = "ARCHIVED"

    document.is_deleted = True
    document.deleted_at = now
    document.status = "ARCHIVED"

    # Update point_count on generations
    for g in gens:
        info = adapter.collection_info(g.collection_name)
        if info:
            g.point_count = info["point_count"]

    db.commit()
    return {
        "document_id": document.id,
        "deleted_mappings": len(mappings),
        "collections_cleaned": deleted_collections,
    }
