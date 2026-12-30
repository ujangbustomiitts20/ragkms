"""Metadata Management, Embedding Models & Vector Database Management Endpoints."""

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.embeddings import build_embedding_adapter, summarize_embedding_preview
from app.adapters.vectordb import (
    ADAPTER_CAPABILITIES,
    PgVectorAdapter,
    PlannedVectorAdapter,
    QdrantAdapter,
    get_vector_adapter,
    reset_qdrant_cache,
)
from app.core.database import get_db
from app.core.permissions import (
    AuthContext,
    enforce_kb_permission,
    get_auth_context,
    log_audit,
    require_roles,
)
from app.core.security import encrypt_secret, validate_endpoint_url
from app.models.documents import Document, DocumentMetadata, MetadataSchema
from app.models.knowledge_base import KnowledgeBase
from app.models.vectors import (
    EmbeddingModel,
    EmbeddingsRegistry,
    IndexGeneration,
    VectorCollection,
    VectorConnection,
)
from app.services.indexing import (
    reconcile_knowledge_base_vectors,
    reindex_knowledge_base,
)
from app.services.seed import compute_embedding_fingerprint

router = APIRouter(tags=["Metadata, Embeddings & Vector DB"])


# -------------------- METADATA --------------------


class CreateMetadataSchemaRequest(BaseModel):
    knowledge_base_id: str | None = None
    field_key: str = Field(min_length=1, max_length=100)
    label: str = Field(min_length=1, max_length=200)
    data_type: str = Field(default="string", pattern="^(string|integer|float|boolean|date|datetime|enum|multi_select|array)$")
    is_required: bool = False
    default_value: str | None = None
    enum_options: list[str] = Field(default_factory=list)
    validation_rules: dict[str, Any] = Field(default_factory=dict)
    is_searchable: bool = True
    is_filterable: bool = True
    template_name: str | None = None


class UpdateDocumentMetadataRequest(BaseModel):
    document_title: str | None = None
    document_type: str | None = None
    source: str | None = None
    source_url: str | None = None
    organization: str | None = None
    department: str | None = None
    author: str | None = None
    language: str | None = None
    category: str | None = None
    tags: list[str] | None = None
    publication_date: date | None = None
    effective_date: date | None = None
    expiration_date: date | None = None
    document_number: str | None = None
    confidentiality_level: str | None = None
    custom_fields: dict[str, Any] | None = None


class BulkMetadataUpdateRequest(BaseModel):
    document_ids: list[str] = Field(min_length=1)
    updates: UpdateDocumentMetadataRequest


