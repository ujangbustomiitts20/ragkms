"""24-Stage Configurable & Idempotent Document Processing Pipeline Engine."""

import threading
import time
from datetime import UTC
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.chunking import run_chunking_engine
from app.adapters.document_intelligence import (
    analyze_document_structure,
    compute_near_duplicate_similarity,
    detect_language_simple,
    extract_regulation_metadata,
    normalize_pages_text,
)
from app.adapters.ocr import get_ocr_adapter
from app.adapters.parsers import parse_document_bytes
from app.adapters.storage import get_storage_adapter
from app.core import database as db_mod
from app.core.config import get_settings
from app.core.security import new_uuid, sha256_text, utcnow
from app.models.chunks import Chunk, ChunkVersion
from app.models.documents import (
    Document,
    DocumentBlock,
    DocumentMetadata,
    DocumentPage,
    DocumentSection,
    DocumentVersion,
    ExtractedContent,
)
from app.models.governance import Approval, Publication
from app.models.knowledge_base import KnowledgeBase
from app.models.pipeline import (
    ProcessingArtifact,
    ProcessingJob,
    ProcessingLog,
    ProcessingStage,
)
from app.models.vectors import IndexGeneration
from app.services.indexing import embed_and_index_document
from app.services.quality import evaluate_kb_quality

PIPELINE_STAGES: list[tuple[int, str, str, bool]] = [
    (1, "file_validation", "File Validation", False),
    (2, "file_registration", "File Registration", False),
    (3, "document_classification", "Document Classification", False),
    (4, "document_parsing", "Document Parsing", False),
    (5, "ocr_detection", "OCR Detection", False),
    (6, "ocr_processing", "OCR Processing", False),
    (7, "layout_analysis", "Layout Analysis", False),
    (8, "text_extraction", "Text Extraction", False),
    (9, "table_extraction", "Table Extraction", False),
    (10, "image_caption_extraction", "Image and Caption Extraction", False),
    (11, "text_cleaning", "Text Cleaning", False),
    (12, "text_normalization", "Text Normalization", False),
    (13, "language_detection", "Language Detection", False),
    (14, "metadata_extraction", "Metadata Extraction", False),
    (15, "duplicate_analysis", "Duplicate Analysis", False),
    (16, "document_quality_assessment", "Document Quality Assessment", False),
    (17, "human_review", "Human Review", True),
    (18, "chunking", "Chunking", False),
    (19, "chunk_review", "Chunk Review", True),
    (20, "embedding", "Embedding", False),
    (21, "vector_indexing", "Vector Indexing", False),
    (22, "retrieval_validation", "Retrieval Validation", False),
    (23, "approval", "Approval", True),
    (24, "kb_publication", "Knowledge Base Publication", False),
]


def _add_log(db: Session, job_id: str, stage_number: int | None, level: str, message: str, details: dict[str, Any] | None = None) -> None:
    db.add(
        ProcessingLog(
            job_id=job_id,
            stage_number=stage_number,
            level=level,
            message=message,
            details_json=details or {},
        )
    )


def create_processing_job(
    db: Session,
    *,
    kb: KnowledgeBase,
    document: Document,
    document_version: DocumentVersion,
    mode: str | None = None,
    priority: int = 5,
    created_by: str | None = None,
    config_override: dict[str, Any] | None = None,
) -> ProcessingJob:
    eff_mode = mode or kb.pipeline_mode or "semi_automatic"
    snapshot = {
        "parser_config": kb.parser_config_json or {},
        "ocr_config": kb.ocr_config_json or {},
        "normalization_config": kb.normalization_config_json or {},
        "chunking_config": kb.chunking_config_json or {},
        "approval_policy": kb.approval_policy,
        **(config_override or {}),
    }
    job = ProcessingJob(
        knowledge_base_id=kb.id,
        document_id=document.id,
        document_version_id=document_version.id,
        mode=eff_mode,
        status="QUEUED",
        priority=priority,
        current_stage_number=0,
        current_stage_name="Queued",
        progress_percent=0,
        config_snapshot_json=snapshot,
        created_by=created_by,
    )
    db.add(job)
    db.flush()

    for num, key, name, is_cp in PIPELINE_STAGES:
        db.add(
            ProcessingStage(
                job_id=job.id,
                stage_number=num,
                stage_key=key,
                stage_name=name,
                status="PENDING",
                progress_percent=0,
                is_checkpoint=is_cp,
                config_snapshot_json=snapshot,
            )
        )

    document.status = "QUEUED"
    document_version.status = "QUEUED"
    _add_log(db, job.id, None, "INFO", f"Job dibuat dalam mode '{eff_mode}' untuk '{document.filename}' v{document_version.version_number}.")
    db.commit()
    return job


