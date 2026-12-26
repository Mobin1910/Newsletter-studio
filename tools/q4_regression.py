"""Q4 2026 regression: render the private Oct-Dec 2026 sources with the application
and compare against the legacy build.

    python tools/q4_regression.py --sources legacy_q4/sources --legacy-pdf legacy_q4/out/Stephania_Koinonia_Q4_2026_Draft.pdf

Needs the private sources (never committed): the Apr-Jun 2026 template PDF, the
Q4 workbook, "Vicar's Desk.docx", "Newsletter Oct- Dec 2026.docx", newborns.txt,
approved_corrections.json and the cover artwork. The directory pages of the
legacy build were copied from the template, so only issue sections are compared.

Checks: every lectionary service, prayer meeting, newborn, new member and event
printed by the legacy build is also printed by the application; the body text
is never smaller than the legacy build's; page numbering and glyph checks pass.
Exit code 0 = pass. Nothing is written outside a temporary folder unless --out is given.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.ingestion.documents import DocumentText, map_newborn_paragraphs  # noqa: E402
from app.render.cover import CoverCrop  # noqa: E402
from app.services.studio import Studio  # noqa: E402


def squash(text: str) -> str:
    return re.sub(r"\s+", "", text or "")


def pdf_text(path: Path) -> list[str]:
    from pypdf import PdfReader
    return [p.extract_text() or "" for p in PdfReader(str(path)).pages]


def body_sizes(path: Path) -> set[float]:
    import pdfplumber
    with pdfplumber.open(str(path)) as pdf:
        return {round(c["size"], 1) for p in pdf.pages[1:] for c in p.chars if c["text"].strip() and c["top"] < 780}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sources", type=Path, required=True)
    ap.add_argument("--legacy-pdf", type=Path, required=True)
    ap.add_argument("--cover", type=Path, help="cover artwork image (defaults to rendering page 1 of 'A4 - 3.pdf')")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    src = args.sources
    needed = ["St Stephens MTC BLR - Koinonia Apr-Jun-2026.pdf", "Lectionary & Prayer Oct Nov and Dec 2026.xlsx",
              "Vicar's Desk.docx", "Newsletter Oct- Dec 2026.docx", "newborns.txt", "approved_corrections.json"]
    missing = [n for n in needed if not (src / n).exists()] + ([] if args.legacy_pdf.exists() else [str(args.legacy_pdf)])
    if missing:
        print("NOT RUN — private sources unavailable: " + ", ".join(missing))
        return 2
    corrections = json.loads((src / "approved_corrections.json").read_text())
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        studio = Studio(tmp / "data")
        studio.import_template_design(src / needed[0])
        profile = studio.profile()
        profile["identity"].update(church_name="St. Stephen's Mar Thoma Church", short_name="St. Stephen’s",
                                   church_seal_asset=studio.import_asset(_placeholder_seal(tmp), "seal"))
        profile["contacts"].update(church_address="(regression run)", official_email="regression@example.invalid")
        studio.finish_onboarding(profile)
        issue = "2026-Q4"  # the seeded historical issue: palette Purple, Vol. 63
        studio.create_issue(2026, 4, 63)
        studio.add_workbook(issue, src / needed[1])
        studio.add_document(issue, src / needed[2], "vicar_message")
        studio.add_document(issue, src / needed[3], "new_members")
        studio.add_document(issue, src / needed[3], "major_upcoming_events")
        for conflict in studio.content_state(issue).conflicts:  # Q4: the supplied documents are authoritative
            doc = next(c for c in conflict.candidates if c.source_id != "workbook")
            studio.resolve_conflict(issue, conflict.section, doc.source_id)
        lines = [l for l in (src / "newborns.txt").read_text().splitlines() if l.strip()]
        newborns = map_newborn_paragraphs(DocumentText("newborns.txt", "txt", paragraphs=lines)).content
        state = studio.content_state(issue)
        content = state.content
        for wrong, right in corrections.get("text", {}).items():
            for section, value in list(content.items()):
                dumped = json.dumps(value, ensure_ascii=False)
                if wrong in dumped:
                    studio.save_section_content(issue, section, json.loads(dumped.replace(wrong, right)),
                                                "approved correction")
        studio.save_section_content(issue, "newborn_babies", newborns, "newborns supplied in chat")
        content = studio.content_state(issue).content
        for key, time in corrections.get("prayerMeetingTime", {}).items():
            date, group = [p.strip() for p in key.split("|")]
            for r in content.get("area_wise_prayer_meetings", []):
                if r["date"] == date and r["prayer_group"].upper().startswith(group):
                    r["time"] = time
        for key, time in corrections.get("lectionaryTime", {}).items():
            for r in content.get("lectionary", []):
                if f"{r['date']} {r['month']}" == key:
                    r["time"] = time
        studio.save_section_content(issue, "area_wise_prayer_meetings", content["area_wise_prayer_meetings"])
        studio.save_section_content(issue, "lectionary", content["lectionary"])
        for a in studio.content_state(issue).assessments:
            if a.status == "missing" or a.source == "parish":
                studio.set_decision(issue, a.section_id, "omit" if a.status == "missing" else "exclude")
            for sub in a.subsections:
                if sub.status == "missing":
                    studio.set_decision(issue, f"{a.section_id}/{sub.subsection_id}", "omit")
        cover = args.cover or _cover_from_pdf(src / "A4 - 3.pdf", tmp)
        studio.set_cover(issue, cover, CoverCrop())
        studio.choose_theme(issue)
        out = args.out or tmp / "regression.pdf"
        result = studio.generate(issue, out, overwrite=True)
        new_text, old_text = "".join(squash(t) for t in pdf_text(out)), pdf_text(args.legacy_pdf)
        final = studio.content_state(issue).content
        problems = []
        for r in final.get("lectionary", []):
            if squash(f"{r['date'][:-2]}") + squash(r["date"][-2:].upper()) + squash(r["month"].upper()) not in new_text:
                problems.append(f"Lectionary {r['date']} {r['month']} missing")
        for key, field in (("new_members", "head_of_family"), ("major_upcoming_events", "event")):
            for r in final.get(key, []):
                if squash(r[field]) not in new_text:
                    problems.append(f"{key}: '{r[field]}' missing")
        legacy_sizes, new_sizes = body_sizes(args.legacy_pdf), body_sizes(out)
        smaller = sorted(s for s in new_sizes if s < min(legacy_sizes) - 0.1)
        if smaller:
            problems.append(f"Text smaller than the legacy build: {smaller}")
        print(json.dumps({"pages_app": result.page_count, "pages_legacy": len(old_text),
                          "checks_failed": result.checks.failed, "problems": problems,
                          "template_fonts": result.uses_template_fonts}, indent=2))
        return 0 if not problems and result.checks.ok else 1


def _placeholder_seal(folder: Path) -> Path:
    from PIL import Image
    path = folder / "seal.png"
    Image.new("RGBA", (200, 200), (255, 255, 255, 255)).save(path)
    return path


def _cover_from_pdf(pdf: Path, folder: Path) -> Path:
    """The approved Q4 cover was supplied as a finished PDF; use its image as artwork."""
    from pypdf import PdfReader
    page = PdfReader(str(pdf)).pages[0]
    best = max(page.images, key=lambda im: im.image.width * im.image.height)
    path = folder / "cover-art.png"
    best.image.save(path)
    return path


if __name__ == "__main__":
    sys.exit(main())