@router.get("/metadata/schemas")
def list_metadata_schemas(
    knowledge_base_id: str | None = None,
    _auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    stmt = select(MetadataSchema)
    if knowledge_base_id:
        stmt = stmt.where((MetadataSchema.knowledge_base_id == knowledge_base_id) | (MetadataSchema.knowledge_base_id.is_(None)))
    rows = db.execute(stmt.order_by(MetadataSchema.created_at.desc())).scalars().all()
    return [
        {
            "id": r.id,
            "knowledge_base_id": r.knowledge_base_id,
            "field_key": r.field_key,
            "label": r.label,
            "data_type": r.data_type,
            "is_required": r.is_required,
            "default_value": r.default_value,
            "enum_options": r.enum_options_json,
            "validation_rules": r.validation_rules_json,
            "is_searchable": r.is_searchable,
            "is_filterable": r.is_filterable,
            "template_name": r.template_name,
        }
        for r in rows
    ]


@router.post("/metadata/schemas", status_code=status.HTTP_201_CREATED)
def create_metadata_schema(
    payload: CreateMetadataSchemaRequest,
    auth: AuthContext = Depends(require_roles("administrator", "operator")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    row = MetadataSchema(
        knowledge_base_id=payload.knowledge_base_id,
        field_key=payload.field_key,
        label=payload.label,
        data_type=payload.data_type,
        is_required=payload.is_required,
        default_value=payload.default_value,
        enum_options_json=payload.enum_options,
        validation_rules_json=payload.validation_rules,
        is_searchable=payload.is_searchable,
        is_filterable=payload.is_filterable,
        template_name=payload.template_name,
    )
    db.add(row)
    db.commit()
    return {"id": row.id, "field_key": row.field_key, "label": row.label, "data_type": row.data_type}


@router.delete("/metadata/schemas/{schema_id}")
def delete_metadata_schema(
    schema_id: str,
    _auth: AuthContext = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    row = db.get(MetadataSchema, schema_id)
    if not row:
        raise HTTPException(status_code=404, detail="Metadata schema not found")
    db.delete(row)
    db.commit()
    return {"deleted": True, "id": schema_id}


def _apply_metadata_update(db: Session, doc: Document, payload: UpdateDocumentMetadataRequest) -> DocumentMetadata:
    meta = db.execute(
        select(DocumentMetadata).where(DocumentMetadata.document_version_id == doc.current_version_id)
    ).scalar_one_or_none()
    if not meta:
        meta = DocumentMetadata(document_version_id=doc.current_version_id, document_title=doc.title, document_type=doc.document_type, language=doc.language)
        db.add(meta)
        db.flush()
    for field_name in (
        "document_title",
        "document_type",
        "source",
        "source_url",
        "organization",
        "department",
        "author",
        "language",
        "category",
        "publication_date",
        "effective_date",
        "expiration_date",
        "document_number",
        "confidentiality_level",
    ):
        val = getattr(payload, field_name)
        if val is not None:
            setattr(meta, field_name, val)
    if payload.tags is not None:
        meta.tags_json = payload.tags
    if payload.custom_fields is not None:
        meta.custom_fields_json = {**(meta.custom_fields_json or {}), **payload.custom_fields}
    if payload.document_title:
        doc.title = payload.document_title
    if payload.document_type:
        doc.document_type = payload.document_type
    if payload.language:
        doc.language = payload.language
    return meta


@router.put("/documents/{doc_id}/metadata")
def update_document_metadata(
    doc_id: str,
    payload: UpdateDocumentMetadataRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    doc = db.execute(select(Document).where(Document.id == doc_id, Document.is_deleted.is_(False))).scalar_one_or_none()
    if not doc or not doc.current_version_id:
        raise HTTPException(status_code=404, detail="Document not found")
    enforce_kb_permission(db, auth, doc.knowledge_base_id, "edit")
    meta = _apply_metadata_update(db, doc, payload)
    db.commit()
    return {"document_id": doc.id, "document_title": meta.document_title, "document_type": meta.document_type, "tags": meta.tags_json, "custom_fields": meta.custom_fields_json}


@router.post("/metadata/bulk-update")
def bulk_update_metadata(
    payload: BulkMetadataUpdateRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    updated = 0
    for doc_id in payload.document_ids:
        doc = db.execute(select(Document).where(Document.id == doc_id, Document.is_deleted.is_(False))).scalar_one_or_none()
        if not doc or not doc.current_version_id:
            continue
        enforce_kb_permission(db, auth, doc.knowledge_base_id, "edit")
        _apply_metadata_update(db, doc, payload.updates)
        updated += 1
    db.commit()
    return {"updated_documents": updated}


# -------------------- EMBEDDING MODELS --------------------


class CreateEmbeddingModelRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    provider: str = Field(pattern="^(ollama|sentence_transformers|huggingface_local|openai_compatible|local_hash)$")
    model_identifier: str = Field(min_length=1, max_length=200)
    model_version: str = "latest"
    endpoint: str | None = None
    api_key: str | None = None
    dimension: int = Field(default=768, ge=32, le=8192)
    max_input_tokens: int = 8192
    batch_size: int = Field(default=16, ge=1, le=256)
    device: str = "auto"
    normalize_embeddings: bool = True
    query_instruction: str | None = None
    document_instruction: str | None = None
    distance_metric: str = "cosine"
    is_cloud: bool = False
    is_default: bool = False


class TestEmbedRequest(BaseModel):
    sample_text: str = "Peraturan Daerah tentang pelayanan publik berbasis digital."


def _serialize_emb_model(db: Session, m: EmbeddingModel) -> dict[str, Any]:
    cached_count = len(
        db.execute(select(EmbeddingsRegistry.id).where(EmbeddingsRegistry.embedding_fingerprint == m.fingerprint)).scalars().all()
    )
    return {
        "id": m.id,
        "name": m.name,
        "provider": m.provider,
        "model_identifier": m.model_identifier,
        "model_version": m.model_version,
        "endpoint": m.endpoint,
        "has_api_key": bool(m.encrypted_api_key),
        "dimension": m.dimension,
        "max_input_tokens": m.max_input_tokens,
        "batch_size": m.batch_size,
        "device": m.device,
        "normalize_embeddings": m.normalize_embeddings,
        "query_instruction": m.query_instruction,
        "document_instruction": m.document_instruction,
        "distance_metric": m.distance_metric,
        "is_cloud": m.is_cloud,
        "is_default": m.is_default,
        "is_active": m.is_active,
        "fingerprint": m.fingerprint,
        "cached_embeddings_count": cached_count,
    }


@router.get("/embeddings/models")
def list_embedding_models(_auth: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.execute(select(EmbeddingModel).order_by(EmbeddingModel.is_default.desc(), EmbeddingModel.name.asc())).scalars().all()
    return [_serialize_emb_model(db, m) for m in rows]


@router.post("/embeddings/models", status_code=status.HTTP_201_CREATED)
def create_embedding_model(
    payload: CreateEmbeddingModelRequest,
    auth: AuthContext = Depends(require_roles("administrator", "operator")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if payload.endpoint:
        try:
            validate_endpoint_url(payload.endpoint, allow_private=True)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    fp = compute_embedding_fingerprint(
        provider=payload.provider,
        model_identifier=payload.model_identifier,
        model_version=payload.model_version,
        dimension=payload.dimension,
        normalize=payload.normalize_embeddings,
        query_instruction=payload.query_instruction,
        document_instruction=payload.document_instruction,
        distance_metric=payload.distance_metric,
    )
    if payload.is_default:
        for old in db.execute(select(EmbeddingModel).where(EmbeddingModel.is_default.is_(True))).scalars().all():
            old.is_default = False

    m = EmbeddingModel(
        name=payload.name,
        provider=payload.provider,
        model_identifier=payload.model_identifier,
        model_version=payload.model_version,
        endpoint=payload.endpoint,
        encrypted_api_key=encrypt_secret(payload.api_key),
        dimension=payload.dimension,
        max_input_tokens=payload.max_input_tokens,
        batch_size=payload.batch_size,
        device=payload.device,
        normalize_embeddings=payload.normalize_embeddings,
        query_instruction=payload.query_instruction,
        document_instruction=payload.document_instruction,
        distance_metric=payload.distance_metric,
        is_cloud=payload.is_cloud,
        is_default=payload.is_default,
        fingerprint=fp,
    )
    db.add(m)
    log_audit(db, action="embedding_model.create", resource_type="embedding_model", resource_id=m.id, user_id=auth.user.id if auth.user else None)
    db.commit()
    return _serialize_emb_model(db, m)


class UpdateEmbeddingModelRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    endpoint: str | None = None
    api_key: str | None = None
    dimension: int | None = Field(default=None, ge=32, le=8192)
    max_input_tokens: int | None = Field(default=None, ge=64, le=32768)
    batch_size: int | None = Field(default=None, ge=1, le=256)
    device: str | None = Field(default=None, pattern="^(cpu|cuda|auto)$")
    query_instruction: str | None = None
    document_instruction: str | None = None
    is_cloud: bool | None = None
    is_active: bool | None = None


@router.patch("/embeddings/models/{model_id}")
def update_embedding_model(
    model_id: str,
    payload: UpdateEmbeddingModelRequest,
    auth: AuthContext = Depends(require_roles("administrator", "operator")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    m = db.get(EmbeddingModel, model_id)
    if not m:
        raise HTTPException(status_code=404, detail="Embedding model not found")
    if payload.endpoint is not None and payload.endpoint.strip():
        try:
            validate_endpoint_url(payload.endpoint.strip(), allow_private=True)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        m.endpoint = payload.endpoint.strip()
    if payload.name is not None:
        m.name = payload.name
    if payload.api_key is not None and payload.api_key.strip():
        m.encrypted_api_key = encrypt_secret(payload.api_key.strip())
    if payload.dimension is not None:
        m.dimension = payload.dimension
    if payload.max_input_tokens is not None:
        m.max_input_tokens = payload.max_input_tokens
    if payload.batch_size is not None:
        m.batch_size = payload.batch_size
    if payload.device is not None:
        m.device = payload.device
    if payload.query_instruction is not None:
        m.query_instruction = payload.query_instruction or None
    if payload.document_instruction is not None:
        m.document_instruction = payload.document_instruction or None
    if payload.is_cloud is not None:
        m.is_cloud = payload.is_cloud
    if payload.is_active is not None:
        m.is_active = payload.is_active

    m.fingerprint = compute_embedding_fingerprint(
        provider=m.provider,
        model_identifier=m.model_identifier,
        model_version=m.model_version,
        dimension=m.dimension,
        normalize=m.normalize_embeddings,
        query_instruction=m.query_instruction,
        document_instruction=m.document_instruction,
        distance_metric=m.distance_metric,
    )
    log_audit(db, action="embedding_model.update", resource_type="embedding_model", resource_id=m.id, user_id=auth.user.id if auth.user else None)
    db.commit()
    return _serialize_emb_model(db, m)


@router.post("/embeddings/models/{model_id}/set-default")
def set_default_embedding_model(
    model_id: str,
    auth: AuthContext = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    m = db.get(EmbeddingModel, model_id)
    if not m:
        raise HTTPException(status_code=404, detail="Embedding model not found")
    for old in db.execute(select(EmbeddingModel).where(EmbeddingModel.is_default.is_(True))).scalars().all():
        old.is_default = False
    m.is_default = True
    m.is_active = True
    log_audit(db, action="embedding_model.set_default", resource_type="embedding_model", resource_id=m.id, user_id=auth.user.id if auth.user else None)
    db.commit()
    return _serialize_emb_model(db, m)


@router.delete("/embeddings/models/{model_id}")
def delete_embedding_model(
    model_id: str,
    auth: AuthContext = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    m = db.get(EmbeddingModel, model_id)
    if not m:
        raise HTTPException(status_code=404, detail="Embedding model not found")
    if m.is_default:
        raise HTTPException(status_code=400, detail="Tidak dapat menghapus model embedding default aktif. Pindahkan default terlebih dahulu.")
    db.delete(m)
    log_audit(db, action="embedding_model.delete", resource_type="embedding_model", resource_id=model_id, user_id=auth.user.id if auth.user else None)
    db.commit()
    return {"deleted": True, "id": model_id}


@router.post("/embeddings/models/{model_id}/test-connection")
def test_embedding_connection(
    model_id: str,
    _auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    m = db.get(EmbeddingModel, model_id)
    if not m:
        raise HTTPException(status_code=404, detail="Embedding model not found")
    try:
        adapter = build_embedding_adapter(m, allow_cloud=True)
        return adapter.test_connection()
    except Exception as exc:
        return {"ok": False, "provider": m.provider, "error": str(exc)}


@router.post("/embeddings/models/{model_id}/test-embed")
def test_embedding_preview(
    model_id: str,
    payload: TestEmbedRequest,
    _auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    m = db.get(EmbeddingModel, model_id)
    if not m:
        raise HTTPException(status_code=404, detail="Embedding model not found")
    try:
        adapter = build_embedding_adapter(m, allow_cloud=False)
        res = adapter.embed_texts([payload.sample_text], is_query=False)
        if res.dimension and res.dimension != m.dimension:
            m.dimension = res.dimension
            db.commit()
        return {
            "ok": True,
            "provider": res.provider,
            "model_identifier": res.model_identifier,
            "fingerprint": m.fingerprint,
            "preview": summarize_embedding_preview(res.vectors, res.latency_ms),
        }
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Test embedding gagal: {exc}") from exc


# -------------------- VECTOR DATABASE --------------------


class CreateVectorConnectionRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    adapter_type: str = Field(default="qdrant", pattern="^(qdrant|pgvector|milvus|chromadb)$")
    mode: str = Field(default="local", pattern="^(local|server|memory)$")
    url: str | None = None
    local_path: str | None = None
    api_key: str | None = None
    extra_config: dict[str, Any] = Field(default_factory=dict)
    is_default: bool = False


class UpdateVectorConnectionRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    mode: str | None = Field(default=None, pattern="^(local|server|memory)$")
    url: str | None = None
    local_path: str | None = None
    api_key: str | None = None
    extra_config: dict[str, Any] | None = None
    is_default: bool | None = None


class TestVectorParamsRequest(BaseModel):
    adapter_type: str = Field(default="qdrant", pattern="^(qdrant|pgvector|milvus|chromadb)$")
    mode: str = Field(default="local", pattern="^(local|server|memory)$")
    url: str | None = None
    local_path: str | None = None
    api_key: str | None = None


class CreateCollectionRequest(BaseModel):
    connection_id: str | None = None
    collection_name: str = Field(min_length=2, max_length=160)
    vector_dimension: int = Field(ge=32, le=8192)
    distance_metric: str = "cosine"


def _serialize_vector_conn(c: VectorConnection) -> dict[str, Any]:
    return {
        "id": c.id,
        "name": c.name,
        "adapter_type": c.adapter_type,
        "mode": c.mode,
        "url": c.url,
        "local_path": c.local_path,
        "has_api_key": bool(c.encrypted_api_key),
        "extra_config": c.extra_config_json or {},
        "is_default": c.is_default,
        "status": c.status,
        "implemented": c.adapter_type in {"qdrant", "pgvector"},
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


@router.get("/vectors/adapters")
def list_vector_adapters(_auth: AuthContext = Depends(get_auth_context)) -> list[dict[str, Any]]:
    return ADAPTER_CAPABILITIES


@router.get("/vectors/connections")
def list_vector_connections(_auth: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    conns = db.execute(select(VectorConnection).order_by(VectorConnection.is_default.desc(), VectorConnection.name.asc())).scalars().all()
    return [_serialize_vector_conn(c) for c in conns]


@router.post("/vectors/connections/test-params")
def test_vector_connection_params(
    payload: TestVectorParamsRequest,
    _auth: AuthContext = Depends(require_roles("administrator", "operator")),
) -> dict[str, Any]:
    """Test vector DB connection parameters dynamically BEFORE saving."""
    if payload.adapter_type == "pgvector":
        return PgVectorAdapter(dsn=payload.url or "").health_check()
    if payload.adapter_type != "qdrant":
        return PlannedVectorAdapter(payload.adapter_type).health_check()
    if payload.mode == "server":
        if not payload.url:
            return {"ok": False, "adapter_type": "qdrant", "mode": "server", "error": "URL Qdrant server wajib diisi untuk mode server."}
        try:
            validate_endpoint_url(payload.url, allow_private=True)
        except ValueError as exc:
            return {"ok": False, "adapter_type": "qdrant", "mode": "server", "error": str(exc)}
    try:
        adapter = QdrantAdapter(
            mode=payload.mode,
            url=payload.url,
            local_path=payload.local_path or "./data/qdrant",
            api_key=payload.api_key or None,
        )
        return adapter.health_check()
    except Exception as exc:
        return {"ok": False, "adapter_type": "qdrant", "mode": payload.mode, "error": str(exc)}


@router.post("/vectors/connections", status_code=status.HTTP_201_CREATED)
def create_vector_connection(
    payload: CreateVectorConnectionRequest,
    auth: AuthContext = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    existing = db.execute(select(VectorConnection).where(VectorConnection.name == payload.name)).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=409, detail=f"Nama koneksi '{payload.name}' sudah digunakan.")

    if payload.url and payload.adapter_type != "pgvector":
        try:
            validate_endpoint_url(payload.url, allow_private=True)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    if payload.adapter_type == "qdrant" and payload.mode == "server" and not payload.url:
        raise HTTPException(status_code=400, detail="URL server Qdrant wajib diisi untuk mode server.")

    is_impl = payload.adapter_type in {"qdrant", "pgvector"}
    make_default = payload.is_default and is_impl
    if make_default:
        for old in db.execute(select(VectorConnection).where(VectorConnection.is_default.is_(True))).scalars().all():
            old.is_default = False

    conn = VectorConnection(
        name=payload.name,
        adapter_type=payload.adapter_type,
        mode=payload.mode,
        url=payload.url if (payload.mode == "server" or payload.adapter_type == "pgvector") else None,
        local_path=payload.local_path if payload.mode == "local" else None,
        encrypted_api_key=encrypt_secret(payload.api_key),
        extra_config_json=payload.extra_config,
        is_default=make_default,
        status="active" if is_impl else "planned",
    )
    db.add(conn)
    log_audit(
        db,
        action="vector_connection.create",
        resource_type="vector_connection",
        resource_id=conn.id,
        user_id=auth.user.id if auth.user else None,
        details={"name": conn.name, "adapter_type": conn.adapter_type, "mode": conn.mode, "is_default": make_default},
    )
    db.commit()
    return _serialize_vector_conn(conn)


@router.patch("/vectors/connections/{conn_id}")
def update_vector_connection(
    conn_id: str,
    payload: UpdateVectorConnectionRequest,
    auth: AuthContext = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Dynamically reconfigure a Vector DB connection (URL, mode, path, encrypted API key, default) without restart."""
    conn = db.get(VectorConnection, conn_id)
    if not conn:
        raise HTTPException(status_code=404, detail="Vector connection not found")

    if payload.name is not None and payload.name != conn.name:
        dup = db.execute(select(VectorConnection).where(VectorConnection.name == payload.name)).scalar_one_or_none()
        if dup:
            raise HTTPException(status_code=409, detail=f"Nama koneksi '{payload.name}' sudah digunakan.")
        conn.name = payload.name

    if payload.mode is not None:
        conn.mode = payload.mode
    if payload.url is not None:
        if payload.url:
            try:
                validate_endpoint_url(payload.url, allow_private=True)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        conn.url = payload.url or None
    if payload.local_path is not None:
        conn.local_path = payload.local_path or None
    if payload.api_key is not None:
        conn.encrypted_api_key = encrypt_secret(payload.api_key) if payload.api_key else None
    if payload.extra_config is not None:
        conn.extra_config_json = {**(conn.extra_config_json or {}), **payload.extra_config}
    if payload.is_default is True:
        if conn.adapter_type not in {"qdrant", "pgvector"}:
            raise HTTPException(status_code=400, detail=f"Adapter '{conn.adapter_type}' masih berstatus PLANNED dan belum dapat dijadikan default.")
        for old in db.execute(select(VectorConnection).where(VectorConnection.is_default.is_(True), VectorConnection.id != conn.id)).scalars().all():
            old.is_default = False
        conn.is_default = True

    reset_qdrant_cache()
    log_audit(
        db,
        action="vector_connection.update",
        resource_type="vector_connection",
        resource_id=conn.id,
        user_id=auth.user.id if auth.user else None,
        details={"name": conn.name, "mode": conn.mode, "is_default": conn.is_default},
    )
    db.commit()
    return _serialize_vector_conn(conn)


@router.post("/vectors/connections/{conn_id}/set-default")
def set_default_vector_connection(
    conn_id: str,
    auth: AuthContext = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    conn = db.get(VectorConnection, conn_id)
    if not conn:
        raise HTTPException(status_code=404, detail="Vector connection not found")
    if conn.adapter_type not in {"qdrant", "pgvector"}:
        raise HTTPException(
            status_code=400,
            detail=f"Adapter '{conn.adapter_type}' masih berstatus PLANNED dan belum dapat dijadikan koneksi default.",
        )
    for old in db.execute(select(VectorConnection).where(VectorConnection.is_default.is_(True))).scalars().all():
        old.is_default = False
    conn.is_default = True
    reset_qdrant_cache()
    log_audit(
        db,
        action="vector_connection.set_default",
        resource_type="vector_connection",
        resource_id=conn.id,
        user_id=auth.user.id if auth.user else None,
        details={"name": conn.name},
    )
    db.commit()
    return _serialize_vector_conn(conn)


@router.delete("/vectors/connections/{conn_id}")
def delete_vector_connection(
    conn_id: str,
    auth: AuthContext = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    conn = db.get(VectorConnection, conn_id)
    if not conn:
        raise HTTPException(status_code=404, detail="Vector connection not found")
    if conn.is_default:
        raise HTTPException(status_code=400, detail="Tidak dapat menghapus koneksi Vector DB yang sedang aktif sebagai default. Pilih default lain terlebih dahulu.")
    db.delete(conn)
    reset_qdrant_cache()
    log_audit(
        db,
        action="vector_connection.delete",
        resource_type="vector_connection",
        resource_id=conn_id,
        user_id=auth.user.id if auth.user else None,
    )
    db.commit()
    return {"deleted": True, "id": conn_id}


@router.post("/vectors/connections/{conn_id}/test")
def test_vector_connection(
    conn_id: str,
    _auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    conn = db.get(VectorConnection, conn_id)
    if not conn:
        raise HTTPException(status_code=404, detail="Vector connection not found")
    adapter = get_vector_adapter(conn)
    return adapter.health_check()


@router.get("/vectors/collections")
def list_vector_collections(
    connection_id: str | None = None,
    _auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    conn = db.get(VectorConnection, connection_id) if connection_id else db.execute(select(VectorConnection).where(VectorConnection.is_default.is_(True))).scalar_one_or_none()
    adapter = get_vector_adapter(conn)
    if conn and conn.adapter_type not in {"qdrant", "pgvector"}:
        return {"adapter": conn.adapter_type, "status": "planned", "collections": []}
    live_cols = adapter.list_collections()
    gens = db.execute(select(IndexGeneration).order_by(IndexGeneration.created_at.desc())).scalars().all()
    gen_by_col = {g.collection_name: g for g in gens}
    for col in live_cols:
        g = gen_by_col.get(col["collection_name"])
        if g:
            col["knowledge_base_id"] = g.knowledge_base_id
            col["generation_id"] = g.id
            col["generation_number"] = g.generation_number
            col["generation_status"] = g.status
            col["embedding_model"] = g.embedding_model_name
            col["embedding_fingerprint"] = g.embedding_fingerprint
    return {"adapter": adapter.adapter_type, "connection_id": conn.id if conn else None, "connection_name": conn.name if conn else "Default", "collections": live_cols}


@router.post("/vectors/collections", status_code=status.HTTP_201_CREATED)
def create_vector_collection(
    payload: CreateCollectionRequest,
    _auth: AuthContext = Depends(require_roles("administrator", "operator")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    conn = db.get(VectorConnection, payload.connection_id) if payload.connection_id else db.execute(select(VectorConnection).where(VectorConnection.is_default.is_(True))).scalar_one_or_none()
    adapter = get_vector_adapter(conn)
    info = adapter.ensure_collection(payload.collection_name, payload.vector_dimension, payload.distance_metric)
    if conn:
        exists = db.execute(select(VectorCollection).where(VectorCollection.collection_name == payload.collection_name)).scalar_one_or_none()
        if not exists:
            db.add(
                VectorCollection(
                    vector_connection_id=conn.id,
                    collection_name=payload.collection_name,
                    vector_dimension=payload.vector_dimension,
                    distance_metric=payload.distance_metric,
                    point_count=info.get("point_count", 0),
                )
            )
            db.commit()
    return info


@router.get("/vectors/collections/{collection_name}/points")
def inspect_collection_points(
    collection_name: str,
    connection_id: str | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    document_id: str | None = None,
    document_type: str | None = None,
    _auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    conn = db.get(VectorConnection, connection_id) if connection_id else db.execute(select(VectorConnection).where(VectorConnection.is_default.is_(True))).scalar_one_or_none()
    adapter = get_vector_adapter(conn)
    filters = {}
    if document_id:
        filters["document_id"] = document_id
    if document_type:
        filters["document_type"] = document_type
    pts = adapter.inspect_points(collection_name, limit=limit, filters=filters or None)
    return {"collection_name": collection_name, "count": len(pts), "points": pts}


@router.post("/vectors/knowledge-bases/{kb_id}/reindex")
def reindex_kb_endpoint(
    kb_id: str,
    force_reembed: bool = False,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    enforce_kb_permission(db, auth, kb_id, "edit")
    kb = db.execute(select(KnowledgeBase).where(KnowledgeBase.id == kb_id, KnowledgeBase.is_deleted.is_(False))).scalar_one_or_none()
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    return reindex_knowledge_base(db, kb, force_reembed=force_reembed)


@router.post("/vectors/knowledge-bases/{kb_id}/reconcile")
def reconcile_kb_endpoint(
    kb_id: str,
    fix_orphans: bool = True,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    enforce_kb_permission(db, auth, kb_id, "edit")
    kb = db.execute(select(KnowledgeBase).where(KnowledgeBase.id == kb_id, KnowledgeBase.is_deleted.is_(False))).scalar_one_or_none()
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    return reconcile_knowledge_base_vectors(db, kb, fix_orphans=fix_orphans)


@router.post("/vectors/collections/{collection_name}/snapshot")
def snapshot_collection(
    collection_name: str,
    _auth: AuthContext = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    conn = db.execute(select(VectorConnection).where(VectorConnection.is_default.is_(True))).scalar_one_or_none()
    adapter = get_vector_adapter(conn)
    if isinstance(adapter, QdrantAdapter):
        return adapter.create_snapshot(collection_name)
    raise HTTPException(status_code=400, detail="Snapshot only supported on Qdrant adapter")