def _persist_chunks_idempotent(
    db: Session,
    *,
    kb: KnowledgeBase,
    doc: Document,
    ver: DocumentVersion,
    generated_chunks: list[Any],
    user_id: str | None,
) -> list[Chunk]:
    """Replace active draft chunks for this document_version idempotently (no duplicates on retry)."""
    old_chunks = db.execute(
        select(Chunk).where(Chunk.document_version_id == ver.id)
    ).scalars().all()
    for oc in old_chunks:
        db.delete(oc)
    db.flush()

    temp_to_real_id: dict[str, str] = {}
    created: list[Chunk] = []

    # Two-pass insert so parent_chunk_id FK is always valid
    for gc in generated_chunks:
        real_id = new_uuid()
        temp_to_real_id[gc.temp_id] = real_id

    for gc in generated_chunks:
        real_id = temp_to_real_id[gc.temp_id]
        parent_real = temp_to_real_id.get(gc.parent_temp_id) if gc.parent_temp_id else None
        ch = Chunk(
            id=real_id,
            knowledge_base_id=kb.id,
            document_id=doc.id,
            document_version_id=ver.id,
            parent_chunk_id=parent_real,
            chunk_index=gc.chunk_index,
            is_parent=gc.is_parent,
            strategy_used=gc.strategy_used,
            content=gc.content,
            content_hash=gc.content_hash,
            token_count=gc.token_count,
            char_count=gc.char_count,
            page_start=gc.page_start,
            page_end=gc.page_end,
            section_title=gc.section_title,
            section_path_json=gc.section_path,
            article_ref=gc.article_ref,
            source_reference_json=gc.source_reference,
            metadata_json=gc.metadata,
            quality_flags_json=gc.quality_flags,
            status="CHUNKED",
            is_stale=True,
            is_approved=False,
        )
        db.add(ch)
        db.add(
            ChunkVersion(
                chunk_id=real_id,
                version_number=1,
                content=gc.content,
                content_hash=gc.content_hash,
                token_count=gc.token_count,
                change_note=f"Generated by strategy '{gc.strategy_used}'",
                edited_by=user_id,
            )
        )
        created.append(ch)
    db.flush()
    return created


def execute_pipeline_job(
    job_id: str,
    *,
    start_stage: int = 1,
    end_stage: int = 24,
) -> dict[str, Any]:
    """Execute the 24-stage pipeline idempotently inside its own DB session."""
    db = db_mod.SessionLocal()
    try:
        return run_pipeline_in_session(db, job_id, start_stage=start_stage, end_stage=end_stage)
    finally:
        db.close()


