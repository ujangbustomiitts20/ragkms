"""Live User Manual, Embedded Screenshots & Downloadable PDF Endpoints."""

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

router = APIRouter(prefix="/manuals", tags=["User Manuals (Live & PDF)"])

REPO_ROOT = Path(__file__).resolve().parents[4]
MANUALS_DIR = REPO_ROOT / "docs" / "manuals"
SCREENSHOTS_DIR = MANUALS_DIR / "screenshots"
PDF_DIR = MANUALS_DIR / "pdf"

MANUAL_CATALOG: list[dict[str, str]] = [
    {
        "slug": "complete",
        "role": "all",
        "title": "User Manual Lengkap (Semua Role)",
        "description": "Indeks utama, matriks hak akses, dan gabungan panduan Operator, Reviewer, Developer, Administrator, serta Troubleshooting.",
        "md_file": "USER_MANUAL.md",
        "pdf_file": "RAG-KMS_User_Manual_Lengkap.pdf",
    },
    {
        "slug": "operator",
        "role": "operator",
        "title": "Panduan Role Operator",
        "description": "Langkah 1–8: Dashboard Wizard, Knowledge Base, Import Dokumen, Processing Center, Document Review 3 Panel + OCR, Chunk Editor, Metadata.",
        "md_file": "OPERATOR_MANUAL.md",
        "pdf_file": "RAG-KMS_Manual_Operator.pdf",
    },
    {
        "slug": "reviewer",
        "role": "reviewer",
        "title": "Panduan Role Reviewer",
        "description": "Approval Workflow, Data Quality 4 Pilar & Evaluation Dataset nyata, Retrieval Playground, Publikasi & Rollback.",
        "md_file": "REVIEWER_MANUAL.md",
        "pdf_file": "RAG-KMS_Manual_Reviewer.pdf",
    },
    {
        "slug": "developer",
        "role": "developer",
        "title": "Panduan Role Developer / API Consumer",
        "description": "Perbandingan Retrieval Side-by-Side, API Key terbatas per KB, contoh cURL, Python, LangChain, LlamaIndex, dan FastAPI RAG.",
        "md_file": "DEVELOPER_MANUAL.md",
        "pdf_file": "RAG-KMS_Manual_Developer.pdf",
    },
    {
        "slug": "administrator",
        "role": "administrator",
        "title": "Panduan Role Administrator",
        "description": "Konfigurasi Dinamis Vector Database (Qdrant), Embedding Models, User Management RBAC, Settings Privasi, dan Backup/Restore.",
        "md_file": "ADMIN_MANUAL.md",
        "pdf_file": "RAG-KMS_Manual_Administrator.pdf",
    },
    {
        "slug": "troubleshooting",
        "role": "all",
        "title": "Troubleshooting & Offline Guide",
        "description": "Solusi cepat kendala operasional dan panduan pemecahan masalah.",
        "md_file": "TROUBLESHOOTING.md",
        "pdf_file": "RAG-KMS_User_Manual_Lengkap.pdf",
    },
]

CATALOG_BY_SLUG = {item["slug"]: item for item in MANUAL_CATALOG}


@router.get("")
def list_manuals() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for item in MANUAL_CATALOG:
        md_path = MANUALS_DIR / item["md_file"]
        pdf_path = PDF_DIR / item["pdf_file"]
        out.append(
            {
                "slug": item["slug"],
                "role": item["role"],
                "title": item["title"],
                "description": item["description"],
                "has_markdown": md_path.exists(),
                "has_pdf": pdf_path.exists(),
                "pdf_filename": item["pdf_file"],
                "pdf_size_kb": round(pdf_path.stat().st_size / 1024, 1) if pdf_path.exists() else 0,
            }
        )
    return out


@router.get("/screenshots/{filename}")
def get_manual_screenshot(filename: str) -> FileResponse:
    safe_name = Path(filename).name
    if safe_name != filename or not safe_name.lower().endswith(".png"):
        raise HTTPException(status_code=400, detail="Invalid screenshot filename")
    target = (SCREENSHOTS_DIR / safe_name).resolve()
    try:
        target.relative_to(SCREENSHOTS_DIR.resolve())
    except ValueError as exc:
        raise HTTPException(status_code=403, detail="Access denied") from exc
    if not target.exists():
        raise HTTPException(status_code=404, detail="Screenshot not found")
    return FileResponse(path=str(target), media_type="image/png")


@router.get("/{slug}")
def get_manual_content(slug: str) -> dict[str, Any]:
    item = CATALOG_BY_SLUG.get(slug)
    if not item:
        raise HTTPException(status_code=404, detail="Manual not found")
    md_path = MANUALS_DIR / item["md_file"]
    if not md_path.exists():
        raise HTTPException(status_code=404, detail="Manual file missing")
    pdf_path = PDF_DIR / item["pdf_file"]
    return {
        "slug": item["slug"],
        "role": item["role"],
        "title": item["title"],
        "description": item["description"],
        "markdown": md_path.read_text(encoding="utf-8"),
        "has_pdf": pdf_path.exists(),
        "pdf_filename": item["pdf_file"],
        "pdf_size_kb": round(pdf_path.stat().st_size / 1024, 1) if pdf_path.exists() else 0,
    }


@router.get("/{slug}/pdf")
def download_manual_pdf(
    slug: str,
    inline: bool = Query(default=False),
) -> FileResponse:
    item = CATALOG_BY_SLUG.get(slug)
    if not item:
        raise HTTPException(status_code=404, detail="Manual not found")
    pdf_path = PDF_DIR / item["pdf_file"]
    if not pdf_path.exists():
        raise HTTPException(status_code=404, detail="PDF manual has not been generated yet")
    disposition = "inline" if inline else "attachment"
    return FileResponse(
        path=str(pdf_path),
        media_type="application/pdf",
        headers={"Content-Disposition": f'{disposition}; filename="{item["pdf_file"]}"'},
    )
