"""Multi-format Document Parsers & Legacy Office Converter (LibreOffice headless)."""

import csv
import io
import json
import mimetypes
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import fitz  # PyMuPDF
from bs4 import BeautifulSoup
from docx import Document as DocxDocument
from openpyxl import load_workbook
from PIL import Image
from pptx import Presentation
from striprtf.striprtf import rtf_to_text

SUPPORTED_EXTENSIONS: set[str] = {
    ".pdf",
    ".docx",
    ".doc",
    ".xlsx",
    ".xls",
    ".csv",
    ".pptx",
    ".ppt",
    ".txt",
    ".md",
    ".markdown",
    ".html",
    ".htm",
    ".json",
    ".xml",
    ".jpg",
    ".jpeg",
    ".png",
    ".tiff",
    ".tif",
    ".webp",
    ".rtf",
    ".zip",
}

LEGACY_OFFICE_MAP: dict[str, str] = {
    ".doc": "docx",
    ".xls": "xlsx",
    ".ppt": "pptx",
}

IMAGE_EXTENSIONS: set[str] = {".jpg", ".jpeg", ".png", ".tiff", ".tif", ".webp"}


@dataclass
class ParsedPage:
    page_number: int
    page_type: str  # digital | scanned | mixed | empty
    raw_text: str
    needs_ocr: bool
    text_layer_quality: float | None = None
    tables: list[dict[str, Any]] = field(default_factory=list)
    images: list[dict[str, Any]] = field(default_factory=list)
    image_bytes_for_ocr: bytes | None = None
    preview_png_bytes: bytes | None = None
    quality_flags: list[str] = field(default_factory=list)


@dataclass
class ParseResult:
    is_supported: bool = True
    unsupported_reason: str | None = None
    is_password_protected: bool = False
    is_corrupt: bool = False
    corrupt_reason: str | None = None
    parser_used: str = "unknown"
    pages: list[ParsedPage] = field(default_factory=list)
    extracted_metadata: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def detect_mime_and_ext(filename: str, data: bytes) -> tuple[str, str]:
    ext = Path(filename).suffix.lower()
    mime, _ = mimetypes.guess_type(filename)
    # Magic-byte sniffing for critical formats to prevent spoofed extensions
    if data.startswith(b"%PDF"):
        mime = "application/pdf"
    elif data.startswith(b"\x89PNG\r\n\x1a\n"):
        mime = "image/png"
    elif data.startswith(b"\xff\xd8\xff"):
        mime = "image/jpeg"
    elif data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        mime = "image/webp"
    elif data.startswith((b"II*\x00", b"MM\x00*")):
        mime = "image/tiff"
    elif data.startswith(b"PK\x03\x04"):
        if ext == ".docx":
            mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        elif ext == ".xlsx":
            mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        elif ext == ".pptx":
            mime = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
        elif ext == ".zip":
            mime = "application/zip"
    return (mime or "application/octet-stream"), ext


def libreoffice_available() -> bool:
    return shutil.which("libreoffice") is not None or shutil.which("soffice") is not None


def docling_available() -> bool:
    try:
        import docling  # noqa: F401

        return True
    except ImportError:
        return False


def convert_legacy_office(data: bytes, ext: str) -> tuple[bytes | None, str | None, str | None]:
    """Convert legacy .doc/.xls/.ppt using LibreOffice headless if installed."""
    target_fmt = LEGACY_OFFICE_MAP.get(ext)
    if not target_fmt:
        return None, None, f"Not a legacy office extension: {ext}"
    lo_bin = shutil.which("libreoffice") or shutil.which("soffice")
    if not lo_bin:
        return (
            None,
            None,
            f"Format {ext.upper()} memerlukan LibreOffice headless untuk konversi ke .{target_fmt}, namun LibreOffice tidak terpasang pada host ini.",
        )
    with tempfile.TemporaryDirectory() as tmp:
        in_file = Path(tmp) / f"input{ext}"
        in_file.write_bytes(data)
        proc = subprocess.run(
            [lo_bin, "--headless", "--convert-to", target_fmt, "--outdir", tmp, str(in_file)],
            capture_output=True,
            timeout=120,
            check=False,
        )
        out_file = Path(tmp) / f"input.{target_fmt}"
        if proc.returncode != 0 or not out_file.exists():
            return None, None, f"LibreOffice conversion failed: {proc.stderr.decode(errors='ignore')}"
        return out_file.read_bytes(), f".{target_fmt}", None


