"""Production RAG Retrieval Engine:
1. Dense (Qdrant / pgvector), BM25 (with Indonesian light stemming & stopword removal), Hybrid (RRF)
2. KB + Global Glossary / Acronym Query Expansion
3. MMR (Maximal Marginal Relevance) Diversity Re-Ranking
4. Neighbor Context Window Expansion (expand_neighbors: ±N)
5. Cross-Reference Linker Expansion (expand_references: Pasal / Peraturan rujukan)
6. Temporal & Lifecycle-Aware Filtering (only_active_effective, as_of_date, recency_boost)
7. Retrieval Observability Logging (zero-hit / low-confidence analytics) & External Feedback Loop
"""

import re
import time
from datetime import date
from typing import Any

from fastapi import HTTPException
from rank_bm25 import BM25Okapi
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.document_intelligence import compute_near_duplicate_similarity
from app.adapters.embeddings import build_embedding_adapter
from app.adapters.reranker import rerank_candidates
from app.adapters.vectordb import get_vector_adapter
from app.core.permissions import AuthContext, enforce_kb_permission
from app.models.chunks import Chunk
from app.models.documents import Document, DocumentMetadata
from app.models.governance import KBGlossaryTerm, Publication, RetrievalFeedback, RetrievalQueryLog
from app.models.knowledge_base import KnowledgeBase
from app.models.vectors import EmbeddingModel, IndexGeneration, VectorPointMapping
from app.services.indexing import resolve_kb_embedding_model, resolve_kb_vector_connection

ID_EN_STOPWORDS: set[str] = {
    "yang", "dan", "di", "ke", "dari", "pada", "untuk", "dengan", "adalah", "ini", "itu",
    "atau", "juga", "oleh", "sebagai", "dalam", "agar", "serta", "telah", "dapat", "secara",
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were", "have", "has",
}

ID_SUFFIXES = ("kannya", "lah", "kah", "nya", "kan", "an", "i")
ID_PREFIXES = ("meng", "meny", "men", "mem", "me", "peng", "peny", "pen", "pem", "per", "pe", "ber", "ter", "di", "ke", "se")


def _stem_id_light(word: str) -> str:
    """Fast, zero-dependency light Indonesian morphological normalizer (e.g. perizinan -> izin)."""
    w = word.lower()
    if len(w) <= 4:
        return w
    for suf in ID_SUFFIXES:
        if len(w) > len(suf) + 3 and w.endswith(suf):
            w = w[: -len(suf)]
            break
    for pre in ID_PREFIXES:
        if len(w) > len(pre) + 3 and w.startswith(pre):
            w = w[len(pre) :]
            break
    return w


def _tokenize_bm25(text: str) -> list[str]:
    raw_tokens = re.findall(r"[a-z0-9]+", (text or "").lower())
    out: list[str] = []
    for tok in raw_tokens:
        if tok in ID_EN_STOPWORDS:
            continue
        out.append(tok)
        stemmed = _stem_id_light(tok)
        if stemmed != tok and len(stemmed) >= 3:
            out.append(stemmed)
    return out


def expand_query_with_glossary(db: Session, kb_id: str, query: str) -> tuple[str, list[dict[str, Any]]]:
    """Expand Indonesian institutional acronyms/synonyms using KB-specific & global glossary."""
    terms = db.execute(
        select(KBGlossaryTerm).where(
            KBGlossaryTerm.is_active.is_(True),
            (KBGlossaryTerm.knowledge_base_id == kb_id) | (KBGlossaryTerm.knowledge_base_id.is_(None)),
        )
    ).scalars().all()
    if not terms:
        return query, []

    q_lower = query.lower()
    q_words = set(re.findall(r"[a-z0-9-]+", q_lower))
    matched: list[dict[str, Any]] = []
    extra_phrases: list[str] = []

    for gt in terms:
        t_low = gt.term.lower().strip()
        expansions = [str(e).strip() for e in (gt.expansions_json or []) if str(e).strip()]
        if not expansions:
            continue
        hit_forward = t_low in q_words or (len(t_low) >= 4 and re.search(rf"\b{re.escape(t_low)}\b", q_lower))
        hit_reverse = any(exp.lower() in q_lower for exp in expansions)
        if hit_forward:
            matched.append({"term": gt.term, "expansions": expansions})
            for exp in expansions:
                if exp.lower() not in q_lower:
                    extra_phrases.append(exp)
        elif hit_reverse and t_low not in q_words:
            matched.append({"term": gt.term, "expansions": [gt.term]})
            extra_phrases.append(gt.term)

    if not extra_phrases:
        return query, []
    expanded = f"{query} ({' '.join(dict.fromkeys(extra_phrases))})"
    return expanded, matched


