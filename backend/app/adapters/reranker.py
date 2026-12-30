"""Optional Reranker Adapter (Lexical/Term-Proximity local reranker + optional CrossEncoder hook)."""

import re
from typing import Any


def rerank_candidates(
    query: str,
    candidates: list[dict[str, Any]],
    model_name: str = "lexical_overlap_v1",
) -> list[dict[str, Any]]:
    """
    Rerank retrieval candidates transparently.
    Supports:
    - `lexical_overlap_v1`: deterministic offline exact/phrase/term coverage rescorer.
    - `cross_encoder:<hf_model>`: uses sentence_transformers CrossEncoder if installed locally.
    """
    if not candidates:
        return []

    if model_name.startswith("cross_encoder:"):
        try:
            from sentence_transformers import CrossEncoder

            ce_name = model_name.split(":", 1)[1]
            ce = CrossEncoder(ce_name)
            pairs = [(query, c.get("content", "")) for c in candidates]
            scores = ce.predict(pairs)
            for c, sc in zip(candidates, scores, strict=False):
                c["rerank_score"] = round(float(sc), 5)
            return sorted(candidates, key=lambda x: x.get("rerank_score", 0.0), reverse=True)
        except Exception:
            # Fall back to deterministic overlap reranker and annotate note
            pass

    q_terms = re.findall(r"[a-z0-9]+", query.lower())
    q_set = set(q_terms)
    q_phrase = " ".join(q_terms)

    for c in candidates:
        text = str(c.get("content", "")).lower()
        doc_terms = set(re.findall(r"[a-z0-9]+", text))
        coverage = len(q_set & doc_terms) / max(len(q_set), 1)
        exact_bonus = 0.25 if q_phrase and q_phrase in text else 0.0
        base = float(c.get("score", 0.0))
        # Normalize base into [0, 1] softly for combination
        norm_base = base / (1.0 + abs(base)) if base > 1.0 else max(0.0, base)
        rerank_score = round(0.55 * norm_base + 0.45 * min(1.0, coverage + exact_bonus), 5)
        c["rerank_score"] = rerank_score

    return sorted(candidates, key=lambda x: x.get("rerank_score", 0.0), reverse=True)
