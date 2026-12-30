"""Document Ingestion, Library, Original Preview, Export, Process & Delete Endpoints."""

import json
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.adapters.document_intelligence import export_intermediate_document
from app.adapters.storage import get_storage_adapter
from app.core.database import get_db
from app.core.permissions import AuthContext, enforce_kb_permission, get_auth_context, log_audit
from app.models.chunks import Chunk
from app.models.documents import (
    Document,
    DocumentBlock,
    DocumentMetadata,
    DocumentPage,
    DocumentSection,
    DocumentVersion,
    ExtractedContent,
)
from app.models.knowledge_base import KnowledgeBase
from app.models.pipeline import ProcessingJob
from app.pipeline.engine import create_processing_job, dispatch_pipeline_job
from app.services.indexing import embed_and_index_document
from app.services.ingestion import (
    delete_document_and_vectors,
    extract_zip_safely,
    import_from_local_directory,
    ingest_single_file,
)

router = APIRouter(prefix="/documents", tags=["Documents"])


class LocalImportRequest(BaseModel):
    knowledge_base_id: str
    directory_path: str
    recursive: bool = False
    auto_process: bool = False


class ProcessDocumentRequest(BaseModel):
    mode: str | None = None
    priority: int = 5
    start_stage: int = 1
    end_stage: int = 24
    run_sync: bool = False
    config_override: dict[str, Any] | None = None


class BulkActionRequest(BaseModel):
    document_ids: list[str]
    action: str  # process | delete | archive


