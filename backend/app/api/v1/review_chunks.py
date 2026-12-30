"""Document Visual Review, Re-OCR, Chunking Engine & Visual Chunk Editor Endpoints."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.adapters.chunking import (
    CHUNKING_STRATEGIES,
    compute_chunk_statistics,
    estimate_tokens,
    run_chunking_engine,
)
from app.adapters.document_intelligence import analyze_document_structure
from app.adapters.ocr import get_ocr_adapter
from app.adapters.storage import get_storage_adapter
from app.core.database import get_db
from app.core.permissions import AuthContext, enforce_kb_permission, get_auth_context, log_audit
from app.core.security import sha256_text, utcnow
from app.models.chunks import Chunk, ChunkReview, ChunkVersion
from app.models.documents import (
    Document,
    DocumentMetadata,
    DocumentPage,
    DocumentReview,
    DocumentVersion,
    ExtractedContent,
)
from app.models.knowledge_base import KnowledgeBase
from app.models.vectors import VectorPointMapping
from app.pipeline.engine import _persist_chunks_idempotent
from app.services.ai_assist import suggest_metadata_with_local_ai, suggest_normalization_diff
from app.services.indexing import embed_and_index_document

router = APIRouter(tags=["Document Review & Chunk Editor"])


class SaveReviewRequest(BaseModel):
    plain_text: str
    markdown_text: str | None = None
    change_note: str | None = "Operator edit"
    approve_review: bool = False


class UpdatePageRequest(BaseModel):
    final_text: str | None = None
    is_irrelevant: bool | None = None


class ReOCRPageRequest(BaseModel):
    engine: str = "rapidocr"
    languages: list[str] = Field(default_factory=lambda: ["id", "en"])
    dpi: int = 250
    deskew: bool = True
    denoise: bool = True
    contrast: bool = True


class RunChunkingRequest(BaseModel):
    config: dict[str, Any] | None = None


class CompareChunkingRequest(BaseModel):
    config_a: dict[str, Any]
    config_b: dict[str, Any]


class CreateChunkRequest(BaseModel):
    content: str = Field(min_length=1)
    chunk_index: int | None = None
    page_start: int = 1
    page_end: int = 1
    section_title: str | None = None
    article_ref: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class UpdateChunkRequest(BaseModel):
    content: str | None = None
    chunk_index: int | None = None
    section_title: str | None = None
    article_ref: str | None = None
    page_start: int | None = None
    page_end: int | None = None
    metadata: dict[str, Any] | None = None
    is_approved: bool | None = None
    change_note: str | None = None


class MergeChunksRequest(BaseModel):
    chunk_ids: list[str] = Field(min_length=2)
    separator: str = "\n\n"


class SplitChunkRequest(BaseModel):
    split_position: int = Field(gt=0)


def _get_latest_layer(db: Session, ver_id: str) -> ExtractedContent | None:
    for layer in ("reviewed", "normalized", "raw_extracted"):
        row = db.execute(
            select(ExtractedContent)
            .where(ExtractedContent.document_version_id == ver_id, ExtractedContent.layer == layer)
            .order_by(ExtractedContent.revision_number.desc())
        ).scalars().first()
        if row:
            return row
    return None


def _serialize_chunk(c: Chunk) -> dict[str, Any]:
    return {
        "id": c.id,
        "knowledge_base_id": c.knowledge_base_id,
        "document_id": c.document_id,
        "document_version_id": c.document_version_id,
        "parent_chunk_id": c.parent_chunk_id,
        "is_parent": c.is_parent,
        "chunk_index": c.chunk_index,
        "strategy_used": c.strategy_used,
        "content": c.content,
        "content_hash": c.content_hash,
        "token_count": c.token_count,
        "char_count": c.char_count,
        "page_start": c.page_start,
        "page_end": c.page_end,
        "section_title": c.section_title,
        "section_path": c.section_path_json,
        "article_ref": c.article_ref,
        "source_reference": c.source_reference_json,
        "metadata": c.metadata_json,
        "quality_flags": c.quality_flags_json,
        "status": c.status,
        "is_stale": c.is_stale,
        "is_approved": c.is_approved,
        "current_version_number": c.current_version_number,
    }


@router.put("/documents/{doc_id}/review")
def save_document_review(
    doc_id: str,
    payload: SaveReviewRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Save operator edits into a new revision of the 'reviewed' layer.
    NEVER overwrites 'raw_extracted' or 'normalized' layers.
    """
    doc = db.execute(select(Document).where(Document.id == doc_id, Document.is_deleted.is_(False))).scalar_one_or_none()
    if not doc or not doc.current_version_id:
        raise HTTPException(status_code=404, detail="Document not found")
    enforce_kb_permission(db, auth, doc.knowledge_base_id, "edit")
    ver = db.get(DocumentVersion, doc.current_version_id)
    if not ver:
        raise HTTPException(status_code=404, detail="Version not found")

    max_rev = db.execute(
        select(func.max(ExtractedContent.revision_number)).where(
            ExtractedContent.document_version_id == ver.id,
            ExtractedContent.layer == "reviewed",
        )
    ).scalar() or 0

    struct = analyze_document_structure(
        document_id=doc.id,
        document_version=ver.version_number,
        title=doc.title,
        source_file=ver.filename,
        document_type=doc.document_type,
        page_texts=[(1, payload.plain_text)],
    )
    reviewed_row = ExtractedContent(
        document_version_id=ver.id,
        layer="reviewed",
        revision_number=max_rev + 1,
        plain_text=payload.plain_text,
        markdown_text=payload.markdown_text or struct["markdown_text"],
        intermediate_json=struct["intermediate_json"],
        content_hash=sha256_text(payload.plain_text),
        change_note=payload.change_note,
        created_by=auth.user.id if auth.user else None,
    )
    db.add(reviewed_row)

    review_rec = DocumentReview(
        document_version_id=ver.id,
        reviewer_id=auth.user.id if auth.user else None,
        status="approved" if payload.approve_review else "edited",
        comments=payload.change_note,
        reviewed_at=utcnow(),
    )
    db.add(review_rec)
    if payload.approve_review:
        doc.reviewed_by = auth.user.id if auth.user else None
        if doc.status == "REVIEW_REQUIRED":
            doc.status = "EXTRACTED"

    log_audit(
        db,
        action="document.review.save",
        resource_type="document",
        resource_id=doc.id,
        user_id=auth.user.id if auth.user else None,
        details={"revision": max_rev + 1, "approved": payload.approve_review},
    )
    db.commit()
    return {
        "document_id": doc.id,
        "layer": "reviewed",
        "revision_number": reviewed_row.revision_number,
        "content_hash": reviewed_row.content_hash,
        "approved": payload.approve_review,
    }


