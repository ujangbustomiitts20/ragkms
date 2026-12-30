"""Knowledge Base Management, Templates, Permissions, Publication & Rollback Endpoints."""

import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.adapters.vectordb import QdrantAdapter, get_vector_adapter
from app.core.database import get_db
from app.core.permissions import (
    AuthContext,
    check_kb_permission,
    enforce_kb_permission,
    get_auth_context,
    log_audit,
    require_roles,
)
from app.core.security import new_uuid, utcnow
from app.models.chunks import Chunk
from app.models.documents import Document
from app.models.governance import Approval, Publication
from app.models.identity import Organization, Role, User
from app.models.knowledge_base import KnowledgeBase, KnowledgeBasePermission, KnowledgeBaseVersion
from app.models.vectors import EmbeddingModel, IndexGeneration, VectorConnection
from app.services.indexing import resolve_kb_vector_connection
from app.services.quality import evaluate_kb_quality
from app.services.templates import KB_TEMPLATES, get_template
from app.services.webhooks import dispatch_webhook_event

router = APIRouter(prefix="/knowledge-bases", tags=["Knowledge Bases"])


class CreateKBRequest(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    description: str | None = None
    organization_id: str | None = None
    category: str | None = None
    template_key: str = "general"
    language: str | None = None
    pipeline_mode: str | None = None
    approval_policy: str | None = None
    required_approvals: int = Field(default=1, ge=1, le=5)
    embedding_model_id: str | None = None
    vector_connection_id: str | None = None
    allow_cloud_ai: bool = False
    parser_config: dict[str, Any] | None = None
    ocr_config: dict[str, Any] | None = None
    normalization_config: dict[str, Any] | None = None
    chunking_config: dict[str, Any] | None = None


class UpdateKBRequest(BaseModel):
    name: str | None = None
    description: str | None = None
    category: str | None = None
    language: str | None = None
    pipeline_mode: str | None = None
    approval_policy: str | None = None
    required_approvals: int | None = None
    embedding_model_id: str | None = None
    vector_connection_id: str | None = None
    allow_cloud_ai: bool | None = None
    parser_config: dict[str, Any] | None = None
    ocr_config: dict[str, Any] | None = None
    normalization_config: dict[str, Any] | None = None
    chunking_config: dict[str, Any] | None = None
    status: str | None = None


class KBPermissionItem(BaseModel):
    user_id: str | None = None
    role_id: str | None = None
    can_read: bool = True
    can_upload: bool = False
    can_edit: bool = False
    can_review: bool = False
    can_approve: bool = False
    can_publish: bool = False
    can_retrieve: bool = True
    can_manage: bool = False


class PublishKBRequest(BaseModel):
    notes: str | None = None
    bypass_quality_gate: bool = False


class RollbackKBRequest(BaseModel):
    target_publication_version: int | None = None
    notes: str | None = None


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "kb"
    return f"{base[:80]}-{new_uuid()[:6]}"


def _serialize_kb(db: Session, kb: KnowledgeBase) -> dict[str, Any]:
    doc_count = db.execute(
        select(func.count(Document.id)).where(Document.knowledge_base_id == kb.id, Document.is_deleted.is_(False))
    ).scalar() or 0
    chunk_count = db.execute(
        select(func.count(Chunk.id)).where(Chunk.knowledge_base_id == kb.id, Chunk.is_deleted.is_(False), Chunk.is_parent.is_(False))
    ).scalar() or 0
    latest_gen = db.execute(
        select(IndexGeneration)
        .where(IndexGeneration.knowledge_base_id == kb.id)
        .order_by(IndexGeneration.generation_number.desc())
    ).scalars().first()
    active_gen = db.get(IndexGeneration, kb.active_index_generation_id) if kb.active_index_generation_id else None
    vector_count = (active_gen.point_count if active_gen else (latest_gen.point_count if latest_gen else 0))

    emb_model = db.get(EmbeddingModel, kb.embedding_model_id) if kb.embedding_model_id else None
    vec_conn = db.get(VectorConnection, kb.vector_connection_id) if kb.vector_connection_id else None
    org = db.get(Organization, kb.organization_id) if kb.organization_id else None

    return {
        "id": kb.id,
        "name": kb.name,
        "slug": kb.slug,
        "description": kb.description,
        "organization_id": kb.organization_id,
        "organization_name": org.name if org else None,
        "category": kb.category,
        "template_key": kb.template_key,
        "language": kb.language,
        "status": kb.status,
        "pipeline_mode": kb.pipeline_mode,
        "approval_policy": kb.approval_policy,
        "required_approvals": kb.required_approvals,
        "allow_cloud_ai": kb.allow_cloud_ai,
        "parser_config": kb.parser_config_json,
        "ocr_config": kb.ocr_config_json,
        "normalization_config": kb.normalization_config_json,
        "chunking_config": kb.chunking_config_json,
        "embedding_model_id": kb.embedding_model_id,
        "embedding_model_name": emb_model.name if emb_model else None,
        "embedding_dimension": kb.embedding_dimension,
        "vector_connection_id": kb.vector_connection_id,
        "vector_connection_name": vec_conn.name if vec_conn else None,
        "vector_db_type": kb.vector_db_type,
        "collection_name": kb.collection_name,
        "active_publication_version": kb.active_publication_version,
        "active_index_generation_id": kb.active_index_generation_id,
        "stats": {
            "document_count": int(doc_count),
            "chunk_count": int(chunk_count),
            "vector_count": int(vector_count),
        },
        "created_at": kb.created_at.isoformat() if kb.created_at else None,
        "updated_at": kb.updated_at.isoformat() if kb.updated_at else None,
    }


@router.get("/templates")
def list_kb_templates(_auth: AuthContext = Depends(get_auth_context)) -> list[dict[str, Any]]:
    return KB_TEMPLATES


@router.get("")
def list_knowledge_bases(
    category: str | None = None,
    status_filter: str | None = None,
    q: str | None = None,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    stmt = select(KnowledgeBase).where(KnowledgeBase.is_deleted.is_(False))
    if category:
        stmt = stmt.where(KnowledgeBase.category == category)
    if status_filter:
        stmt = stmt.where(KnowledgeBase.status == status_filter)
    if q:
        stmt = stmt.where(KnowledgeBase.name.ilike(f"%{q}%"))
    kbs = db.execute(stmt.order_by(KnowledgeBase.created_at.desc())).scalars().all()
    return [_serialize_kb(db, kb) for kb in kbs if check_kb_permission(db, auth, kb.id, "read")]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_knowledge_base(
    payload: CreateKBRequest,
    auth: AuthContext = Depends(require_roles("administrator", "operator")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    tpl = get_template(payload.template_key)
    slug = _slugify(payload.name)
    collection_name = f"kb_{re.sub(r'[^a-z0-9_]+', '_', slug.lower())}"[:120]

    org_id = payload.organization_id
    if not org_id:
        default_org = db.execute(select(Organization).where(Organization.slug == "default-org")).scalar_one_or_none()
        org_id = default_org.id if default_org else None

    emb_model: EmbeddingModel | None = None
    if payload.embedding_model_id:
        emb_model = db.get(EmbeddingModel, payload.embedding_model_id)
    if not emb_model:
        emb_model = db.execute(select(EmbeddingModel).where(EmbeddingModel.is_default.is_(True))).scalar_one_or_none()
    if not emb_model:
        emb_model = db.execute(select(EmbeddingModel)).scalars().first()

    vec_conn: VectorConnection | None = None
    if payload.vector_connection_id:
        vec_conn = db.get(VectorConnection, payload.vector_connection_id)
    if not vec_conn:
        vec_conn = db.execute(select(VectorConnection).where(VectorConnection.is_default.is_(True))).scalar_one_or_none()

    kb = KnowledgeBase(
        organization_id=org_id,
        name=payload.name,
        slug=slug,
        description=payload.description or tpl["description"],
        category=payload.category or tpl["category"],
        template_key=tpl["key"],
        language=payload.language or tpl["default_language"],
        status="DRAFT",
        parser_config_json={**tpl["parser_config"], **(payload.parser_config or {})},
        ocr_config_json={**tpl["ocr_config"], **(payload.ocr_config or {})},
        normalization_config_json={**tpl["normalization_config"], **(payload.normalization_config or {})},
        chunking_config_json={**tpl["chunking_config"], **(payload.chunking_config or {})},
        pipeline_mode=payload.pipeline_mode or tpl["pipeline_mode"],
        approval_policy=payload.approval_policy or tpl["approval_policy"],
        required_approvals=payload.required_approvals,
        allow_cloud_ai=payload.allow_cloud_ai,
        embedding_model_id=emb_model.id if emb_model else None,
        embedding_dimension=emb_model.dimension if emb_model else 768,
        vector_connection_id=vec_conn.id if vec_conn else None,
        vector_db_type=vec_conn.adapter_type if vec_conn else "qdrant",
        collection_name=collection_name,
        created_by=auth.user.id if auth.user else None,
    )
    db.add(kb)
    db.flush()

    db.add(
        KnowledgeBaseVersion(
            knowledge_base_id=kb.id,
            version_number=1,
            config_snapshot_json={
                "template_key": kb.template_key,
                "parser_config": kb.parser_config_json,
                "ocr_config": kb.ocr_config_json,
                "chunking_config": kb.chunking_config_json,
            },
            change_summary="Initial KB creation",
            created_by=auth.user.id if auth.user else None,
        )
    )
    log_audit(
        db,
        action="kb.create",
        resource_type="knowledge_base",
        resource_id=kb.id,
        user_id=auth.user.id if auth.user else None,
        details={"name": kb.name, "template": kb.template_key},
    )
    db.commit()
    return _serialize_kb(db, kb)


@router.get("/{kb_id}")
def get_knowledge_base(
    kb_id: str,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    enforce_kb_permission(db, auth, kb_id, "read")
    kb = db.execute(select(KnowledgeBase).where(KnowledgeBase.id == kb_id, KnowledgeBase.is_deleted.is_(False))).scalar_one_or_none()
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    return _serialize_kb(db, kb)


@router.patch("/{kb_id}")
def update_knowledge_base(
    kb_id: str,
    payload: UpdateKBRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    enforce_kb_permission(db, auth, kb_id, "edit")
    kb = db.execute(select(KnowledgeBase).where(KnowledgeBase.id == kb_id, KnowledgeBase.is_deleted.is_(False))).scalar_one_or_none()
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found")

    if payload.name is not None:
        kb.name = payload.name
    if payload.description is not None:
        kb.description = payload.description
    if payload.category is not None:
        kb.category = payload.category
    if payload.language is not None:
        kb.language = payload.language
    if payload.pipeline_mode is not None:
        kb.pipeline_mode = payload.pipeline_mode
    if payload.approval_policy is not None:
        kb.approval_policy = payload.approval_policy
    if payload.required_approvals is not None:
        kb.required_approvals = payload.required_approvals
    if payload.allow_cloud_ai is not None and auth.is_admin:
        kb.allow_cloud_ai = payload.allow_cloud_ai
    if payload.embedding_model_id is not None:
        em = db.get(EmbeddingModel, payload.embedding_model_id)
        if not em:
            raise HTTPException(status_code=404, detail="Embedding model not found")
        kb.embedding_model_id = em.id
        kb.embedding_dimension = em.dimension
    if payload.vector_connection_id is not None:
        vc = db.get(VectorConnection, payload.vector_connection_id)
        if not vc:
            raise HTTPException(status_code=404, detail="Vector connection not found")
        if vc.adapter_type not in {"qdrant", "pgvector"}:
            raise HTTPException(status_code=400, detail=f"Koneksi vector '{vc.name}' ({vc.adapter_type}) masih berstatus PLANNED.")
        kb.vector_connection_id = vc.id
        kb.vector_db_type = vc.adapter_type
    if payload.parser_config is not None:
        kb.parser_config_json = {**(kb.parser_config_json or {}), **payload.parser_config}
    if payload.ocr_config is not None:
        kb.ocr_config_json = {**(kb.ocr_config_json or {}), **payload.ocr_config}
    if payload.normalization_config is not None:
        kb.normalization_config_json = {**(kb.normalization_config_json or {}), **payload.normalization_config}
    if payload.chunking_config is not None:
        kb.chunking_config_json = {**(kb.chunking_config_json or {}), **payload.chunking_config}
    if payload.status is not None:
        kb.status = payload.status

    max_ver = db.execute(
        select(func.max(KnowledgeBaseVersion.version_number)).where(KnowledgeBaseVersion.knowledge_base_id == kb.id)
    ).scalar() or 0
    db.add(
        KnowledgeBaseVersion(
            knowledge_base_id=kb.id,
            version_number=max_ver + 1,
            config_snapshot_json={
                "parser_config": kb.parser_config_json,
                "ocr_config": kb.ocr_config_json,
                "chunking_config": kb.chunking_config_json,
                "embedding_model_id": kb.embedding_model_id,
            },
            change_summary="Updated configuration",
            created_by=auth.user.id if auth.user else None,
        )
    )
    log_audit(
        db,
        action="kb.update",
        resource_type="knowledge_base",
        resource_id=kb.id,
        user_id=auth.user.id if auth.user else None,
    )
    db.commit()
    return _serialize_kb(db, kb)


@router.delete("/{kb_id}")
def delete_knowledge_base(
    kb_id: str,
    auth: AuthContext = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    kb = db.execute(select(KnowledgeBase).where(KnowledgeBase.id == kb_id, KnowledgeBase.is_deleted.is_(False))).scalar_one_or_none()
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    kb.is_deleted = True
    kb.deleted_at = utcnow()
    kb.status = "ARCHIVED"
    log_audit(db, action="kb.delete", resource_type="knowledge_base", resource_id=kb.id, user_id=auth.user.id if auth.user else None)
    db.commit()
    return {"deleted": True, "knowledge_base_id": kb_id}


@router.get("/{kb_id}/permissions")
def get_kb_permissions(
    kb_id: str,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    enforce_kb_permission(db, auth, kb_id, "read")
    rows = db.execute(select(KnowledgeBasePermission).where(KnowledgeBasePermission.knowledge_base_id == kb_id)).scalars().all()
    out = []
    for p in rows:
        user = db.get(User, p.user_id) if p.user_id else None
        role = db.get(Role, p.role_id) if p.role_id else None
        out.append({
            "id": p.id,
            "user_id": p.user_id,
            "user_email": user.email if user else None,
            "role_id": p.role_id,
            "role_name": role.name if role else None,
            "can_read": p.can_read,
            "can_upload": p.can_upload,
            "can_edit": p.can_edit,
            "can_review": p.can_review,
            "can_approve": p.can_approve,
            "can_publish": p.can_publish,
            "can_retrieve": p.can_retrieve,
            "can_manage": p.can_manage,
        })
    return out


@router.put("/{kb_id}/permissions")
def set_kb_permissions(
    kb_id: str,
    items: list[KBPermissionItem],
    auth: AuthContext = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    old = db.execute(select(KnowledgeBasePermission).where(KnowledgeBasePermission.knowledge_base_id == kb_id)).scalars().all()
    for row in old:
        db.delete(row)
    db.flush()
    for item in items:
        db.add(
            KnowledgeBasePermission(
                knowledge_base_id=kb_id,
                user_id=item.user_id,
                role_id=item.role_id,
                can_read=item.can_read,
                can_upload=item.can_upload,
                can_edit=item.can_edit,
                can_review=item.can_review,
                can_approve=item.can_approve,
                can_publish=item.can_publish,
                can_retrieve=item.can_retrieve,
                can_manage=item.can_manage,
            )
        )
    log_audit(db, action="kb.permissions.update", resource_type="knowledge_base", resource_id=kb_id, user_id=auth.user.id if auth.user else None)
    db.commit()
    return get_kb_permissions(kb_id, auth, db)


@router.get("/{kb_id}/publications")
def list_publications(
    kb_id: str,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    enforce_kb_permission(db, auth, kb_id, "read")
    pubs = db.execute(
        select(Publication).where(Publication.knowledge_base_id == kb_id).order_by(Publication.publication_version.desc())
    ).scalars().all()
    return [
        {
            "id": p.id,
            "publication_version": p.publication_version,
            "index_generation_id": p.index_generation_id,
            "status": p.status,
            "quality_gate_passed": p.quality_gate_passed,
            "document_count": p.document_count,
            "chunk_count": p.chunk_count,
            "vector_count": p.vector_count,
            "published_at": p.published_at.isoformat() if p.published_at else None,
            "notes": p.notes,
        }
        for p in pubs
    ]


@router.post("/{kb_id}/publish")
def publish_knowledge_base(
    kb_id: str,
    payload: PublishKBRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    enforce_kb_permission(db, auth, kb_id, "publish")
    kb = db.execute(select(KnowledgeBase).where(KnowledgeBase.id == kb_id, KnowledgeBase.is_deleted.is_(False))).scalar_one_or_none()
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found")

    # Find latest staging or active index generation
    gen = db.execute(
        select(IndexGeneration)
        .where(IndexGeneration.knowledge_base_id == kb.id)
        .order_by(IndexGeneration.generation_number.desc())
    ).scalars().first()
    if not gen or gen.point_count <= 0:
        raise HTTPException(status_code=400, detail="Belum ada vector yang terindeks pada Qdrant untuk dipublikasikan.")

    # Evaluate Quality Gate
    qreport = evaluate_kb_quality(db, kb)
    if not qreport.gate_passed and not (payload.bypass_quality_gate and auth.is_admin):
        raise HTTPException(
            status_code=400,
            detail={
                "message": "Quality Gate belum terpenuhi sebelum publikasi.",
                "overall_score": qreport.overall_score,
                "issues": qreport.issues_json,
            },
        )

    # Check approval policy if multi-reviewer/reviewer required and user is not approving directly
    if kb.approval_policy == "multiple_reviewer":
        approved_cnt = db.execute(
            select(func.count(Approval.id)).where(
                Approval.knowledge_base_id == kb.id,
                Approval.decision == "approved",
            )
        ).scalar() or 0
        if approved_cnt < kb.required_approvals and not auth.is_admin:
            raise HTTPException(
                status_code=400,
                detail=f"Membutuhkan minimal {kb.required_approvals} persetujuan reviewer sebelum publikasi (saat ini: {approved_cnt}).",
            )

    # Supersede previous active generation & switch active pointer / Qdrant alias
    prev_gens = db.execute(
        select(IndexGeneration).where(
            IndexGeneration.knowledge_base_id == kb.id,
            IndexGeneration.status == "active",
            IndexGeneration.id != gen.id,
        )
    ).scalars().all()
    for pg in prev_gens:
        pg.status = "superseded"

    gen.status = "active"
    alias_info: dict[str, Any] = {}
    conn = resolve_kb_vector_connection(db, kb)
    adapter = get_vector_adapter(conn)
    if isinstance(adapter, QdrantAdapter):
        alias_info = adapter.switch_alias(kb.collection_name, gen.collection_name)

    next_pub_ver = kb.active_publication_version + 1
    kb.active_publication_version = next_pub_ver
    kb.active_index_generation_id = gen.id
    kb.status = "PUBLISHED"

    # Update indexed documents to PUBLISHED
    docs = db.execute(
        select(Document).where(
            Document.knowledge_base_id == kb.id,
            Document.is_deleted.is_(False),
            Document.status.in_(["INDEXED", "VALIDATING_RETRIEVAL", "READY_FOR_APPROVAL"]),
        )
    ).scalars().all()
    for d in docs:
        d.status = "PUBLISHED"

    doc_count = db.execute(
        select(func.count(Document.id)).where(Document.knowledge_base_id == kb.id, Document.is_deleted.is_(False))
    ).scalar() or 0
    chunk_count = db.execute(
        select(func.count(Chunk.id)).where(Chunk.knowledge_base_id == kb.id, Chunk.is_deleted.is_(False), Chunk.is_parent.is_(False))
    ).scalar() or 0

    pub = Publication(
        knowledge_base_id=kb.id,
        publication_version=next_pub_ver,
        index_generation_id=gen.id,
        status="published",
        quality_gate_passed=qreport.gate_passed,
        document_count=int(doc_count),
        chunk_count=int(chunk_count),
        vector_count=gen.point_count,
        published_by=auth.user.id if auth.user else None,
        published_at=utcnow(),
        notes=payload.notes or f"Publikasi versi {next_pub_ver}",
        snapshot_meta_json={"alias_info": alias_info, "quality_score": qreport.overall_score},
    )
    db.add(pub)
    log_audit(
        db,
        action="kb.publish",
        resource_type="knowledge_base",
        resource_id=kb.id,
        user_id=auth.user.id if auth.user else None,
        details={"publication_version": next_pub_ver, "generation_id": gen.id},
    )
    db.commit()
    webhook_deliveries = dispatch_webhook_event(
        db,
        event_type="kb.published",
        knowledge_base_id=kb.id,
        payload={
            "knowledge_base_id": kb.id,
            "knowledge_base_name": kb.name,
            "publication_version": next_pub_ver,
            "collection_name": gen.collection_name,
            "vector_count": gen.point_count,
        },
    )
    return {
        "knowledge_base_id": kb.id,
        "publication_version": next_pub_ver,
        "index_generation_id": gen.id,
        "collection_name": gen.collection_name,
        "quality_score": qreport.overall_score,
        "status": "PUBLISHED",
        "alias_info": alias_info,
        "webhook_deliveries": webhook_deliveries,
    }


@router.post("/{kb_id}/rollback")
def rollback_knowledge_base(
    kb_id: str,
    payload: RollbackKBRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    enforce_kb_permission(db, auth, kb_id, "publish")
    kb = db.execute(select(KnowledgeBase).where(KnowledgeBase.id == kb_id, KnowledgeBase.is_deleted.is_(False))).scalar_one_or_none()
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found")

    if payload.target_publication_version is not None:
        target_pub = db.execute(
            select(Publication).where(
                Publication.knowledge_base_id == kb.id,
                Publication.publication_version == payload.target_publication_version,
            )
        ).scalar_one_or_none()
    else:
        target_pub = db.execute(
            select(Publication)
            .where(
                Publication.knowledge_base_id == kb.id,
                Publication.publication_version < kb.active_publication_version,
            )
            .order_by(Publication.publication_version.desc())
        ).scalars().first()

    if not target_pub or not target_pub.index_generation_id:
        raise HTTPException(status_code=404, detail="Versi publikasi sebelumnya untuk rollback tidak ditemukan.")

    target_gen = db.get(IndexGeneration, target_pub.index_generation_id)
    if not target_gen:
        raise HTTPException(status_code=404, detail="Index generation target rollback tidak ditemukan.")

    # Mark current active generation as rolled_back & reactivate target_gen
    if kb.active_index_generation_id and kb.active_index_generation_id != target_gen.id:
        cur_gen = db.get(IndexGeneration, kb.active_index_generation_id)
        if cur_gen:
            cur_gen.status = "rolled_back"

    target_gen.status = "active"
    kb.active_index_generation_id = target_gen.id
    kb.active_publication_version = target_pub.publication_version

    conn = resolve_kb_vector_connection(db, kb)
    adapter = get_vector_adapter(conn)
    if isinstance(adapter, QdrantAdapter):
        adapter.switch_alias(kb.collection_name, target_gen.collection_name)

    log_audit(
        db,
        action="kb.rollback",
        resource_type="knowledge_base",
        resource_id=kb.id,
        user_id=auth.user.id if auth.user else None,
        details={"rolled_back_to_version": target_pub.publication_version, "notes": payload.notes},
    )
    db.commit()
    webhook_deliveries = dispatch_webhook_event(
        db,
        event_type="kb.rolled_back",
        knowledge_base_id=kb.id,
        payload={
            "knowledge_base_id": kb.id,
            "knowledge_base_name": kb.name,
            "active_publication_version": kb.active_publication_version,
            "collection_name": target_gen.collection_name,
        },
    )
    return {
        "knowledge_base_id": kb.id,
        "active_publication_version": kb.active_publication_version,
        "active_index_generation_id": target_gen.id,
        "collection_name": target_gen.collection_name,
        "status": "ROLLED_BACK",
        "webhook_deliveries": webhook_deliveries,
    }