def run_pipeline_in_session(
    db: Session,
    job_id: str,
    *,
    start_stage: int = 1,
    end_stage: int = 24,
) -> dict[str, Any]:
    job = db.get(ProcessingJob, job_id)
    if not job:
        raise ValueError(f"ProcessingJob '{job_id}' not found")
    kb = db.get(KnowledgeBase, job.knowledge_base_id)
    doc = db.get(Document, job.document_id) if job.document_id else None
    ver = db.get(DocumentVersion, job.document_version_id) if job.document_version_id else None
    if not kb or not doc or not ver:
        job.status = "FAILED"
        job.error_detail = "KnowledgeBase, Document, or DocumentVersion missing"
        db.commit()
        return {"job_id": job.id, "status": "FAILED"}

    stages = list(
        db.execute(
            select(ProcessingStage)
            .where(ProcessingStage.job_id == job.id)
            .order_by(ProcessingStage.stage_number.asc())
        ).scalars().all()
    )
    cfg = job.config_snapshot_json or {}
    storage = get_storage_adapter()

    job.status = "PROCESSING"
    job.is_paused = False
    if not job.started_at:
        job.started_at = utcnow()
    doc.status = "PROCESSING"
    ver.status = "PROCESSING"
    db.commit()

    # In-memory pipeline context passed across stages (also persisted to DB at each checkpoint)
    ctx: dict[str, Any] = {"raw_bytes": None, "parse_result": None, "tables": [], "images": []}

    for st in stages:
        if st.stage_number < start_stage or st.stage_number > end_stage:
            continue

        db.refresh(job)
        if job.is_cancelled:
            job.status = "CANCELLED"
            doc.status = "CANCELLED"
            ver.status = "CANCELLED"
            _add_log(db, job.id, st.stage_number, "WARNING", "Job dibatalkan oleh operator.")
            db.commit()
            return {"job_id": job.id, "status": "CANCELLED"}

        if job.is_paused:
            job.status = "REVIEW_REQUIRED"
            _add_log(db, job.id, st.stage_number, "INFO", f"Job dijeda sebelum Stage {st.stage_number:02d}.")
            db.commit()
            return {"job_id": job.id, "status": "PAUSED"}

        # Idempotent skip if stage already succeeded unless explicitly restarted from here
        if st.status == "COMPLETED" and st.stage_number < start_stage:
            continue

        st.status = "RUNNING"
        st.started_at = utcnow()
        st.error_detail = None
        job.current_stage_number = st.stage_number
        job.current_stage_name = st.stage_name
        job.progress_percent = int(((st.stage_number - 1) / 24) * 100)
        db.commit()

        t0 = time.perf_counter()
        try:
            stage_num = st.stage_number
            warnings: list[str] = []
            metrics: dict[str, Any] = {}

            if stage_num == 1:  # File Validation
                doc.status = "VALIDATING"
                ver.status = "VALIDATING"
                if not ver.is_supported:
                    raise ValueError(ver.unsupported_reason or "Format file tidak didukung.")
                if ver.is_password_protected:
                    raise ValueError("File dilindungi kata sandi dan tidak dapat diproses.")
                raw_bytes = storage.get_bytes(ver.storage_key)
                if len(raw_bytes) == 0:
                    raise ValueError("Berkas kosong (0 bytes).")
                ctx["raw_bytes"] = raw_bytes
                metrics = {"file_size_bytes": len(raw_bytes), "mime_type": ver.mime_type}

            elif stage_num == 2:  # File Registration
                metrics = {"checksum": ver.sha256_checksum, "version": ver.version_number, "storage_key": ver.storage_key}
                db.add(
                    ProcessingArtifact(
                        job_id=job.id,
                        stage_id=st.id,
                        direction="input",
                        artifact_type="original_document",
                        storage_key=ver.storage_key,
                        content_hash=ver.sha256_checksum,
                        size_bytes=ver.file_size_bytes,
                    )
                )

            elif stage_num == 3:  # Document Classification
                if kb.template_key == "legal_regulatory":
                    doc.document_type = "regulation"
                metrics = {"document_type": doc.document_type, "extension": ver.file_extension}

            elif stage_num == 4:  # Document Parsing
                raw_bytes = ctx.get("raw_bytes") or storage.get_bytes(ver.storage_key)
                parse_res = parse_document_bytes(ver.filename, raw_bytes, cfg.get("parser_config"))
                if not parse_res.is_supported:
                    ver.is_supported = False
                    ver.unsupported_reason = parse_res.unsupported_reason
                    raise ValueError(parse_res.unsupported_reason or "Format tidak didukung.")
                if parse_res.is_password_protected:
                    ver.is_password_protected = True
                    raise ValueError("Dokumen dilindungi kata sandi.")
                if parse_res.is_corrupt:
                    raise ValueError(parse_res.corrupt_reason or "Dokumen korup / tidak dapat dibaca.")
                ctx["parse_result"] = parse_res
                ver.page_count = len(parse_res.pages)
                doc.page_count = len(parse_res.pages)

                # Idempotently upsert DocumentPage rows (preserving existing successful OCR if present!)
                existing_pages = {
                    p.page_number: p
                    for p in db.execute(
                        select(DocumentPage).where(DocumentPage.document_version_id == ver.id)
                    ).scalars().all()
                }
                for pp in parse_res.pages:
                    prev_key: str | None = None
                    if pp.preview_png_bytes:
                        prev_key = f"kb/{kb.id}/docs/{doc.id}/v{ver.version_number}/previews/page_{pp.page_number}.png"
                        storage.put_bytes(prev_key, pp.preview_png_bytes, content_type="image/png")

                    if pp.page_number in existing_pages:
                        dp = existing_pages[pp.page_number]
                        dp.page_type = pp.page_type
                        dp.text_layer_quality = pp.text_layer_quality
                        dp.needs_ocr = pp.needs_ocr
                        dp.raw_text = pp.raw_text
                        if not dp.ocr_applied:
                            dp.final_text = pp.raw_text
                        if prev_key:
                            dp.preview_storage_key = prev_key
                        dp.quality_flags_json = pp.quality_flags
                    else:
                        db.add(
                            DocumentPage(
                                document_version_id=ver.id,
                                page_number=pp.page_number,
                                page_type=pp.page_type,
                                text_layer_quality=pp.text_layer_quality,
                                needs_ocr=pp.needs_ocr,
                                raw_text=pp.raw_text,
                                final_text=pp.raw_text,
                                preview_storage_key=prev_key,
                                quality_flags_json=pp.quality_flags,
                            )
                        )
                    ctx["tables"].extend(pp.tables)
                    ctx["images"].extend(pp.images)
                metrics = {"parser": parse_res.parser_used, "page_count": len(parse_res.pages)}

            elif stage_num == 5:  # OCR Detection
                pages = db.execute(
                    select(DocumentPage).where(DocumentPage.document_version_id == ver.id)
                ).scalars().all()
                ocr_pages = [p.page_number for p in pages if p.needs_ocr]
                metrics = {"total_pages": len(pages), "pages_needing_ocr": len(ocr_pages), "page_numbers": ocr_pages}
                if ocr_pages:
                    doc.status = "OCR_REQUIRED"
                    ver.status = "OCR_REQUIRED"

            elif stage_num == 6:  # OCR Processing (Selective & never repeats already-succeeded OCR!)
                ocr_cfg = cfg.get("ocr_config") or {}
                ocr_enabled = ocr_cfg.get("enabled", True)
                pages = db.execute(
                    select(DocumentPage)
                    .where(DocumentPage.document_version_id == ver.id)
                    .order_by(DocumentPage.page_number.asc())
                ).scalars().all()
                parse_res = ctx.get("parse_result")
                pp_by_num = {pp.page_number: pp for pp in (parse_res.pages if parse_res else [])}
                adapter = get_ocr_adapter(str(ocr_cfg.get("engine", "rapidocr")))

                ocr_run_count = 0
                ocr_skipped_cached = 0
                confs: list[float] = []
                for dp in pages:
                    if not dp.needs_ocr or not ocr_enabled:
                        continue
                    if dp.ocr_applied and dp.ocr_text and not ocr_cfg.get("force_ocr", False):
                        ocr_skipped_cached += 1
                        if dp.ocr_confidence is not None:
                            confs.append(dp.ocr_confidence)
                        continue
                    img_bytes = pp_by_num[dp.page_number].image_bytes_for_ocr if dp.page_number in pp_by_num else None
                    if not img_bytes and dp.preview_storage_key and storage.exists(dp.preview_storage_key):
                        img_bytes = storage.get_bytes(dp.preview_storage_key)
                    if not img_bytes:
                        warnings.append(f"Halaman {dp.page_number}: gambar OCR tidak tersedia.")
                        continue
                    res = adapter.run_on_image_bytes(img_bytes, ocr_cfg)
                    dp.ocr_applied = True
                    dp.ocr_engine = res.engine
                    dp.ocr_confidence = res.confidence  # None if engine didn't provide it
                    dp.ocr_duration_ms = res.duration_ms
                    dp.ocr_text = res.text
                    dp.bounding_boxes_json = res.bounding_boxes
                    dp.final_text = (
                        f"{dp.raw_text.strip()}\n\n{res.text.strip()}".strip()
                        if dp.page_type == "mixed" and dp.raw_text.strip()
                        else res.text.strip()
                    )
                    if res.warnings:
                        warnings.extend([f"Hal {dp.page_number}: {w}" for w in res.warnings])
                        dp.quality_flags_json = list(set((dp.quality_flags_json or []) + ["low_ocr_confidence"]))
                    if res.confidence is not None:
                        confs.append(res.confidence)
                    ocr_run_count += 1

                metrics = {
                    "engine": adapter.engine_name,
                    "ocr_pages_processed": ocr_run_count,
                    "ocr_pages_reused": ocr_skipped_cached,
                    "avg_confidence": round(sum(confs) / len(confs), 4) if confs else None,
                }

            elif stage_num in {7, 8, 9, 10}:  # Layout, Text, Table, Image/Caption Extraction
                if stage_num == 8:
                    pages = db.execute(
                        select(DocumentPage)
                        .where(DocumentPage.document_version_id == ver.id, DocumentPage.is_irrelevant.is_(False))
                        .order_by(DocumentPage.page_number.asc())
                    ).scalars().all()
                    raw_page_tuples = [(p.page_number, p.final_text or p.raw_text or "") for p in pages]
                    ctx["raw_page_tuples"] = raw_page_tuples
                    raw_struct = analyze_document_structure(
                        document_id=doc.id,
                        document_version=ver.version_number,
                        title=doc.title,
                        source_file=ver.filename,
                        document_type=doc.document_type,
                        page_texts=raw_page_tuples,
                        tables=ctx.get("tables", []),
                        images=ctx.get("images", []),
                    )
                    # Save immutable raw_extracted layer (only revision 1; never overwritten by edits!)
                    existing_raw = db.execute(
                        select(ExtractedContent).where(
                            ExtractedContent.document_version_id == ver.id,
                            ExtractedContent.layer == "raw_extracted",
                            ExtractedContent.revision_number == 1,
                        )
                    ).scalar_one_or_none()
                    if not existing_raw:
                        db.add(
                            ExtractedContent(
                                document_version_id=ver.id,
                                layer="raw_extracted",
                                revision_number=1,
                                plain_text=raw_struct["plain_text"],
                                markdown_text=raw_struct["markdown_text"],
                                intermediate_json=raw_struct["intermediate_json"],
                                content_hash=sha256_text(raw_struct["plain_text"]),
                                change_note="Initial raw extraction",
                            )
                        )
                    doc.status = "EXTRACTED"
                    ver.status = "EXTRACTED"
                    metrics = {"chars_extracted": len(raw_struct["plain_text"]), "pages": len(pages)}
                elif stage_num == 9:
                    metrics = {"tables_extracted": len(ctx.get("tables", []))}
                elif stage_num == 10:
                    metrics = {"images_extracted": len(ctx.get("images", []))}
                else:
                    metrics = {"layout_engine": "heuristic_structure_v1"}

            elif stage_num in {11, 12}:  # Text Cleaning & Text Normalization
                if stage_num == 12:
                    pages = db.execute(
                        select(DocumentPage)
                        .where(DocumentPage.document_version_id == ver.id, DocumentPage.is_irrelevant.is_(False))
                        .order_by(DocumentPage.page_number.asc())
                    ).scalars().all()
                    raw_tuples = [(p.page_number, p.final_text or p.raw_text or "") for p in pages]
                    norm_tuples, norm_report = normalize_pages_text(raw_tuples, cfg.get("normalization_config"))
                    ctx["norm_tuples"] = norm_tuples
                    norm_struct = analyze_document_structure(
                        document_id=doc.id,
                        document_version=ver.version_number,
                        title=doc.title,
                        source_file=ver.filename,
                        document_type=doc.document_type,
                        page_texts=norm_tuples,
                        tables=ctx.get("tables", []),
                        images=ctx.get("images", []),
                        processing_metadata={"normalization": norm_report},
                    )
                    ctx["norm_struct"] = norm_struct

                    # Persist normalized layer
                    existing_norm = db.execute(
                        select(ExtractedContent).where(
                            ExtractedContent.document_version_id == ver.id,
                            ExtractedContent.layer == "normalized",
                            ExtractedContent.revision_number == 1,
                        )
                    ).scalar_one_or_none()
                    if existing_norm:
                        existing_norm.plain_text = norm_struct["plain_text"]
                        existing_norm.markdown_text = norm_struct["markdown_text"]
                        existing_norm.intermediate_json = norm_struct["intermediate_json"]
                        existing_norm.content_hash = sha256_text(norm_struct["plain_text"])
                    else:
                        db.add(
                            ExtractedContent(
                                document_version_id=ver.id,
                                layer="normalized",
                                revision_number=1,
                                plain_text=norm_struct["plain_text"],
                                markdown_text=norm_struct["markdown_text"],
                                intermediate_json=norm_struct["intermediate_json"],
                                content_hash=sha256_text(norm_struct["plain_text"]),
                                change_note="Normalized content",
                            )
                        )

                    # Persist sections & blocks idempotently
                    for old_b in db.execute(select(DocumentBlock).where(DocumentBlock.document_version_id == ver.id)).scalars().all():
                        db.delete(old_b)
                    for old_s in db.execute(select(DocumentSection).where(DocumentSection.document_version_id == ver.id)).scalars().all():
                        db.delete(old_s)
                    db.flush()

                    sec_id_map: dict[str, str] = {}
                    for sec in norm_struct["sections"]:
                        sid = sec["section_id"]
                        sec_id_map[sid] = sid
                        db.add(
                            DocumentSection(
                                id=sid,
                                document_version_id=ver.id,
                                section_type=sec["section_type"],
                                numbering=sec.get("numbering"),
                                title=sec["title"],
                                level=sec["level"],
                                page_start=sec["page_start"],
                                page_end=sec["page_end"],
                                reading_order=sec["reading_order"],
                                section_path_json=sec.get("section_path", []),
                            )
                        )
                    db.flush()
                    for blk in norm_struct["blocks"]:
                        db.add(
                            DocumentBlock(
                                id=blk["block_id"],
                                document_version_id=ver.id,
                                section_id=blk.get("section_id") if blk.get("section_id") in sec_id_map else None,
                                block_type=blk["type"],
                                content=blk["content"],
                                page_start=blk["page_start"],
                                page_end=blk["page_end"],
                                section_path_json=blk.get("section_path", []),
                                reading_order=blk["reading_order"],
                                source_reference_json=blk.get("source_reference", {}),
                                quality_flags_json=blk.get("quality_flags", []),
                            )
                        )
                    metrics = {
                        "sections": len(norm_struct["sections"]),
                        "blocks": len(norm_struct["blocks"]),
                        **norm_report,
                    }
                else:
                    metrics = {"cleaning_rules_prepared": True}

            elif stage_num == 13:  # Language Detection
                norm_row = db.execute(
                    select(ExtractedContent).where(
                        ExtractedContent.document_version_id == ver.id,
                        ExtractedContent.layer == "normalized",
                    )
                ).scalars().first()
                lang = detect_language_simple(norm_row.plain_text if norm_row else "")
                doc.language = lang
                meta_row = db.execute(select(DocumentMetadata).where(DocumentMetadata.document_version_id == ver.id)).scalar_one_or_none()
                if meta_row:
                    meta_row.language = lang
                metrics = {"detected_language": lang}

            elif stage_num == 14:  # Metadata Extraction
                norm_row = db.execute(
                    select(ExtractedContent).where(
                        ExtractedContent.document_version_id == ver.id,
                        ExtractedContent.layer == "normalized",
                    )
                ).scalars().first()
                reg_meta = extract_regulation_metadata(norm_row.plain_text if norm_row else "")
                meta_row = db.execute(select(DocumentMetadata).where(DocumentMetadata.document_version_id == ver.id)).scalar_one_or_none()
                if meta_row and reg_meta:
                    meta_row.regulation_meta_json = reg_meta
                    if reg_meta.get("regulation_number") and not meta_row.document_number:
                        meta_row.document_number = f"Nomor {reg_meta['regulation_number']} Tahun {reg_meta.get('regulation_year', '')}".strip()
                    if reg_meta.get("regulation_name"):
                        doc.document_type = "regulation"
                        meta_row.document_type = "regulation"
                metrics = {"regulation_metadata_keys": list(reg_meta.keys())}

            elif stage_num == 15:  # Duplicate & Near-Duplicate Analysis
                dups = db.execute(
                    select(Document).where(
                        Document.knowledge_base_id == kb.id,
                        Document.latest_checksum == ver.sha256_checksum,
                        Document.id != doc.id,
                        Document.is_deleted.is_(False),
                    )
                ).scalars().all()
                if dups:
                    warnings.append(f"Terdeteksi {len(dups)} dokumen lain dengan checksum identik di KB ini.")

                # Near-duplicate detection against existing docs in same KB (Jaccard shingle >= 0.85)
                near_dups: list[dict[str, Any]] = []
                cur_norm = db.execute(
                    select(ExtractedContent).where(
                        ExtractedContent.document_version_id == ver.id,
                        ExtractedContent.layer == "normalized",
                    )
                ).scalars().first()
                if cur_norm and len(cur_norm.plain_text.strip()) >= 80:
                    other_docs = db.execute(
                        select(Document).where(
                            Document.knowledge_base_id == kb.id,
                            Document.id != doc.id,
                            Document.is_deleted.is_(False),
                            Document.current_version_id.is_not(None),
                        ).limit(50)
                    ).scalars().all()
                    for od in other_docs:
                        onorm = db.execute(
                            select(ExtractedContent).where(
                                ExtractedContent.document_version_id == od.current_version_id,
                                ExtractedContent.layer == "normalized",
                            )
                        ).scalars().first()
                        if onorm and onorm.plain_text:
                            sim = compute_near_duplicate_similarity(cur_norm.plain_text[:8000], onorm.plain_text[:8000])
                            if sim >= 0.85:
                                near_dups.append({"document_id": od.id, "filename": od.filename, "similarity": sim})
                if near_dups:
                    warnings.append(
                        f"Terdeteksi {len(near_dups)} dokumen near-duplicate (kemiripan >= 85%): "
                        + ", ".join(f"{nd['filename']} ({nd['similarity']*100:.0f}%)" for nd in near_dups[:3])
                    )
                metrics = {"exact_duplicates": len(dups), "near_duplicates": near_dups}

            elif stage_num == 16:  # Document Quality Assessment
                pages = db.execute(select(DocumentPage).where(DocumentPage.document_version_id == ver.id)).scalars().all()
                empty_p = sum(1 for p in pages if p.page_type == "empty")
                low_ocr = sum(1 for p in pages if p.ocr_confidence is not None and p.ocr_confidence < 0.70)
                metrics = {"pages": len(pages), "empty_pages": empty_p, "low_ocr_pages": low_ocr}
                if empty_p > 0:
                    warnings.append(f"{empty_p} halaman kosong terdeteksi.")

            elif stage_num == 17:  # Human Review Checkpoint
                if job.mode in {"semi_automatic", "manual"} and end_stage >= 17 and start_stage <= 17:
                    # Pause cleanly at checkpoint if no reviewed layer exists yet
                    has_reviewed = db.execute(
                        select(ExtractedContent).where(
                            ExtractedContent.document_version_id == ver.id,
                            ExtractedContent.layer == "reviewed",
                        )
                    ).scalars().first()
                    if not has_reviewed:
                        st.status = "WAITING_REVIEW"
                        st.finished_at = utcnow()
                        st.duration_ms = int((time.perf_counter() - t0) * 1000)
                        job.status = "REVIEW_REQUIRED"
                        job.progress_percent = int((17 / 24) * 100)
                        doc.status = "REVIEW_REQUIRED"
                        ver.status = "REVIEW_REQUIRED"
                        _add_log(db, job.id, 17, "INFO", "Menunggu review ekstraksi dokumen oleh operator (checkpoint Stage 17).")
                        db.commit()
                        return {"job_id": job.id, "status": "REVIEW_REQUIRED", "checkpoint_stage": 17}
                metrics = {"review_checkpoint": "passed"}

            elif stage_num == 18:  # Chunking
                # Prefer reviewed content, fallback to normalized, then raw_extracted
                content_row = (
                    db.execute(
                        select(ExtractedContent)
                        .where(ExtractedContent.document_version_id == ver.id, ExtractedContent.layer == "reviewed")
                        .order_by(ExtractedContent.revision_number.desc())
                    ).scalars().first()
                    or db.execute(
                        select(ExtractedContent)
                        .where(ExtractedContent.document_version_id == ver.id, ExtractedContent.layer == "normalized")
                        .order_by(ExtractedContent.revision_number.desc())
                    ).scalars().first()
                    or db.execute(
                        select(ExtractedContent)
                        .where(ExtractedContent.document_version_id == ver.id, ExtractedContent.layer == "raw_extracted")
                        .order_by(ExtractedContent.revision_number.desc())
                    ).scalars().first()
                )
                if not content_row:
                    raise ValueError("Konten ekstraksi tidak ditemukan untuk chunking.")
                meta_row = db.execute(select(DocumentMetadata).where(DocumentMetadata.document_version_id == ver.id)).scalar_one_or_none()
                doc_meta = {
                    "document_type": meta_row.document_type if meta_row else doc.document_type,
                    "category": meta_row.category if meta_row else kb.category,
                    "document_number": meta_row.document_number if meta_row else None,
                }
                chunk_cfg = cfg.get("chunking_config") or kb.chunking_config_json or {}
                gen_chunks = run_chunking_engine(
                    intermediate_json=content_row.intermediate_json or {},
                    plain_text=content_row.plain_text,
                    markdown_text=content_row.markdown_text,
                    config=chunk_cfg,
                    document_metadata=doc_meta,
                )
                created = _persist_chunks_idempotent(
                    db, kb=kb, doc=doc, ver=ver, generated_chunks=gen_chunks, user_id=job.created_by
                )
                doc.status = "CHUNKED"
                ver.status = "CHUNKED"
                metrics = {"chunks_created": len(created), "strategy": chunk_cfg.get("strategy", "recursive")}

            elif stage_num == 19:  # Chunk Review Checkpoint
                if job.mode in {"semi_automatic", "manual"} and start_stage <= 19:
                    unapproved = db.execute(
                        select(Chunk).where(
                            Chunk.document_version_id == ver.id,
                            Chunk.is_deleted.is_(False),
                            Chunk.is_approved.is_(False),
                        )
                    ).scalars().first()
                    if unapproved is not None:
                        st.status = "WAITING_REVIEW"
                        st.finished_at = utcnow()
                        st.duration_ms = int((time.perf_counter() - t0) * 1000)
                        job.status = "REVIEW_REQUIRED"
                        job.progress_percent = int((19 / 24) * 100)
                        doc.status = "CHUNKED"
                        ver.status = "CHUNKED"
                        _add_log(db, job.id, 19, "INFO", "Menunggu validasi & persetujuan chunk di Chunk Editor (checkpoint Stage 19).")
                        db.commit()
                        return {"job_id": job.id, "status": "REVIEW_REQUIRED", "checkpoint_stage": 19}
                metrics = {"chunk_review": "approved"}

            elif stage_num == 20:  # Embedding
                doc.status = "EMBEDDING"
                ver.status = "EMBEDDING"
                db.commit()
                idx_res = embed_and_index_document(db, kb=kb, document=doc, document_version=ver)
                ctx["index_result"] = idx_res
                metrics = idx_res

            elif stage_num == 21:  # Vector Indexing
                idx_res = ctx.get("index_result")
                if not idx_res:
                    idx_res = embed_and_index_document(db, kb=kb, document=doc, document_version=ver)
                    ctx["index_result"] = idx_res
                metrics = {"collection_name": idx_res.get("collection_name"), "indexed_count": idx_res.get("indexed_count", 0)}

            elif stage_num == 22:  # Retrieval Validation
                doc.status = "VALIDATING_RETRIEVAL"
                ver.status = "VALIDATING_RETRIEVAL"
                qreport = evaluate_kb_quality(db, kb)
                metrics = {"overall_quality_score": qreport.overall_score, "gate_passed": qreport.gate_passed}
                if not qreport.gate_passed:
                    warnings.append(f"Quality Gate belum terpenuhi (skor {qreport.overall_score}).")

            elif stage_num == 23:  # Approval
                doc.status = "READY_FOR_APPROVAL"
                ver.status = "READY_FOR_APPROVAL"
                if kb.approval_policy == "automatic" and job.mode == "automatic":
                    db.add(
                        Approval(
                            knowledge_base_id=kb.id,
                            target_type="document",
                            target_id=doc.id,
                            policy="automatic",
                            decision="approved",
                            requested_by=job.created_by,
                            decided_by=job.created_by,
                            notes="Auto-approved by automatic policy",
                            decided_at=utcnow(),
                        )
                    )
                    metrics = {"approval": "auto_approved"}
                else:
                    existing_req = db.execute(
                        select(Approval).where(
                            Approval.knowledge_base_id == kb.id,
                            Approval.target_id == doc.id,
                            Approval.decision == "approved",
                        )
                    ).scalar_one_or_none()
                    if not existing_req:
                        db.add(
                            Approval(
                                knowledge_base_id=kb.id,
                                target_type="document",
                                target_id=doc.id,
                                policy=kb.approval_policy,
                                decision="pending",
                                requested_by=job.created_by,
                            )
                        )
                        st.status = "WAITING_APPROVAL"
                        st.finished_at = utcnow()
                        st.duration_ms = int((time.perf_counter() - t0) * 1000)
                        job.status = "READY_FOR_APPROVAL"
                        job.progress_percent = int((23 / 24) * 100)
                        _add_log(db, job.id, 23, "INFO", "Menunggu persetujuan Reviewer sebelum publikasi.")
                        db.commit()
                        return {"job_id": job.id, "status": "READY_FOR_APPROVAL", "checkpoint_stage": 23}
                    metrics = {"approval": "already_approved"}

            elif stage_num == 24:  # Knowledge Base Publication
                if job.mode == "automatic" and kb.approval_policy == "automatic":
                    latest_gen = db.execute(
                        select(IndexGeneration)
                        .where(IndexGeneration.knowledge_base_id == kb.id)
                        .order_by(IndexGeneration.generation_number.desc())
                    ).scalars().first()
                    if latest_gen:
                        latest_gen.status = "active"
                        kb.active_index_generation_id = latest_gen.id
                        kb.active_publication_version += 1
                        kb.status = "PUBLISHED"
                        doc.status = "PUBLISHED"
                        ver.status = "PUBLISHED"
                        db.add(
                            Publication(
                                knowledge_base_id=kb.id,
                                publication_version=kb.active_publication_version,
                                index_generation_id=latest_gen.id,
                                status="published",
                                quality_gate_passed=True,
                                vector_count=latest_gen.point_count,
                                published_by=job.created_by,
                                published_at=utcnow(),
                                notes="Auto-published by automatic pipeline",
                            )
                        )
                        metrics = {"publication_version": kb.active_publication_version}
                else:
                    metrics = {"publication": "ready_for_manual_publish"}

            st.status = "COMPLETED"
            st.progress_percent = 100
            st.warnings_json = warnings
            st.metrics_json = metrics
            st.finished_at = utcnow()
            st.duration_ms = int((time.perf_counter() - t0) * 1000)
            _add_log(db, job.id, st.stage_number, "INFO", f"Stage {st.stage_number:02d} ({st.stage_name}) selesai.", metrics)
            db.commit()

        except Exception as exc:
            st.status = "FAILED"
            st.error_detail = str(exc)
            st.finished_at = utcnow()
            st.duration_ms = int((time.perf_counter() - t0) * 1000)
            job.status = "FAILED"
            job.error_detail = f"Stage {st.stage_number:02d} ({st.stage_name}): {exc}"
            job.finished_at = utcnow()
            doc.status = "FAILED"
            ver.status = "FAILED"
            _add_log(db, job.id, st.stage_number, "ERROR", f"Stage {st.stage_number:02d} gagal: {exc}")
            db.commit()
            return {"job_id": job.id, "status": "FAILED", "failed_stage": st.stage_number, "error": str(exc)}

    job.status = "COMPLETED"
    job.progress_percent = 100
    job.finished_at = utcnow()
    if job.started_at:
        started = job.started_at if job.started_at.tzinfo else job.started_at.replace(tzinfo=UTC)
        job.duration_ms = int((job.finished_at - started).total_seconds() * 1000)
    db.commit()
    return {"job_id": job.id, "status": "COMPLETED"}


def dispatch_pipeline_job(
    job_id: str,
    *,
    start_stage: int = 1,
    end_stage: int = 24,
    run_sync: bool = False,
) -> dict[str, Any]:
    """Dispatch job via Celery (production) or background thread / sync (local mode)."""
    settings = get_settings()
    if run_sync:
        return execute_pipeline_job(job_id, start_stage=start_stage, end_stage=end_stage)

    if settings.TASK_RUNNER_MODE == "celery":
        from app.workers.celery_app import run_document_pipeline_task

        async_res = run_document_pipeline_task.delay(job_id, start_stage, end_stage)
        return {"job_id": job_id, "dispatched": "celery", "celery_task_id": async_res.id}

    thread = threading.Thread(
        target=execute_pipeline_job,
        kwargs={"job_id": job_id, "start_stage": start_stage, "end_stage": end_stage},
        daemon=True,
    )
    thread.start()
    return {"job_id": job_id, "dispatched": "local_thread"}
