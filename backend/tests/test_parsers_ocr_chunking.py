"""Unit & Integration Tests for Multi-Format Parsers, RapidOCR, Document Intelligence & 14 Chunking Strategies."""

from pathlib import Path

from app.adapters.chunking import CHUNKING_STRATEGIES, compute_chunk_statistics, run_chunking_engine
from app.adapters.document_intelligence import (
    analyze_document_structure,
    export_intermediate_document,
    normalize_pages_text,
)
from app.adapters.ocr import RapidOCRAdapter
from app.adapters.parsers import parse_document_bytes


def test_parse_all_supported_formats(sample_dataset: dict[str, str]) -> None:
    # 1. Digital PDF
    pdf_res = parse_document_bytes("perda.pdf", Path(sample_dataset["digital_pdf"]).read_bytes())
    assert pdf_res.is_supported and not pdf_res.is_corrupt
    assert len(pdf_res.pages) == 2
    assert pdf_res.pages[0].page_type == "digital"
    assert not pdf_res.pages[0].needs_ocr
    assert "Pasal 1" in pdf_res.pages[0].raw_text

    # 2. Scanned PDF (must detect scanned & require OCR)
    scan_res = parse_document_bytes("scan.pdf", Path(sample_dataset["scanned_pdf"]).read_bytes())
    assert len(scan_res.pages) == 1
    assert scan_res.pages[0].page_type == "scanned"
    assert scan_res.pages[0].needs_ocr is True
    assert scan_res.pages[0].image_bytes_for_ocr is not None

    # 3. Mixed PDF (Page 1 digital, Page 2 scanned)
    mix_res = parse_document_bytes("mixed.pdf", Path(sample_dataset["mixed_pdf"]).read_bytes())
    assert len(mix_res.pages) == 2
    assert mix_res.pages[0].needs_ocr is False
    assert mix_res.pages[1].needs_ocr is True

    # 4. DOCX with table
    docx_res = parse_document_bytes("sop.docx", Path(sample_dataset["docx"]).read_bytes())
    assert "SOP Pelayanan Pengaduan" in docx_res.pages[0].raw_text
    assert len(docx_res.pages[0].tables) == 1

    # 5. XLSX
    xlsx_res = parse_document_bytes("tarif.xlsx", Path(sample_dataset["xlsx"]).read_bytes())
    assert "Izin Usaha Mikro" in xlsx_res.pages[0].raw_text
    assert len(xlsx_res.pages[0].tables) == 1

    # 6. PPTX
    pptx_res = parse_document_bytes("slides.pptx", Path(sample_dataset["pptx"]).read_bytes())
    assert "Arsitektur RAG" in pptx_res.pages[0].raw_text

    # 7. HTML with untrusted <script> tag MUST strip script content (XSS security!)
    html_res = parse_document_bytes("table.html", Path(sample_dataset["html_tabular"]).read_bytes())
    assert "Portal Perizinan" in html_res.pages[0].raw_text
    assert "XSS_SHOULD_BE_STRIPPED" not in html_res.pages[0].raw_text
    assert "<script>" not in html_res.pages[0].raw_text

    # 8. Corrupt PDF
    corrupt_res = parse_document_bytes("corrupt.pdf", Path(sample_dataset["corrupt_pdf"]).read_bytes())
    assert corrupt_res.is_corrupt is True

    # 9. Unsupported extension reported honestly
    unsup = parse_document_bytes("archive.xyz", b"random binary")
    assert unsup.is_supported is False
    assert unsup.unsupported_reason


def test_real_rapidocr_on_scanned_pdf_and_image(sample_dataset: dict[str, str]) -> None:
    adapter = RapidOCRAdapter()
    assert adapter.is_available() is True

    # Run real OCR on scanned PNG image
    img_bytes = Path(sample_dataset["image_png"]).read_bytes()
    res = adapter.run_on_image_bytes(img_bytes, {"contrast": True})
    assert "PENGUMUMAN" in res.text.upper() or "KOMINFO" in res.text.upper()
    assert res.confidence is not None
    assert 0.0 < res.confidence <= 1.0
    assert len(res.bounding_boxes) > 0

    # Run real OCR on scanned PDF page rendered by PyMuPDF
    scan_parse = parse_document_bytes("scan.pdf", Path(sample_dataset["scanned_pdf"]).read_bytes())
    ocr_res = adapter.run_on_image_bytes(scan_parse.pages[0].image_bytes_for_ocr or b"")
    assert "SURAT EDARAN" in ocr_res.text.upper() or "ARSIP" in ocr_res.text.upper()
    assert ocr_res.confidence is not None


