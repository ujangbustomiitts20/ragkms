"""Generate complete synthetic & Indonesian legal test dataset (12 document types) into /sample_data."""

import io
import shutil
from pathlib import Path

from docx import Document as DocxDocument
from openpyxl import Workbook
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

OUT_DIR = Path(__file__).resolve().parents[2] / "sample_data"


def _render_text_image(lines: list[str], width: int = 1200, height: int = 900) -> bytes:
    img = Image.new("RGB", (width, height), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 34)
    except Exception:
        font = ImageFont.load_default()
    y = 70
    for line in lines:
        draw.text((70, y), line, fill=(10, 10, 10), font=font)
        y += 62
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def generate_all(output_dir: Path = OUT_DIR) -> dict[str, str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    generated: dict[str, str] = {}

    # 1. Digital PDF — Indonesian Regulation (Perda dengan BAB, Bagian, Pasal, Ayat)
    digital_pdf = output_dir / "perda_perizinan_digital_v1.pdf"
    c = canvas.Canvas(str(digital_pdf), pagesize=A4)
    lines_p1 = [
        "PERATURAN DAERAH KOTA NUSANTARA",
        "NOMOR 7 TAHUN 2026",
        "TENTANG PENYELENGGARAAN PERIZINAN BERUSAHA BERBASIS DIGITAL",
        "",
        "BAB I KETENTUAN UMUM",
        "Pasal 1",
        "(1) Dalam Peraturan Daerah ini yang dimaksud dengan Perizinan Berusaha adalah",
        "legalitas yang diberikan kepada pelaku usaha untuk memulai dan menjalankan usaha.",
        "(2) Sistem Pelayanan Terpadu Satu Pintu wajib beroperasi secara elektronik dan transparan.",
        "",
        "BAB II PROSEDUR PENGAJUAN IZIN",
        "Pasal 2",
        "(1) Pemohon mengajukan permohonan izin usaha melalui portal OSS Daerah.",
        "(2) Kelengkapan dokumen meliputi NIB, KTP elektronik, dan surat keterangan domisili.",
        "(3) Verifikasi administratif diselesaikan paling lambat 3 hari kerja sejak berkas lengkap.",
    ]
    y = 790
    c.setFont("Helvetica", 11)
    for ln in lines_p1:
        c.drawString(50, y, ln)
        y -= 20
    c.showPage()
    lines_p2 = [
        "Pasal 3",
        "(1) Izin usaha sektor mikro tidak dipungut biaya retribusi daerah (Rp 0).",
        "(2) Pengawasan lapangan dilaksanakan berkala setiap 6 bulan oleh dinas terkait.",
        "Mengacu pada Undang-Undang Nomor 6 Tahun 2023 tentang Cipta Kerja.",
        "",
        "Ditetapkan di Kota Nusantara pada tanggal 15 Maret 2026.",
    ]
    y = 790
    c.setFont("Helvetica", 11)
    for ln in lines_p2:
        c.drawString(50, y, ln)
        y -= 20
    c.save()
    generated["digital_pdf"] = str(digital_pdf)

    # 2. Scanned PDF (image-only, no text layer -> triggers Selective OCR!)
    scanned_pdf = output_dir / "surat_edaran_scan.pdf"
    scan_img = _render_text_image([
        "SURAT EDARAN WALIKOTA NOMOR 14 TAHUN 2026",
        "TENTANG LAYANAN DIGITAL ARSIP TERPADU",
        "Seluruh unit kerja wajib melakukan digitalisasi",
        "dokumen surat masuk dan keluar sebelum publikasi.",
        "Batas waktu pelaporan adalah 30 Juni 2026.",
    ])
    c2 = canvas.Canvas(str(scanned_pdf), pagesize=A4)
    c2.drawImage(ImageReader(io.BytesIO(scan_img)), 30, 320, width=530, height=400)
    c2.save()
    generated["scanned_pdf"] = str(scanned_pdf)

    # 3. Mixed PDF (Page 1 digital text + Page 2 scanned image)
    mixed_pdf = output_dir / "laporan_campuran.pdf"
    c3 = canvas.Canvas(str(mixed_pdf), pagesize=A4)
    c3.setFont("Helvetica", 12)
    c3.drawString(50, 760, "LAPORAN EVALUASI SISTEM INFORMASI DAERAH 2026")
    c3.drawString(50, 730, "Halaman 1 berisi teks digital asli tentang capaian integrasi data publik.")
    c3.drawString(50, 705, "Tingkat ketersediaan layanan mencapai 99.5 persen pada kuartal pertama.")
    c3.showPage()
    mixed_img = _render_text_image([
        "LAMPIRAN SCAN HALAMAN KEDUA",
        "Data audit keamanan jaringan dan kontrol akses",
        "dilaksanakan oleh tim SOC setiap minggu.",
    ])
    c3.drawImage(ImageReader(io.BytesIO(mixed_img)), 30, 320, width=530, height=400)
    c3.save()
    generated["mixed_pdf"] = str(mixed_pdf)

    # 4. DOCX (SOP with Heading & Table)
    docx_path = output_dir / "sop_pelayanan_publik.docx"
    d = DocxDocument()
    d.add_heading("SOP Pelayanan Pengaduan Masyarakat", level=1)
    d.add_paragraph("Dokumen ini mengatur alur penanganan pengaduan masyarakat melalui kanal resmi instansi.")
    d.add_heading("Tahapan Penanganan", level=2)
    d.add_paragraph("1. Penerimaan tiket pengaduan melalui portal atau loket layanan.")
    d.add_paragraph("2. Klasifikasi urgensi dalam waktu maksimal 2 jam kerja.")
    tbl = d.add_table(rows=3, cols=3)
    headers = ["Tahap", "Penanggung Jawab", "SLA"]
    for i, h in enumerate(headers):
        tbl.rows[0].cells[i].text = h
    tbl.rows[1].cells[0].text = "Verifikasi Awal"
    tbl.rows[1].cells[1].text = "Operator Layanan"
    tbl.rows[1].cells[2].text = "2 Jam"
    tbl.rows[2].cells[0].text = "Tindak Lanjut Teknis"
    tbl.rows[2].cells[1].text = "Bidang Terkait"
    tbl.rows[2].cells[2].text = "3 Hari Kerja"
    d.save(str(docx_path))
    generated["docx"] = str(docx_path)

    # 5. XLSX (Excel table)
    xlsx_path = output_dir / "tarif_retribusi.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Tarif Layanan"
    ws.append(["Kode", "Jenis Layanan", "Tarif (IDR)", "Keterangan"])
    ws.append(["SRV-01", "Izin Usaha Mikro", 0, "Gratis sesuai Perda 7/2026"])
    ws.append(["SRV-02", "Sertifikat Laik Fungsi", 250000, "Per bangunan komersial"])
    ws.append(["SRV-03", "Rekomendasi Teknis", 100000, "Masa berlaku 2 tahun"])
    wb.save(str(xlsx_path))
    generated["xlsx"] = str(xlsx_path)

    # 6. PPTX (PowerPoint)
    pptx_path = output_dir / "paparan_rag_platform.pptx"
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    slide.shapes.title.text = "Arsitektur RAG Knowledge Platform"
    slide.placeholders[1].text = (
        "Pusat pengelolaan pengetahuan untuk AI Pemda, AI Kampus, AI Desa, dan SOC Copilot.\n"
        "Menggunakan PostgreSQL sebagai source of truth dan Qdrant sebagai vector search index."
    )
    prs.save(str(pptx_path))
    generated["pptx"] = str(pptx_path)

    # 7. PNG Image (Standalone OCR Image)
    img_path = output_dir / "pengumuman_resmi.png"
    img_path.write_bytes(
        _render_text_image([
            "PENGUMUMAN RESMI DINAS KOMINFO",
            "Pemeliharaan jaringan lokal dijadwalkan",
            "pada hari Sabtu pukul 22:00 WIB.",
        ])
    )
    generated["image_png"] = str(img_path)

    # 8. HTML with untrusted script tag + table (Security XSS test)
    html_path = output_dir / "dokumen_bertabel.html"
    html_path.write_text(
        """<!DOCTYPE html>
<html><head><title>Daftar Layanan Digital</title>
<script>alert('XSS_SHOULD_BE_STRIPPED')</script></head>
<body>
<h1>Daftar Layanan Digital Instansi</h1>
<p>Ringkasan layanan digital yang tersedia untuk masyarakat dan perangkat daerah.</p>
<table>
  <tr><th>Layanan</th><th>Status</th><th>Endpoint</th></tr>
  <tr><td>Portal Perizinan</td><td>Aktif</td><td>/oss-daerah</td></tr>
  <tr><td>Layanan Arsip</td><td>Aktif</td><td>/arsip-digital</td></tr>
</table>
</body></html>""",
        encoding="utf-8",
    )
    generated["html_tabular"] = str(html_path)

    # 9. Regulation Markdown (Pasal & Ayat detail)
    reg_md = output_dir / "perwali_keamanan_data.md"
    reg_md.write_text(
        """PERATURAN WALIKOTA NUSANTARA
NOMOR 12 TAHUN 2026
TENTANG KEAMANAN DATA DAN PRIVASI SISTEM ELEKTRONIK

BAB I KETENTUAN UMUM

Pasal 1
(1) Data publik dan data internal instansi wajib disimpan pada infrastruktur on-premise.
(2) Pengiriman dokumen ke layanan cloud eksternal dinonaktifkan secara default.

BAB II KONTROL AKSES DAN AUDIT

Pasal 2
(1) Setiap pengguna sistem wajib memiliki akun unik dengan kontrol akses berbasis peran (RBAC).
(2) Seluruh aktivitas unggah, edit, publikasi, dan akses API dicatat dalam audit trail.

Pasal 3
(1) Cadangan data (backup) dilaksanakan secara berkala dan diverifikasi integritasnya menggunakan SHA-256.
""",
        encoding="utf-8",
    )
    generated["regulation_md"] = str(reg_md)

    # 10. Corrupt PDF
    corrupt_pdf = output_dir / "dokumen_korup.pdf"
    corrupt_pdf.write_bytes(b"%PDF-1.7\nCORRUPT_GARBAGE_BYTES_NOT_A_VALID_PDF_STRUCTURE\x00\xff")
    generated["corrupt_pdf"] = str(corrupt_pdf)

    # 11. Duplicate PDF (identical bytes to digital_pdf)
    dup_pdf = output_dir / "perda_perizinan_duplikat.pdf"
    shutil.copy2(digital_pdf, dup_pdf)
    generated["duplicate_pdf"] = str(dup_pdf)

    # 12. Version 2 Updated PDF (same logical doc with updated Pasal 3 & new Pasal 4)
    v2_pdf = output_dir / "perda_perizinan_digital_v2.pdf"
    cv2 = canvas.Canvas(str(v2_pdf), pagesize=A4)
    cv2.setFont("Helvetica", 11)
    v2_lines = [
        "PERATURAN DAERAH KOTA NUSANTARA",
        "NOMOR 7 TAHUN 2026 (REVISI VERSI 2)",
        "TENTANG PENYELENGGARAAN PERIZINAN BERUSAHA BERBASIS DIGITAL",
        "",
        "BAB II PROSEDUR PENGAJUAN IZIN",
        "Pasal 2",
        "(1) Pemohon mengajukan permohonan izin usaha melalui portal OSS Daerah.",
        "(3) Verifikasi administratif diselesaikan paling lambat 2 hari kerja sejak berkas lengkap.",
        "",
        "Pasal 4",
        "(1) Pelaku usaha dapat memantau status izin secara real-time melalui notifikasi portal.",
    ]
    y = 790
    for ln in v2_lines:
        cv2.drawString(50, y, ln)
        y -= 20
    cv2.save()
    generated["v2_pdf"] = str(v2_pdf)

    return generated


if __name__ == "__main__":
    res = generate_all()
    for k, v in res.items():
        print(f"{k}: {v}")
