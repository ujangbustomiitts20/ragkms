"""Configurable Chunking Engine supporting 14 strategies (including Indonesian Article-Aware & Parent-Child)."""

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from app.adapters.document_intelligence import (
    compute_near_duplicate_similarity,
    extract_cross_references,
)
from app.core.security import new_uuid, sha256_text

CHUNKING_STRATEGIES: list[dict[str, Any]] = [
    {"key": "fixed_size", "name": "Fixed-Size Chunking", "category": "basic", "description": "Membagi teks berdasarkan ukuran karakter/token tetap."},
    {"key": "sliding_window", "name": "Sliding Window Chunking", "category": "basic", "description": "Jendela geser dengan overlap tetap antar potongan."},
    {"key": "recursive", "name": "Recursive Character Chunking", "category": "basic", "description": "Memecah bertahap pada batas paragraf, baris, kalimat, lalu kata (default umum: 512 token, 64 overlap)."},
    {"key": "token_based", "name": "Token-Based Chunking", "category": "basic", "description": "Membagi berdasarkan batas jumlah token presisi."},
    {"key": "sentence_based", "name": "Sentence-Based Chunking", "category": "basic", "description": "Mengelompokkan kalimat utuh hingga mendekati batas ukuran chunk."},
    {"key": "paragraph_based", "name": "Paragraph-Based Chunking", "category": "basic", "description": "Mengelompokkan paragraf utuh tanpa memotong tengah paragraf."},
    {"key": "semantic", "name": "Semantic Chunking", "category": "advanced", "description": "Mengelompokkan kalimat/paragraf berdasarkan kohesi kemiripan leksikal/topik antar blok."},
    {"key": "heading_based", "name": "Heading-Based Chunking", "category": "structure", "description": "Memecah berdasarkan hierarki heading/subjudul dokumen (ideal untuk akademik)."},
    {"key": "markdown_aware", "name": "Markdown-Aware Chunking", "category": "structure", "description": "Menghormati struktur Markdown (#, ##, blok kode, tabel)."},
    {"key": "structure_aware", "name": "Document Structure-Aware Chunking", "category": "structure", "description": "Menggunakan blok dan section Intermediate Document Format."},
    {"key": "article_aware", "name": "Article-Aware Chunking (Peraturan)", "category": "legal", "description": "Memprioritaskan batas BAB, Bagian, Pasal, dan Ayat dengan parent-child dan provenance halaman."},
    {"key": "parent_child", "name": "Parent-Child Chunking", "category": "advanced", "description": "Menghasilkan parent chunk luas dan child chunk presisi untuk retrieval kontekstual."},
    {"key": "table_aware", "name": "Table-Aware Chunking", "category": "structure", "description": "Menjaga tabel Markdown tetap utuh sebagai chunk tersendiri dengan header kolom."},
    {"key": "custom_hybrid", "name": "Custom Hybrid Chunking", "category": "advanced", "description": "Kombinasi structure-aware + table preservation + recursive split."},
]

RE_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(\[])")
RE_PASAL_HEADER = re.compile(r"^Pasal\s+[0-9]+[A-Za-z]?\b", re.IGNORECASE)
RE_AYAT_LINE = re.compile(r"^\([0-9]+\)\s+")


def estimate_tokens(text: str, tokenizer: str = "whitespace_approx") -> int:
    """Fast deterministic token count estimator (~1.3 tokens per word for ID/EN)."""
    words = re.findall(r"\S+", text or "")
    if not words:
        return 0
    if tokenizer == "char_div_4":
        return max(1, math.ceil(len(text) / 4))
    return max(1, int(math.ceil(len(words) * 1.25)))


@dataclass
class GeneratedChunk:
    temp_id: str
    chunk_index: int
    content: str
    token_count: int
    char_count: int
    page_start: int = 1
    page_end: int = 1
    section_title: str | None = None
    section_path: list[str] = field(default_factory=list)
    article_ref: str | None = None
    parent_temp_id: str | None = None
    is_parent: bool = False
    strategy_used: str = "recursive"
    source_reference: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)
    quality_flags: list[str] = field(default_factory=list)
    content_hash: str = ""

    def __post_init__(self) -> None:
        self.char_count = len(self.content)
        self.content_hash = sha256_text(self.content.strip())


def verbalize_markdown_table(table_md: str) -> str:
    """
    Table Dual-Indexing helper: convert Markdown table rows into natural structured sentences
    so dense & lexical search accurately match specific row/column values (e.g. tariffs, SLAs).
    """
    lines = [ln.strip() for ln in (table_md or "").splitlines() if ln.strip().startswith("|")]
    if len(lines) < 3:
        return ""
    headers = [c.strip() for c in lines[0].strip("|").split("|")]
    sentences: list[str] = []
    for row_idx, raw_row in enumerate(lines[2:], start=1):
        cells = [c.strip() for c in raw_row.strip("|").split("|")]
        pairs = [f"{headers[i]}: {cells[i]}" for i in range(min(len(headers), len(cells))) if headers[i] and cells[i]]
        if pairs:
            sentences.append(f"Baris {row_idx} — " + "; ".join(pairs) + ".")
    return "\n".join(sentences)


def _apply_context_prefix(
    body: str,
    title: str,
    section_path: list[str],
    cfg: dict[str, Any],
) -> str:
    prefixes: list[str] = []
    if cfg.get("include_title", True) and title:
        prefixes.append(f"Dokumen: {title}")
    if cfg.get("include_heading_context", True) and section_path:
        prefixes.append(f"Bagian: {' > '.join(section_path)}")
    if prefixes and not body.startswith(prefixes[0]):
        return "\n".join(prefixes) + "\n\n" + body.strip()
    return body.strip()


def _split_words_by_tokens(text: str, chunk_size: int, overlap: int, tokenizer: str) -> list[str]:
    words = text.split()
    if not words:
        return []
    # Convert token target to word target
    words_per_chunk = max(10, int(chunk_size / 1.25))
    words_overlap = max(0, min(words_per_chunk - 1, int(overlap / 1.25)))
    step = max(1, words_per_chunk - words_overlap)
    pieces: list[str] = []
    for start in range(0, len(words), step):
        seg = " ".join(words[start : start + words_per_chunk]).strip()
        if seg:
            pieces.append(seg)
        if start + words_per_chunk >= len(words):
            break
    return pieces


def _recursive_split(text: str, chunk_size: int, overlap: int, separators: list[str], tokenizer: str) -> list[str]:
    text = text.strip()
    if not text:
        return []
    if estimate_tokens(text, tokenizer) <= chunk_size:
        return [text]

    sep = separators[0] if separators else " "
    next_seps = separators[1:] if len(separators) > 1 else []
    parts = [p.strip() for p in text.split(sep) if p.strip()] if sep else [text]
    if len(parts) <= 1:
        if next_seps:
            return _recursive_split(text, chunk_size, overlap, next_seps, tokenizer)
        return _split_words_by_tokens(text, chunk_size, overlap, tokenizer)

    chunks: list[str] = []
    current: list[str] = []
    current_tokens = 0
    for part in parts:
        ptok = estimate_tokens(part, tokenizer)
        if ptok > chunk_size:
            if current:
                chunks.append(sep.join(current).strip())
                current, current_tokens = [], 0
            sub_pieces = (
                _recursive_split(part, chunk_size, overlap, next_seps, tokenizer)
                if next_seps
                else _split_words_by_tokens(part, chunk_size, overlap, tokenizer)
            )
            chunks.extend(sub_pieces)
            continue

        if current and current_tokens + ptok > chunk_size:
            chunks.append(sep.join(current).strip())
            # Keep tail overlap
            overlap_buf: list[str] = []
            ov_tok = 0
            for prev in reversed(current):
                t = estimate_tokens(prev, tokenizer)
                if ov_tok + t <= overlap:
                    overlap_buf.insert(0, prev)
                    ov_tok += t
                else:
                    break
            current = overlap_buf + [part]
            current_tokens = ov_tok + ptok
        else:
            current.append(part)
            current_tokens += ptok

    if current:
        chunks.append(sep.join(current).strip())
    return chunks


def _cosine_bow(a: str, b: str) -> float:
    ta = Counter(re.findall(r"[a-z0-9]{3,}", a.lower()))
    tb = Counter(re.findall(r"[a-z0-9]{3,}", b.lower()))
    if not ta or not tb:
        return 0.0
    common = set(ta.keys()) & set(tb.keys())
    dot = sum(ta[k] * tb[k] for k in common)
    na = math.sqrt(sum(v * v for v in ta.values()))
    nb = math.sqrt(sum(v * v for v in tb.values()))
    return dot / (na * nb) if na and nb else 0.0


def run_chunking_engine(
    *,
    intermediate_json: dict[str, Any],
    plain_text: str,
    markdown_text: str,
    config: dict[str, Any] | None = None,
    document_metadata: dict[str, Any] | None = None,
) -> list[GeneratedChunk]:
    """Execute one of the 14 configurable chunking strategies over the intermediate document."""
    cfg = {
        "strategy": "recursive",
        "chunk_size": 512,
        "chunk_overlap": 64,
        "min_chunk_size": 40,
        "max_chunk_size": 1024,
        "tokenizer": "whitespace_approx",
        "separator": "\n\n",
        "preserve_sentence": True,
        "preserve_paragraph": True,
        "preserve_table": True,
        "preserve_section": True,
        "include_title": True,
        "include_heading_context": True,
        "include_document_metadata": True,
        "parent_chunk_size": 1200,
        **(config or {}),
    }

    strategy = str(cfg.get("strategy", "recursive")).lower()
    chunk_size = max(50, int(cfg.get("chunk_size", 512)))
    overlap = max(0, min(chunk_size // 2, int(cfg.get("chunk_overlap", 64))))
    min_size = max(1, int(cfg.get("min_chunk_size", 40)))
    max_size = max(chunk_size, int(cfg.get("max_chunk_size", 1024)))
    tokenizer = str(cfg.get("tokenizer", "whitespace_approx"))

    title = str(intermediate_json.get("title") or "")
    source_file = str(intermediate_json.get("source_file") or "")
    blocks: list[dict[str, Any]] = list(intermediate_json.get("blocks") or [])
    doc_meta = document_metadata if cfg.get("include_document_metadata", True) else {}

    out: list[GeneratedChunk] = []

    def add_chunk(
        text: str,
        *,
        page_start: int = 1,
        page_end: int = 1,
        section_path: list[str] | None = None,
        article_ref: str | None = None,
        parent_temp_id: str | None = None,
        is_parent: bool = False,
        extra_meta: dict[str, Any] | None = None,
    ) -> GeneratedChunk:
        sec_path = list(section_path or [])
        enriched_body = text.strip()
        is_dual_table = False
        if cfg.get("verbalize_tables", True) and enriched_body.startswith("|") and "\n|" in enriched_body:
            verbal = verbalize_markdown_table(enriched_body)
            if verbal:
                enriched_body = f"{enriched_body}\n\nRingkasan Baris Tabel:\n{verbal}"
                is_dual_table = True
        formatted = _apply_context_prefix(enriched_body, title, sec_path, cfg)
        tok = estimate_tokens(formatted, tokenizer)
        sec_title = sec_path[-1] if sec_path else None
        art = article_ref or next((p for p in reversed(sec_path) if p.lower().startswith("pasal")), None)
        xrefs = extract_cross_references(enriched_body)
        ch = GeneratedChunk(
            temp_id=new_uuid(),
            chunk_index=len(out),
            content=formatted,
            token_count=tok,
            char_count=len(formatted),
            page_start=page_start,
            page_end=page_end,
            section_title=sec_title,
            section_path=sec_path,
            article_ref=art,
            parent_temp_id=parent_temp_id,
            is_parent=is_parent,
            strategy_used=strategy,
            source_reference={
                "source_file": source_file,
                "page_start": page_start,
                "page_end": page_end,
                "section_path": sec_path,
                "article": art,
                "cross_references": xrefs,
                "dual_indexed_table": is_dual_table,
            },
            metadata={**(doc_meta or {}), **(extra_meta or {})},
        )
        out.append(ch)
        return ch

    if strategy == "article_aware":
        # Group blocks by Pasal (or BAB/Section fallback) so articles are never split arbitrarily
        groups: list[dict[str, Any]] = []
        current_group: dict[str, Any] | None = None

        for b in blocks:
            b_content = str(b.get("content", "")).strip()
            if not b_content:
                continue
            b_type = str(b.get("type", "paragraph"))
            sec_path = list(b.get("section_path") or [])
            p_start = int(b.get("page_start", 1))
            p_end = int(b.get("page_end", p_start))
            art = next((p for p in reversed(sec_path) if p.lower().startswith("pasal")), None)

            starts_new_article = b_type == "article_heading" or RE_PASAL_HEADER.match(b_content) is not None
            if starts_new_article or current_group is None:
                if current_group:
                    groups.append(current_group)
                current_group = {
                    "blocks": [b_content],
                    "page_start": p_start,
                    "page_end": p_end,
                    "section_path": sec_path,
                    "article": art or (b_content if starts_new_article else None),
                }
            else:
                current_group["blocks"].append(b_content)
                current_group["page_end"] = max(current_group["page_end"], p_end)
                if sec_path and not current_group["section_path"]:
                    current_group["section_path"] = sec_path
        if current_group:
            groups.append(current_group)

        for grp in groups:
            full_article_text = "\n\n".join(grp["blocks"]).strip()
            tok = estimate_tokens(full_article_text, tokenizer)
            if tok <= max_size and not cfg.get("parent_child", False):
                add_chunk(
                    full_article_text,
                    page_start=grp["page_start"],
                    page_end=grp["page_end"],
                    section_path=grp["section_path"],
                    article_ref=grp["article"],
                )
            else:
                # Create parent chunk for the entire article, and split children cleanly on Ayat / paragraph boundaries
                parent = add_chunk(
                    full_article_text,
                    page_start=grp["page_start"],
                    page_end=grp["page_end"],
                    section_path=grp["section_path"],
                    article_ref=grp["article"],
                    is_parent=True,
                )
                # Split children respecting Ayat lines
                child_buf: list[str] = []
                child_tok = 0
                for blk_txt in grp["blocks"]:
                    btok = estimate_tokens(blk_txt, tokenizer)
                    if child_buf and child_tok + btok > chunk_size:
                        add_chunk(
                            "\n\n".join(child_buf),
                            page_start=grp["page_start"],
                            page_end=grp["page_end"],
                            section_path=grp["section_path"],
                            article_ref=grp["article"],
                            parent_temp_id=parent.temp_id,
                        )
                        child_buf = [blk_txt]
                        child_tok = btok
                    else:
                        child_buf.append(blk_txt)
                        child_tok += btok
                if child_buf:
                    add_chunk(
                        "\n\n".join(child_buf),
                        page_start=grp["page_start"],
                        page_end=grp["page_end"],
                        section_path=grp["section_path"],
                        article_ref=grp["article"],
                        parent_temp_id=parent.temp_id,
                    )

    elif strategy == "parent_child":
        parent_size = max(chunk_size * 2, int(cfg.get("parent_chunk_size", 1200)))
        parent_texts = _recursive_split(plain_text, parent_size, overlap, ["\n\n", "\n", ". ", " "], tokenizer)
        for pt in parent_texts:
            parent = add_chunk(pt, is_parent=True)
            child_texts = _recursive_split(pt, chunk_size, overlap, ["\n\n", "\n", ". ", " "], tokenizer)
            for ct in child_texts:
                add_chunk(ct, parent_temp_id=parent.temp_id)

    elif strategy in {"heading_based", "structure_aware", "table_aware", "custom_hybrid"}:
        # Group blocks by section_path while keeping tables intact when preserve_table=True
        buf_texts: list[str] = []
        buf_path: list[str] = []
        buf_p_start, buf_p_end = 1, 1

        def flush_section_buf() -> None:
            if not buf_texts:
                return
            joined = "\n\n".join(buf_texts)
            if estimate_tokens(joined, tokenizer) <= chunk_size:
                add_chunk(joined, page_start=buf_p_start, page_end=buf_p_end, section_path=buf_path)
            else:
                for piece in _recursive_split(joined, chunk_size, overlap, ["\n\n", "\n", ". ", " "], tokenizer):
                    add_chunk(piece, page_start=buf_p_start, page_end=buf_p_end, section_path=buf_path)
            buf_texts.clear()

        for b in blocks:
            b_content = str(b.get("content", "")).strip()
            if not b_content:
                continue
            b_type = str(b.get("type", "paragraph"))
            sec_path = list(b.get("section_path") or [])
            p_start = int(b.get("page_start", 1))
            p_end = int(b.get("page_end", p_start))

            if b_type == "table" and cfg.get("preserve_table", True):
                flush_section_buf()
                add_chunk(
                    b_content,
                    page_start=p_start,
                    page_end=p_end,
                    section_path=sec_path,
                    extra_meta={"block_type": "table"},
                )
                continue

            if buf_texts and sec_path != buf_path and (strategy in {"heading_based", "structure_aware", "custom_hybrid"}):
                flush_section_buf()

            if not buf_texts:
                buf_path = sec_path
                buf_p_start = p_start
                buf_p_end = p_end
            else:
                buf_p_end = max(buf_p_end, p_end)
            buf_texts.append(b_content)
        flush_section_buf()

    elif strategy == "markdown_aware":
        sections_md = re.split(r"(?m)^(?=#{1,6}\s+)", markdown_text or plain_text)
        for sec in sections_md:
            sec = sec.strip()
            if not sec:
                continue
            first_line = sec.splitlines()[0].lstrip("#").strip() if sec.startswith("#") else None
            sec_path = [first_line] if first_line else []
            for piece in _recursive_split(sec, chunk_size, overlap, ["\n\n", "\n", ". ", " "], tokenizer):
                add_chunk(piece, section_path=sec_path)

    elif strategy == "sentence_based":
        sentences = [s.strip() for s in RE_SENTENCE_SPLIT.split(plain_text.strip()) if s.strip()]
        buf: list[str] = []
        tok = 0
        for s in sentences:
            st = estimate_tokens(s, tokenizer)
            if buf and tok + st > chunk_size:
                add_chunk(" ".join(buf))
                buf = [s]
                tok = st
            else:
                buf.append(s)
                tok += st
        if buf:
            add_chunk(" ".join(buf))

    elif strategy == "paragraph_based":
        paras = [p.strip() for p in re.split(r"\n{2,}", plain_text.strip()) if p.strip()]
        buf = []
        tok = 0
        for p in paras:
            pt = estimate_tokens(p, tokenizer)
            if buf and tok + pt > chunk_size:
                add_chunk("\n\n".join(buf))
                buf = [p]
                tok = pt
            else:
                buf.append(p)
                tok += pt
        if buf:
            add_chunk("\n\n".join(buf))

    elif strategy == "semantic":
        paras = [p.strip() for p in re.split(r"\n{2,}", plain_text.strip()) if p.strip()]
        sim_threshold = float(cfg.get("semantic_threshold", 0.12))
        buf = []
        tok = 0
        for p in paras:
            pt = estimate_tokens(p, tokenizer)
            if buf:
                sim = _cosine_bow(buf[-1], p)
                if (sim < sim_threshold and tok >= min_size) or (tok + pt > chunk_size):
                    add_chunk("\n\n".join(buf))
                    buf = [p]
                    tok = pt
                    continue
            buf.append(p)
            tok += pt
        if buf:
            add_chunk("\n\n".join(buf))

    elif strategy in {"fixed_size", "sliding_window", "token_based"}:
        effective_overlap = overlap if strategy != "fixed_size" else 0
        for piece in _split_words_by_tokens(plain_text, chunk_size, effective_overlap, tokenizer):
            add_chunk(piece)

    else:  # default: recursive
        custom_sep = str(cfg.get("separator") or "\n\n")
        seps = [custom_sep, "\n\n", "\n", ". ", " "]
        for piece in _recursive_split(plain_text, chunk_size, overlap, seps, tokenizer):
            add_chunk(piece)

    # Fallback if blocks were empty
    if not out and plain_text.strip():
        for piece in _recursive_split(plain_text, chunk_size, overlap, ["\n\n", "\n", ". ", " "], tokenizer):
            add_chunk(piece)

    # Quality flag tagging (oversized, undersized, empty, duplicate, near_duplicate)
    seen_hashes: set[str] = set()
    kept_texts: list[str] = []
    for ch in out:
        flags: list[str] = []
        if not ch.content.strip():
            flags.append("empty_chunk")
        if not ch.is_parent and ch.token_count > max_size:
            flags.append("oversized_chunk")
        if not ch.is_parent and ch.token_count < min_size:
            flags.append("undersized_chunk")
        if ch.content_hash in seen_hashes:
            flags.append("duplicate_chunk")
        else:
            seen_hashes.add(ch.content_hash)
            if not ch.is_parent and len(kept_texts) < 150:
                if any(compute_near_duplicate_similarity(ch.content, prev) >= 0.92 for prev in kept_texts):
                    flags.append("near_duplicate_chunk")
                kept_texts.append(ch.content)
        ch.quality_flags = flags

    return out


def compute_chunk_statistics(chunks: list[dict[str, Any]], max_chunk_size: int = 1024, min_chunk_size: int = 40) -> dict[str, Any]:
    if not chunks:
        return {
            "total_chunks": 0,
            "avg_token_count": 0.0,
            "min_token_count": 0,
            "max_token_count": 0,
            "oversized_chunks": 0,
            "undersized_chunks": 0,
            "empty_chunks": 0,
            "duplicate_chunks": 0,
            "stale_chunks": 0,
            "approved_chunks": 0,
            "distribution": {"0-128": 0, "129-256": 0, "257-512": 0, "513-1024": 0, "1025+": 0},
        }
    tokens = [int(c.get("token_count", 0)) for c in chunks]
    seen: set[str] = set()
    dup_count = 0
    dist = {"0-128": 0, "129-256": 0, "257-512": 0, "513-1024": 0, "1025+": 0}
    for c in chunks:
        h = c.get("content_hash") or sha256_text(str(c.get("content", "")).strip())
        if h in seen:
            dup_count += 1
        else:
            seen.add(h)
        t = int(c.get("token_count", 0))
        if t <= 128:
            dist["0-128"] += 1
        elif t <= 256:
            dist["129-256"] += 1
        elif t <= 512:
            dist["257-512"] += 1
        elif t <= 1024:
            dist["513-1024"] += 1
        else:
            dist["1025+"] += 1

    return {
        "total_chunks": len(chunks),
        "avg_token_count": round(sum(tokens) / len(tokens), 2),
        "min_token_count": min(tokens),
        "max_token_count": max(tokens),
        "oversized_chunks": sum(1 for c in chunks if not c.get("is_parent") and int(c.get("token_count", 0)) > max_chunk_size),
        "undersized_chunks": sum(1 for c in chunks if not c.get("is_parent") and int(c.get("token_count", 0)) < min_chunk_size),
        "empty_chunks": sum(1 for c in chunks if not str(c.get("content", "")).strip()),
        "duplicate_chunks": dup_count,
        "stale_chunks": sum(1 for c in chunks if c.get("is_stale")),
        "approved_chunks": sum(1 for c in chunks if c.get("is_approved")),
        "distribution": dist,
    }
