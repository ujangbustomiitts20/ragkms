"""Data Quality Management (4 Pillars + Quality Gate) & Real IR Metrics Evaluation Engine.

Rule: NEVER fabricate retrieval evaluation metrics. If no evaluation queries / relevance
judgments exist, return explicit status = 'NOT_EVALUATED' and null metric values.
"""

import math
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import AuthContext
from app.models.chunks import Chunk
from app.models.documents import Document, DocumentMetadata, DocumentPage, DocumentVersion
from app.models.governance import (
    EvaluationDataset,
    EvaluationQuery,
    EvaluationResult,
    QualityReport,
    RelevanceJudgment,
    SystemSetting,
)
from app.models.knowledge_base import KnowledgeBase
from app.models.vectors import IndexGeneration, VectorPointMapping
from app.services.retrieval import execute_retrieval


def _get_threshold(db: Session, key: str, default: float) -> float:
    row = db.execute(select(SystemSetting).where(SystemSetting.key == key)).scalar_one_or_none()
    if row and isinstance(row.value_json, int | float):
        return float(row.value_json)
    return default


def evaluate_kb_quality(db: Session, kb: KnowledgeBase) -> QualityReport:
    """
    Compute transparent, deterministic 4-pillar quality scores (0-100):
    Overall = 0.25*Document + 0.20*Metadata + 0.30*Chunk + 0.25*Vector
    """
    min_overall = _get_threshold(db, "quality_gate_min_overall", 70.0)
    min_doc = _get_threshold(db, "quality_gate_min_document", 60.0)
    min_chunk = _get_threshold(db, "quality_gate_min_chunk", 60.0)
    min_vec = _get_threshold(db, "quality_gate_min_vector", 80.0)

    docs = db.execute(
        select(Document).where(
            Document.knowledge_base_id == kb.id,
            Document.is_deleted.is_(False),
            Document.status != "ARCHIVED",
        )
    ).scalars().all()

    issues: list[dict[str, Any]] = []
    version_ids = [d.current_version_id for d in docs if d.current_version_id]
    versions = (
        db.execute(select(DocumentVersion).where(DocumentVersion.id.in_(version_ids))).scalars().all()
        if version_ids
        else []
    )
    pages = (
        db.execute(select(DocumentPage).where(DocumentPage.document_version_id.in_(version_ids))).scalars().all()
        if version_ids
        else []
    )
    metas = (
        db.execute(select(DocumentMetadata).where(DocumentMetadata.document_version_id.in_(version_ids))).scalars().all()
        if version_ids
        else []
    )
    chunks = (
        db.execute(
            select(Chunk).where(
                Chunk.knowledge_base_id == kb.id,
                Chunk.document_version_id.in_(version_ids),
                Chunk.is_deleted.is_(False),
                Chunk.is_parent.is_(False),
            )
        ).scalars().all()
        if version_ids
        else []
    )

    # 1. Document Quality (valid files, non-empty pages, OCR confidence)
    if not versions:
        doc_score = 0.0
        issues.append({"pillar": "document", "severity": "error", "message": "Belum ada dokumen aktif dalam Knowledge Base."})
        doc_checks = {"total_documents": 0, "valid_documents": 0, "empty_pages": 0, "low_ocr_pages": 0}
    else:
        valid_docs = sum(1 for v in versions if v.is_supported and not v.is_password_protected and v.status != "FAILED")
        empty_pages = sum(1 for p in pages if p.page_type == "empty" and not p.is_irrelevant)
        low_ocr_pages = sum(1 for p in pages if p.ocr_confidence is not None and p.ocr_confidence < 0.70)
        valid_ratio = valid_docs / len(versions)
        page_penalty = min(30.0, (empty_pages / max(len(pages), 1)) * 40.0 + (low_ocr_pages / max(len(pages), 1)) * 35.0)
        doc_score = round(max(0.0, min(100.0, valid_ratio * 100.0 - page_penalty)), 2)
        doc_checks = {
            "total_documents": len(versions),
            "valid_documents": valid_docs,
            "total_pages": len(pages),
            "empty_pages": empty_pages,
            "low_ocr_pages": low_ocr_pages,
        }
        if valid_docs < len(versions):
            issues.append({"pillar": "document", "severity": "warning", "message": f"{len(versions) - valid_docs} dokumen gagal/tidak didukung."})
        if low_ocr_pages > 0:
            issues.append({"pillar": "document", "severity": "warning", "message": f"{low_ocr_pages} halaman memiliki OCR confidence < 0.70."})

    # 2. Metadata Quality (completeness of title, document_type, language, category)
    if not metas:
        meta_score = 0.0
        meta_checks = {"total_records": 0, "avg_completeness": 0.0}
    else:
        completeness_vals: list[float] = []
        for m in metas:
            filled = sum(
                1
                for v in [m.document_title, m.document_type, m.language, m.category]
                if v and str(v).strip()
            )
            completeness_vals.append(filled / 4.0)
        avg_comp = sum(completeness_vals) / len(completeness_vals)
        meta_score = round(avg_comp * 100.0, 2)
        meta_checks = {"total_records": len(metas), "avg_completeness": round(avg_comp, 4)}
        if meta_score < 80.0:
            issues.append({"pillar": "metadata", "severity": "warning", "message": "Beberapa dokumen belum memiliki metadata inti lengkap."})

    # 3. Chunk Quality (empty, oversized, duplicate, missing context)
    if not chunks:
        chunk_score = 0.0
        chunk_checks = {"total_chunks": 0, "empty_chunks": 0, "oversized_chunks": 0, "duplicate_chunks": 0}
        issues.append({"pillar": "chunk", "severity": "error", "message": "Belum ada chunk yang dihasilkan."})
    else:
        empty_c = sum(1 for c in chunks if not c.content.strip())
        oversized_c = sum(1 for c in chunks if "oversized_chunk" in (c.quality_flags_json or []))
        seen_hashes: set[str] = set()
        dup_c = 0
        for c in chunks:
            if c.content_hash in seen_hashes:
                dup_c += 1
            else:
                seen_hashes.add(c.content_hash)
        bad_ratio = (empty_c * 2.0 + oversized_c * 0.6 + dup_c * 0.8) / max(len(chunks), 1)
        chunk_score = round(max(0.0, min(100.0, (1.0 - bad_ratio) * 100.0)), 2)
        chunk_checks = {
            "total_chunks": len(chunks),
            "empty_chunks": empty_c,
            "oversized_chunks": oversized_c,
            "duplicate_chunks": dup_c,
        }
        if dup_c > 0:
            issues.append({"pillar": "chunk", "severity": "warning", "message": f"{dup_c} chunk terdeteksi duplikat."})
        if oversized_c > 0:
            issues.append({"pillar": "chunk", "severity": "warning", "message": f"{oversized_c} chunk melebihi batas ukuran maksimum."})

    # 4. Vector Quality (coverage, stale embeddings, synced mappings)
    latest_gen = db.execute(
        select(IndexGeneration)
        .where(IndexGeneration.knowledge_base_id == kb.id)
        .order_by(IndexGeneration.generation_number.desc())
    ).scalars().first()
    if not chunks or not latest_gen:
        vector_score = 0.0
        vector_checks = {"expected_chunks": len(chunks), "indexed_points": 0, "stale_chunks": 0}
        issues.append({"pillar": "vector", "severity": "error", "message": "Chunk belum diindeks ke Vector Database (Qdrant)."})
    else:
        mapped = db.execute(
            select(VectorPointMapping).where(
                VectorPointMapping.index_generation_id == latest_gen.id,
                VectorPointMapping.sync_status == "synced",
            )
        ).scalars().all()
        mapped_chunk_ids = {m.chunk_id for m in mapped}
        active_chunk_ids = {c.id for c in chunks}
        covered = len(active_chunk_ids & mapped_chunk_ids)
        stale_c = sum(1 for c in chunks if c.is_stale)
        coverage = covered / max(len(active_chunk_ids), 1)
        stale_penalty = (stale_c / max(len(active_chunk_ids), 1)) * 50.0
        vector_score = round(max(0.0, min(100.0, coverage * 100.0 - stale_penalty)), 2)
        vector_checks = {
            "generation_id": latest_gen.id,
            "expected_chunks": len(active_chunk_ids),
            "indexed_points": covered,
            "stale_chunks": stale_c,
        }
        if stale_c > 0:
            issues.append({"pillar": "vector", "severity": "warning", "message": f"{stale_c} chunk mengalami perubahan dan vector-nya berstatus STALE."})
        if covered < len(active_chunk_ids):
            issues.append({"pillar": "vector", "severity": "warning", "message": f"{len(active_chunk_ids) - covered} chunk belum terindeks di Qdrant."})

    overall = round(0.25 * doc_score + 0.20 * meta_score + 0.30 * chunk_score + 0.25 * vector_score, 2)
    gate_passed = (
        overall >= min_overall
        and doc_score >= min_doc
        and chunk_score >= min_chunk
        and vector_score >= min_vec
    )

    report = QualityReport(
        knowledge_base_id=kb.id,
        scope="knowledge_base",
        document_score=doc_score,
        metadata_score=meta_score,
        chunk_score=chunk_score,
        vector_score=vector_score,
        overall_score=overall,
        gate_passed=gate_passed,
        formula_json={
            "expression": "0.25 * document_score + 0.20 * metadata_score + 0.30 * chunk_score + 0.25 * vector_score",
            "weights": {"document": 0.25, "metadata": 0.20, "chunk": 0.30, "vector": 0.25},
        },
        thresholds_json={
            "min_overall": min_overall,
            "min_document": min_doc,
            "min_chunk": min_chunk,
            "min_vector": min_vec,
        },
        checks_json={
            "document": doc_checks,
            "metadata": meta_checks,
            "chunk": chunk_checks,
            "vector": vector_checks,
        },
        issues_json=issues,
    )
    db.add(report)
    db.commit()
    return report


