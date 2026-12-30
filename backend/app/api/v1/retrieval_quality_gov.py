"""Retrieval API & Playground, Data Quality & Evaluation, Approvals, API Keys, Audit, Settings, Backup & System Health."""

from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.adapters.ocr import list_ocr_engines_status
from app.adapters.parsers import docling_available, libreoffice_available
from app.adapters.storage import get_storage_adapter
from app.adapters.vectordb import get_vector_adapter
from app.api.v1.jobs import _system_telemetry
from app.core.config import get_settings
from app.core.database import get_db
from app.core.permissions import (
    AuthContext,
    enforce_kb_permission,
    get_auth_context,
    log_audit,
    require_roles,
)
from app.core.security import generate_api_key, utcnow
from app.models.chunks import Chunk
from app.models.documents import Document
from app.models.governance import (
    ApiKey,
    Approval,
    AuditLog,
    EvaluationDataset,
    EvaluationQuery,
    EvaluationResult,
    KBGlossaryTerm,
    RelevanceJudgment,
    RetrievalFeedback,
    SystemSetting,
)
from app.models.knowledge_base import KnowledgeBase
from app.models.pipeline import ProcessingJob
from app.models.vectors import EmbeddingModel, IndexGeneration, VectorConnection
from app.services.backup import create_backup, list_backups, restore_backup, verify_backup
from app.services.quality import evaluate_kb_quality, run_retrieval_evaluation
from app.services.retrieval import execute_retrieval, get_retrieval_analytics

router = APIRouter(tags=["Retrieval, Quality, Governance & System"])


# -------------------- RETRIEVAL API & PLAYGROUND --------------------


class RetrievalRequest(BaseModel):
    knowledge_base_id: str
    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=10, ge=1, le=50)
    search_type: str = Field(default="hybrid", pattern="^(dense|bm25|lexical|hybrid)$")
    scope: str = Field(default="published", pattern="^(published|staging)$")
    similarity_threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    filters: dict[str, Any] | None = None
    use_reranker: bool = False
    reranker_model: str = "lexical_overlap_v1"
    include_parent_context: bool = False
    use_glossary_expansion: bool = True
    use_mmr: bool = False
    mmr_lambda: float = Field(default=0.7, ge=0.1, le=1.0)
    expand_neighbors: int = Field(default=0, ge=0, le=3)
    expand_references: bool = False
    only_active_effective: bool = False
    as_of_date: date | None = None
    recency_boost: bool = False


class RetrievalFeedbackRequest(BaseModel):
    knowledge_base_id: str
    query_log_id: str | None = None
    chunk_id: str | None = None
    query_text: str = ""
    rating: str = Field(pattern="^(relevant|irrelevant)$")
    comment: str | None = None


class CreateGlossaryRequest(BaseModel):
    knowledge_base_id: str | None = None
    term: str = Field(min_length=1, max_length=120)
    expansions: list[str] = Field(min_length=1)
    category: str | None = None


class CompareRetrievalRequest(BaseModel):
    knowledge_base_id: str
    query: str = Field(min_length=1)
    top_k: int = Field(default=5, ge=1, le=20)
    scope: str = "staging"
    filters: dict[str, Any] | None = None
    left_search_type: str = "dense"
    left_reranker: bool = False
    right_search_type: str = "hybrid"
    right_reranker: bool = True