def _is_temporally_active(item: dict[str, Any], as_of: date) -> bool:
    eff = item.get("effective_date")
    exp = item.get("expiration_date")
    if eff and eff > as_of:
        return False
    if exp and exp < as_of:
        return False
    status_val = str((item.get("metadata") or {}).get("status_peraturan", "")).strip().lower()
    if status_val in {"dicabut", "kedaluwarsa", "tidak berlaku", "revoked", "expired"}:
        return False
    return True


def _matches_filters(item_meta: dict[str, Any], filters: dict[str, Any] | None) -> bool:
    if not filters:
        return True
    for k, expected in filters.items():
        if expected is None or expected == "":
            continue
        actual = item_meta.get(k)
        if actual is None and isinstance(item_meta.get("metadata"), dict):
            actual = item_meta["metadata"].get(k)
        if isinstance(expected, list):
            if isinstance(actual, list):
                if not (set(expected) & set(actual)):
                    return False
            elif actual not in expected:
                return False
        else:
            if isinstance(actual, list):
                if expected not in actual:
                    return False
            elif str(actual).lower() != str(expected).lower():
                return False
    return True


def _apply_mmr_diversity(candidates: list[dict[str, Any]], top_k: int, lam: float = 0.7) -> list[dict[str, Any]]:
    """Maximal Marginal Relevance (MMR) re-ranking balancing relevance and content diversity."""
    if len(candidates) <= 1:
        return candidates[:top_k]
    max_sc = max((abs(float(c.get("score", 0.0))) for c in candidates), default=1.0) or 1.0
    selected: list[dict[str, Any]] = []
    remaining = list(candidates)

    while remaining and len(selected) < top_k:
        best_idx = 0
        best_val = -1e9
        for idx, cand in enumerate(remaining):
            rel = float(cand.get("score", 0.0)) / max_sc
            if not selected:
                mmr = rel
            else:
                max_sim = max(
                    compute_near_duplicate_similarity(cand.get("content", ""), sel.get("content", ""), shingle_size=4)
                    for sel in selected
                )
                mmr = lam * rel - (1.0 - lam) * max_sim
            if mmr > best_val:
                best_val = mmr
                best_idx = idx
        chosen = remaining.pop(best_idx)
        chosen["mmr_score"] = round(best_val, 5)
        selected.append(chosen)
    return selected


def _resolve_target_generation(
    db: Session,
    kb: KnowledgeBase,
    scope: str,
) -> tuple[IndexGeneration | None, int]:
    if scope == "published":
        if not kb.active_index_generation_id or kb.active_publication_version <= 0:
            return None, 0
        gen = db.get(IndexGeneration, kb.active_index_generation_id)
        return gen, kb.active_publication_version

    gen = db.execute(
        select(IndexGeneration)
        .where(
            IndexGeneration.knowledge_base_id == kb.id,
            IndexGeneration.status == "staging",
        )
        .order_by(IndexGeneration.generation_number.desc())
    ).scalars().first()
    if gen:
        return gen, kb.active_publication_version
    if kb.active_index_generation_id:
        return db.get(IndexGeneration, kb.active_index_generation_id), kb.active_publication_version
    gen = db.execute(
        select(IndexGeneration)
        .where(IndexGeneration.knowledge_base_id == kb.id)
        .order_by(IndexGeneration.generation_number.desc())
    ).scalars().first()
    return gen, kb.active_publication_version


