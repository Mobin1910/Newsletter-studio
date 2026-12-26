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


# --------------------------------------------------------------------- synthetic parish assets
def make_artwork(path: Path, size=(1800, 2550)) -> Path:
    """A night-sky style artwork (no text, no seal), like an uploaded cover image."""
    from PIL import Image, ImageDraw
    w, h = size
    im = Image.new("RGB", (w, h))
    draw = ImageDraw.Draw(im)
    for y in range(h):
        t = y / h
        draw.line([(0, y), (w, y)], fill=(int(20 + 60 * t), int(30 + 40 * t), int(80 - 30 * t)))
    for i in range(60):
        x, y = (i * 997) % w, (i * 613) % (h // 2)
        draw.ellipse([x, y, x + 6, y + 6], fill=(255, 240, 200))
    draw.polygon([(w * 0.2, h * 0.75), (w * 0.5, h * 0.45), (w * 0.8, h * 0.75)], fill=(120, 80, 40))
    im.save(path)
    return path


def make_seal(path: Path) -> Path:
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (400, 400), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([10, 10, 390, 390], fill=(255, 255, 255, 255), outline=(180, 20, 30, 255), width=14)
    d.rectangle([185, 90, 215, 310], fill=(40, 40, 40, 255))
    d.rectangle([120, 150, 280, 180], fill=(40, 40, 40, 255))
    im.save(path)
    return path


def make_qr_like(path: Path, seed: int = 7) -> Path:
    from PIL import Image, ImageDraw
    import random
    rnd = random.Random(seed)
    im = Image.new("RGB", (290, 290), "white")
    d = ImageDraw.Draw(im)
    for x in range(29):
        for y in range(29):
            if rnd.random() < 0.45:
                d.rectangle([x * 10, y * 10, x * 10 + 9, y * 10 + 9], fill="black")
    im.save(path)
    return path


def synthetic_profile(store, folder: Path) -> dict:
    """A complete, fictional parish profile with managed assets."""
    from app.core.parish_profile import complete_onboarding, empty_profile
    import datetime as _dt
    p = empty_profile()
    p["identity"].update(church_name="St. Example Parish Church", short_name="St. Example’s",
                         seal_ring_top="St. Example Parish Church", seal_ring_bottom="Sampletown",
                         church_seal_asset=store.import_asset(make_seal(folder / "seal.png"), "seal"))
    p["contacts"].update(church_address="PB No. 1, Example Road, Sampletown 000001",
                         parsonage_address="Flat 2, Sample Residency, Sampletown 000002",
                         phone_numbers=["+91 00000 00001", "000 0000000"], official_email="office@example.org",
                         website="example.org")
    p["leadership"]["office_bearers"] = [
        {"role": "Vicar & President", "name": "Rev. Sample Vicar", "email": "vicar@example.org",
         "phones": "00000 00010\n00000 00011 (WhatsApp)"},
        {"role": "Secretary", "name": "Mr. Example Secretary", "email": "", "phones": "00000 00012"},
        {"role": "Trustee (Finance)", "name": "Mrs. Sample Trustee", "email": "", "phones": "00000 00013"}]
    p["organisations"] = [{"name": "Choir", "coordinator": "Mr. Sample Singer", "phone": "00000 00020"},
                          {"name": "Sunday School", "coordinator": "Mrs. Sample Teacher", "phone": "00000 00021"}]
    p["prayer_groups"] = [{"name": "Northside", "contact": "Mr. Sample North", "phone": "00000 00030"}]
    p["fellowships"] = []
    p["payments"].update(intro_text="You can contribute to the church account using the UPI ID below.\n\n"
                                    "Please mention your ER number with every payment.",
                         upi_id="example@upi", bank_name="Example Bank", branch="Sampletown",
                         account_name="St. Example Parish Church", account_number="000000000000", ifsc="EXMP0000001",
                         qr_asset=store.import_asset(make_qr_like(folder / "qr.png"), "qr"))
    p["directory_app"].update(member_login_url="members.example.org",
                              instructions="Our church directory app helps members stay in touch.\n\n"
                                           "Search for 'Example Directory' in your app store and sign in "
                                           "with the email address the church office has for you.",
                              qr_assets=[{"label": "App Store", "asset": store.import_asset(make_qr_like(folder / "a.png", 3), "qr")}])
    return complete_onboarding(p, _dt.date(2027, 1, 1))