def _table_to_markdown(rows: list[list[str]]) -> str:
    if not rows:
        return ""
    col_count = max(len(r) for r in rows)
    norm_rows = [
        [str(cell if cell is not None else "").replace("\n", " ").strip() for cell in r]
        + [""] * (col_count - len(r))
        for r in rows
    ]
    header = norm_rows[0]
    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(["---"] * col_count) + " |",
    ]
    for row in norm_rows[1:]:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def _assess_text_layer_quality(text: str) -> float:
    stripped = text.strip()
    if not stripped:
        return 0.0
    printable = sum(1 for c in stripped if c.isprintable() or c in "\n\r\t")
    alnum = sum(1 for c in stripped if c.isalnum())
    ratio_printable = printable / max(len(stripped), 1)
    ratio_alnum = alnum / max(len(stripped), 1)
    garbage_penalty = 0.3 if "\ufffd" in stripped else 0.0
    score = max(0.0, min(1.0, (0.6 * ratio_printable + 0.4 * min(1.0, ratio_alnum * 1.4)) - garbage_penalty))
    return round(score, 3)


def parse_pdf(data: bytes, config: dict[str, Any]) -> ParseResult:
    """Stream-parse PDF page by page with PyMuPDF; detect digital/scanned/mixed per page."""
    dpi = int(config.get("dpi", 150))
    render_preview = bool(config.get("render_preview", True))
    extract_tables = bool(config.get("extract_tables", True))

    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception as exc:
        return ParseResult(is_corrupt=True, corrupt_reason=f"PDF corrupt or unreadable: {exc}", parser_used="pymupdf")

    try:
        if doc.is_encrypted:
            # Try empty password check first
            if not doc.authenticate(""):
                return ParseResult(
                    is_password_protected=True,
                    parser_used="pymupdf",
                    warnings=["PDF dilindungi password dan tidak dapat diekstrak tanpa kata sandi."],
                )

        meta = doc.metadata or {}
        pages: list[ParsedPage] = []
        for idx in range(len(doc)):
            page = doc.load_page(idx)
            raw_text = page.get_text("text") or ""
            images_info = page.get_images(full=True)
            img_count = len(images_info)
            clean_len = len(raw_text.strip())
            quality = _assess_text_layer_quality(raw_text)

            flags: list[str] = []
            if clean_len < 25 and img_count > 0:
                page_type = "scanned"
                needs_ocr = True
            elif clean_len < 10 and img_count == 0:
                page_type = "empty"
                needs_ocr = False
                flags.append("empty_page")
            elif clean_len < 120 and img_count > 0:
                page_type = "mixed"
                needs_ocr = True
            elif quality < 0.55:
                page_type = "mixed"
                needs_ocr = True
                flags.append("low_text_layer_quality")
            else:
                page_type = "digital"
                needs_ocr = False

            tables_out: list[dict[str, Any]] = []
            if extract_tables and page_type in {"digital", "mixed"}:
                try:
                    found_tables = page.find_tables()
                    for t_idx, tbl in enumerate(found_tables.tables):
                        extracted = tbl.extract() or []
                        if extracted:
                            tables_out.append(
                                {
                                    "table_index": t_idx,
                                    "page": idx + 1,
                                    "rows": extracted,
                                    "markdown": _table_to_markdown(extracted),
                                }
                            )
                except Exception:
                    pass

            ocr_png: bytes | None = None
            preview_png: bytes | None = None
            if needs_ocr:
                pix = page.get_pixmap(dpi=max(dpi, 180))
                ocr_png = pix.tobytes("png")
            if render_preview:
                prev_pix = page.get_pixmap(dpi=110)
                preview_png = prev_pix.tobytes("png")

            pages.append(
                ParsedPage(
                    page_number=idx + 1,
                    page_type=page_type,
                    raw_text=raw_text,
                    needs_ocr=needs_ocr,
                    text_layer_quality=quality,
                    tables=tables_out,
                    images=[{"page": idx + 1, "image_index": i, "xref": im[0]} for i, im in enumerate(images_info)],
                    image_bytes_for_ocr=ocr_png,
                    preview_png_bytes=preview_png,
                    quality_flags=flags,
                )
            )

        return ParseResult(
            parser_used="pymupdf",
            pages=pages,
            extracted_metadata={
                "title": meta.get("title") or None,
                "author": meta.get("author") or None,
                "subject": meta.get("subject") or None,
                "creator": meta.get("creator") or None,
                "page_count": len(pages),
            },
        )
    finally:
        doc.close()


