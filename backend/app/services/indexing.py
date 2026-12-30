"""Embedding, Vector Indexing, Index Generation Management, Reindex, & Reconciliation Service."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.embeddings import build_embedding_adapter
from app.adapters.vectordb import QdrantAdapter, get_vector_adapter
from app.core.security import deterministic_uuid
from app.models.chunks import Chunk
from app.models.documents import Document, DocumentMetadata, DocumentVersion
from app.models.knowledge_base import KnowledgeBase
from app.models.vectors import (
    EmbeddingConfiguration,
    EmbeddingModel,
    EmbeddingsRegistry,
    IndexGeneration,
    VectorCollection,
    VectorConnection,
    VectorPointMapping,
)


def resolve_kb_embedding_model(db: Session, kb: KnowledgeBase) -> EmbeddingModel:
    if kb.embedding_model_id:
        model = db.get(EmbeddingModel, kb.embedding_model_id)
        if model and model.is_active:
            return model
    model = db.execute(
        select(EmbeddingModel).where(EmbeddingModel.is_default.is_(True), EmbeddingModel.is_active.is_(True))
    ).scalar_one_or_none()
    if not model:
        model = db.execute(select(EmbeddingModel).where(EmbeddingModel.is_active.is_(True))).scalars().first()
    if not model:
        raise RuntimeError("No active embedding model configured")
    return model


def resolve_kb_vector_connection(db: Session, kb: KnowledgeBase) -> VectorConnection | None:
    if kb.vector_connection_id:
        return db.get(VectorConnection, kb.vector_connection_id)
    return db.execute(select(VectorConnection).where(VectorConnection.is_default.is_(True))).scalar_one_or_none()


def get_or_create_staging_generation(
    db: Session,
    *,
    kb: KnowledgeBase,
    model: EmbeddingModel,
    actual_dimension: int,
    force_new: bool = False,
) -> IndexGeneration:
    """
    Ensure incompatible embedding fingerprints NEVER mix in the same active/staging collection.
    Returns an existing compatible staging generation, or creates a brand new generation & Qdrant collection.
    """
    if not force_new:
        existing_staging = db.execute(
            select(IndexGeneration)
            .where(
                IndexGeneration.knowledge_base_id == kb.id,
                IndexGeneration.status == "staging",
                IndexGeneration.embedding_fingerprint == model.fingerprint,
                IndexGeneration.vector_dimension == actual_dimension,
            )
            .order_by(IndexGeneration.generation_number.desc())
        ).scalars().first()
        if existing_staging:
            return existing_staging

        # If active generation has same fingerprint & dimension, we can either reuse a new staging or build incrementally
        latest_any = db.execute(
            select(IndexGeneration)
            .where(
                IndexGeneration.knowledge_base_id == kb.id,
                IndexGeneration.embedding_fingerprint == model.fingerprint,
                IndexGeneration.vector_dimension == actual_dimension,
                IndexGeneration.status.in_(["staging", "active"]),
            )
            .order_by(IndexGeneration.generation_number.desc())
        ).scalars().first()
        if latest_any and latest_any.status == "staging":
            return latest_any

    max_gen = db.execute(
        select(IndexGeneration.generation_number)
        .where(IndexGeneration.knowledge_base_id == kb.id)
        .order_by(IndexGeneration.generation_number.desc())
    ).scalars().first()
    next_num = (max_gen or 0) + 1
    collection_name = f"{kb.collection_name}_g{next_num}"

    conn = resolve_kb_vector_connection(db, kb)
    adapter = get_vector_adapter(conn)
    adapter.ensure_collection(collection_name, actual_dimension, model.distance_metric)

    vc: VectorCollection | None = None
    if conn:
        vc = db.execute(
            select(VectorCollection).where(VectorCollection.collection_name == collection_name)
        ).scalar_one_or_none()
        if not vc:
            vc = VectorCollection(
                vector_connection_id=conn.id,
                knowledge_base_id=kb.id,
                collection_name=collection_name,
                alias_name=kb.collection_name,
                vector_dimension=actual_dimension,
                distance_metric=model.distance_metric,
                point_count=0,
                status="staging",
            )
            db.add(vc)
            db.flush()

    gen = IndexGeneration(
        knowledge_base_id=kb.id,
        vector_collection_id=vc.id if vc else None,
        generation_number=next_num,
        collection_name=collection_name,
        embedding_fingerprint=model.fingerprint,
        embedding_model_name=model.model_identifier,
        vector_dimension=actual_dimension,
        status="staging",
        point_count=0,
    )
    db.add(gen)
    db.flush()
    return gen


def embed_and_index_document(
    db: Session,
    *,
    kb: KnowledgeBase,
    document: Document,
    document_version: DocumentVersion,
    force_reembed: bool = False,
    target_generation: IndexGeneration | None = None,
) -> dict[str, Any]:
    """
    Generate (or reuse cached) embeddings for active chunks of a document version,
    upsert deterministic UUIDv5 points into Qdrant, and remove obsolete points from older versions.
    """
    model = resolve_kb_embedding_model(db, kb)
    emb_adapter = build_embedding_adapter(model, allow_cloud=kb.allow_cloud_ai)

    # Record active EmbeddingConfiguration snapshot
    emb_cfg = db.execute(
        select(EmbeddingConfiguration).where(
            EmbeddingConfiguration.knowledge_base_id == kb.id,
            EmbeddingConfiguration.fingerprint == model.fingerprint,
        )
    ).scalar_one_or_none()
    if not emb_cfg:
        emb_cfg = EmbeddingConfiguration(
            knowledge_base_id=kb.id,
            embedding_model_id=model.id,
            fingerprint=model.fingerprint,
            config_version=1,
            snapshot_json={
                "provider": model.provider,
                "model_identifier": model.model_identifier,
                "dimension": model.dimension,
                "distance_metric": model.distance_metric,
            },
            is_active=True,
        )
        db.add(emb_cfg)
        db.flush()

    chunks = list(
        db.execute(
            select(Chunk)
            .where(
                Chunk.document_version_id == document_version.id,
                Chunk.is_deleted.is_(False),
                Chunk.is_parent.is_(False),  # Index leaf/child chunks; parent chunks kept for expansion
            )
            .order_by(Chunk.chunk_index.asc())
        ).scalars().all()
    )
    # If all chunks are parent (edge case), index them all
    if not chunks:
        chunks = list(
            db.execute(
                select(Chunk)
                .where(
                    Chunk.document_version_id == document_version.id,
                    Chunk.is_deleted.is_(False),
                )
                .order_by(Chunk.chunk_index.asc())
            ).scalars().all()
        )
    if not chunks:
        return {"indexed_count": 0, "reused_from_cache": 0, "newly_embedded": 0, "generation_id": None}

    # Incremental embedding reuse via EmbeddingsRegistry keyed by (content_hash, fingerprint)
    vectors_by_chunk: dict[str, list[float]] = {}
    chunks_to_embed: list[Chunk] = []
    reused_count = 0

    for ch in chunks:
        if not force_reembed:
            cached = db.execute(
                select(EmbeddingsRegistry).where(
                    EmbeddingsRegistry.content_hash == ch.content_hash,
                    EmbeddingsRegistry.embedding_fingerprint == model.fingerprint,
                )
            ).scalar_one_or_none()
            if cached and cached.vector_json:
                vectors_by_chunk[ch.id] = list(cached.vector_json)
                reused_count += 1
                continue
        chunks_to_embed.append(ch)

    actual_dim = model.dimension
    if chunks_to_embed:
        emb_res = emb_adapter.embed_texts([c.content for c in chunks_to_embed], is_query=False)
        actual_dim = emb_res.dimension or model.dimension
        # Keep model dimension synchronized if provider returned actual dimension (e.g. Ollama qwen3)
        if actual_dim and model.dimension != actual_dim:
            model.dimension = actual_dim
            kb.embedding_dimension = actual_dim
        for ch, vec in zip(chunks_to_embed, emb_res.vectors, strict=True):
            vectors_by_chunk[ch.id] = vec
            existing_reg = db.execute(
                select(EmbeddingsRegistry).where(
                    EmbeddingsRegistry.content_hash == ch.content_hash,
                    EmbeddingsRegistry.embedding_fingerprint == model.fingerprint,
                )
            ).scalar_one_or_none()
            if existing_reg:
                existing_reg.vector_json = vec
                existing_reg.dimension = len(vec)
                existing_reg.chunk_id = ch.id
            else:
                db.add(
                    EmbeddingsRegistry(
                        chunk_id=ch.id,
                        embedding_config_id=emb_cfg.id,
                        content_hash=ch.content_hash,
                        embedding_fingerprint=model.fingerprint,
                        dimension=len(vec),
                        vector_json=vec,
                    )
                )
    elif vectors_by_chunk:
        first_vec = next(iter(vectors_by_chunk.values()))
        actual_dim = len(first_vec)

    gen = get_or_create_staging_generation(
        db, kb=kb, model=model, actual_dimension=actual_dim
    ) if target_generation is None else target_generation

    # If a new staging generation was just created while an active generation exists,
    # carry forward all other active documents' chunks (from embedding cache) so staging is a complete atomic snapshot!
    if target_generation is None and gen.point_count == 0 and kb.active_index_generation_id and kb.active_index_generation_id != gen.id:
        sibling_docs = db.execute(
            select(Document).where(
                Document.knowledge_base_id == kb.id,
                Document.id != document.id,
                Document.is_deleted.is_(False),
                Document.status != "ARCHIVED",
            )
        ).scalars().all()
        for sib in sibling_docs:
            if sib.current_version_id:
                sib_ver = db.get(DocumentVersion, sib.current_version_id)
                if sib_ver:
                    embed_and_index_document(
                        db,
                        kb=kb,
                        document=sib,
                        document_version=sib_ver,
                        force_reembed=False,
                        target_generation=gen,
                    )

    conn = resolve_kb_vector_connection(db, kb)
    vec_adapter = get_vector_adapter(conn)
    vec_adapter.ensure_collection(gen.collection_name, actual_dim, model.distance_metric)

    # Remove old points for this document in the target generation before upserting new version (prevents duplicates on v2 update!)
    old_mappings = db.execute(
        select(VectorPointMapping).where(
            VectorPointMapping.document_id == document.id,
            VectorPointMapping.index_generation_id == gen.id,
        )
    ).scalars().all()
    if old_mappings:
        vec_adapter.delete_points_by_ids(gen.collection_name, [m.point_id for m in old_mappings])
        for m in old_mappings:
            db.delete(m)
        db.flush()

    meta_row = db.execute(
        select(DocumentMetadata).where(DocumentMetadata.document_version_id == document_version.id)
    ).scalar_one_or_none()

    points_payload: list[dict[str, Any]] = []
    for ch in chunks:
        point_id = deterministic_uuid(f"{kb.id}:{document.id}:v{document_version.version_number}:{ch.id}:{gen.id}")
        payload = {
            "knowledge_base_id": kb.id,
            "document_id": document.id,
            "document_version": document_version.version_number,
            "document_version_id": document_version.id,
            "chunk_id": ch.id,
            "parent_chunk_id": ch.parent_chunk_id,
            "chunk_index": ch.chunk_index,
            "text": ch.content,
            "title": meta_row.document_title if meta_row else document.title,
            "filename": document.filename,
            "document_type": meta_row.document_type if meta_row else document.document_type,
            "category": meta_row.category if meta_row else kb.category,
            "organization": meta_row.organization if meta_row else None,
            "department": meta_row.department if meta_row else None,
            "page_start": ch.page_start,
            "page_end": ch.page_end,
            "section": ch.section_title,
            "article": ch.article_ref,
            "language": meta_row.language if meta_row else document.language,
            "tags": list(meta_row.tags_json) if meta_row else [],
            "metadata": {
                **(meta_row.custom_fields_json if meta_row else {}),
                **(ch.metadata_json or {}),
            },
            "embedding_model": model.model_identifier,
            "embedding_fingerprint": model.fingerprint,
            "index_generation": gen.id,
            "source_reference": ch.source_reference_json or {},
            "content_hash": ch.content_hash,
        }
        points_payload.append({"id": point_id, "vector": vectors_by_chunk[ch.id], "payload": payload})
        db.add(
            VectorPointMapping(
                knowledge_base_id=kb.id,
                document_id=document.id,
                document_version_id=document_version.id,
                chunk_id=ch.id,
                index_generation_id=gen.id,
                collection_name=gen.collection_name,
                point_id=point_id,
                content_hash=ch.content_hash,
                embedding_fingerprint=model.fingerprint,
                sync_status="synced",
            )
        )
        ch.is_stale = False
        ch.status = "INDEXED"

    upserted = vec_adapter.upsert_points(gen.collection_name, points_payload)
    info = vec_adapter.collection_info(gen.collection_name)
    if info:
        gen.point_count = info["point_count"]
        if gen.vector_collection_id:
            vc = db.get(VectorCollection, gen.vector_collection_id)
            if vc:
                vc.point_count = info["point_count"]

    # Also clear stale flag on parent chunks for this document version
    parent_chunks = db.execute(
        select(Chunk).where(
            Chunk.document_version_id == document_version.id,
            Chunk.is_deleted.is_(False),
            Chunk.is_parent.is_(True),
        )
    ).scalars().all()
    for pc in parent_chunks:
        pc.is_stale = False
        pc.status = "INDEXED"

    document.status = "INDEXED"
    document_version.status = "INDEXED"
    db.commit()

    return {
        "indexed_count": upserted,
        "reused_from_cache": reused_count,
        "newly_embedded": len(chunks_to_embed),
        "generation_id": gen.id,
        "collection_name": gen.collection_name,
        "vector_dimension": actual_dim,
        "embedding_fingerprint": model.fingerprint,
    }


def reindex_knowledge_base(db: Session, kb: KnowledgeBase, force_reembed: bool = False) -> dict[str, Any]:
    """Rebuild a fresh Qdrant index generation for all active documents in a Knowledge Base from PostgreSQL."""
    model = resolve_kb_embedding_model(db, kb)
    emb_adapter = build_embedding_adapter(model, allow_cloud=kb.allow_cloud_ai)

    # Probe dimension cleanly
    probe = emb_adapter.embed_texts(["dimension probe"], is_query=False)
    actual_dim = probe.dimension or model.dimension
    if actual_dim != model.dimension:
        model.dimension = actual_dim
        kb.embedding_dimension = actual_dim

    new_gen = get_or_create_staging_generation(db, kb=kb, model=model, actual_dimension=actual_dim, force_new=True)
    docs = db.execute(
        select(Document).where(
            Document.knowledge_base_id == kb.id,
            Document.is_deleted.is_(False),
            Document.status != "ARCHIVED",
        )
    ).scalars().all()

    total_indexed = 0
    total_reused = 0
    docs_processed = 0
    for doc in docs:
        if not doc.current_version_id:
            continue
        ver = db.get(DocumentVersion, doc.current_version_id)
        if not ver:
            continue
        res = embed_and_index_document(
            db,
            kb=kb,
            document=doc,
            document_version=ver,
            force_reembed=force_reembed,
            target_generation=new_gen,
        )
        total_indexed += res["indexed_count"]
        total_reused += res["reused_from_cache"]
        docs_processed += 1

    return {
        "knowledge_base_id": kb.id,
        "generation_id": new_gen.id,
        "collection_name": new_gen.collection_name,
        "documents_processed": docs_processed,
        "total_points_indexed": total_indexed,
        "reused_from_cache": total_reused,
    }


def reconcile_knowledge_base_vectors(db: Session, kb: KnowledgeBase, fix_orphans: bool = True) -> dict[str, Any]:
    """Detect and optionally clean orphan/missing/stale vectors between PostgreSQL and Qdrant."""
    conn = resolve_kb_vector_connection(db, kb)
    adapter = get_vector_adapter(conn)
    if not isinstance(adapter, QdrantAdapter):
        raise NotImplementedError(f"Reconciliation not implemented for adapter '{adapter.adapter_type}'")

    target_gen_id = kb.active_index_generation_id
    gen = db.get(IndexGeneration, target_gen_id) if target_gen_id else None
    if not gen:
        gen = db.execute(
            select(IndexGeneration)
            .where(IndexGeneration.knowledge_base_id == kb.id)
            .order_by(IndexGeneration.generation_number.desc())
        ).scalars().first()
    if not gen:
        return {"status": "no_index_generation", "orphan_points": 0, "missing_points": 0, "stale_chunks": 0}

    pg_mappings = db.execute(
        select(VectorPointMapping).where(VectorPointMapping.index_generation_id == gen.id)
    ).scalars().all()
    pg_point_ids = {m.point_id for m in pg_mappings}
    qdrant_point_ids = adapter.all_point_ids(gen.collection_name)

    orphan_ids = sorted(qdrant_point_ids - pg_point_ids)
    missing_ids = sorted(pg_point_ids - qdrant_point_ids)

    stale_chunks = db.execute(
        select(Chunk).where(
            Chunk.knowledge_base_id == kb.id,
            Chunk.is_deleted.is_(False),
            Chunk.is_parent.is_(False),
            Chunk.is_stale.is_(True),
        )
    ).scalars().all()

    cleaned_orphans = 0
    if fix_orphans and orphan_ids:
        adapter.delete_points_by_ids(gen.collection_name, orphan_ids)
        cleaned_orphans = len(orphan_ids)

    info = adapter.collection_info(gen.collection_name)
    if info:
        gen.point_count = info["point_count"]
    db.commit()

    return {
        "knowledge_base_id": kb.id,
        "generation_id": gen.id,
        "collection_name": gen.collection_name,
        "pg_mapped_points": len(pg_point_ids),
        "qdrant_actual_points": info["point_count"] if info else len(qdrant_point_ids),
        "orphan_points_found": len(orphan_ids),
        "orphan_points_cleaned": cleaned_orphans,
        "missing_points_found": len(missing_ids),
        "stale_chunks_found": len(stale_chunks),
        "is_consistent": (len(orphan_ids) - cleaned_orphans == 0) and len(missing_ids) == 0 and len(stale_chunks) == 0,
    }