@router.post("/retrieval/search")
def retrieval_search(
    payload: RetrievalRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return execute_retrieval(
        db,
        auth=auth,
        knowledge_base_id=payload.knowledge_base_id,
        query=payload.query,
        top_k=payload.top_k,
        search_type=payload.search_type,
        scope=payload.scope,
        similarity_threshold=payload.similarity_threshold,
        filters=payload.filters,
        use_reranker=payload.use_reranker,
        reranker_model=payload.reranker_model,
        include_parent_context=payload.include_parent_context,
        use_glossary_expansion=payload.use_glossary_expansion,
        use_mmr=payload.use_mmr,
        mmr_lambda=payload.mmr_lambda,
        expand_neighbors=payload.expand_neighbors,
        expand_references=payload.expand_references,
        only_active_effective=payload.only_active_effective,
        as_of_date=payload.as_of_date,
        recency_boost=payload.recency_boost,
    )


@router.post("/retrieval/hybrid")
def retrieval_hybrid(
    payload: RetrievalRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return execute_retrieval(
        db,
        auth=auth,
        knowledge_base_id=payload.knowledge_base_id,
        query=payload.query,
        top_k=payload.top_k,
        search_type="hybrid",
        scope=payload.scope,
        similarity_threshold=payload.similarity_threshold,
        filters=payload.filters,
        use_reranker=payload.use_reranker,
        reranker_model=payload.reranker_model,
        include_parent_context=payload.include_parent_context,
        use_glossary_expansion=payload.use_glossary_expansion,
        use_mmr=payload.use_mmr,
        mmr_lambda=payload.mmr_lambda,
        expand_neighbors=payload.expand_neighbors,
        expand_references=payload.expand_references,
        only_active_effective=payload.only_active_effective,
        as_of_date=payload.as_of_date,
        recency_boost=payload.recency_boost,
    )


@router.post("/retrieval/feedback", status_code=status.HTTP_201_CREATED)
def submit_retrieval_feedback(
    payload: RetrievalFeedbackRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Record relevance feedback from external RAG apps (via X-API-Key) or Playground."""
    enforce_kb_permission(db, auth, payload.knowledge_base_id, "retrieve")
    fb = RetrievalFeedback(
        knowledge_base_id=payload.knowledge_base_id,
        query_log_id=payload.query_log_id,
        chunk_id=payload.chunk_id,
        query_text=payload.query_text,
        rating=payload.rating,
        comment=payload.comment,
        submitted_by=auth.principal_id,
    )
    db.add(fb)
    db.commit()
    return {"id": fb.id, "rating": fb.rating, "recorded": True}


@router.get("/quality/knowledge-bases/{kb_id}/analytics")
def get_kb_retrieval_analytics(
    kb_id: str,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    enforce_kb_permission(db, auth, kb_id, "read")
    return get_retrieval_analytics(db, kb_id)


@router.get("/glossary")
def list_glossary_terms(
    knowledge_base_id: str | None = None,
    _auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    stmt = select(KBGlossaryTerm).where(KBGlossaryTerm.is_active.is_(True))
    if knowledge_base_id:
        stmt = stmt.where(
            (KBGlossaryTerm.knowledge_base_id == knowledge_base_id)
            | (KBGlossaryTerm.knowledge_base_id.is_(None))
        )
    rows = db.execute(stmt.order_by(KBGlossaryTerm.term.asc())).scalars().all()
    return [
        {
            "id": r.id,
            "knowledge_base_id": r.knowledge_base_id,
            "term": r.term,
            "expansions": r.expansions_json,
            "category": r.category,
        }
        for r in rows
    ]


@router.post("/glossary", status_code=status.HTTP_201_CREATED)
def create_glossary_term(
    payload: CreateGlossaryRequest,
    auth: AuthContext = Depends(require_roles("administrator", "operator")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    row = KBGlossaryTerm(
        knowledge_base_id=payload.knowledge_base_id,
        term=payload.term.strip().lower(),
        expansions_json=[e.strip() for e in payload.expansions if e.strip()],
        category=payload.category,
        is_active=True,
    )
    db.add(row)
    db.commit()
    return {"id": row.id, "term": row.term, "expansions": row.expansions_json, "category": row.category}


@router.delete("/glossary/{term_id}")
def delete_glossary_term(
    term_id: str,
    _auth: AuthContext = Depends(require_roles("administrator", "operator")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    row = db.get(KBGlossaryTerm, term_id)
    if not row:
        raise HTTPException(status_code=404, detail="Glossary term not found")
    db.delete(row)
    db.commit()
    return {"deleted": True, "id": term_id}


@router.post("/retrieval/compare")
def retrieval_compare(
    payload: CompareRetrievalRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    left = execute_retrieval(
        db,
        auth=auth,
        knowledge_base_id=payload.knowledge_base_id,
        query=payload.query,
        top_k=payload.top_k,
        search_type=payload.left_search_type,
        scope=payload.scope,
        filters=payload.filters,
        use_reranker=payload.left_reranker,
    )
    right = execute_retrieval(
        db,
        auth=auth,
        knowledge_base_id=payload.knowledge_base_id,
        query=payload.query,
        top_k=payload.top_k,
        search_type=payload.right_search_type,
        scope=payload.scope,
        filters=payload.filters,
        use_reranker=payload.right_reranker,
    )
    return {
        "score_comparability_notice": (
            "Catatan: Skor mentah dari metode berbeda (mis. cosine similarity dense, BM25, RRF hybrid, dan reranker) "
            "memiliki skala matematis yang berbeda dan tidak dapat dibandingkan secara langsung secara numerik. "
            "Bandingkan berdasarkan urutan ranking dan relevansi konten sumber."
        ),
        "left": left,
        "right": right,
    }


# -------------------- DATA QUALITY & EVALUATION --------------------


class CreateDatasetRequest(BaseModel):
    knowledge_base_id: str
    name: str = Field(min_length=2, max_length=200)
    description: str | None = None


class AddEvalQueryRequest(BaseModel):
    query_text: str = Field(min_length=2)
    filters: dict[str, Any] = Field(default_factory=dict)
    expected_document_id: str | None = None
    expected_chunk_id: str | None = None
    expected_section: str | None = None
    relevance_grade: int = Field(default=2, ge=1, le=3)


class RunEvalRequest(BaseModel):
    search_type: str = "hybrid"
    top_k: int = Field(default=5, ge=1, le=20)
    scope: str = "staging"


@router.get("/quality/knowledge-bases/{kb_id}")
def get_kb_quality_dashboard(
    kb_id: str,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    enforce_kb_permission(db, auth, kb_id, "read")
    kb = db.execute(select(KnowledgeBase).where(KnowledgeBase.id == kb_id, KnowledgeBase.is_deleted.is_(False))).scalar_one_or_none()
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    report = evaluate_kb_quality(db, kb)
    latest_eval = db.execute(
        select(EvaluationResult).where(EvaluationResult.knowledge_base_id == kb.id).order_by(EvaluationResult.created_at.desc())
    ).scalars().first()
    return {
        "knowledge_base_id": kb.id,
        "knowledge_base_name": kb.name,
        "quality_report": {
            "id": report.id,
            "document_score": report.document_score,
            "metadata_score": report.metadata_score,
            "chunk_score": report.chunk_score,
            "vector_score": report.vector_score,
            "overall_score": report.overall_score,
            "gate_passed": report.gate_passed,
            "formula": report.formula_json,
            "thresholds": report.thresholds_json,
            "checks": report.checks_json,
            "issues": report.issues_json,
            "evaluated_at": report.created_at.isoformat() if report.created_at else None,
        },
        "retrieval_evaluation": {
            "status": latest_eval.status if latest_eval else "NOT_EVALUATED",
            "query_count": latest_eval.query_count if latest_eval else 0,
            "search_type": latest_eval.search_type if latest_eval else None,
            "top_k": latest_eval.top_k if latest_eval else None,
            "precision_at_k": latest_eval.precision_at_k if latest_eval else None,
            "recall_at_k": latest_eval.recall_at_k if latest_eval else None,
            "hit_rate_at_k": latest_eval.hit_rate_at_k if latest_eval else None,
            "mrr": latest_eval.mrr if latest_eval else None,
            "ndcg": latest_eval.ndcg if latest_eval else None,
            "avg_latency_ms": latest_eval.avg_latency_ms if latest_eval else None,
        },
    }


@router.post("/quality/knowledge-bases/{kb_id}/evaluate-quality")
def trigger_kb_quality_eval(
    kb_id: str,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return get_kb_quality_dashboard(kb_id, auth, db)


@router.get("/quality/datasets")
def list_eval_datasets(
    knowledge_base_id: str | None = None,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    stmt = select(EvaluationDataset)
    if knowledge_base_id:
        enforce_kb_permission(db, auth, knowledge_base_id, "read")
        stmt = stmt.where(EvaluationDataset.knowledge_base_id == knowledge_base_id)
    datasets = db.execute(stmt.order_by(EvaluationDataset.created_at.desc())).scalars().all()
    out = []
    for ds in datasets:
        q_cnt = db.execute(select(func.count(EvaluationQuery.id)).where(EvaluationQuery.dataset_id == ds.id)).scalar() or 0
        latest = db.execute(
            select(EvaluationResult).where(EvaluationResult.dataset_id == ds.id).order_by(EvaluationResult.created_at.desc())
        ).scalars().first()
        out.append({
            "id": ds.id,
            "knowledge_base_id": ds.knowledge_base_id,
            "name": ds.name,
            "description": ds.description,
            "query_count": int(q_cnt),
            "latest_result": {
                "status": latest.status,
                "precision_at_k": latest.precision_at_k,
                "recall_at_k": latest.recall_at_k,
                "hit_rate_at_k": latest.hit_rate_at_k,
                "mrr": latest.mrr,
                "ndcg": latest.ndcg,
                "avg_latency_ms": latest.avg_latency_ms,
            }
            if latest
            else {"status": "NOT_EVALUATED"},
        })
    return out


@router.post("/quality/datasets", status_code=status.HTTP_201_CREATED)
def create_eval_dataset(
    payload: CreateDatasetRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    enforce_kb_permission(db, auth, payload.knowledge_base_id, "edit")
    ds = EvaluationDataset(
        knowledge_base_id=payload.knowledge_base_id,
        name=payload.name,
        description=payload.description,
        created_by=auth.user.id if auth.user else None,
    )
    db.add(ds)
    db.commit()
    return {"id": ds.id, "knowledge_base_id": ds.knowledge_base_id, "name": ds.name}


@router.post("/quality/datasets/{dataset_id}/queries", status_code=status.HTTP_201_CREATED)
def add_eval_query(
    dataset_id: str,
    payload: AddEvalQueryRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ds = db.get(EvaluationDataset, dataset_id)
    if not ds:
        raise HTTPException(status_code=404, detail="Evaluation dataset not found")
    enforce_kb_permission(db, auth, ds.knowledge_base_id, "edit")
    q = EvaluationQuery(dataset_id=ds.id, query_text=payload.query_text, filters_json=payload.filters)
    db.add(q)
    db.flush()
    if payload.expected_document_id or payload.expected_chunk_id or payload.expected_section:
        db.add(
            RelevanceJudgment(
                query_id=q.id,
                expected_document_id=payload.expected_document_id,
                expected_chunk_id=payload.expected_chunk_id,
                expected_section=payload.expected_section,
                relevance_grade=payload.relevance_grade,
            )
        )
    db.commit()
    return {"query_id": q.id, "dataset_id": ds.id, "query_text": q.query_text}


@router.post("/quality/datasets/{dataset_id}/run")
def run_eval_dataset_endpoint(
    dataset_id: str,
    payload: RunEvalRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ds = db.get(EvaluationDataset, dataset_id)
    if not ds:
        raise HTTPException(status_code=404, detail="Evaluation dataset not found")
    enforce_kb_permission(db, auth, ds.knowledge_base_id, "read")
    res = run_retrieval_evaluation(
        db, auth=auth, dataset=ds, search_type=payload.search_type, top_k=payload.top_k, scope=payload.scope
    )
    return {
        "id": res.id,
        "dataset_id": res.dataset_id,
        "status": res.status,
        "query_count": res.query_count,
        "precision_at_k": res.precision_at_k,
        "recall_at_k": res.recall_at_k,
        "hit_rate_at_k": res.hit_rate_at_k,
        "mrr": res.mrr,
        "ndcg": res.ndcg,
        "avg_latency_ms": res.avg_latency_ms,
        "per_query_results": res.per_query_results_json,
    }


# -------------------- APPROVALS --------------------


class CreateApprovalRequest(BaseModel):
    knowledge_base_id: str
    target_type: str = "knowledge_base"
    target_id: str
    notes: str | None = None


class DecideApprovalRequest(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")
    notes: str | None = None


@router.get("/approvals")
def list_approvals(
    knowledge_base_id: str | None = None,
    decision: str | None = None,
    _auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    stmt = select(Approval)
    if knowledge_base_id:
        stmt = stmt.where(Approval.knowledge_base_id == knowledge_base_id)
    if decision:
        stmt = stmt.where(Approval.decision == decision)
    rows = db.execute(stmt.order_by(Approval.created_at.desc())).scalars().all()
    return [
        {
            "id": a.id,
            "knowledge_base_id": a.knowledge_base_id,
            "target_type": a.target_type,
            "target_id": a.target_id,
            "policy": a.policy,
            "decision": a.decision,
            "notes": a.notes,
            "requested_by": a.requested_by,
            "decided_by": a.decided_by,
            "decided_at": a.decided_at.isoformat() if a.decided_at else None,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        }
        for a in rows
    ]


@router.post("/approvals", status_code=status.HTTP_201_CREATED)
def request_approval(
    payload: CreateApprovalRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    enforce_kb_permission(db, auth, payload.knowledge_base_id, "read")
    kb = db.get(KnowledgeBase, payload.knowledge_base_id)
    row = Approval(
        knowledge_base_id=payload.knowledge_base_id,
        target_type=payload.target_type,
        target_id=payload.target_id,
        policy=kb.approval_policy if kb else "reviewer",
        decision="pending",
        requested_by=auth.user.id if auth.user else None,
        notes=payload.notes,
    )
    db.add(row)
    db.commit()
    return {"id": row.id, "decision": row.decision}


@router.post("/approvals/{approval_id}/decide")
def decide_approval(
    approval_id: str,
    payload: DecideApprovalRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    row = db.get(Approval, approval_id)
    if not row:
        raise HTTPException(status_code=404, detail="Approval request not found")
    enforce_kb_permission(db, auth, row.knowledge_base_id, "approve")
    row.decision = payload.decision
    row.notes = payload.notes
    row.decided_by = auth.user.id if auth.user else None
    row.decided_at = utcnow()
    log_audit(db, action=f"approval.{payload.decision}", resource_type="approval", resource_id=row.id, user_id=auth.user.id if auth.user else None)
    db.commit()
    return {"id": row.id, "decision": row.decision, "decided_at": row.decided_at.isoformat()}


# -------------------- API KEYS --------------------


class CreateApiKeyRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    scopes: list[str] = Field(default_factory=lambda: ["retrieval:read", "kb:read"])
    allowed_kb_ids: list[str] | None = None
    rate_limit_per_minute: int = Field(default=60, ge=5, le=1000)
    expires_in_days: int | None = Field(default=None, ge=1, le=3650)


@router.get("/api-keys")
def list_api_keys(
    _auth: AuthContext = Depends(require_roles("administrator", "developer")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = db.execute(select(ApiKey).where(ApiKey.is_deleted.is_(False)).order_by(ApiKey.created_at.desc())).scalars().all()
    return [
        {
            "id": k.id,
            "name": k.name,
            "key_prefix": k.key_prefix,
            "scopes": k.scopes_json,
            "allowed_kb_ids": k.allowed_kb_ids_json,
            "rate_limit_per_minute": k.rate_limit_per_minute,
            "is_active": k.is_active,
            "expires_at": k.expires_at.isoformat() if k.expires_at else None,
            "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None,
            "created_at": k.created_at.isoformat() if k.created_at else None,
        }
        for k in rows
    ]


@router.post("/api-keys", status_code=status.HTTP_201_CREATED)
def create_api_key(
    payload: CreateApiKeyRequest,
    auth: AuthContext = Depends(require_roles("administrator", "developer")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    raw_key, prefix, key_hash = generate_api_key()
    expires_at = utcnow() + timedelta(days=payload.expires_in_days) if payload.expires_in_days else None
    row = ApiKey(
        name=payload.name,
        key_prefix=prefix,
        key_hash=key_hash,
        scopes_json=payload.scopes,
        allowed_kb_ids_json=payload.allowed_kb_ids,
        rate_limit_per_minute=payload.rate_limit_per_minute,
        expires_at=expires_at,
        created_by=auth.user.id if auth.user else None,
    )
    db.add(row)
    log_audit(db, action="apikey.create", resource_type="api_key", resource_id=row.id, user_id=auth.user.id if auth.user else None, details={"name": row.name})
    db.commit()
    return {
        "id": row.id,
        "name": row.name,
        "key_prefix": prefix,
        "api_key": raw_key,  # Returned ONCE at creation time
        "scopes": row.scopes_json,
        "allowed_kb_ids": row.allowed_kb_ids_json,
        "notice": "Simpan API key ini sekarang. Key tidak disimpan dalam plain text dan tidak dapat ditampilkan kembali.",
    }


@router.delete("/api-keys/{key_id}")
def revoke_api_key(
    key_id: str,
    auth: AuthContext = Depends(require_roles("administrator", "developer")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    row = db.get(ApiKey, key_id)
    if not row or row.is_deleted:
        raise HTTPException(status_code=404, detail="API key not found")
    row.is_active = False
    row.is_deleted = True
    row.deleted_at = utcnow()
    log_audit(db, action="apikey.revoke", resource_type="api_key", resource_id=row.id, user_id=auth.user.id if auth.user else None)
    db.commit()
    return {"revoked": True, "id": key_id}


# -------------------- AUDIT LOGS, SETTINGS & BACKUPS --------------------


@router.get("/audit-logs")
def list_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    action: str | None = None,
    _auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action.ilike(f"%{action}%"))
    rows = db.execute(stmt.order_by(AuditLog.created_at.desc()).limit(limit)).scalars().all()
    return [
        {
            "id": r.id,
            "user_id": r.user_id,
            "action": r.action,
            "resource_type": r.resource_type,
            "resource_id": r.resource_id,
            "ip_address": r.ip_address,
            "details": r.details_json,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.get("/settings")
def get_system_settings(
    _auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = db.execute(select(SystemSetting).order_by(SystemSetting.key.asc())).scalars().all()
    return [
        {"key": r.key, "value": r.value_json, "description": r.description, "is_secret": r.is_secret}
        for r in rows
        if not r.is_secret
    ]


@router.put("/settings")
def update_system_settings(
    updates: dict[str, Any],
    auth: AuthContext = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    for k, v in updates.items():
        row = db.execute(select(SystemSetting).where(SystemSetting.key == k)).scalar_one_or_none()
        if row:
            row.value_json = v
        else:
            db.add(SystemSetting(key=k, value_json=v))
    log_audit(db, action="settings.update", resource_type="system_settings", user_id=auth.user.id if auth.user else None, details={"keys": list(updates.keys())})
    db.commit()
    return {"updated": list(updates.keys())}


@router.get("/backups")
def get_backups(_auth: AuthContext = Depends(require_roles("administrator"))) -> list[dict[str, Any]]:
    return list_backups()


@router.post("/backups", status_code=status.HTTP_201_CREATED)
def trigger_backup(
    label: str = "manual",
    auth: AuthContext = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    manifest = create_backup(db, label=label)
    log_audit(db, action="backup.create", resource_type="backup", resource_id=manifest["backup_id"], user_id=auth.user.id if auth.user else None)
    db.commit()
    return manifest


@router.post("/backups/{backup_id}/verify")
def verify_backup_endpoint(backup_id: str, _auth: AuthContext = Depends(require_roles("administrator"))) -> dict[str, Any]:
    try:
        return verify_backup(backup_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/backups/{backup_id}/restore")
def restore_backup_endpoint(
    backup_id: str,
    auth: AuthContext = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        res = restore_backup(backup_id)
        log_audit(db, action="backup.restore", resource_type="backup", resource_id=backup_id, user_id=auth.user.id if auth.user else None)
        db.commit()
        return res
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# -------------------- SYSTEM HEALTH & STATS --------------------


@router.get("/system/health")
def system_health(db: Session = Depends(get_db)) -> dict[str, Any]:
    settings = get_settings()
    db_ok = True
    try:
        db.execute(select(func.count(KnowledgeBase.id))).scalar()
    except Exception:
        db_ok = False

    storage_health = get_storage_adapter().health_check()
    conn = db.execute(select(VectorConnection).where(VectorConnection.is_default.is_(True))).scalar_one_or_none()
    qdrant_health = get_vector_adapter(conn).health_check()

    return {
        "status": "healthy" if (db_ok and qdrant_health.get("ok")) else "degraded",
        "app_name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "offline_mode": settings.OFFLINE_MODE,
        "cloud_ai_enabled": settings.CLOUD_AI_ENABLED,
        "services": {
            "database": {"ok": db_ok, "dialect": settings.DATABASE_URL.split(":", 1)[0]},
            "storage": storage_health,
            "vector_db": qdrant_health,
            "ocr_engines": list_ocr_engines_status(),
            "libreoffice_converter": libreoffice_available(),
            "docling_parser": docling_available(),
        },
        "telemetry": _system_telemetry(),
    }


@router.get("/system/stats")
def system_stats(
    _auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    kb_total = db.execute(select(func.count(KnowledgeBase.id)).where(KnowledgeBase.is_deleted.is_(False))).scalar() or 0
    kb_published = db.execute(
        select(func.count(KnowledgeBase.id)).where(KnowledgeBase.is_deleted.is_(False), KnowledgeBase.status == "PUBLISHED")
    ).scalar() or 0
    doc_total = db.execute(select(func.count(Document.id)).where(Document.is_deleted.is_(False))).scalar() or 0
    doc_review = db.execute(
        select(func.count(Document.id)).where(Document.is_deleted.is_(False), Document.status == "REVIEW_REQUIRED")
    ).scalar() or 0
    chunk_total = db.execute(
        select(func.count(Chunk.id)).where(Chunk.is_deleted.is_(False), Chunk.is_parent.is_(False))
    ).scalar() or 0
    stale_chunks = db.execute(
        select(func.count(Chunk.id)).where(Chunk.is_deleted.is_(False), Chunk.is_stale.is_(True))
    ).scalar() or 0
    gens = db.execute(select(IndexGeneration).where(IndexGeneration.status.in_(["active", "staging"]))).scalars().all()
    vector_total = sum(g.point_count for g in gens)
    active_jobs = db.execute(
        select(func.count(ProcessingJob.id)).where(ProcessingJob.status.in_(["QUEUED", "PROCESSING"]))
    ).scalar() or 0
    failed_jobs = db.execute(
        select(func.count(ProcessingJob.id)).where(ProcessingJob.status == "FAILED")
    ).scalar() or 0
    pending_approvals = db.execute(
        select(func.count(Approval.id)).where(Approval.decision == "pending")
    ).scalar() or 0
    emb_models = db.execute(select(func.count(EmbeddingModel.id)).where(EmbeddingModel.is_active.is_(True))).scalar() or 0

    return {
        "knowledge_bases_total": int(kb_total),
        "knowledge_bases_published": int(kb_published),
        "documents_total": int(doc_total),
        "documents_needing_review": int(doc_review),
        "chunks_total": int(chunk_total),
        "chunks_stale": int(stale_chunks),
        "vectors_total": int(vector_total),
        "active_jobs": int(active_jobs),
        "failed_jobs": int(failed_jobs),
        "pending_approvals": int(pending_approvals),
        "active_embedding_models": int(emb_models),
    }
