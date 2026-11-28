"""Synthetic test fixtures. All names, numbers and addresses are fictional."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import openpyxl


def write_workbook(path: Path, sheets: dict) -> Path:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        for row in rows:
            ws.append(list(row))
    wb.save(path)
    return path


ISSUE = [["Field", "Value"], ["Year", 2027], ["Quarter", 1], ["Volume", 64]]
LECT_HEADER = ["Day", "Month", "Date", "Language", "Time", "Theme / Special Day", "1st Lesson", "2nd Lesson",
               "Epistle", "Worship Assistance", "Kiss of Peace", "Offertory", "Prayer"]


def lect_row(day="Sun", month="January", date=3, time=dt.time(8, 30), theme="Sample", **kw):
    return [day, month, date, kw.get("language", "Malayalam"), time, theme,
            kw.get("first", "Isa 1:1-5 Reader One (ER 66)"), kw.get("second", ""), kw.get("epistle", "Rom 1:1"),
            kw.get("assist", "1. Helper One (ER 7)\n2. Helper Two"), "", kw.get("offertory", ""), ""]


def write_text_pdf(path: Path, lines: list[str]) -> Path:
    """Minimal single-page PDF with real (selectable) Helvetica text."""
    content = "BT /F1 12 Tf 50 780 Td 16 TL " + " ".join(
        "(" + ln.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ") Tj T*" for ln in lines) + " ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> "
        "/Contents 5 0 R >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(content)} >>\nstream\n{content}\nendstream",
    ]
    out = b"%PDF-1.4\n"
    offsets = []
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{obj}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    path.write_bytes(out)
    return path


def write_scanned_pdf(path: Path) -> Path:
    """A page carrying only an image (no text layer), like a scanned document."""
    from PIL import Image
    Image.new("RGB", (200, 280), "white").save(path, "PDF")
    return path


def write_docx(path: Path, paragraphs: list[str], tables: list[list[list[str]]] = ()) -> Path:
    import docx
    document = docx.Document()
    for p in paragraphs:
        document.add_paragraph(p)
    for table in tables:
        t = document.add_table(rows=len(table), cols=len(table[0]))
        for r, row in enumerate(table):
            for c, value in enumerate(row):
                t.cell(r, c).text = value
    document.save(path)
    return path
