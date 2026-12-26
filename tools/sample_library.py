"""A fictional parish library for screenshots and demos: exported, shared, archived, draft and historical issues.

    python tools/sample_library.py DATA_FOLDER

Synthetic data only (tests/fixtures.py). Each exported issue is really generated and exported,
so the library shows real PDF covers.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.paths import resource_root  # noqa: E402
from app.services.studio import Studio  # noqa: E402
from tests.fixtures import synthetic_profile  # noqa: E402
from tools.sample_art import cover_art, portrait  # noqa: E402

SAMPLE = resource_root() / "samples" / "Sample_Quarterly_Workbook.xlsx"


def omit_missing(studio: Studio, issue: str) -> None:
    state = studio.content_state(issue)
    for a in state.assessments:
        if a.status == "missing":
            studio.set_decision(issue, a.section_id, "omit")
        for sub in a.subsections:
            if sub.status == "missing":
                studio.set_decision(issue, f"{a.section_id}/{sub.subsection_id}", "omit")


def build(folder: Path, exported: bool = True) -> Studio:
    folder.mkdir(parents=True, exist_ok=True)
    studio = Studio(folder / "data")
    profile = synthetic_profile(studio.store, folder)
    profile["publication_assets"]["vicar_photo"] = studio.import_asset(portrait(folder / "vicar.png"), "vicar-photo")
    studio.finish_onboarding(profile)
    for pid in ("teal", "terracotta", "blue", "olive"):
        studio.set_palette_approval(pid, True)
    out = folder / "exports"
    out.mkdir(exist_ok=True)
    if exported:
        for (year, quarter, volume, scene) in ((2026, 3, 62, "garden"), (2027, 1, 64, "dawn"),
                                               (2027, 2, 65, "evening"), (2027, 3, 66, "garden")):
            issue = studio.create_issue(year, quarter, volume)["issue_id"]
            studio.add_workbook(issue, SAMPLE)
            omit_missing(studio, issue)
            studio.set_cover(issue, cover_art(folder / f"cover-{issue}.png", scene))
            studio.choose_theme(issue)
            studio.generate(issue, out / f"{issue}.pdf", overwrite=True)
        studio.mark_shared("2027-Q1", "local")
        studio.set_archived("2026-Q3", True)
    draft = studio.create_issue(2027, 4, 67)["issue_id"]
    studio.add_workbook(draft, SAMPLE)
    studio.set_cover(draft, cover_art(folder / "cover-draft.png", "night"))
    return studio


if __name__ == "__main__":
    build(Path(sys.argv[1]))
