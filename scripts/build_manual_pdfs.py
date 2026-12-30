"""Generate high-resolution, print-ready PDF User Manuals (Complete + Per-Role) using Chrome Headless."""

import html
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANUALS_DIR = ROOT / "docs" / "manuals"
SCREENSHOTS_DIR = MANUALS_DIR / "screenshots"
PDF_DIR = MANUALS_DIR / "pdf"

CSS_PRINT = """
@page {
  size: A4;
  margin: 16mm 15mm 18mm 15mm;
}
* { box-sizing: border-box; }
body {
  font-family: 'Segoe UI', 'DejaVu Sans', Arial, sans-serif;
  color: #0f172a;
  font-size: 10.5pt;
  line-height: 1.55;
  margin: 0;
  padding: 0;
}
.cover {
  page-break-after: always;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  min-height: 252mm;
  padding: 18mm 14mm;
  background: linear-gradient(155deg, #0f172a 0%, #1e3a8a 60%, #2563eb 100%);
  color: #ffffff;
  border-radius: 10px;
}
.cover-badge {
  display: inline-block;
  background: rgba(255,255,255,0.16);
  border: 1px solid rgba(255,255,255,0.3);
  padding: 6px 14px;
  border-radius: 999px;
  font-size: 9pt;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}
.cover h1 {
  font-size: 28pt;
  line-height: 1.18;
  margin: 18px 0 12px 0;
  color: #ffffff;
  border: none;
  padding: 0;
}
.cover .subtitle {
  font-size: 13pt;
  color: #dbeafe;
  max-width: 90%;
}
.cover-meta {
  margin-top: 28px;
  border-top: 1px solid rgba(255,255,255,0.25);
  padding-top: 16px;
  font-size: 9.5pt;
  color: #e2e8f0;
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}
.section-break { page-break-before: always; }
h1 {
  font-size: 18pt;
  color: #1e3a8a;
  border-bottom: 2px solid #2563eb;
  padding-bottom: 5px;
  margin-top: 20px;
  margin-bottom: 12px;
  page-break-after: avoid;
}
h2 {
  font-size: 13.5pt;
  color: #0f172a;
  border-left: 4px solid #2563eb;
  padding-left: 10px;
  margin-top: 18px;
  margin-bottom: 8px;
  page-break-after: avoid;
}
h3 {
  font-size: 11.5pt;
  color: #1e40af;
  margin-top: 14px;
  margin-bottom: 6px;
  page-break-after: avoid;
}
p { margin: 6px 0 9px 0; }
ul, ol { margin: 6px 0 10px 0; padding-left: 22px; }
li { margin-bottom: 4px; }
table {
  width: 100%;
  border-collapse: collapse;
  margin: 10px 0 14px 0;
  font-size: 9pt;
  page-break-inside: avoid;
}
th, td {
  border: 1px solid #cbd5e1;
  padding: 6px 8px;
  text-align: left;
  vertical-align: top;
}
th {
  background: #f1f5f9;
  font-weight: 700;
  color: #0f172a;
}
tr:nth-child(even) td { background: #f8fafc; }
blockquote {
  margin: 10px 0;
  padding: 9px 12px;
  background: #eff6ff;
  border-left: 4px solid #2563eb;
  border-radius: 4px;
  color: #1e3a8a;
  font-size: 9.5pt;
}
code {
  font-family: 'DejaVu Sans Mono', monospace;
  font-size: 8.8pt;
  background: #f1f5f9;
  padding: 1px 4px;
  border-radius: 3px;
  color: #0f172a;
}
pre {
  background: #0f172a;
  color: #e2e8f0;
  padding: 10px 12px;
  border-radius: 6px;
  font-size: 8.2pt;
  line-height: 1.45;
  overflow-x: auto;
  white-space: pre-wrap;
  word-break: break-word;
  page-break-inside: avoid;
}
pre code { background: none; color: inherit; padding: 0; }
figure {
  margin: 12px 0 16px 0;
  text-align: center;
  page-break-inside: avoid;
}
figure img {
  max-width: 100%;
  max-height: 138mm;
  object-fit: contain;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  box-shadow: 0 3px 10px rgba(15, 23, 42, 0.08);
}
figcaption {
  margin-top: 5px;
  font-size: 8.5pt;
  color: #475569;
  font-style: italic;
}
hr {
  border: none;
  border-top: 1px solid #e2e8f0;
  margin: 14px 0;
}
.mermaid-note {
  background: #f8fafc;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  padding: 8px 12px;
  font-family: 'DejaVu Sans Mono', monospace;
  font-size: 8.2pt;
  white-space: pre-wrap;
}
"""


