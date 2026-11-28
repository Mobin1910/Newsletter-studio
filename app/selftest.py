"""Self-test for installed builds: generate a synthetic newsletter offline.

    <app> --self-test [output-folder]

Creates a throw-away data folder, a fictional parish profile and artwork, reads
the bundled sample workbook, generates a newsletter with the bundled Chromium,
runs the built-in checks, and returns exit code 0 only if everything passed and
no network request was attempted. Used by CI on Windows and macOS builds.
"""
from __future__ import annotations

import json
import sys
import tempfile
import time
from pathlib import Path


def _images(folder: Path) -> dict[str, Path]:
    from PIL import Image, ImageDraw
    art = Image.new("RGB", (1500, 2120), (30, 40, 90))
    d = ImageDraw.Draw(art)
    d.polygon([(300, 1600), (750, 900), (1200, 1600)], fill=(130, 90, 50))
    seal = Image.new("RGBA", (300, 300), (0, 0, 0, 0))
    ImageDraw.Draw(seal).ellipse([5, 5, 295, 295], fill=(255, 255, 255, 255), outline=(170, 20, 30, 255), width=12)
    paths = {"art": folder / "art.png", "seal": folder / "seal.png"}
    art.save(paths["art"])
    seal.save(paths["seal"])
    return paths


def _say(text: str) -> None:
    """Windowed builds have no console; printing must never fail."""
    if sys.stdout is not None:
        try:
            print(text, flush=True)
        except (OSError, ValueError):
            pass


def run(output_folder: str | None = None) -> int:
    from .core.parish_profile import empty_profile
    from .paths import resource_root
    from .services.studio import Studio
    started = time.time()
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        studio = Studio(tmp_path / "data")
        images = _images(tmp_path)
        profile = empty_profile()
        profile["identity"].update(church_name="Self-test Parish", short_name="Self-test",
                                   church_seal_asset=studio.import_asset(images["seal"], "seal"))
        profile["contacts"].update(church_address="1 Test Road, Testtown", official_email="test@example.invalid",
                                   phone_numbers=["000"])
        profile["leadership"]["office_bearers"] = [{"role": "Secretary", "name": "Test Person", "phones": "000"}]
        studio.finish_onboarding(profile)
        studio.set_palette_approval("teal", True)
        issue = studio.create_issue(2027, 1, 64)["issue_id"]
        studio.add_workbook(issue, resource_root() / "samples" / "Sample_Quarterly_Workbook.xlsx")
        state = studio.content_state(issue)
        for a in state.assessments:
            if a.status == "missing":
                studio.set_decision(issue, a.section_id, "omit")
            for sub in a.subsections:
                if sub.status == "missing":
                    studio.set_decision(issue, f"{a.section_id}/{sub.subsection_id}", "omit")
        studio.set_cover(issue, images["art"])
        studio.choose_theme(issue)
        out_dir = Path(output_folder) if output_folder else tmp_path
        out_dir.mkdir(parents=True, exist_ok=True)
        result = studio.generate(issue, out_dir / "self-test-newsletter.pdf", overwrite=True,
                                 progress=lambda i, n, s: _say(f"[{i + 1}/{n}] {s}"))
        summary = {"ok": result.checks.ok and not result.blocked_requests, "pages": result.page_count,
                   "checks_passed": len(result.checks.passed), "checks_failed": result.checks.failed,
                   "blocked_requests": result.blocked_requests, "seconds": round(time.time() - started, 1),
                   "output": str(result.output_path) if output_folder else "(temporary)"}
        _say(json.dumps(summary, indent=2))
        if output_folder:
            (out_dir / "self-test.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        return 0 if summary["ok"] else 1


if __name__ == "__main__":
    sys.exit(run(sys.argv[1] if len(sys.argv) > 1 else None))