def run_retrieval_evaluation(
    db: Session,
    *,
    auth: AuthContext,
    dataset: EvaluationDataset,
    search_type: str = "hybrid",
    top_k: int = 5,
    scope: str = "staging",
) -> EvaluationResult:
    """
    Run REAL Information Retrieval evaluation (Precision@K, Recall@K, Hit Rate@K, MRR, nDCG, Latency).
    If no queries or no relevance judgments exist, strictly returns status='NOT_EVALUATED' with NULL metrics.
    """
    queries = db.execute(
        select(EvaluationQuery).where(EvaluationQuery.dataset_id == dataset.id)
    ).scalars().all()

    evaluable_pairs: list[tuple[EvaluationQuery, list[RelevanceJudgment]]] = []
    for q in queries:
        judgments = list(
            db.execute(select(RelevanceJudgment).where(RelevanceJudgment.query_id == q.id)).scalars().all()
        )
        if judgments:
            evaluable_pairs.append((q, judgments))

    if not evaluable_pairs:
        res = EvaluationResult(
            dataset_id=dataset.id,
            knowledge_base_id=dataset.knowledge_base_id,
            status="NOT_EVALUATED",
            search_type=search_type,
            top_k=top_k,
            query_count=0,
            precision_at_k=None,
            recall_at_k=None,
            hit_rate_at_k=None,
            mrr=None,
            ndcg=None,
            avg_latency_ms=None,
            per_query_results_json=[],
        )
        db.add(res)
        db.commit()
        return res

    precisions, recalls, hits, mrrs, ndcgs, latencies = [], [], [], [], [], []
    per_query: list[dict[str, Any]] = []

    for q, judgments in evaluable_pairs:
        ret = execute_retrieval(
            db,
            auth=auth,
            knowledge_base_id=dataset.knowledge_base_id,
            query=q.query_text,
            top_k=top_k,
            search_type=search_type,
            scope=scope,
            filters=q.filters_json or None,
        )
        results = ret["results"]
        latencies.append(float(ret["latency_ms"]))

        # Determine relevance grade per retrieved item
        gains: list[int] = []
        matched_judgments: set[str] = set()
        first_rel_rank: int | None = None

        for rank_idx, r in enumerate(results, start=1):
            grade = 0
            for j in judgments:
                match = False
                if j.expected_chunk_id and r.get("chunk_id") == j.expected_chunk_id:
                    match = True
                elif j.expected_document_id and r.get("document_id") == j.expected_document_id:
                    if not j.expected_section or (
                        r.get("section") and j.expected_section.lower() in str(r.get("section")).lower()
                    ):
                        match = True
                elif j.expected_section and r.get("section") and j.expected_section.lower() in str(r.get("section")).lower():
                    match = True
                if match:
                    grade = max(grade, int(j.relevance_grade))
                    matched_judgments.add(j.id)
            gains.append(grade)
            if grade > 0 and first_rel_rank is None:
                first_rel_rank = rank_idx

        rel_retrieved = sum(1 for g in gains if g > 0)
        p_at_k = rel_retrieved / max(top_k, 1)
        r_at_k = len(matched_judgments) / max(len(judgments), 1)
        hit = 1.0 if rel_retrieved > 0 else 0.0
        rr = (1.0 / first_rel_rank) if first_rel_rank else 0.0

        # nDCG@K (always normalized cleanly to [0.0, 1.0])
        dcg = sum((2**g - 1) / math.log2(idx + 2) for idx, g in enumerate(gains))
        max_rel_slots = max(len(judgments), sum(1 for g in gains if g > 0))
        ideal_gains = sorted(gains, reverse=True)
        if len(ideal_gains) < max_rel_slots:
            ideal_gains = sorted([int(j.relevance_grade) for j in judgments], reverse=True)
        ideal_gains = ideal_gains[:top_k]
        idcg = sum((2**g - 1) / math.log2(idx + 2) for idx, g in enumerate(ideal_gains))
        ndcg = min(1.0, (dcg / idcg)) if idcg > 0 else 0.0

        precisions.append(p_at_k)
        recalls.append(r_at_k)
        hits.append(hit)
        mrrs.append(rr)
        ndcgs.append(ndcg)
        per_query.append(
            {
                "query_id": q.id,
                "query_text": q.query_text,
                "precision_at_k": round(p_at_k, 4),
                "recall_at_k": round(r_at_k, 4),
                "hit": bool(hit),
                "reciprocal_rank": round(rr, 4),
                "ndcg": round(ndcg, 4),
                "latency_ms": ret["latency_ms"],
            }
        )

    n = len(evaluable_pairs)
    eval_res = EvaluationResult(
        dataset_id=dataset.id,
        knowledge_base_id=dataset.knowledge_base_id,
        status="EVALUATED",
        search_type=search_type,
        top_k=top_k,
        query_count=n,
        precision_at_k=round(sum(precisions) / n, 4),
        recall_at_k=round(sum(recalls) / n, 4),
        hit_rate_at_k=round(sum(hits) / n, 4),
        mrr=round(sum(mrrs) / n, 4),
        ndcg=round(sum(ndcgs) / n, 4),
        avg_latency_ms=round(sum(latencies) / n, 2),
        per_query_results_json=per_query,
    )
    db.add(eval_res)
    db.commit()
    return eval_res