def execute_retrieval(
    db: Session,
    *,
    auth: AuthContext,
    knowledge_base_id: str,
    query: str,
    top_k: int = 10,
    search_type: str = "hybrid",
    scope: str = "published",
    similarity_threshold: float | None = None,
    filters: dict[str, Any] | None = None,
    use_reranker: bool = False,
    reranker_model: str = "lexical_overlap_v1",
    include_parent_context: bool = False,
    use_glossary_expansion: bool = True,
    use_mmr: bool = False,
    mmr_lambda: float = 0.7,
    expand_neighbors: int = 0,
    expand_references: bool = False,
    only_active_effective: bool = False,
    as_of_date: date | None = None,
    recency_boost: bool = False,
    log_query: bool = True,
) -> dict[str, Any]:
    """
    Execute production RAG retrieval with STRICT pre-retrieval KB permission check.
    No LLM answer generation is performed here.
    """
    t0 = time.perf_counter()

    # 1. Pre-retrieval permission check (MUST run BEFORE accessing any vectors or chunks!)
    enforce_kb_permission(db, auth, knowledge_base_id, "retrieve")

    kb = db.execute(
        select(KnowledgeBase).where(
            KnowledgeBase.id == knowledge_base_id,
            KnowledgeBase.is_deleted.is_(False),
        )
    ).scalar_one_or_none()
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found")

    if scope != "published" and auth.api_key is not None and "staging:read" not in auth.scopes and "*" not in auth.scopes:
        raise HTTPException(status_code=403, detail="API key hanya diizinkan mengakses knowledge base yang sudah published.")

    # Glossary & acronym expansion
    effective_query, matched_glossary = (
        expand_query_with_glossary(db, kb.id, query) if use_glossary_expansion else (query, [])
    )

    gen, pub_version = _resolve_target_generation(db, kb, scope)
    if not gen:
        return {
            "knowledge_base_id": kb.id,
            "query": query,
            "expanded_query": effective_query if matched_glossary else None,
            "matched_glossary": matched_glossary,
            "search_type": search_type,
            "scope": scope,
            "publication_version": pub_version,
            "latency_ms": int((time.perf_counter() - t0) * 1000),
            "results": [],
            "note": (
                "Knowledge base belum dipublikasikan."
                if scope == "published"
                else "Belum ada indeks vector untuk knowledge base ini."
            ),
        }

    emb_model = db.execute(
        select(EmbeddingModel).where(EmbeddingModel.fingerprint == gen.embedding_fingerprint)
    ).scalars().first() or resolve_kb_embedding_model(db, kb)

    mapped_rows = db.execute(
        select(VectorPointMapping, Chunk, Document)
        .join(Chunk, Chunk.id == VectorPointMapping.chunk_id)
        .join(Document, Document.id == Chunk.document_id)
        .where(
            VectorPointMapping.index_generation_id == gen.id,
            Chunk.is_deleted.is_(False),
            Document.is_deleted.is_(False),
        )
    ).all()

    ref_date = as_of_date or date.today()
    chunk_lookup: dict[str, dict[str, Any]] = {}
    doc_meta_cache: dict[str, DocumentMetadata | None] = {}
    for _vpm, ch, doc in mapped_rows:
        if ch.document_version_id not in doc_meta_cache:
            doc_meta_cache[ch.document_version_id] = db.execute(
                select(DocumentMetadata).where(DocumentMetadata.document_version_id == ch.document_version_id)
            ).scalar_one_or_none()
        dm = doc_meta_cache[ch.document_version_id]
        enriched = {
            "chunk_id": ch.id,
            "chunk_index": ch.chunk_index,
            "parent_chunk_id": ch.parent_chunk_id,
            "document_id": doc.id,
            "document_version": doc.current_version_number,
            "document_version_id": ch.document_version_id,
            "document_title": dm.document_title if dm else doc.title,
            "filename": doc.filename,
            "document_type": dm.document_type if dm else doc.document_type,
            "category": dm.category if dm else kb.category,
            "language": dm.language if dm else doc.language,
            "tags": list(dm.tags_json) if dm else [],
            "effective_date": dm.effective_date if dm else None,
            "expiration_date": dm.expiration_date if dm else None,
            "publication_date": dm.publication_date if dm else None,
            "content": ch.content,
            "page_start": ch.page_start,
            "page_end": ch.page_end,
            "section": ch.section_title,
            "section_path": list(ch.section_path_json or []),
            "article": ch.article_ref,
            "source_reference": dict(ch.source_reference_json or {}),
            "metadata": {**(dm.custom_fields_json if dm else {}), **(ch.metadata_json or {})},
        }
        if only_active_effective and not _is_temporally_active(enriched, ref_date):
            continue
        chunk_lookup[ch.id] = enriched

    dense_ranked: list[tuple[str, float]] = []
    bm25_ranked: list[tuple[str, float]] = []

    search_mode = search_type.lower()
    if search_mode in {"dense", "hybrid"}:
        emb_adapter = build_embedding_adapter(emb_model, allow_cloud=kb.allow_cloud_ai)
        q_vec = emb_adapter.embed_texts([effective_query], is_query=True).vectors[0]
        conn = resolve_kb_vector_connection(db, kb)
        vec_adapter = get_vector_adapter(conn)
        hits = vec_adapter.search(
            collection_name=gen.collection_name,
            query_vector=q_vec,
            top_k=max(top_k * 3, 25),
            filters=filters,
            score_threshold=similarity_threshold,
        )
        for h in hits:
            cid = h["payload"].get("chunk_id")
            if cid and cid in chunk_lookup:
                dense_ranked.append((cid, float(h["score"])))

    if search_mode in {"bm25", "lexical", "hybrid"}:
        eligible = [(cid, item) for cid, item in chunk_lookup.items() if _matches_filters(item, filters)]
        if eligible:
            corpus = [_tokenize_bm25(item["content"]) for _, item in eligible]
            q_tokens = _tokenize_bm25(effective_query)
            if q_tokens and any(corpus):
                bm25 = BM25Okapi(corpus)
                scores = bm25.get_scores(q_tokens)
                scored = [(eligible[i][0], float(scores[i])) for i in range(len(eligible)) if scores[i] > 0]
                scored.sort(key=lambda x: x[1], reverse=True)
                bm25_ranked = scored[: max(top_k * 3, 25)]

    combined_scores: dict[str, dict[str, Any]] = {}
    if search_mode == "dense":
        for cid, sc in dense_ranked:
            combined_scores[cid] = {"score": sc, "dense_score": sc, "bm25_score": None}
    elif search_mode in {"bm25", "lexical"}:
        for cid, sc in bm25_ranked:
            combined_scores[cid] = {"score": sc, "dense_score": None, "bm25_score": sc}
    else:
        rrf_k = 60.0
        for rank, (cid, sc) in enumerate(dense_ranked, start=1):
            rec = combined_scores.setdefault(cid, {"score": 0.0, "dense_score": None, "bm25_score": None})
            rec["score"] += 1.0 / (rrf_k + rank)
            rec["dense_score"] = sc
        for rank, (cid, sc) in enumerate(bm25_ranked, start=1):
            rec = combined_scores.setdefault(cid, {"score": 0.0, "dense_score": None, "bm25_score": None})
            rec["score"] += 1.0 / (rrf_k + rank)
            rec["bm25_score"] = sc

    # Optional recency boost for newer effective/publication dates
    if recency_boost:
        for cid, sc_rec in combined_scores.items():
            d_eff = chunk_lookup[cid].get("effective_date") or chunk_lookup[cid].get("publication_date")
            if d_eff:
                age_years = max(0.0, (ref_date - d_eff).days / 365.25)
                boost = 1.0 + max(0.0, 0.15 * (1.0 / (1.0 + age_years)))
                sc_rec["score"] *= boost

    ordered_ids = sorted(combined_scores.keys(), key=lambda c: combined_scores[c]["score"], reverse=True)
    candidates: list[dict[str, Any]] = []
    for cid in ordered_ids[: max(top_k * 3, 25)]:
        base = dict(chunk_lookup[cid])
        # Convert dates to ISO strings for JSON response
        base["effective_date"] = base["effective_date"].isoformat() if base.get("effective_date") else None
        base["expiration_date"] = base["expiration_date"].isoformat() if base.get("expiration_date") else None
        base["publication_date"] = base["publication_date"].isoformat() if base.get("publication_date") else None
        sc_info = combined_scores[cid]
        base["score"] = round(float(sc_info["score"]), 6)
        base["dense_score"] = round(float(sc_info["dense_score"]), 6) if sc_info["dense_score"] is not None else None
        base["bm25_score"] = round(float(sc_info["bm25_score"]), 6) if sc_info["bm25_score"] is not None else None
        base["rerank_score"] = None
        base["citation"] = {
            "document_title": base["document_title"],
            "filename": base["filename"],
            "page_start": base["page_start"],
            "page_end": base["page_end"],
            "section": base["section"],
            "article": base["article"],
            "publication_version": pub_version,
        }
        candidates.append(base)

    if use_reranker and candidates:
        candidates = rerank_candidates(effective_query, candidates, model_name=reranker_model)

    if use_mmr and candidates:
        selected_candidates = _apply_mmr_diversity(candidates, top_k=top_k, lam=mmr_lambda)
    else:
        selected_candidates = candidates[:top_k]

    # Post-selection context enrichments (Parent-Child, Neighbor Window, Cross-References)
    final_results: list[dict[str, Any]] = []
    for rank, item in enumerate(selected_candidates, start=1):
        item["rank"] = rank
        if include_parent_context and item.get("parent_chunk_id"):
            parent = db.get(Chunk, item["parent_chunk_id"])
            if parent and not parent.is_deleted:
                item["parent_content"] = parent.content

        if expand_neighbors > 0:
            win = min(3, int(expand_neighbors))
            cidx = int(item.get("chunk_index", 0))
            ver_id = item.get("document_version_id")
            if ver_id:
                nbrs = db.execute(
                    select(Chunk)
                    .where(
                        Chunk.document_version_id == ver_id,
                        Chunk.is_deleted.is_(False),
                        Chunk.is_parent.is_(False),
                        Chunk.chunk_index >= cidx - win,
                        Chunk.chunk_index <= cidx + win,
                        Chunk.id != item["chunk_id"],
                    )
                    .order_by(Chunk.chunk_index.asc())
                ).scalars().all()
                item["neighbor_before"] = [
                    {"chunk_id": n.id, "chunk_index": n.chunk_index, "content": n.content}
                    for n in nbrs
                    if n.chunk_index < cidx
                ]
                item["neighbor_after"] = [
                    {"chunk_id": n.id, "chunk_index": n.chunk_index, "content": n.content}
                    for n in nbrs
                    if n.chunk_index > cidx
                ]

        if expand_references:
            xrefs = (item.get("source_reference") or {}).get("cross_references") or {}
            internal_refs: list[str] = list(xrefs.get("internal_articles") or [])
            referenced: list[dict[str, Any]] = []
            for ref_label in internal_refs[:5]:
                # Extract base "Pasal N"
                m_p = re.match(r"(Pasal\s+[0-9]+[A-Za-z]?)", ref_label, re.IGNORECASE)
                target_pasal = m_p.group(1) if m_p else ref_label
                match_ch = db.execute(
                    select(Chunk).where(
                        Chunk.document_id == item["document_id"],
                        Chunk.is_deleted.is_(False),
                        Chunk.id != item["chunk_id"],
                        Chunk.article_ref.ilike(f"{target_pasal}%"),
                    )
                ).scalars().first()
                if match_ch:
                    referenced.append(
                        {
                            "reference": ref_label,
                            "chunk_id": match_ch.id,
                            "article": match_ch.article_ref,
                            "page_start": match_ch.page_start,
                            "content": match_ch.content[:1200],
                        }
                    )
            item["referenced_chunks"] = referenced

        final_results.append(item)

    latency_ms = int((time.perf_counter() - t0) * 1000)
    top_score = final_results[0]["score"] if final_results else None
    is_zero_hit = len(final_results) == 0
    is_low_conf = is_zero_hit or (
        search_mode == "dense" and top_score is not None and top_score < 0.25
    )

    query_log_id: str | None = None
    if log_query:
        qlog = RetrievalQueryLog(
            knowledge_base_id=kb.id,
            query_text=query,
            expanded_query=effective_query if matched_glossary else None,
            search_type=search_mode,
            scope=scope,
            result_count=len(final_results),
            top_score=top_score,
            latency_ms=latency_ms,
            is_zero_hit=is_zero_hit,
            is_low_confidence=is_low_conf,
            principal_id=auth.principal_id,
        )
        db.add(qlog)
        db.commit()
        query_log_id = qlog.id

    return {
        "query_log_id": query_log_id,
        "knowledge_base_id": kb.id,
        "knowledge_base_name": kb.name,
        "query": query,
        "expanded_query": effective_query if matched_glossary else None,
        "matched_glossary": matched_glossary,
        "search_type": search_mode,
        "scope": scope,
        "publication_version": pub_version,
        "index_generation_id": gen.id,
        "embedding_model": emb_model.model_identifier,
        "reranked": use_reranker,
        "mmr_applied": use_mmr,
        "only_active_effective": only_active_effective,
        "latency_ms": latency_ms,
        "total_candidates": len(ordered_ids),
        "results": final_results,
    }


