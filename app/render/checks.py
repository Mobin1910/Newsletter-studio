"""Checks run on every generated newsletter (ported from the Q4 2026 validator).

These use only pypdf so they run inside the installed application. The test
suite adds deeper layout checks with pdfplumber.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Mapping

from pypdf import PdfReader

A4 = (595.32, 841.92)
SECTION_MARKERS = {
    "vicar_message": "VICAR’S MESSAGE", "secretary_desk": "SECRETARY’S DESK", "newborn_babies": "NEWBORN BABIES",
    "new_members": "NEW MEMBERS", "major_upcoming_events": "MAJOR UPCOMING EVENTS", "lectionary": "LECTIONARY",
    "area_wise_prayer_meetings": "AREA WISE PRAYER MEETINGS", "birthdays": "BIRTHDAYS",
    "marriage_anniversaries": "MARRIAGE ANNIVERSARIES", "giving_details": "UPI ID AND QR CODE",
    "parish_directory_app": "PARISH DIRECTORY APP", "organisations": "ORGANISATIONS",
    "prayer_groups_directory": "PRAYER GROUPS", "fellowships": "FELLOWSHIPS",
}
ALLOWED_SMALL_SIZES = (8.0, 9.0)  # ordinal superscripts and the page footer


@dataclass
class CheckReport:
    passed: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    section_pages: dict[str, int] = field(default_factory=dict)
    page_count: int = 0

    @property
    def ok(self) -> bool:
        return not self.failed

    def check(self, ok: bool, message: str) -> None:
        (self.passed if ok else self.failed).append(message)


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", text or "").upper()


FOOTER = re.compile(r"P\s*A\s*G\s*E\s*((?:\d\s*){1,4})$")


def footer_number(text: str) -> int | None:
    """The letter-spaced footer ("PAG E 1 2") is drawn last, so it ends the page text."""
    m = FOOTER.search((text or "").replace("\xa0", " ").strip())
    return int(re.sub(r"\s", "", m.group(1))) if m else None


def _page_font_sizes(page) -> list[float]:
    sizes: list[float] = []

    def visit(text, cm, tm, font_dict, font_size):
        if text and text.strip():
            scale_tm = (tm[0] ** 2 + tm[1] ** 2) ** 0.5
            scale_cm = (cm[0] ** 2 + cm[1] ** 2) ** 0.5
            sizes.append(round(font_size * scale_tm * scale_cm, 1))
    page.extract_text(visitor_text=visit)
    return sizes


def check_newsletter(pdf_path: Path, included: Iterable[str], excluded: Iterable[str],
                     expected_text: Mapping[str, list[str]] | None = None,
                     min_body_pt: float = 11.0) -> CheckReport:
    report = CheckReport()
    reader = PdfReader(str(pdf_path))
    pages = reader.pages
    report.page_count = len(pages)
    report.check(len(pages) >= 2, f"Newsletter has a cover and content ({len(pages)} pages)")
    sizes_ok = all(abs(float(p.mediabox.width) - A4[0]) < 1.5 and abs(float(p.mediabox.height) - A4[1]) < 1.5
                   for p in pages)
    report.check(sizes_ok, "Every page is A4")
    texts = [p.extract_text() or "" for p in pages]
    squashed = [_squash(t) for t in texts]
    footer_problems = []
    for number, text in enumerate(texts[1:], start=2):
        found = footer_number(text)
        if found != number:
            footer_problems.append(f"page {number} shows {found or 'no page number'}")
    report.check(not footer_problems, "Pages are numbered 2.." + str(len(pages)) +
                 ("" if not footer_problems else ": " + "; ".join(footer_problems)))
    report.check(footer_number(texts[0]) is None if texts else True, "Cover has no page number")
    broken = [i + 1 for i, t in enumerate(texts) if "◌" in t or "�" in t]
    report.check(not broken, "No broken or missing glyphs" + (f" (pages {broken})" if broken else ""))
    for sid in included:
        marker = SECTION_MARKERS.get(sid)
        if not marker:
            continue
        page_no = next((i + 1 for i, t in enumerate(squashed) if _squash(marker) in t), None)
        if page_no:
            report.section_pages[sid] = page_no
        report.check(page_no is not None, f"{marker.title()} is printed")
    for sid in excluded:
        marker = SECTION_MARKERS.get(sid)
        if marker and sid != "lectionary":
            report.check(not any(_squash(marker) in t for t in squashed[1:]),
                         f"Left-out section '{marker.title()}' is not printed")
    for sid, needles in (expected_text or {}).items():
        body = "".join(squashed[1:])
        missing = [n for n in needles if _squash(n) and _squash(n) not in body]
        report.check(not missing, f"All {SECTION_MARKERS.get(sid, sid).title()} records are printed"
                     + (f" (missing: {missing[:3]})" if missing else ""))
    small = sorted({s for page in pages[1:] for s in _page_font_sizes(page)
                    if s < min_body_pt - 0.05 and not any(abs(s - a) < 0.15 for a in ALLOWED_SMALL_SIZES)})
    report.check(not small, f"No body text smaller than {min_body_pt:g} pt" + (f" (found {small})" if small else ""))
    return report