def _inline_md(text: str) -> str:
    s = html.escape(text)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", s)
    # Links [label](url) -> styled bold text for print
    s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"<strong>\1</strong>", s)
    s = s.replace("&lt;br/&gt;", "<br/>").replace("&lt;br&gt;", "<br/>")
    return s


def markdown_to_html(md_text: str) -> str:
    lines = md_text.splitlines()
    out: list[str] = []
    i = 0
    in_ul = False
    in_ol = False

    def close_lists() -> None:
        nonlocal in_ul, in_ol
        if in_ul:
            out.append("</ul>")
            in_ul = False
        if in_ol:
            out.append("</ol>")
            in_ol = False

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # Fenced code block
        if stripped.startswith("```"):
            close_lists()
            lang = stripped[3:].strip().lower()
            code_lines: list[str] = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            code_esc = html.escape("\n".join(code_lines))
            if lang == "mermaid":
                out.append(f'<div class="mermaid-note"><strong>Diagram Alur:</strong>\n{code_esc}</div>')
            else:
                out.append(f"<pre><code>{code_esc}</code></pre>")
            i += 1
            continue

        # Image: ![alt](screenshots/file.png)
        m_img = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)$", stripped)
        if m_img:
            close_lists()
            alt, rel_path = m_img.group(1), m_img.group(2)
            abs_img = (MANUALS_DIR / rel_path).resolve()
            if abs_img.exists():
                out.append(
                    f'<figure><img src="file://{abs_img}" alt="{html.escape(alt)}" />'
                    f"<figcaption>{html.escape(alt)}</figcaption></figure>"
                )
            i += 1
            continue

        # Table
        if stripped.startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s:\-|]+\|$", lines[i + 1].strip()):
            close_lists()
            headers = [c.strip() for c in stripped.strip("|").split("|")]
            out.append("<table><thead><tr>" + "".join(f"<th>{_inline_md(h)}</th>" for h in headers) + "</tr></thead><tbody>")
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                out.append("<tr>" + "".join(f"<td>{_inline_md(c)}</td>" for c in cells) + "</tr>")
                i += 1
            out.append("</tbody></table>")
            continue

        # Horizontal rule
        if stripped in {"---", "***"}:
            close_lists()
            out.append("<hr/>")
            i += 1
            continue

        # Headings
        if m_h := re.match(r"^(#{1,4})\s+(.+)$", stripped):
            close_lists()
            lvl = len(m_h.group(1))
            out.append(f"<h{lvl}>{_inline_md(m_h.group(2))}</h{lvl}>")
            i += 1
            continue

        # Blockquote
        if stripped.startswith(">"):
            close_lists()
            q_lines = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                q_lines.append(lines[i].strip().lstrip(">").strip())
                i += 1
            out.append("<blockquote>" + "<br/>".join(_inline_md(q) for q in q_lines) + "</blockquote>")
            continue

        # Unordered list
        if m_ul := re.match(r"^[\-\*]\s+(.+)$", stripped):
            if in_ol:
                out.append("</ol>")
                in_ol = False
            if not in_ul:
                out.append("<ul>")
                in_ul = True
            out.append(f"<li>{_inline_md(m_ul.group(1))}</li>")
            i += 1
            continue

        # Ordered list
        if m_ol := re.match(r"^[0-9]+\.\s+(.+)$", stripped):
            if in_ul:
                out.append("</ul>")
                in_ul = False
            if not in_ol:
                out.append("<ol>")
                in_ol = True
            out.append(f"<li>{_inline_md(m_ol.group(1))}</li>")
            i += 1
            continue

        if not stripped:
            close_lists()
            i += 1
            continue

        # Paragraph
        close_lists()
        out.append(f"<p>{_inline_md(stripped)}</p>")
        i += 1

    close_lists()
    return "\n".join(out)


def render_pdf(title: str, subtitle: str, role_badge: str, sections: list[Path], out_pdf: Path) -> None:
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    body_parts: list[str] = [
        f"""
        <div class="cover">
          <div>
            <span class="cover-badge">{html.escape(role_badge)}</span>
            <h1>{html.escape(title)}</h1>
            <p class="subtitle">{html.escape(subtitle)}</p>
          </div>
          <div class="cover-meta">
            <div><strong>Sistem:</strong> RAG Knowledge Management System (RAG-KMS)</div>
            <div><strong>Versi Dokumen:</strong> v1.0 (Production Ready)</div>
            <div><strong>Arsitektur:</strong> On-Premise Local-First (PostgreSQL + Qdrant + FastAPI + Next.js)</div>
            <div><strong>Tanggal Terbit:</strong> 2026-12-30</div>
          </div>
        </div>
        """
    ]

    for idx, md_file in enumerate(sections):
        md_text = md_file.read_text(encoding="utf-8")
        sec_html = markdown_to_html(md_text)
        cls = ' class="section-break"' if idx > 0 else ""
        body_parts.append(f"<section{cls}>{sec_html}</section>")

    full_html = (
        f"<!DOCTYPE html><html lang='id'><head><meta charset='utf-8'>"
        f"<title>{html.escape(title)}</title><style>{CSS_PRINT}</style></head>"
        f"<body>{''.join(body_parts)}</body></html>"
    )

    with tempfile.TemporaryDirectory() as tmp:
        html_path = Path(tmp) / "manual.html"
        html_path.write_text(full_html, encoding="utf-8")
        cmd = [
            "/usr/bin/google-chrome",
            "--headless",
            "--disable-gpu",
            "--no-sandbox",
            "--allow-file-access-from-files",
            "--no-pdf-header-footer",
            f"--print-to-pdf={out_pdf}",
            f"file://{html_path}",
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode != 0 or not out_pdf.exists():
            raise RuntimeError(f"Chrome PDF generation failed for {out_pdf.name}: {proc.stderr}")
    print(f"Generated PDF: {out_pdf.name} ({out_pdf.stat().st_size / 1024:.1f} KB)")


def main() -> None:
    targets = [
        (
            "RAG-KMS User Manual Lengkap (Semua Role)",
            "Panduan Operasional Lengkap untuk Operator, Reviewer, Developer, dan Administrator disertai 20 Screenshot Asli dan Contoh Nyata Memasukkan Data.",
            "Panduan Lengkap · Semua Role",
            [
                MANUALS_DIR / "USER_MANUAL.md",
                MANUALS_DIR / "OPERATOR_MANUAL.md",
                MANUALS_DIR / "REVIEWER_MANUAL.md",
                MANUALS_DIR / "DEVELOPER_MANUAL.md",
                MANUALS_DIR / "ADMIN_MANUAL.md",
                MANUALS_DIR / "TROUBLESHOOTING.md",
            ],
            PDF_DIR / "RAG-KMS_User_Manual_Lengkap.pdf",
        ),
        (
            "RAG-KMS User Manual — Role Operator",
            "Panduan langkah-demi-langkah bagi Operator Nonteknis: membuat KB, upload/import dokumen, koreksi OCR 3 panel, chunking, metadata, dan indexing Qdrant.",
            "Role: Operator",
            [MANUALS_DIR / "OPERATOR_MANUAL.md"],
            PDF_DIR / "RAG-KMS_Manual_Operator.pdf",
        ),
        (
            "RAG-KMS User Manual — Role Reviewer",
            "Panduan validasi kualitas 4 pilar, Evaluation Dataset nyata, Retrieval Playground, persetujuan Approval Workflow, Publikasi, dan Rollback.",
            "Role: Reviewer",
            [MANUALS_DIR / "REVIEWER_MANUAL.md"],
            PDF_DIR / "RAG-KMS_Manual_Reviewer.pdf",
        ),
        (
            "RAG-KMS User Manual — Role Developer",
            "Panduan pengujian Retrieval Playground (Side-by-Side), pembuatan API Key terbatas per KB, dan integrasi cURL, Python, LangChain, LlamaIndex, serta FastAPI RAG.",
            "Role: Developer / API Consumer",
            [MANUALS_DIR / "DEVELOPER_MANUAL.md"],
            PDF_DIR / "RAG-KMS_Manual_Developer.pdf",
        ),
        (
            "RAG-KMS User Manual — Role Administrator",
            "Panduan konfigurasi dinamis Vector Database (Qdrant), manajemen Embedding Models, User RBAC, kunci privasi offline/cloud AI, dan Backup/Restore.",
            "Role: Administrator",
            [MANUALS_DIR / "ADMIN_MANUAL.md", MANUALS_DIR / "BACKUP_RECOVERY.md"],
            PDF_DIR / "RAG-KMS_Manual_Administrator.pdf",
        ),
    ]
    for title, subtitle, badge, secs, out_pdf in targets:
        render_pdf(title, subtitle, badge, secs, out_pdf)


if __name__ == "__main__":
    main()