def test_document_intelligence_normalization_and_exports(sample_dataset: dict[str, str]) -> None:
    # Repeated header/footer removal across 3 pages while preserving Pasal/Ayat
    raw_pages = [
        (1, "HEADER INSTANSI RESMI\nPERATURAN DAERAH NOMOR 7 TAHUN 2026\nTENTANG PERIZINAN\nBAB I KETENTUAN\nPasal 1\n(1) Izin usaha adalah legalitas resmi.\n- 1 -"),
        (2, "HEADER INSTANSI RESMI\nPasal 2\n(1) Verifikasi paling lambat 3 hari kerja.\n- 2 -"),
        (3, "HEADER INSTANSI RESMI\nPasal 3\n(1) Biaya retribusi sebesar Rp 0.\n- 3 -"),
    ]
    cleaned, report = normalize_pages_text(raw_pages)
    assert "HEADER INSTANSI RESMI" in report["removed_headers"]
    assert report["removed_page_numbers"] == 3
    assert "Pasal 1" in cleaned[0][1]
    assert "Rp 0" in cleaned[2][1]

    struct = analyze_document_structure(
        document_id="doc-1",
        document_version=1,
        title="Perda 7/2026",
        source_file="perda.pdf",
        document_type="general",
        page_texts=cleaned,
    )
    assert struct["document_type"] == "regulation"
    assert struct["language"] == "id"
    assert struct["regulation_metadata"].get("regulation_number") == "7"
    assert struct["regulation_metadata"].get("regulation_year") == 2026
    assert any(s["section_type"] == "pasal" for s in struct["sections"])

    # Verify all 6 export formats
    for fmt in ("txt", "md", "json", "jsonl", "csv", "html"):
        data, media_type, ext = export_intermediate_document(
            struct["intermediate_json"], struct["markdown_text"], struct["plain_text"], fmt
        )
        assert len(data) > 20
        assert media_type
        assert ext


def test_all_14_chunking_strategies(sample_dataset: dict[str, str]) -> None:
    text = Path(sample_dataset["regulation_md"]).read_text(encoding="utf-8")
    struct = analyze_document_structure(
        document_id="doc-reg",
        document_version=1,
        title="Perwali Keamanan Data",
        source_file="perwali.md",
        document_type="regulation",
        page_texts=[(1, text)],
    )
    assert len(CHUNKING_STRATEGIES) == 14

    for strat in CHUNKING_STRATEGIES:
        chunks = run_chunking_engine(
            intermediate_json=struct["intermediate_json"],
            plain_text=struct["plain_text"],
            markdown_text=struct["markdown_text"],
            config={"strategy": strat["key"], "chunk_size": 120, "chunk_overlap": 20, "parent_child": True},
        )
        assert len(chunks) >= 1, f"Strategy {strat['key']} returned 0 chunks"
        stats = compute_chunk_statistics([{"content": c.content, "token_count": c.token_count, "content_hash": c.content_hash, "is_parent": c.is_parent} for c in chunks])
        assert stats["total_chunks"] == len(chunks)

    # Specifically verify article_aware preserves Pasal refs & parent-child links
    art_chunks = run_chunking_engine(
        intermediate_json=struct["intermediate_json"],
        plain_text=struct["plain_text"],
        markdown_text=struct["markdown_text"],
        config={"strategy": "article_aware", "chunk_size": 120, "chunk_overlap": 16, "parent_child": True},
    )
    assert any(c.article_ref and "Pasal" in c.article_ref for c in art_chunks)
    assert any(c.is_parent for c in art_chunks)
    assert any(c.parent_temp_id is not None for c in art_chunks)