def parse_docx(data: bytes) -> ParseResult:
    try:
        doc = DocxDocument(io.BytesIO(data))
    except Exception as exc:
        return ParseResult(is_corrupt=True, corrupt_reason=f"DOCX invalid/corrupt: {exc}", parser_used="python-docx")

    lines: list[str] = []
    for p in doc.paragraphs:
        txt = p.text.strip()
        if not txt:
            continue
        style_name = (p.style.name if p.style else "").lower()
        if style_name.startswith("heading"):
            lvl = "".join(ch for ch in style_name if ch.isdigit())
            hashes = "#" * min(max(int(lvl) if lvl else 1, 1), 6)
            lines.append(f"{hashes} {txt}")
        else:
            lines.append(txt)

    tables_out: list[dict[str, Any]] = []
    for t_idx, table in enumerate(doc.tables):
        rows = [[cell.text.strip() for cell in row.cells] for row in table.rows]
        if rows:
            md = _table_to_markdown(rows)
            tables_out.append({"table_index": t_idx, "page": 1, "rows": rows, "markdown": md})
            lines.append("\n" + md)

    core = doc.core_properties
    return ParseResult(
        parser_used="python-docx",
        pages=[
            ParsedPage(
                page_number=1,
                page_type="digital" if lines else "empty",
                raw_text="\n\n".join(lines),
                needs_ocr=False,
                text_layer_quality=1.0 if lines else 0.0,
                tables=tables_out,
            )
        ],
        extracted_metadata={
            "title": core.title or None,
            "author": core.author or None,
            "category": core.category or None,
        },
    )


def parse_xlsx(data: bytes) -> ParseResult:
    try:
        wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    except Exception as exc:
        return ParseResult(is_corrupt=True, corrupt_reason=f"XLSX invalid/corrupt: {exc}", parser_used="openpyxl")

    pages: list[ParsedPage] = []
    try:
        for idx, sheet_name in enumerate(wb.sheetnames, start=1):
            ws = wb[sheet_name]
            rows: list[list[str]] = []
            for row in ws.iter_rows(values_only=True):
                vals = [str(v).strip() if v is not None else "" for v in row]
                if any(vals):
                    rows.append(vals)
            md = _table_to_markdown(rows) if rows else ""
            raw = f"# Sheet: {sheet_name}\n\n{md}" if md else f"# Sheet: {sheet_name}"
            pages.append(
                ParsedPage(
                    page_number=idx,
                    page_type="digital" if rows else "empty",
                    raw_text=raw,
                    needs_ocr=False,
                    text_layer_quality=1.0 if rows else 0.0,
                    tables=[{"table_index": 0, "sheet": sheet_name, "page": idx, "rows": rows, "markdown": md}]
                    if rows
                    else [],
                )
            )
    finally:
        wb.close()

    return ParseResult(parser_used="openpyxl", pages=pages, extracted_metadata={"sheet_count": len(pages)})


def parse_pptx(data: bytes) -> ParseResult:
    try:
        prs = Presentation(io.BytesIO(data))
    except Exception as exc:
        return ParseResult(is_corrupt=True, corrupt_reason=f"PPTX invalid/corrupt: {exc}", parser_used="python-pptx")

    pages: list[ParsedPage] = []
    for idx, slide in enumerate(prs.slides, start=1):
        lines: list[str] = []
        tables_out: list[dict[str, Any]] = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                txt = shape.text_frame.text.strip()
                if txt:
                    if shape == slide.shapes.title:
                        lines.insert(0, f"## Slide {idx}: {txt}")
                    else:
                        lines.append(txt)
            if shape.has_table:
                rows = [[cell.text.strip() for cell in r.cells] for r in shape.table.rows]
                if rows:
                    md = _table_to_markdown(rows)
                    tables_out.append({"table_index": len(tables_out), "page": idx, "rows": rows, "markdown": md})
                    lines.append(md)
        raw = "\n\n".join(lines)
        pages.append(
            ParsedPage(
                page_number=idx,
                page_type="digital" if raw else "empty",
                raw_text=raw,
                needs_ocr=False,
                text_layer_quality=1.0 if raw else 0.0,
                tables=tables_out,
            )
        )
    return ParseResult(parser_used="python-pptx", pages=pages, extracted_metadata={"slide_count": len(pages)})


def parse_html_or_xml(data: bytes, ext: str) -> ParseResult:
    text = data.decode("utf-8", errors="replace")
    parser = "xml" if ext == ".xml" else "lxml"
    soup = BeautifulSoup(text, parser)
    # Security: strip untrusted executable/embedded elements
    for bad_tag in soup(["script", "style", "iframe", "object", "embed", "noscript"]):
        bad_tag.decompose()

    title = soup.title.get_text(strip=True) if soup.title else None
    lines: list[str] = []
    tables_out: list[dict[str, Any]] = []

    if ext == ".xml":
        raw = soup.get_text("\n", strip=True)
    else:
        for el in soup.find_all(["h1", "h2", "h3", "h4", "p", "li", "table"]):
            if el.name in {"h1", "h2", "h3", "h4"}:
                lvl = int(el.name[1])
                lines.append(f"{'#' * lvl} {el.get_text(' ', strip=True)}")
            elif el.name == "table":
                rows = [
                    [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                    for tr in el.find_all("tr")
                ]
                rows = [r for r in rows if any(r)]
                if rows:
                    md = _table_to_markdown(rows)
                    tables_out.append({"table_index": len(tables_out), "page": 1, "rows": rows, "markdown": md})
                    lines.append(md)
            else:
                txt = el.get_text(" ", strip=True)
                if txt:
                    lines.append(txt)
        raw = "\n\n".join(lines) if lines else soup.get_text("\n", strip=True)

    return ParseResult(
        parser_used="beautifulsoup4",
        pages=[
            ParsedPage(
                page_number=1,
                page_type="digital" if raw.strip() else "empty",
                raw_text=raw,
                needs_ocr=False,
                text_layer_quality=1.0 if raw.strip() else 0.0,
                tables=tables_out,
            )
        ],
        extracted_metadata={"title": title},
    )


def parse_csv(data: bytes) -> ParseResult:
    text = data.decode("utf-8-sig", errors="replace")
    reader = csv.reader(io.StringIO(text))
    rows = [[cell.strip() for cell in row] for row in reader if any(cell.strip() for cell in row)]
    md = _table_to_markdown(rows) if rows else ""
    return ParseResult(
        parser_used="csv",
        pages=[
            ParsedPage(
                page_number=1,
                page_type="digital" if rows else "empty",
                raw_text=md,
                needs_ocr=False,
                text_layer_quality=1.0 if rows else 0.0,
                tables=[{"table_index": 0, "page": 1, "rows": rows, "markdown": md}] if rows else [],
            )
        ],
    )


def parse_text_based(data: bytes, ext: str) -> ParseResult:
    text = data.decode("utf-8-sig", errors="replace")
    if ext == ".json":
        try:
            obj = json.loads(text)
            text = json.dumps(obj, indent=2, ensure_ascii=False)
        except json.JSONDecodeError as exc:
            return ParseResult(is_corrupt=True, corrupt_reason=f"Invalid JSON: {exc}", parser_used="json")
    elif ext == ".rtf":
        try:
            text = rtf_to_text(text)
        except Exception as exc:
            return ParseResult(is_corrupt=True, corrupt_reason=f"Invalid RTF: {exc}", parser_used="striprtf")

    return ParseResult(
        parser_used="text_parser",
        pages=[
            ParsedPage(
                page_number=1,
                page_type="digital" if text.strip() else "empty",
                raw_text=text,
                needs_ocr=False,
                text_layer_quality=1.0 if text.strip() else 0.0,
            )
        ],
    )


def parse_image(data: bytes) -> ParseResult:
    try:
        img = Image.open(io.BytesIO(data))
        img.verify()
        img = Image.open(io.BytesIO(data))
        buf = io.BytesIO()
        img.convert("RGB").save(buf, format="PNG")
        png_bytes = buf.getvalue()
        width, height = img.size
    except Exception as exc:
        return ParseResult(is_corrupt=True, corrupt_reason=f"Image file corrupt: {exc}", parser_used="pillow")

    return ParseResult(
        parser_used="pillow_image",
        pages=[
            ParsedPage(
                page_number=1,
                page_type="scanned",
                raw_text="",
                needs_ocr=True,
                text_layer_quality=0.0,
                images=[{"page": 1, "width": width, "height": height}],
                image_bytes_for_ocr=png_bytes,
                preview_png_bytes=png_bytes,
            )
        ],
        extracted_metadata={"image_width": width, "image_height": height},
    )


def parse_document_bytes(filename: str, data: bytes, config: dict[str, Any] | None = None) -> ParseResult:
    """Dispatch document bytes to the appropriate parser adapter."""
    cfg = config or {}
    _mime, ext = detect_mime_and_ext(filename, data)

    if ext not in SUPPORTED_EXTENSIONS:
        return ParseResult(
            is_supported=False,
            unsupported_reason=f"Format berkas '{ext or 'tanpa ekstensi'}' tidak didukung oleh parser RAG-KMS.",
            parser_used="none",
        )

    if ext in LEGACY_OFFICE_MAP:
        converted, new_ext, err = convert_legacy_office(data, ext)
        if err or converted is None or new_ext is None:
            return ParseResult(
                is_supported=False,
                unsupported_reason=err or f"Konversi format legacy {ext} gagal.",
                parser_used="libreoffice",
            )
        data = converted
        ext = new_ext

    if ext == ".pdf":
        return parse_pdf(data, cfg)
    if ext == ".docx":
        return parse_docx(data)
    if ext == ".xlsx":
        return parse_xlsx(data)
    if ext == ".pptx":
        return parse_pptx(data)
    if ext == ".csv":
        return parse_csv(data)
    if ext in {".html", ".htm", ".xml"}:
        return parse_html_or_xml(data, ext)
    if ext in {".txt", ".md", ".markdown", ".json", ".rtf"}:
        return parse_text_based(data, ext)
    if ext in IMAGE_EXTENSIONS:
        return parse_image(data)

    return ParseResult(
        is_supported=False,
        unsupported_reason=f"Parser untuk ekstensi '{ext}' belum tersedia.",
        parser_used="none",
    )