def _serialize_doc(db: Session, doc: Document) -> dict[str, Any]:
    ver = db.get(DocumentVersion, doc.current_version_id) if doc.current_version_id else None
    meta = (
        db.execute(select(DocumentMetadata).where(DocumentMetadata.document_version_id == ver.id)).scalar_one_or_none()
        if ver
        else None
    )
    chunk_cnt = db.execute(
        select(func.count(Chunk.id)).where(Chunk.document_id == doc.id, Chunk.is_deleted.is_(False), Chunk.is_parent.is_(False))
    ).scalar() or 0
    latest_job = db.execute(
        select(ProcessingJob).where(ProcessingJob.document_id == doc.id).order_by(ProcessingJob.created_at.desc())
    ).scalars().first()

    return {
        "id": doc.id,
        "knowledge_base_id": doc.knowledge_base_id,
        "title": doc.title,
        "filename": doc.filename,
        "document_type": doc.document_type,
        "language": doc.language,
        "status": doc.status,
        "current_version_number": doc.current_version_number,
        "current_version_id": doc.current_version_id,
        "checksum": doc.latest_checksum,
        "page_count": doc.page_count,
        "chunk_count": int(chunk_cnt),
        "file_size_bytes": ver.file_size_bytes if ver else 0,
        "mime_type": ver.mime_type if ver else None,
        "file_extension": ver.file_extension if ver else None,
        "is_supported": ver.is_supported if ver else True,
        "unsupported_reason": ver.unsupported_reason if ver else None,
        "is_password_protected": ver.is_password_protected if ver else False,
        "latest_job_id": latest_job.id if latest_job else None,
        "latest_job_status": latest_job.status if latest_job else None,
        "latest_job_progress": latest_job.progress_percent if latest_job else 0,
        "metadata": {
            "document_title": meta.document_title,
            "document_type": meta.document_type,
            "source": meta.source,
            "source_url": meta.source_url,
            "organization": meta.organization,
            "department": meta.department,
            "author": meta.author,
            "language": meta.language,
            "category": meta.category,
            "tags": meta.tags_json,
            "document_number": meta.document_number,
            "confidentiality_level": meta.confidentiality_level,
            "publication_date": meta.publication_date.isoformat() if meta.publication_date else None,
            "effective_date": meta.effective_date.isoformat() if meta.effective_date else None,
            "expiration_date": meta.expiration_date.isoformat() if meta.expiration_date else None,
            "regulation_meta": meta.regulation_meta_json,
            "custom_fields": meta.custom_fields_json,
        }
        if meta
        else {},
        "created_at": doc.created_at.isoformat() if doc.created_at else None,
        "updated_at": doc.updated_at.isoformat() if doc.updated_at else None,
    }


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_document(
    knowledge_base_id: str = Form(...),
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    document_type: str | None = Form(default=None),
    language: str | None = Form(default=None),
    metadata_json: str | None = Form(default=None),
    target_document_id: str | None = Form(default=None),
    allow_duplicate: bool = Form(default=False),
    auto_process: bool = Form(default=False),
    run_sync: bool = Form(default=False),
    mode: str | None = Form(default=None),
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    enforce_kb_permission(db, auth, knowledge_base_id, "upload")
    kb = db.execute(select(KnowledgeBase).where(KnowledgeBase.id == knowledge_base_id, KnowledgeBase.is_deleted.is_(False))).scalar_one_or_none()
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found")

    raw_bytes = await file.read()
    filename = file.filename or "untitled"
    meta_extra = json.loads(metadata_json) if metadata_json else None

    # Handle ZIP transparently even on single upload endpoint
    if filename.lower().endswith(".zip"):
        entries = extract_zip_safely(raw_bytes)
        items = []
        for entry_name, entry_bytes in entries:
            res = ingest_single_file(
                db,
                kb=kb,
                filename=entry_name,
                data=entry_bytes,
                uploaded_by=auth.user.id if auth.user else None,
                ingestion_method="zip_upload",
                document_type=document_type,
                language=language,
                metadata_extra=meta_extra,
                allow_duplicate=allow_duplicate,
            )
            items.append(res)
        return {"status": "zip_ingested", "count": len(items), "items": items}

    res = ingest_single_file(
        db,
        kb=kb,
        filename=filename,
        data=raw_bytes,
        uploaded_by=auth.user.id if auth.user else None,
        ingestion_method="single_upload",
        title=title,
        document_type=document_type,
        language=language,
        metadata_extra=meta_extra,
        target_document_id=target_document_id,
        allow_duplicate=allow_duplicate,
    )
    log_audit(
        db,
        action="document.upload",
        resource_type="document",
        resource_id=res.get("document_id"),
        user_id=auth.user.id if auth.user else None,
        details={"filename": filename, "status": res.get("status")},
    )
    db.commit()

    if auto_process and res.get("status") in {"uploaded", "new_version"} and res.get("is_supported") and not res.get("is_password_protected"):
        doc = db.get(Document, res["document_id"])
        ver = db.get(DocumentVersion, res["document_version_id"])
        if doc and ver:
            job = create_processing_job(db, kb=kb, document=doc, document_version=ver, mode=mode, created_by=auth.user.id if auth.user else None)
            dispatch_res = dispatch_pipeline_job(job.id, run_sync=run_sync)
            res["job_id"] = job.id
            res["pipeline_result"] = dispatch_res

    return res


@router.post("/bulk-upload", status_code=status.HTTP_201_CREATED)
async def bulk_upload_documents(
    knowledge_base_id: str = Form(...),
    files: list[UploadFile] = File(...),
    document_type: str | None = Form(default=None),
    language: str | None = Form(default=None),
    auto_process: bool = Form(default=False),
    mode: str | None = Form(default=None),
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    enforce_kb_permission(db, auth, knowledge_base_id, "upload")
    kb = db.execute(select(KnowledgeBase).where(KnowledgeBase.id == knowledge_base_id, KnowledgeBase.is_deleted.is_(False))).scalar_one_or_none()
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found")

    results: list[dict[str, Any]] = []
    for f in files:
        raw = await f.read()
        fname = f.filename or "untitled"
        if fname.lower().endswith(".zip"):
            for zname, zbytes in extract_zip_safely(raw):
                r = ingest_single_file(
                    db,
                    kb=kb,
                    filename=zname,
                    data=zbytes,
                    uploaded_by=auth.user.id if auth.user else None,
                    ingestion_method="zip_upload",
                    document_type=document_type,
                    language=language,
                )
                results.append(r)
        else:
            r = ingest_single_file(
                db,
                kb=kb,
                filename=fname,
                data=raw,
                uploaded_by=auth.user.id if auth.user else None,
                ingestion_method="bulk_upload",
                document_type=document_type,
                language=language,
            )
            results.append(r)

        if auto_process:
            last = results[-1]
            if last.get("status") in {"uploaded", "new_version"} and last.get("is_supported"):
                doc = db.get(Document, last["document_id"])
                ver = db.get(DocumentVersion, last["document_version_id"])
                if doc and ver:
                    job = create_processing_job(db, kb=kb, document=doc, document_version=ver, mode=mode, created_by=auth.user.id if auth.user else None)
                    dispatch_pipeline_job(job.id, run_sync=False)
                    last["job_id"] = job.id

    return {"count": len(results), "items": results}


@router.post("/import-local", status_code=status.HTTP_201_CREATED)
def import_local_dir(
    payload: LocalImportRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    enforce_kb_permission(db, auth, payload.knowledge_base_id, "upload")
    kb = db.execute(select(KnowledgeBase).where(KnowledgeBase.id == payload.knowledge_base_id, KnowledgeBase.is_deleted.is_(False))).scalar_one_or_none()
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    items = import_from_local_directory(
        db,
        kb=kb,
        directory_path=payload.directory_path,
        uploaded_by=auth.user.id if auth.user else None,
        recursive=payload.recursive,
    )
    if payload.auto_process:
        for it in items:
            if it.get("status") in {"uploaded", "new_version"} and it.get("is_supported"):
                doc = db.get(Document, it["document_id"])
                ver = db.get(DocumentVersion, it["document_version_id"])
                if doc and ver:
                    job = create_processing_job(db, kb=kb, document=doc, document_version=ver, created_by=auth.user.id if auth.user else None)
                    dispatch_pipeline_job(job.id)
                    it["job_id"] = job.id
    return {"count": len(items), "items": items}


@router.get("")
def list_documents(
    knowledge_base_id: str | None = None,
    status_filter: str | None = None,
    document_type: str | None = None,
    language: str | None = None,
    q: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if knowledge_base_id:
        enforce_kb_permission(db, auth, knowledge_base_id, "read")
    stmt = select(Document).where(Document.is_deleted.is_(False))
    if knowledge_base_id:
        stmt = stmt.where(Document.knowledge_base_id == knowledge_base_id)
    if status_filter:
        stmt = stmt.where(Document.status == status_filter)
    if document_type:
        stmt = stmt.where(Document.document_type == document_type)
    if language:
        stmt = stmt.where(Document.language == language)
    if q:
        stmt = stmt.where((Document.title.ilike(f"%{q}%")) | (Document.filename.ilike(f"%{q}%")))

    all_docs = db.execute(stmt.order_by(Document.updated_at.desc())).scalars().all()
    total = len(all_docs)
    offset = (page - 1) * page_size
    items = [_serialize_doc(db, d) for d in all_docs[offset : offset + page_size]]
    return {"total": total, "page": page, "page_size": page_size, "items": items}


@router.get("/{doc_id}")
def get_document(
    doc_id: str,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    doc = db.execute(select(Document).where(Document.id == doc_id, Document.is_deleted.is_(False))).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    enforce_kb_permission(db, auth, doc.knowledge_base_id, "read")
    versions = db.execute(
        select(DocumentVersion).where(DocumentVersion.document_id == doc.id).order_by(DocumentVersion.version_number.desc())
    ).scalars().all()
    data = _serialize_doc(db, doc)
    data["versions"] = [
        {
            "id": v.id,
            "version_number": v.version_number,
            "filename": v.filename,
            "file_size_bytes": v.file_size_bytes,
            "sha256_checksum": v.sha256_checksum,
            "status": v.status,
            "page_count": v.page_count,
            "created_at": v.created_at.isoformat() if v.created_at else None,
        }
        for v in versions
    ]
    return data


@router.post("/bulk-action")
def bulk_action_documents(
    payload: BulkActionRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    affected: list[dict[str, Any]] = []
    for doc_id in payload.document_ids:
        doc = db.execute(select(Document).where(Document.id == doc_id, Document.is_deleted.is_(False))).scalar_one_or_none()
        if not doc:
            continue
        enforce_kb_permission(db, auth, doc.knowledge_base_id, "edit")
        if payload.action == "delete":
            affected.append(delete_document_and_vectors(db, doc))
        elif payload.action == "archive":
            doc.status = "ARCHIVED"
            db.commit()
            affected.append({"document_id": doc.id, "status": "ARCHIVED"})
        elif payload.action == "process":
            kb = db.get(KnowledgeBase, doc.knowledge_base_id)
            ver = db.get(DocumentVersion, doc.current_version_id) if doc.current_version_id else None
            if kb and ver:
                job = create_processing_job(db, kb=kb, document=doc, document_version=ver, created_by=auth.user.id if auth.user else None)
                dispatch_pipeline_job(job.id)
                affected.append({"document_id": doc.id, "job_id": job.id})
    return {"action": payload.action, "count": len(affected), "results": affected}


@router.delete("/{doc_id}")
def delete_document(
    doc_id: str,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    doc = db.execute(select(Document).where(Document.id == doc_id, Document.is_deleted.is_(False))).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    enforce_kb_permission(db, auth, doc.knowledge_base_id, "edit")
    res = delete_document_and_vectors(db, doc)
    log_audit(db, action="document.delete", resource_type="document", resource_id=doc_id, user_id=auth.user.id if auth.user else None, details=res)
    db.commit()
    return res


@router.get("/{doc_id}/original")
def download_original_document(
    doc_id: str,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> Response:
    doc = db.execute(select(Document).where(Document.id == doc_id, Document.is_deleted.is_(False))).scalar_one_or_none()
    if not doc or not doc.current_version_id:
        raise HTTPException(status_code=404, detail="Document not found")
    enforce_kb_permission(db, auth, doc.knowledge_base_id, "read")
    ver = db.get(DocumentVersion, doc.current_version_id)
    if not ver:
        raise HTTPException(status_code=404, detail="Document version not found")
    storage = get_storage_adapter()
    data = storage.get_bytes(ver.storage_key)
    return Response(
        content=data,
        media_type=ver.mime_type,
        headers={"Content-Disposition": f'inline; filename="{ver.filename}"'},
    )


@router.get("/{doc_id}/pages/{page_number}/preview")
def get_page_preview_image(
    doc_id: str,
    page_number: int,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> Response:
    doc = db.execute(select(Document).where(Document.id == doc_id, Document.is_deleted.is_(False))).scalar_one_or_none()
    if not doc or not doc.current_version_id:
        raise HTTPException(status_code=404, detail="Document not found")
    enforce_kb_permission(db, auth, doc.knowledge_base_id, "read")
    page = db.execute(
        select(DocumentPage).where(
            DocumentPage.document_version_id == doc.current_version_id,
            DocumentPage.page_number == page_number,
        )
    ).scalar_one_or_none()
    if not page or not page.preview_storage_key:
        raise HTTPException(status_code=404, detail="Preview gambar tidak tersedia untuk halaman ini.")
    storage = get_storage_adapter()
    return Response(content=storage.get_bytes(page.preview_storage_key), media_type="image/png")


@router.get("/{doc_id}/content")
def get_document_content(
    doc_id: str,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return 4 content layers (original meta, raw_extracted, normalized, reviewed), pages, sections, and blocks."""
    doc = db.execute(select(Document).where(Document.id == doc_id, Document.is_deleted.is_(False))).scalar_one_or_none()
    if not doc or not doc.current_version_id:
        raise HTTPException(status_code=404, detail="Document not found")
    enforce_kb_permission(db, auth, doc.knowledge_base_id, "read")

    ver_id = doc.current_version_id
    layers: dict[str, Any] = {}
    for layer_name in ("raw_extracted", "normalized", "reviewed"):
        row = db.execute(
            select(ExtractedContent)
            .where(ExtractedContent.document_version_id == ver_id, ExtractedContent.layer == layer_name)
            .order_by(ExtractedContent.revision_number.desc())
        ).scalars().first()
        if row:
            layers[layer_name] = {
                "id": row.id,
                "revision_number": row.revision_number,
                "plain_text": row.plain_text,
                "markdown_text": row.markdown_text,
                "intermediate_json": row.intermediate_json,
                "content_hash": row.content_hash,
                "change_note": row.change_note,
                "updated_at": row.updated_at.isoformat() if row.updated_at else None,
            }

    pages = db.execute(
        select(DocumentPage).where(DocumentPage.document_version_id == ver_id).order_by(DocumentPage.page_number.asc())
    ).scalars().all()
    sections = db.execute(
        select(DocumentSection).where(DocumentSection.document_version_id == ver_id).order_by(DocumentSection.reading_order.asc())
    ).scalars().all()
    blocks = db.execute(
        select(DocumentBlock).where(DocumentBlock.document_version_id == ver_id).order_by(DocumentBlock.reading_order.asc())
    ).scalars().all()

    ocr_pages = [p for p in pages if p.ocr_applied]
    low_conf_pages = [p.page_number for p in ocr_pages if p.ocr_confidence is not None and p.ocr_confidence < 0.70]

    return {
        "document": _serialize_doc(db, doc),
        "layers": layers,
        "ocr_summary": {
            "total_pages": len(pages),
            "ocr_pages_count": len(ocr_pages),
            "low_confidence_pages": low_conf_pages,
            "total_ocr_duration_ms": sum(p.ocr_duration_ms or 0 for p in ocr_pages),
        },
        "pages": [
            {
                "page_number": p.page_number,
                "page_type": p.page_type,
                "text_layer_quality": p.text_layer_quality,
                "needs_ocr": p.needs_ocr,
                "ocr_applied": p.ocr_applied,
                "ocr_engine": p.ocr_engine,
                "ocr_confidence": p.ocr_confidence,
                "ocr_duration_ms": p.ocr_duration_ms,
                "raw_text": p.raw_text,
                "ocr_text": p.ocr_text,
                "final_text": p.final_text,
                "has_preview": bool(p.preview_storage_key),
                "bounding_boxes": p.bounding_boxes_json,
                "is_irrelevant": p.is_irrelevant,
                "quality_flags": p.quality_flags_json,
            }
            for p in pages
        ],
        "sections": [
            {
                "id": s.id,
                "section_type": s.section_type,
                "numbering": s.numbering,
                "title": s.title,
                "level": s.level,
                "page_start": s.page_start,
                "page_end": s.page_end,
                "section_path": s.section_path_json,
            }
            for s in sections
        ],
        "blocks": [
            {
                "id": b.id,
                "type": b.block_type,
                "content": b.content,
                "page_start": b.page_start,
                "page_end": b.page_end,
                "section_path": b.section_path_json,
                "reading_order": b.reading_order,
                "quality_flags": b.quality_flags_json,
            }
            for b in blocks
        ],
    }


@router.get("/{doc_id}/export")
def export_document(
    doc_id: str,
    format: str = Query(default="json", pattern="^(txt|md|markdown|json|jsonl|csv|html)$"),
    layer: str = Query(default="reviewed", pattern="^(raw_extracted|normalized|reviewed)$"),
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> Response:
    doc = db.execute(select(Document).where(Document.id == doc_id, Document.is_deleted.is_(False))).scalar_one_or_none()
    if not doc or not doc.current_version_id:
        raise HTTPException(status_code=404, detail="Document not found")
    enforce_kb_permission(db, auth, doc.knowledge_base_id, "read")

    order = [layer, "reviewed", "normalized", "raw_extracted"]
    row = None
    for lyr in order:
        row = db.execute(
            select(ExtractedContent)
            .where(ExtractedContent.document_version_id == doc.current_version_id, ExtractedContent.layer == lyr)
            .order_by(ExtractedContent.revision_number.desc())
        ).scalars().first()
        if row:
            break
    if not row:
        raise HTTPException(status_code=404, detail="Dokumen belum memiliki hasil ekstraksi untuk diekspor.")

    chunks = db.execute(
        select(Chunk)
        .where(Chunk.document_version_id == doc.current_version_id, Chunk.is_deleted.is_(False))
        .order_by(Chunk.chunk_index.asc())
    ).scalars().all()
    chunk_dicts = [
        {
            "id": c.id,
            "chunk_index": c.chunk_index,
            "page_start": c.page_start,
            "page_end": c.page_end,
            "section_title": c.section_title,
            "article_ref": c.article_ref,
            "token_count": c.token_count,
            "content": c.content,
        }
        for c in chunks
    ]
    data, media_type, ext = export_intermediate_document(
        row.intermediate_json or {},
        row.markdown_text,
        row.plain_text,
        format,
        chunks=chunk_dicts if format in {"csv", "jsonl"} and chunk_dicts else None,
    )
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{doc.id}.{ext}"'},
    )


@router.post("/{doc_id}/process")
def process_document(
    doc_id: str,
    payload: ProcessDocumentRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    doc = db.execute(select(Document).where(Document.id == doc_id, Document.is_deleted.is_(False))).scalar_one_or_none()
    if not doc or not doc.current_version_id:
        raise HTTPException(status_code=404, detail="Document not found")
    enforce_kb_permission(db, auth, doc.knowledge_base_id, "edit")
    kb = db.get(KnowledgeBase, doc.knowledge_base_id)
    ver = db.get(DocumentVersion, doc.current_version_id)
    if not kb or not ver:
        raise HTTPException(status_code=404, detail="KB or DocumentVersion missing")

    job = create_processing_job(
        db,
        kb=kb,
        document=doc,
        document_version=ver,
        mode=payload.mode,
        priority=payload.priority,
        created_by=auth.user.id if auth.user else None,
        config_override=payload.config_override,
    )
    res = dispatch_pipeline_job(
        job.id,
        start_stage=payload.start_stage,
        end_stage=payload.end_stage,
        run_sync=payload.run_sync,
    )
    return {"job_id": job.id, "document_id": doc.id, "mode": job.mode, "result": res}


@router.post("/{doc_id}/retry")
def retry_document_processing(
    doc_id: str,
    run_sync: bool = False,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    doc = db.execute(select(Document).where(Document.id == doc_id, Document.is_deleted.is_(False))).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    enforce_kb_permission(db, auth, doc.knowledge_base_id, "edit")
    job = db.execute(
        select(ProcessingJob).where(ProcessingJob.document_id == doc.id).order_by(ProcessingJob.created_at.desc())
    ).scalars().first()
    if not job:
        raise HTTPException(status_code=404, detail="Belum ada processing job untuk dokumen ini.")
    job.is_cancelled = False
    job.is_paused = False
    job.retry_count += 1
    start_from = max(1, job.current_stage_number or 1)
    db.commit()
    res = dispatch_pipeline_job(job.id, start_stage=start_from, run_sync=run_sync)
    return {"job_id": job.id, "restarted_from_stage": start_from, "result": res}


@router.post("/{doc_id}/reindex")
def reindex_document(
    doc_id: str,
    force_reembed: bool = False,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    doc = db.execute(select(Document).where(Document.id == doc_id, Document.is_deleted.is_(False))).scalar_one_or_none()
    if not doc or not doc.current_version_id:
        raise HTTPException(status_code=404, detail="Document not found")
    enforce_kb_permission(db, auth, doc.knowledge_base_id, "edit")
    kb = db.get(KnowledgeBase, doc.knowledge_base_id)
    ver = db.get(DocumentVersion, doc.current_version_id)
    if not kb or not ver:
        raise HTTPException(status_code=404, detail="KB or DocumentVersion missing")
    return embed_and_index_document(db, kb=kb, document=doc, document_version=ver, force_reembed=force_reembed)


@router.get("/{doc_id}/download")
def download_document_attachment(
    doc_id: str,
    version_number: int | None = None,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> Response:
    """Download the immutable original uploaded file (permission checked first)."""
    doc = db.execute(select(Document).where(Document.id == doc_id, Document.is_deleted.is_(False))).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    enforce_kb_permission(db, auth, doc.knowledge_base_id, "read")

    if version_number is not None:
        ver = db.execute(
            select(DocumentVersion).where(
                DocumentVersion.document_id == doc.id,
                DocumentVersion.version_number == version_number,
            )
        ).scalar_one_or_none()
    else:
        ver = db.get(DocumentVersion, doc.current_version_id) if doc.current_version_id else None
    if not ver:
        raise HTTPException(status_code=404, detail="Document version not found")

    try:
        raw_bytes = get_storage_adapter().get_bytes(ver.storage_key)
    except Exception as exc:
        raise HTTPException(status_code=404, detail=f"File asli tidak ditemukan di storage: {exc}") from exc

    safe_name = ver.filename.replace('"', "").replace("\n", "").replace("\r", "")
    return Response(
        content=raw_bytes,
        media_type=ver.mime_type or "application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )
