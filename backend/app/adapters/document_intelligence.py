"""Document Intelligence, Indonesian Regulation Structure Parser, Text Normalization & Intermediate JSON v1.0."""

import csv
import html
import io
import json
import re
import unicodedata
from collections import Counter
from typing import Any

from app.core.security import new_uuid

# Indonesian legal / regulatory patterns
RE_BAB = re.compile(r"^(BAB\s+[IVXLCDM0-9]+)\b(.*)$", re.IGNORECASE)
RE_BAGIAN = re.compile(r"^(Bagian\s+(?:Kesatu|Kedua|Ketiga|Keempat|Kelima|Keenam|Ketujuh|Kedelapan|Kesembilan|Kesepuluh|[A-Za-z0-9]+))\b(.*)$", re.IGNORECASE)
RE_PARAGRAF = re.compile(r"^(Paragraf\s+[0-9]+)\b(.*)$", re.IGNORECASE)
RE_PASAL = re.compile(r"^(Pasal\s+[0-9]+[A-Za-z]?)\b(.*)$", re.IGNORECASE)
RE_AYAT = re.compile(r"^\(([0-9]+)\)\s+(.+)$")
RE_HURUF = re.compile(r"^([a-z])\.\s+(.+)$")
RE_ANGKA = re.compile(r"^([0-9]+)\.\s+(.+)$")
RE_LAMPIRAN = re.compile(r"^(LAMPIRAN\s*[IVXLCDM0-9]*)\b(.*)$", re.IGNORECASE)
RE_MD_HEADING = re.compile(r"^(#{1,6})\s+(.+)$")
RE_CHAPTER = re.compile(r"^(Chapter\s+[0-9IVXLCDM]+|Section\s+[0-9.]+)\b(.*)$", re.IGNORECASE)
RE_NUMBERED_HEADING = re.compile(r"^([0-9]+(?:\.[0-9]+){1,3})\s+([A-Z].{2,100})$")
RE_BULLET = re.compile(r"^([\-\*\u2022\u25cf\u25aa])\s+(.+)$")
RE_PAGE_NUM = re.compile(r"^(?:halaman|hal\.?|page|p\.?)?\s*-?\s*\d{1,4}\s*-?$", re.IGNORECASE)

# Regulation metadata regexes
RE_REG_NAME = re.compile(
    r"(PERATURAN\s+(?:DAERAH|WALIKOTA|BUPATI|GUBERNUR|PEMERINTAH|MENTERI|PRESIDEN)|UNDANG-UNDANG|KEPUTUSAN\s+[A-Z ]+)[^\n]*",
    re.IGNORECASE,
)
RE_REG_NUM = re.compile(r"NOMOR\s+([0-9A-Za-z./-]+)\s+TAHUN\s+([0-9]{4})", re.IGNORECASE)
RE_REG_TENTANG = re.compile(r"TENTANG\s+([^\n]+(?:\n[A-Z0-9 ,./-]{4,})?)", re.IGNORECASE)
RE_REG_DATE = re.compile(r"(?:Ditetapkan|Diundangkan)[^\n]*?tanggal\s+([0-9]{1,2}\s+[A-Za-z]+\s+[0-9]{4})", re.IGNORECASE)
RE_REG_REF = re.compile(
    r"\b(?:Undang-Undang|UU|PP|Perda|Perwali|Perbup|Peraturan\s+(?:Pemerintah|Presiden|Menteri|Daerah|Walikota|Bupati|Gubernur))\s+Nomor\s+[0-9A-Za-z./-]+\s+Tahun\s+[0-9]{4}",
    re.IGNORECASE,
)
RE_INTERNAL_PASAL_REF = re.compile(
    r"\b(?:sebagaimana\s+dimaksud\s+(?:pada|dalam)\s+|sesuai\s+(?:dengan\s+)?|berdasarkan\s+|pada\s+|dalam\s+|dan\s+|atau\s+|serta\s+)(Pasal\s+[0-9]+[A-Za-z]?(?:\s+ayat\s*\([0-9]+\))?)",
    re.IGNORECASE,
)


def extract_cross_references(text: str) -> dict[str, list[str]]:
    """Extract internal article references (Pasal X / ayat Y) and external regulation references."""
    if not text:
        return {"internal_articles": [], "external_regulations": []}
    internal = sorted({re.sub(r"\s+", " ", m.group(1)).strip() for m in RE_INTERNAL_PASAL_REF.finditer(text)})
    external = sorted({re.sub(r"\s+", " ", r).strip() for r in RE_REG_REF.findall(text)})
    return {"internal_articles": internal[:25], "external_regulations": external[:25]}


def compute_near_duplicate_similarity(text_a: str, text_b: str, shingle_size: int = 5) -> float:
    """Fast deterministic Jaccard similarity over word k-shingles for near-duplicate detection."""
    wa = re.findall(r"[a-z0-9]+", (text_a or "").lower())
    wb = re.findall(r"[a-z0-9]+", (text_b or "").lower())
    if not wa or not wb:
        return 0.0
    if len(wa) < shingle_size or len(wb) < shingle_size:
        sa, sb = set(wa), set(wb)
    else:
        sa = {" ".join(wa[i : i + shingle_size]) for i in range(len(wa) - shingle_size + 1)}
        sb = {" ".join(wb[i : i + shingle_size]) for i in range(len(wb) - shingle_size + 1)}
    union = sa | sb
    return round(len(sa & sb) / len(union), 4) if union else 0.0


def detect_language_simple(text: str) -> str:
    """Lightweight offline language detector focusing on Indonesian vs English."""
    sample = text[:5000].lower()
    words = re.findall(r"[a-z]+", sample)
    if not words:
        return "id"
    id_markers = {"yang", "dan", "dengan", "untuk", "dalam", "pasal", "peraturan", "atau", "adalah", "pada", "dari", "tidak", "dapat"}
    en_markers = {"the", "and", "with", "for", "that", "this", "from", "are", "was", "have", "which", "section", "shall"}
    id_score = sum(1 for w in words if w in id_markers)
    en_score = sum(1 for w in words if w in en_markers)
    if en_score > id_score * 1.25 and en_score >= 5:
        return "en"
    return "id"


def extract_regulation_metadata(full_text: str) -> dict[str, Any]:
    """Extract Indonesian regulatory metadata if patterns exist."""
    meta: dict[str, Any] = {}
    head = full_text[:3000]
    m_name = RE_REG_NAME.search(head)
    if m_name:
        meta["regulation_name"] = re.sub(r"\s+", " ", m_name.group(0)).strip()
    m_num = RE_REG_NUM.search(head)
    if m_num:
        meta["regulation_number"] = m_num.group(1).strip()
        meta["regulation_year"] = int(m_num.group(2))
    m_tentang = RE_REG_TENTANG.search(head)
    if m_tentang:
        meta["subject"] = re.sub(r"\s+", " ", m_tentang.group(1)).strip()
    m_date = RE_REG_DATE.search(full_text[-3000:])
    if m_date:
        meta["enactment_date_text"] = m_date.group(1).strip()
    refs = sorted(set(re.sub(r"\s+", " ", r).strip() for r in RE_REG_REF.findall(full_text)))
    if refs:
        meta["cross_references"] = refs[:50]
    return meta


def normalize_pages_text(
    page_texts: list[tuple[int, str]],
    config: dict[str, Any] | None = None,
) -> tuple[list[tuple[int, str]], dict[str, Any]]:
    """
    Configurable text cleaning & normalization preserving legal numbers, units, tables, and structure.
    Never rewrites meaning via LLM.
    """
    cfg = {
        "unicode_nfc": True,
        "normalize_whitespace": True,
        "fix_line_breaks": True,
        "fix_hyphenation": True,
        "remove_repeated_headers": True,
        "remove_repeated_footers": True,
        "separate_page_numbers": True,
        "remove_empty_paragraphs": True,
        "normalize_bullets": True,
        "clean_html_tags": True,
        **(config or {}),
    }
    report: dict[str, Any] = {
        "removed_headers": [],
        "removed_footers": [],
        "removed_page_numbers": 0,
        "duplicate_paragraphs_flagged": 0,
    }

    # Detect repeated headers/footers across >= 3 pages
    first_lines: Counter[str] = Counter()
    last_lines: Counter[str] = Counter()
    if len(page_texts) >= 3:
        for _pno, txt in page_texts:
            lines = [ln.strip() for ln in txt.splitlines() if ln.strip()]
            if lines:
                first_lines[lines[0]] += 1
                last_lines[lines[-1]] += 1

    threshold = max(3, int(len(page_texts) * 0.6))
    repeated_headers = {k for k, v in first_lines.items() if v >= threshold and len(k) < 120} if cfg["remove_repeated_headers"] else set()
    repeated_footers = {k for k, v in last_lines.items() if v >= threshold and len(k) < 120} if cfg["remove_repeated_footers"] else set()
    report["removed_headers"] = sorted(repeated_headers)
    report["removed_footers"] = sorted(repeated_footers)

    cleaned_pages: list[tuple[int, str]] = []
    seen_paragraphs: set[str] = set()

    for page_num, raw in page_texts:
        txt = raw or ""
        if cfg["unicode_nfc"]:
            txt = unicodedata.normalize("NFC", txt)
        if cfg["clean_html_tags"] and "<" in txt and ">" in txt:
            # Remove dangerous/stray HTML tags without touching math inequalities like x < 5
            txt = re.sub(r"</?(?:script|style|div|span|br|p|font|iframe|object)[^>]*>", " ", txt, flags=re.IGNORECASE)
        if cfg["fix_hyphenation"]:
            txt = re.sub(r"([A-Za-z])-\n([a-z])", r"\1\2", txt)

        lines = txt.splitlines()
        out_lines: list[str] = []
        for idx, line in enumerate(lines):
            stripped = line.strip()
            if idx == 0 and stripped in repeated_headers:
                continue
            if idx == len(lines) - 1 and stripped in repeated_footers:
                continue
            if cfg["separate_page_numbers"] and stripped and RE_PAGE_NUM.match(stripped):
                report["removed_page_numbers"] += 1
                continue
            if cfg["normalize_bullets"] and stripped:
                m_b = RE_BULLET.match(stripped)
                if m_b:
                    stripped = f"- {m_b.group(2)}"
            if cfg["normalize_whitespace"] and stripped and not stripped.startswith("|"):
                stripped = re.sub(r"[ \t]+", " ", stripped)
            out_lines.append(stripped)

        # Group into paragraphs while preserving structural headings/pasal/tables/lists
        paragraphs: list[str] = []
        buf: list[str] = []

        def flush_buf(
            _buf: list[str] = buf,
            _paragraphs: list[str] = paragraphs,
            _fix: bool = bool(cfg["fix_line_breaks"]),
        ) -> None:
            if not _buf:
                return
            joined = " ".join(_buf).strip() if _fix else "\n".join(_buf).strip()
            if joined:
                _paragraphs.append(joined)
            _buf.clear()

        for ln in out_lines:
            if not ln:
                flush_buf()
                continue
            is_structural = bool(
                ln.startswith(("#", "|", "- "))
                or RE_BAB.match(ln)
                or RE_BAGIAN.match(ln)
                or RE_PARAGRAF.match(ln)
                or RE_PASAL.match(ln)
                or RE_AYAT.match(ln)
                or RE_HURUF.match(ln)
                or RE_ANGKA.match(ln)
                or RE_LAMPIRAN.match(ln)
                or RE_CHAPTER.match(ln)
                or RE_NUMBERED_HEADING.match(ln)
            )
            if is_structural:
                flush_buf()
                paragraphs.append(ln)
            else:
                buf.append(ln)
        flush_buf()

        if cfg["remove_empty_paragraphs"]:
            paragraphs = [p for p in paragraphs if p.strip()]

        for p in paragraphs:
            if len(p) > 60:
                norm_key = re.sub(r"\s+", " ", p.lower())
                if norm_key in seen_paragraphs:
                    report["duplicate_paragraphs_flagged"] += 1
                else:
                    seen_paragraphs.add(norm_key)

        cleaned_pages.append((page_num, "\n\n".join(paragraphs)))

    return cleaned_pages, report


def analyze_document_structure(
    *,
    document_id: str,
    document_version: int,
    title: str,
    source_file: str,
    document_type: str,
    page_texts: list[tuple[int, str]],
    tables: list[dict[str, Any]] | None = None,
    images: list[dict[str, Any]] | None = None,
    metadata: dict[str, Any] | None = None,
    processing_metadata: dict[str, Any] | None = None,
    quality_report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Build structured sections, blocks, Markdown, and parser-independent Intermediate Document Format v1.0.
    Preserves reading order, page provenance, and Indonesian regulatory hierarchy (BAB/Bagian/Paragraf/Pasal/Ayat).
    """
    full_text = "\n\n".join(txt for _, txt in page_texts if txt.strip())
    language = detect_language_simple(full_text)
    reg_meta = extract_regulation_metadata(full_text)

    if document_type == "general" and (reg_meta.get("regulation_name") or RE_PASAL.search(full_text)):
        detected_doc_type = "regulation"
    else:
        detected_doc_type = document_type

    sections: list[dict[str, Any]] = []
    blocks: list[dict[str, Any]] = []
    md_lines: list[str] = [f"# {title}"]

    # Track current hierarchy stack by level
    hierarchy: dict[int, str] = {}
    reading_order = 0

    def current_section_path() -> list[str]:
        return [hierarchy[lvl] for lvl in sorted(hierarchy.keys())]

    def set_section(level: int, sec_type: str, numbering: str | None, heading_text: str, page_num: int) -> dict[str, Any]:
        nonlocal reading_order
        # Clear deeper levels
        for k in list(hierarchy.keys()):
            if k >= level:
                del hierarchy[k]
        hierarchy[level] = heading_text
        sec = {
            "section_id": new_uuid(),
            "section_type": sec_type,
            "numbering": numbering,
            "title": heading_text,
            "level": level,
            "page_start": page_num,
            "page_end": page_num,
            "reading_order": reading_order,
            "section_path": current_section_path(),
        }
        sections.append(sec)
        return sec

    for page_num, text in page_texts:
        if not text.strip():
            continue
        # Ensure standalone Markdown/Pasal/BAB heading lines are split cleanly even if followed by single \n
        separated = re.sub(
            r"(?m)^((?:#{1,6}\s+.+|(?:BAB\s+[IVXLCDM0-9]+|Pasal\s+[0-9]+[A-Za-z]?)\b[^\n]*))\n(?!\n)",
            r"\1\n\n",
            text,
        )
        paras = [p.strip() for p in re.split(r"\n{2,}", separated) if p.strip()]
        for para in paras:
            reading_order += 1
            block_type = "paragraph"
            sec_ref: dict[str, Any] | None = None

            if m := RE_BAB.match(para):
                sec_ref = set_section(1, "bab", m.group(1).upper(), para, page_num)
                block_type = "heading"
                md_lines.append(f"\n## {para}")
            elif m := RE_BAGIAN.match(para):
                sec_ref = set_section(2, "bagian", m.group(1), para, page_num)
                block_type = "heading"
                md_lines.append(f"\n### {para}")
            elif m := RE_PARAGRAF.match(para):
                sec_ref = set_section(3, "paragraf", m.group(1), para, page_num)
                block_type = "heading"
                md_lines.append(f"\n#### {para}")
            elif m := RE_PASAL.match(para):
                sec_ref = set_section(4, "pasal", m.group(1), para, page_num)
                block_type = "article_heading"
                md_lines.append(f"\n#### {para}")
            elif m := RE_LAMPIRAN.match(para):
                sec_ref = set_section(1, "lampiran", m.group(1).upper(), para, page_num)
                block_type = "appendix"
                md_lines.append(f"\n## {para}")
            elif m := RE_MD_HEADING.match(para):
                lvl = len(m.group(1))
                hd_title = m.group(2).strip()
                if mp := RE_PASAL.match(hd_title):
                    sec_ref = set_section(4, "pasal", mp.group(1), hd_title, page_num)
                    block_type = "article_heading"
                else:
                    sec_ref = set_section(lvl, "heading", None, hd_title, page_num)
                    block_type = "heading"
                md_lines.append(f"\n{para}")
            elif m := RE_CHAPTER.match(para):
                sec_ref = set_section(1, "chapter", m.group(1), para, page_num)
                block_type = "heading"
                md_lines.append(f"\n## {para}")
            elif m := RE_NUMBERED_HEADING.match(para):
                lvl = min(6, m.group(1).count(".") + 1)
                sec_ref = set_section(lvl, "section", m.group(1), para, page_num)
                block_type = "heading"
                md_lines.append(f"\n{'#' * (lvl + 1)} {para}")
            elif para.startswith("|") and "\n|" in para:
                block_type = "table"
                md_lines.append(f"\n{para}")
            elif RE_AYAT.match(para):
                block_type = "clause_ayat"
                md_lines.append(para)
            elif RE_HURUF.match(para) or RE_ANGKA.match(para) or para.startswith("- "):
                block_type = "list_item"
                md_lines.append(para)
            else:
                md_lines.append(para)

            path = current_section_path()
            article_ref = next((p for p in reversed(path) if p.lower().startswith("pasal")), None)
            blocks.append(
                {
                    "block_id": new_uuid(),
                    "type": block_type,
                    "content": para,
                    "page_start": page_num,
                    "page_end": page_num,
                    "section_path": path,
                    "section_id": sec_ref["section_id"] if sec_ref else (sections[-1]["section_id"] if sections else None),
                    "reading_order": reading_order,
                    "source_reference": {
                        "source_file": source_file,
                        "page": page_num,
                        "section_path": path,
                        "article": article_ref,
                    },
                    "quality_flags": [],
                }
            )

    # Update page_end on sections
    for idx, sec in enumerate(sections):
        if idx + 1 < len(sections):
            sec["page_end"] = max(sec["page_start"], sections[idx + 1]["page_start"])
        elif page_texts:
            sec["page_end"] = max(sec["page_start"], page_texts[-1][0])

    merged_meta = {**(metadata or {})}
    if reg_meta:
        merged_meta["regulation"] = reg_meta

    intermediate = {
        "schema_version": "1.0",
        "document_id": document_id,
        "document_version": document_version,
        "title": title,
        "source_file": source_file,
        "language": language,
        "document_type": detected_doc_type,
        "metadata": merged_meta,
        "pages": [{"page_number": pno, "char_count": len(txt)} for pno, txt in page_texts],
        "sections": sections,
        "blocks": blocks,
        "tables": tables or [],
        "images": images or [],
        "processing_metadata": processing_metadata or {},
        "quality_report": quality_report or {},
    }
    return {
        "language": language,
        "document_type": detected_doc_type,
        "regulation_metadata": reg_meta,
        "plain_text": full_text,
        "markdown_text": "\n\n".join(md_lines),
        "intermediate_json": intermediate,
        "sections": sections,
        "blocks": blocks,
    }


def export_intermediate_document(
    intermediate_json: dict[str, Any],
    markdown_text: str,
    plain_text: str,
    fmt: str,
    chunks: list[dict[str, Any]] | None = None,
) -> tuple[bytes, str, str]:
    """Export intermediate document to TXT, Markdown, JSON, JSONL, CSV, or HTML."""
    fmt = fmt.lower()
    if fmt == "txt":
        return plain_text.encode("utf-8"), "text/plain; charset=utf-8", "txt"
    if fmt in {"md", "markdown"}:
        return markdown_text.encode("utf-8"), "text/markdown; charset=utf-8", "md"
    if fmt == "json":
        return (
            json.dumps(intermediate_json, indent=2, ensure_ascii=False).encode("utf-8"),
            "application/json; charset=utf-8",
            "json",
        )
    if fmt == "jsonl":
        items = chunks if chunks else intermediate_json.get("blocks", [])
        lines = [json.dumps(item, ensure_ascii=False) for item in items]
        return "\n".join(lines).encode("utf-8"), "application/x-ndjson; charset=utf-8", "jsonl"
    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        if chunks:
            writer.writerow(["chunk_id", "chunk_index", "page_start", "page_end", "section", "article", "token_count", "content"])
            for c in chunks:
                writer.writerow([
                    c.get("id", ""),
                    c.get("chunk_index", ""),
                    c.get("page_start", ""),
                    c.get("page_end", ""),
                    c.get("section_title", ""),
                    c.get("article_ref", ""),
                    c.get("token_count", ""),
                    c.get("content", ""),
                ])
        else:
            writer.writerow(["block_id", "type", "page_start", "page_end", "section_path", "content"])
            for b in intermediate_json.get("blocks", []):
                writer.writerow([
                    b.get("block_id", ""),
                    b.get("type", ""),
                    b.get("page_start", ""),
                    b.get("page_end", ""),
                    " > ".join(b.get("section_path", [])),
                    b.get("content", ""),
                ])
        return buf.getvalue().encode("utf-8"), "text/csv; charset=utf-8", "csv"
    if fmt == "html":
        title = html.escape(str(intermediate_json.get("title", "Document")))
        body_parts = [f"<h1>{title}</h1>"]
        for b in intermediate_json.get("blocks", []):
            content = html.escape(str(b.get("content", "")))
            btype = b.get("type", "paragraph")
            if btype in {"heading", "article_heading", "appendix"}:
                body_parts.append(f"<h2>{content}</h2>")
            else:
                body_parts.append(f"<p>{content}</p>")
        doc_html = (
            "<!DOCTYPE html><html lang='id'><head><meta charset='utf-8'>"
            f"<title>{title}</title></head><body>{''.join(body_parts)}</body></html>"
        )
        return doc_html.encode("utf-8"), "text/html; charset=utf-8", "html"
    raise ValueError(f"Unsupported export format: {fmt}")