def get_retrieval_analytics(db: Session, kb_id: str) -> dict[str, Any]:
    """Summarize retrieval observability: volume, latency, zero-hit queries, & feedback ratio."""
    logs = db.execute(
        select(RetrievalQueryLog)
        .where(RetrievalQueryLog.knowledge_base_id == kb_id)
        .order_by(RetrievalQueryLog.created_at.desc())
        .limit(500)
    ).scalars().all()
    feedbacks = db.execute(
        select(RetrievalFeedback)
        .where(RetrievalFeedback.knowledge_base_id == kb_id)
        .order_by(RetrievalFeedback.created_at.desc())
        .limit(500)
    ).scalars().all()

    total_q = len(logs)
    zero_hits = [lg for lg in logs if lg.is_zero_hit]
    low_confs = [lg for lg in logs if lg.is_low_confidence]
    avg_lat = round(sum(lg.latency_ms for lg in logs) / total_q, 1) if total_q else 0.0

    rel_cnt = sum(1 for fb in feedbacks if fb.rating == "relevant")
    irrel_cnt = sum(1 for fb in feedbacks if fb.rating == "irrelevant")
    fb_total = rel_cnt + irrel_cnt

    # Aggregate top missed / low-confidence queries
    missed_counts: dict[str, int] = {}
    for lg in low_confs:
        key = lg.query_text.strip()
        missed_counts[key] = missed_counts.get(key, 0) + 1
    top_missed = [
        {"query": q, "count": cnt}
        for q, cnt in sorted(missed_counts.items(), key=lambda x: x[1], reverse=True)[:10]
    ]

    return {
        "knowledge_base_id": kb_id,
        "total_queries": total_q,
        "avg_latency_ms": avg_lat,
        "zero_hit_count": len(zero_hits),
        "zero_hit_rate": round(len(zero_hits) / total_q, 4) if total_q else 0.0,
        "low_confidence_count": len(low_confs),
        "feedback_summary": {
            "total": fb_total,
            "relevant": rel_cnt,
            "irrelevant": irrel_cnt,
            "approval_rate": round(rel_cnt / fb_total, 4) if fb_total else None,
        },
        "top_missed_queries": top_missed,
        "recent_queries": [
            {
                "id": lg.id,
                "query_text": lg.query_text,
                "expanded_query": lg.expanded_query,
                "search_type": lg.search_type,
                "scope": lg.scope,
                "result_count": lg.result_count,
                "top_score": lg.top_score,
                "latency_ms": lg.latency_ms,
                "is_zero_hit": lg.is_zero_hit,
                "created_at": lg.created_at.isoformat() if lg.created_at else None,
            }
            for lg in logs[:20]
        ],
    }


def get_latest_published_version(db: Session, kb_id: str) -> Publication | None:
    return db.execute(
        select(Publication)
        .where(Publication.knowledge_base_id == kb_id, Publication.status == "published")
        .order_by(Publication.publication_version.desc())
    ).scalars().first()