@router.get("/documents/{doc_id}/revisions")
def list_document_revisions(
    doc_id: str,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    doc = db.execute(select(Document).where(Document.id == doc_id, Document.is_deleted.is_(False))).scalar_one_or_none()
    if not doc or not doc.current_version_id:
        raise HTTPException(status_code=404, detail="Document not found")
    enforce_kb_permission(db, auth, doc.knowledge_base_id, "read")
    rows = db.execute(
        select(ExtractedContent)
        .where(ExtractedContent.document_version_id == doc.current_version_id)
        .order_by(ExtractedContent.created_at.desc())
    ).scalars().all()
    return [
        {
            "id": r.id,
            "layer": r.layer,
            "revision_number": r.revision_number,
            "content_hash": r.content_hash,
            "change_note": r.change_note,
            "char_count": len(r.plain_text),
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.patch("/documents/{doc_id}/pages/{page_number}")
def update_document_page(
    doc_id: str,
    page_number: int,
    payload: UpdatePageRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    doc = db.execute(select(Document).where(Document.id == doc_id, Document.is_deleted.is_(False))).scalar_one_or_none()
    if not doc or not doc.current_version_id:
        raise HTTPException(status_code=404, detail="Document not found")
    enforce_kb_permission(db, auth, doc.knowledge_base_id, "edit")
    page = db.execute(
        select(DocumentPage).where(
            DocumentPage.document_version_id == doc.current_version_id,
            DocumentPage.page_number == page_number,
        )
    ).scalar_one_or_none()
    if not page:
        raise HTTPException(status_code=404, detail="Page not found")
    if payload.final_text is not None:
        page.final_text = payload.final_text
    if payload.is_irrelevant is not None:
        page.is_irrelevant = payload.is_irrelevant
    db.commit()
    return {"page_number": page.page_number, "is_irrelevant": page.is_irrelevant, "final_text": page.final_text}


@router.post("/documents/{doc_id}/pages/{page_number}/re-ocr")
def re_ocr_document_page(
    doc_id: str,
    page_number: int,
    payload: ReOCRPageRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    doc = db.execute(select(Document).where(Document.id == doc_id, Document.is_deleted.is_(False))).scalar_one_or_none()
    if not doc or not doc.current_version_id:
        raise HTTPException(status_code=404, detail="Document not found")
    enforce_kb_permission(db, auth, doc.knowledge_base_id, "edit")
    ver = db.get(DocumentVersion, doc.current_version_id)
    page = db.execute(
        select(DocumentPage).where(
            DocumentPage.document_version_id == doc.current_version_id,
            DocumentPage.page_number == page_number,
        )
    ).scalar_one_or_none()
    if not ver or not page:
        raise HTTPException(status_code=404, detail="Page not found")

    storage = get_storage_adapter()
    img_bytes: bytes | None = None
    if ver.file_extension == ".pdf":
        import fitz

        pdf_doc = fitz.open(stream=storage.get_bytes(ver.storage_key), filetype="pdf")
        try:
            p = pdf_doc.load_page(page_number - 1)
            img_bytes = p.get_pixmap(dpi=payload.dpi).tobytes("png")
        finally:
            pdf_doc.close()
    elif page.preview_storage_key and storage.exists(page.preview_storage_key):
        img_bytes = storage.get_bytes(page.preview_storage_key)

    if not img_bytes:
        raise HTTPException(status_code=400, detail="Tidak dapat merender gambar halaman untuk re-OCR.")

    adapter = get_ocr_adapter(payload.engine)
    res = adapter.run_on_image_bytes(img_bytes, payload.model_dump())
    page.ocr_applied = True
    page.ocr_engine = res.engine
    page.ocr_confidence = res.confidence
    page.ocr_duration_ms = res.duration_ms
    page.ocr_text = res.text
    page.final_text = res.text
    page.bounding_boxes_json = res.bounding_boxes
    db.commit()

    return {
        "page_number": page_number,
        "ocr_engine": res.engine,
        "ocr_confidence": res.confidence,
        "ocr_duration_ms": res.duration_ms,
        "text": res.text,
        "warnings": res.warnings,
    }


@router.get("/chunking/strategies")
def list_chunking_strategies(_auth: AuthContext = Depends(get_auth_context)) -> list[dict[str, Any]]:
    return CHUNKING_STRATEGIES


@router.post("/documents/{doc_id}/chunk")
def run_document_chunking(
    doc_id: str,
    payload: RunChunkingRequest,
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
        raise HTTPException(status_code=404, detail="KB or version not found")

    content_row = _get_latest_layer(db, ver.id)
    if not content_row:
        raise HTTPException(status_code=400, detail="Dokumen belum diekstraksi; jalankan parsing terlebih dahulu.")

    meta_row = db.execute(select(DocumentMetadata).where(DocumentMetadata.document_version_id == ver.id)).scalar_one_or_none()
    doc_meta = {"document_type": meta_row.document_type if meta_row else doc.document_type, "category": meta_row.category if meta_row else kb.category}
    eff_cfg = {**(kb.chunking_config_json or {}), **(payload.config or {})}
    gen = run_chunking_engine(
        intermediate_json=content_row.intermediate_json or {},
        plain_text=content_row.plain_text,
        markdown_text=content_row.markdown_text,
        config=eff_cfg,
        document_metadata=doc_meta,
    )
    created = _persist_chunks_idempotent(db, kb=kb, doc=doc, ver=ver, generated_chunks=gen, user_id=auth.user.id if auth.user else None)
    doc.status = "CHUNKED"
    ver.status = "CHUNKED"
    db.commit()

    serialized = [_serialize_chunk(c) for c in created]
    return {
        "document_id": doc.id,
        "strategy": eff_cfg.get("strategy", "recursive"),
        "statistics": compute_chunk_statistics(serialized, max_chunk_size=int(eff_cfg.get("max_chunk_size", 1024)), min_chunk_size=int(eff_cfg.get("min_chunk_size", 40))),
        "chunks": serialized,
    }


@router.post("/documents/{doc_id}/chunk/compare")
def compare_chunking_strategies(
    doc_id: str,
    payload: CompareChunkingRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    doc = db.execute(select(Document).where(Document.id == doc_id, Document.is_deleted.is_(False))).scalar_one_or_none()
    if not doc or not doc.current_version_id:
        raise HTTPException(status_code=404, detail="Document not found")
    enforce_kb_permission(db, auth, doc.knowledge_base_id, "read")
    content_row = _get_latest_layer(db, doc.current_version_id)
    if not content_row:
        raise HTTPException(status_code=400, detail="Konten ekstraksi belum tersedia.")

    gen_a = run_chunking_engine(
        intermediate_json=content_row.intermediate_json or {},
        plain_text=content_row.plain_text,
        markdown_text=content_row.markdown_text,
        config=payload.config_a,
    )
    gen_b = run_chunking_engine(
        intermediate_json=content_row.intermediate_json or {},
        plain_text=content_row.plain_text,
        markdown_text=content_row.markdown_text,
        config=payload.config_b,
    )
    list_a = [
        {"chunk_index": c.chunk_index, "content": c.content, "token_count": c.token_count, "section_title": c.section_title, "article_ref": c.article_ref, "is_parent": c.is_parent, "content_hash": c.content_hash, "quality_flags": c.quality_flags}
        for c in gen_a
    ]
    list_b = [
        {"chunk_index": c.chunk_index, "content": c.content, "token_count": c.token_count, "section_title": c.section_title, "article_ref": c.article_ref, "is_parent": c.is_parent, "content_hash": c.content_hash, "quality_flags": c.quality_flags}
        for c in gen_b
    ]
    return {
        "strategy_a": {"config": payload.config_a, "statistics": compute_chunk_statistics(list_a), "sample_chunks": list_a[:10]},
        "strategy_b": {"config": payload.config_b, "statistics": compute_chunk_statistics(list_b), "sample_chunks": list_b[:10]},
    }


@router.get("/documents/{doc_id}/chunks")
def list_document_chunks(
    doc_id: str,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    doc = db.execute(select(Document).where(Document.id == doc_id, Document.is_deleted.is_(False))).scalar_one_or_none()
    if not doc or not doc.current_version_id:
        raise HTTPException(status_code=404, detail="Document not found")
    enforce_kb_permission(db, auth, doc.knowledge_base_id, "read")
    chunks = db.execute(
        select(Chunk)
        .where(Chunk.document_version_id == doc.current_version_id, Chunk.is_deleted.is_(False))
        .order_by(Chunk.chunk_index.asc())
    ).scalars().all()
    items = [_serialize_chunk(c) for c in chunks]
    return {"document_id": doc.id, "statistics": compute_chunk_statistics(items), "chunks": items}


@router.post("/documents/{doc_id}/chunks", status_code=status.HTTP_201_CREATED)
def add_manual_chunk(
    doc_id: str,
    payload: CreateChunkRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    doc = db.execute(select(Document).where(Document.id == doc_id, Document.is_deleted.is_(False))).scalar_one_or_none()
    if not doc or not doc.current_version_id:
        raise HTTPException(status_code=404, detail="Document not found")
    enforce_kb_permission(db, auth, doc.knowledge_base_id, "edit")
    max_idx = db.execute(
        select(func.max(Chunk.chunk_index)).where(Chunk.document_version_id == doc.current_version_id, Chunk.is_deleted.is_(False))
    ).scalar()
    idx = payload.chunk_index if payload.chunk_index is not None else ((max_idx or -1) + 1)
    ch = Chunk(
        knowledge_base_id=doc.knowledge_base_id,
        document_id=doc.id,
        document_version_id=doc.current_version_id,
        chunk_index=idx,
        strategy_used="manual",
        content=payload.content,
        content_hash=sha256_text(payload.content.strip()),
        token_count=estimate_tokens(payload.content),
        char_count=len(payload.content),
        page_start=payload.page_start,
        page_end=payload.page_end,
        section_title=payload.section_title,
        article_ref=payload.article_ref,
        metadata_json=payload.metadata,
        status="DRAFT",
        is_stale=True,
    )
    db.add(ch)
    db.commit()
    return _serialize_chunk(ch)


@router.patch("/chunks/{chunk_id}")
def update_chunk(
    chunk_id: str,
    payload: UpdateChunkRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ch = db.execute(select(Chunk).where(Chunk.id == chunk_id, Chunk.is_deleted.is_(False))).scalar_one_or_none()
    if not ch:
        raise HTTPException(status_code=404, detail="Chunk not found")
    enforce_kb_permission(db, auth, ch.knowledge_base_id, "edit")

    content_changed = False
    if payload.content is not None and payload.content != ch.content:
        ch.content = payload.content
        ch.content_hash = sha256_text(payload.content.strip())
        ch.token_count = estimate_tokens(payload.content)
        ch.char_count = len(payload.content)
        ch.current_version_number += 1
        ch.is_stale = True
        content_changed = True
        db.add(
            ChunkVersion(
                chunk_id=ch.id,
                version_number=ch.current_version_number,
                content=ch.content,
                content_hash=ch.content_hash,
                token_count=ch.token_count,
                change_note=payload.change_note or "Edited in Chunk Editor",
                edited_by=auth.user.id if auth.user else None,
            )
        )
        # Mark existing vector mappings stale so re-indexing is enforced before next publication
        mappings = db.execute(select(VectorPointMapping).where(VectorPointMapping.chunk_id == ch.id)).scalars().all()
        for m in mappings:
            m.sync_status = "stale"

    if payload.chunk_index is not None:
        ch.chunk_index = payload.chunk_index
    if payload.section_title is not None:
        ch.section_title = payload.section_title
    if payload.article_ref is not None:
        ch.article_ref = payload.article_ref
    if payload.page_start is not None:
        ch.page_start = payload.page_start
    if payload.page_end is not None:
        ch.page_end = payload.page_end
    if payload.metadata is not None:
        ch.metadata_json = payload.metadata
        ch.is_stale = True
    if payload.is_approved is not None:
        ch.is_approved = payload.is_approved
        db.add(ChunkReview(chunk_id=ch.id, reviewer_id=auth.user.id if auth.user else None, status="approved" if payload.is_approved else "rejected", reviewed_at=utcnow()))

    log_audit(db, action="chunk.update", resource_type="chunk", resource_id=ch.id, user_id=auth.user.id if auth.user else None, details={"content_changed": content_changed})
    db.commit()
    return _serialize_chunk(ch)


@router.delete("/chunks/{chunk_id}")
def delete_chunk(
    chunk_id: str,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ch = db.execute(select(Chunk).where(Chunk.id == chunk_id, Chunk.is_deleted.is_(False))).scalar_one_or_none()
    if not ch:
        raise HTTPException(status_code=404, detail="Chunk not found")
    enforce_kb_permission(db, auth, ch.knowledge_base_id, "edit")
    ch.is_deleted = True
    ch.deleted_at = utcnow()
    ch.is_stale = True
    db.commit()
    return {"deleted": True, "chunk_id": chunk_id}


@router.post("/chunks/merge")
def merge_chunks(
    payload: MergeChunksRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    chunks = list(
        db.execute(
            select(Chunk)
            .where(Chunk.id.in_(payload.chunk_ids), Chunk.is_deleted.is_(False))
            .order_by(Chunk.chunk_index.asc())
        ).scalars().all()
    )
    if len(chunks) < 2:
        raise HTTPException(status_code=400, detail="Pilih minimal 2 chunk valid untuk digabungkan.")
    enforce_kb_permission(db, auth, chunks[0].knowledge_base_id, "edit")

    primary = chunks[0]
    merged_text = payload.separator.join(c.content.strip() for c in chunks)
    primary.content = merged_text
    primary.content_hash = sha256_text(merged_text)
    primary.token_count = estimate_tokens(merged_text)
    primary.char_count = len(merged_text)
    primary.page_end = max(c.page_end for c in chunks)
    primary.is_stale = True
    primary.current_version_number += 1

    for other in chunks[1:]:
        other.is_deleted = True
        other.deleted_at = utcnow()

    db.commit()
    return _serialize_chunk(primary)


@router.post("/chunks/{chunk_id}/split")
def split_chunk(
    chunk_id: str,
    payload: SplitChunkRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ch = db.execute(select(Chunk).where(Chunk.id == chunk_id, Chunk.is_deleted.is_(False))).scalar_one_or_none()
    if not ch:
        raise HTTPException(status_code=404, detail="Chunk not found")
    enforce_kb_permission(db, auth, ch.knowledge_base_id, "edit")
    if payload.split_position >= len(ch.content):
        raise HTTPException(status_code=400, detail="Posisi pemisahan melebihi panjang teks chunk.")

    part1 = ch.content[: payload.split_position].strip()
    part2 = ch.content[payload.split_position :].strip()
    if not part1 or not part2:
        raise HTTPException(status_code=400, detail="Hasil pemisahan chunk tidak boleh kosong.")

    # Shift subsequent indices
    subsequent = db.execute(
        select(Chunk).where(
            Chunk.document_version_id == ch.document_version_id,
            Chunk.chunk_index > ch.chunk_index,
            Chunk.is_deleted.is_(False),
        )
    ).scalars().all()
    for s in subsequent:
        s.chunk_index += 1

    ch.content = part1
    ch.content_hash = sha256_text(part1)
    ch.token_count = estimate_tokens(part1)
    ch.char_count = len(part1)
    ch.is_stale = True

    second = Chunk(
        knowledge_base_id=ch.knowledge_base_id,
        document_id=ch.document_id,
        document_version_id=ch.document_version_id,
        parent_chunk_id=ch.parent_chunk_id,
        chunk_index=ch.chunk_index + 1,
        strategy_used=ch.strategy_used,
        content=part2,
        content_hash=sha256_text(part2),
        token_count=estimate_tokens(part2),
        char_count=len(part2),
        page_start=ch.page_start,
        page_end=ch.page_end,
        section_title=ch.section_title,
        section_path_json=ch.section_path_json,
        article_ref=ch.article_ref,
        source_reference_json=ch.source_reference_json,
        metadata_json=ch.metadata_json,
        status="DRAFT",
        is_stale=True,
    )
    db.add(second)
    db.commit()
    return {"first": _serialize_chunk(ch), "second": _serialize_chunk(second)}


@router.post("/documents/{doc_id}/chunks/approve")
def approve_document_chunks(
    doc_id: str,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    doc = db.execute(select(Document).where(Document.id == doc_id, Document.is_deleted.is_(False))).scalar_one_or_none()
    if not doc or not doc.current_version_id:
        raise HTTPException(status_code=404, detail="Document not found")
    enforce_kb_permission(db, auth, doc.knowledge_base_id, "edit")
    chunks = db.execute(
        select(Chunk).where(Chunk.document_version_id == doc.current_version_id, Chunk.is_deleted.is_(False))
    ).scalars().all()
    for c in chunks:
        c.is_approved = True
        c.status = "APPROVED"
    db.commit()
    return {"document_id": doc.id, "approved_chunks": len(chunks)}


@router.post("/documents/{doc_id}/embed-index")
def embed_and_index_endpoint(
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
        raise HTTPException(status_code=404, detail="KB or DocumentVersion not found")
    return embed_and_index_document(db, kb=kb, document=doc, document_version=ver, force_reembed=force_reembed)


@router.post("/documents/{doc_id}/suggest-metadata")
def ai_suggest_metadata_endpoint(
    doc_id: str,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Optional local-Ollama metadata suggestion (returns draft for operator verification; NEVER auto-saved)."""
    doc = db.execute(select(Document).where(Document.id == doc_id, Document.is_deleted.is_(False))).scalar_one_or_none()
    if not doc or not doc.current_version_id:
        raise HTTPException(status_code=404, detail="Document not found")
    enforce_kb_permission(db, auth, doc.knowledge_base_id, "edit")
    layer = _get_latest_layer(db, doc.current_version_id)
    if not layer:
        raise HTTPException(status_code=400, detail="Dokumen belum diekstraksi.")
    return suggest_metadata_with_local_ai(title=doc.title, filename=doc.filename, text_sample=layer.plain_text)


@router.post("/documents/{doc_id}/suggest-normalization")
def ai_suggest_normalization_endpoint(
    doc_id: str,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Optional local-Ollama OCR/formatting suggestion with unified diff (NEVER auto-overwrites content)."""
    doc = db.execute(select(Document).where(Document.id == doc_id, Document.is_deleted.is_(False))).scalar_one_or_none()
    if not doc or not doc.current_version_id:
        raise HTTPException(status_code=404, detail="Document not found")
    enforce_kb_permission(db, auth, doc.knowledge_base_id, "edit")
    layer = _get_latest_layer(db, doc.current_version_id)
    if not layer:
        raise HTTPException(status_code=400, detail="Dokumen belum diekstraksi.")
    return suggest_normalization_diff(original_text=layer.plain_text)


class ReorderChunksRequest(BaseModel):
    ordered_chunk_ids: list[str] = Field(min_length=1)


@router.post("/documents/{doc_id}/chunks/reorder")
def reorder_document_chunks(
    doc_id: str,
    payload: ReorderChunksRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    doc = db.execute(select(Document).where(Document.id == doc_id, Document.is_deleted.is_(False))).scalar_one_or_none()
    if not doc or not doc.current_version_id:
        raise HTTPException(status_code=404, detail="Document not found")
    enforce_kb_permission(db, auth, doc.knowledge_base_id, "edit")
    chunks = db.execute(
        select(Chunk).where(Chunk.document_version_id == doc.current_version_id, Chunk.is_deleted.is_(False))
    ).scalars().all()
    by_id = {c.id: c for c in chunks}
    idx = 0
    for cid in payload.ordered_chunk_ids:
        if cid in by_id:
            by_id[cid].chunk_index = idx
            by_id[cid].is_stale = True
            idx += 1
    db.commit()
    return {"document_id": doc.id, "reordered": idx}
