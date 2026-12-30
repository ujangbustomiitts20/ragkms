"""Performance Benchmark: 1,000-Page PDF Streaming Parse, Normalization & Article-Aware Chunking."""

import json
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path

import fitz
import psutil

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.adapters.chunking import run_chunking_engine
from app.adapters.document_intelligence import analyze_document_structure, normalize_pages_text
from app.adapters.parsers import parse_pdf


def build_1000_page_pdf(out_path: Path, num_pages: int = 1000) -> int:
    doc = fitz.open()
    for i in range(1, num_pages + 1):
        page = doc.new_page(width=595, height=842)
        bab_num = ((i - 1) // 50) + 1
        body = (
            f"HEADER RESMI PERATURAN DAERAH TAHUN 2026\n"
            f"BAB {bab_num} KETENTUAN PENYELENGGARAAN BAGIAN {bab_num}\n"
            f"Pasal {i}\n"
            f"(1) Setiap perangkat daerah wajib melaksanakan pengelolaan arsip elektronik secara terpadu "
            f"dan terverifikasi pada halaman {i} sesuai standar operasional prosedur.\n"
            f"(2) Batas waktu penyelesaian layanan pada pasal {i} adalah paling lambat {(i % 5) + 1} hari kerja "
            f"sejak dokumen pemohon dinyatakan lengkap secara administratif.\n"
            f"- {i} -\n"
        )
        page.insert_text((50, 70), body, fontsize=10)
    doc.save(str(out_path), deflate=True)
    doc.close()
    return out_path.stat().st_size


def main() -> None:
    proc = psutil.Process()
    rss_start_mb = proc.memory_info().rss / (1024 * 1024)

    with tempfile.TemporaryDirectory() as tmp:
        pdf_path = Path(tmp) / "benchmark_1000_pages.pdf"
        t_gen = time.perf_counter()
        size_bytes = build_1000_page_pdf(pdf_path, num_pages=1000)
        gen_ms = int((time.perf_counter() - t_gen) * 1000)

        tracemalloc.start()
        t0 = time.perf_counter()
        raw_bytes = pdf_path.read_bytes()
        # Disable preview PNG rendering during high-volume batch benchmark (render on demand in Review)
        parse_res = parse_pdf(raw_bytes, {"render_preview": False, "extract_tables": False})
        parse_ms = int((time.perf_counter() - t0) * 1000)

        t1 = time.perf_counter()
        page_tuples = [(p.page_number, p.raw_text) for p in parse_res.pages]
        cleaned, norm_report = normalize_pages_text(page_tuples)
        norm_ms = int((time.perf_counter() - t1) * 1000)

        t2 = time.perf_counter()
        struct = analyze_document_structure(
            document_id="bench-1000",
            document_version=1,
            title="Benchmark Perda 1000 Halaman",
            source_file="benchmark_1000_pages.pdf",
            document_type="regulation",
            page_texts=cleaned,
        )
        struct_ms = int((time.perf_counter() - t2) * 1000)

        t3 = time.perf_counter()
        chunks = run_chunking_engine(
            intermediate_json=struct["intermediate_json"],
            plain_text=struct["plain_text"],
            markdown_text=struct["markdown_text"],
            config={"strategy": "article_aware", "chunk_size": 512, "chunk_overlap": 64, "parent_child": False},
        )
        chunk_ms = int((time.perf_counter() - t3) * 1000)

        _cur, peak_py_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        rss_end_mb = proc.memory_info().rss / (1024 * 1024)

    report = {
        "pages": len(parse_res.pages),
        "pdf_size_kb": round(size_bytes / 1024, 1),
        "generate_pdf_ms": gen_ms,
        "parse_1000_pages_ms": parse_ms,
        "normalize_ms": norm_ms,
        "structure_analysis_ms": struct_ms,
        "chunking_ms": chunk_ms,
        "total_pipeline_ms": parse_ms + norm_ms + struct_ms + chunk_ms,
        "removed_headers_detected": norm_report["removed_headers"],
        "removed_page_numbers": norm_report["removed_page_numbers"],
        "sections_detected": len(struct["sections"]),
        "blocks_detected": len(struct["blocks"]),
        "chunks_created": len(chunks),
        "peak_python_heap_mb": round(peak_py_bytes / (1024 * 1024), 2),
        "rss_delta_mb": round(max(0.0, rss_end_mb - rss_start_mb), 2),
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
