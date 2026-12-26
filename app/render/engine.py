"""Compose a complete newsletter PDF from a structured issue.

    generate_newsletter(request, progress=callback) -> GenerationResult

Pipeline (each stage is reported to ``progress`` as it actually happens):
  1. Prepare fonts and content          (template fonts or bundled fallbacks)
  2. Lay out pages                      (HTML for the cover, body and footers)
  3. Print pages with QtWebEngine       (transparent pages, exact A4 geometry)
  4. Add page backgrounds               (background artwork under every body page)
  5. Number pages                       (footers added after final assembly)
  6. Check the newsletter               (page numbers, glyphs, sections, sizes)
  7. Save the PDF                       (atomic; never overwrites without permission)

Only the sections listed in ``request.sections`` are printed, in catalogue
order; omitted sections leave no heading, table or blank page.
"""
from __future__ import annotations

import datetime as dt
import html
import os
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

import pypdf
from pypdf.generic import RectangleObject

from ..core.issue_metadata import IssueMetadata
from ..core.section_policy import ResolvedSection
from . import sections as S
from .checks import CheckReport, check_newsletter
from .cover import CoverCrop, cover_html
from .fonts import font_face_css, resolve_font_faces
from .printer import PrintJob, print_html
from .styles import BODY_MARGINS, MIN_BODY_PT, PAGE_H, PAGE_W, stylesheet

STAGES = ("Preparing fonts and content", "Laying out pages", "Printing pages", "Adding page backgrounds",
          "Numbering pages", "Checking the newsletter", "Saving the PDF")


@dataclass
class GenerationRequest:
    issue: IssueMetadata
    content: Mapping[str, Any]
    sections: Sequence[ResolvedSection]
    catalog: Sequence[Mapping[str, Any]]
    profile: Mapping[str, Any]
    asset_path: Callable[[str], Path | None]
    tokens: Mapping[str, str]
    cover_artwork: Path
    output_path: Path
    work_dir: Path
    cover_crop: CoverCrop = field(default_factory=CoverCrop)
    cover_overlay: str = "none"   # optional readability overlay: "none" or "subtle"
    settings: Mapping[str, Any] = field(default_factory=dict)
    expected_text: Mapping[str, list[str]] = field(default_factory=dict)
    overwrite: bool = False
    keep_work_files: bool = False


@dataclass
class GenerationResult:
    output_path: Path
    page_count: int
    checks: CheckReport
    uses_template_fonts: bool
    blocked_requests: list[str]
    section_pages: dict[str, int]


class GenerationError(RuntimeError):
    pass


def _html(css: str, body: str) -> str:
    return f"<!doctype html><html><head><meta charset='utf-8'><style>{css}</style></head><body>{body}</body></html>"


def section_blocks(ctx: S.RenderContext, included: Sequence[str],
                   catalog: Mapping[str, Mapping[str, Any]]) -> list[tuple[str, bool, str]]:
    """(section id, starts a new page, markup) for the included sections in catalogue order."""
    order = sorted(included, key=lambda sid: int(catalog[sid].get("order", 0)))
    blocks: list[tuple[str, bool, str]] = []
    previous = None
    i = 0
    while i < len(order):
        sid = order[i]
        conf = catalog[sid]
        starts_page = previous is None or previous not in conf.get("continues_after", [])
        if conf.get("render_group") == "directory":
            group = []
            while i < len(order) and catalog[order[i]].get("render_group") == "directory":
                group.append(order[i])
                i += 1
            markup = S.directory(ctx, group)
            previous = group[-1]
            starts_page = True
        else:
            markup = S.BUILDERS[sid](ctx, starts_page)
            previous = sid
            i += 1
        blocks.append((sid, starts_page, markup))
    return blocks


def body_html(request: GenerationRequest, css: str) -> str:
    ctx = S.RenderContext(request.issue, request.content, request.profile, request.asset_path, request.tokens,
                          request.settings, {r.section_id: r.subsections for r in request.sections})
    catalog = {c["id"]: c for c in request.catalog}
    blocks = []
    for n, (sid, starts_page, markup) in enumerate(
            section_blocks(ctx, [r.section_id for r in request.sections], catalog)):
        cls = "sec newpage" if starts_page and n else "sec"
        blocks.append(f"<div class='{cls}' data-section='{html.escape(sid)}'>{markup}</div>")
    return _html(css, "".join(blocks))


def footer_html(css: str, page_count: int) -> str:
    pages = "".join(f"<div class='pg'>{'<span>PAGE&nbsp;' + str(n) + '</span>' if n > 1 else ''}</div>"
                    for n in range(1, page_count + 1))
    # QtWebEngine rounds the page to 840.96pt high; a full-height block would spill onto a second page.
    extra = (".pg { height: 830pt; position: relative; break-after: page; overflow: hidden; }"
             ".pg span { position: absolute; right: 37pt; top: 785.5pt; font-family: 'KFooter', 'KFallback';"
             " font-size: 9pt; line-height: 9pt; letter-spacing: 0.97pt; color: #000; }")
    return _html(css + extra, pages)


def background_html(css: str, uri: str, placement: Any) -> str:
    if isinstance(placement, Mapping):
        style = (f"left:{placement['left']}pt; top:{placement['top']}pt; width:{placement['width']}pt; "
                 f"height:{placement['height']}pt;")
    else:
        style = "left:0; top:0; width:595.32pt; height:841.92pt; object-fit:cover;"
    return _html(css + ".bg{position:relative;width:595.32pt;height:841.92pt;overflow:hidden}"
                       ".bg img{position:absolute}",
                 f"<div class='bg'><img src='{uri}' style='{style}'></div>")


def generate_newsletter(request: GenerationRequest,
                        progress: Callable[[int, int, str], None] | None = None) -> GenerationResult:
    def stage(n: int) -> None:
        if progress:
            progress(n, len(STAGES), STAGES[n])

    out = Path(request.output_path)
    if out.exists() and not request.overwrite:
        raise FileExistsError(f"{out} already exists. Choose another name or confirm replacing it.")
    if not request.sections:
        raise GenerationError("No sections are selected for printing.")
    work = Path(request.work_dir)
    work.mkdir(parents=True, exist_ok=True)
    try:
        stage(0)
        assets = request.profile.get("publication_assets", {})
        faces, uses_template = resolve_font_faces(assets.get("template_fonts", {}), request.asset_path)
        font_css = font_face_css(faces)
        css = stylesheet(request.tokens, font_css)

        stage(1)
        files = {name: work / f"{name}.html" for name in ("body", "cover", "background")}
        files["body"].write_text(body_html(request, css), encoding="utf-8")
        files["cover"].write_text(cover_html(request.issue, request.profile, Path(request.cover_artwork),
                                             request.cover_crop, request.asset_path, font_css,
                                             overlay=request.cover_overlay), encoding="utf-8")
        jobs = [PrintJob(files["cover"], work / "cover.pdf", (PAGE_W, PAGE_H), (0, 0, 0, 0)),
                PrintJob(files["body"], work / "body.pdf", (PAGE_W, PAGE_H), BODY_MARGINS)]
        bg_asset = request.asset_path(assets.get("background_artwork", "")) if assets.get("background_artwork") else None
        if bg_asset:
            files["background"].write_text(background_html("", bg_asset.resolve().as_uri(),
                                                            assets.get("background_placement", "cover")),
                                           encoding="utf-8")
            jobs.append(PrintJob(files["background"], work / "background.pdf", (PAGE_W, PAGE_H), (0, 0, 0, 0)))

        stage(2)
        printed = print_html(jobs, work)
        blocked = list(printed.get("blocked_requests", []))

        stage(3)
        writer = pypdf.PdfWriter()
        box = RectangleObject([0, 0, PAGE_W, PAGE_H])
        cover_page = pypdf.PdfReader(str(work / "cover.pdf")).pages[0]
        cover_page.mediabox = box
        writer.add_page(cover_page)
        background = pypdf.PdfReader(str(work / "background.pdf")).pages[0] if bg_asset else None
        for page in pypdf.PdfReader(str(work / "body.pdf")).pages:
            page.mediabox = box
            if background is not None:
                page.merge_page(background, over=False)
            writer.add_page(page)

        stage(4)
        total = len(writer.pages)
        (work / "footers.html").write_text(footer_html(css, total), encoding="utf-8")
        footer_result = print_html([PrintJob(work / "footers.html", work / "footers.pdf", (PAGE_W, PAGE_H),
                                             (0, 0, 0, 0))], work)
        blocked += footer_result.get("blocked_requests", [])
        footers = pypdf.PdfReader(str(work / "footers.pdf")).pages
        for index in range(1, total):
            writer.pages[index].merge_page(footers[index])
        writer.add_metadata({
            "/Title": f"{request.profile.get('identity', {}).get('publication_title') or 'Stephanian Koinonia'} – "
                      f"{request.issue.cover_period} ({request.issue.cover_volume})",
            "/Producer": "Stephanian Koinonia Newsletter Generator",
            "/CreationDate": dt.datetime.now().strftime("D:%Y%m%d%H%M%S")})
        draft = work / "newsletter.pdf"
        with open(draft, "wb") as handle:
            writer.write(handle)

        stage(5)
        included = [r.section_id for r in request.sections]
        excluded = [c["id"] for c in request.catalog if c["id"] not in included]
        checks = check_newsletter(draft, included, excluded, request.expected_text, MIN_BODY_PT)
        checks.check(not blocked, "No network requests were made while printing"
                     + (f" (blocked: {blocked[:3]})" if blocked else ""))

        stage(6)
        out.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(prefix=".koinonia-", suffix=".pdf", dir=str(out.parent))
        os.close(fd)
        shutil.copyfile(draft, temp_name)
        os.replace(temp_name, out)
        return GenerationResult(out, total, checks, uses_template, blocked, checks.section_pages)
    finally:
        if not request.keep_work_files:
            shutil.rmtree(work, ignore_errors=True)


def render_cover_preview(issue: IssueMetadata, profile: Mapping[str, Any], artwork: Path, crop: CoverCrop,
                         asset_path: Callable[[str], Path | None], output: Path, work_dir: Path,
                         overlay: str = "none") -> Path:
    """Print only the cover (same renderer as the newsletter) for the crop/position preview."""
    work_dir.mkdir(parents=True, exist_ok=True)
    faces, _ = resolve_font_faces(profile.get("publication_assets", {}).get("template_fonts", {}), asset_path)
    page = work_dir / "cover-preview.html"
    page.write_text(cover_html(issue, profile, Path(artwork), crop, asset_path, font_face_css(faces), overlay=overlay),
                    encoding="utf-8")
    try:
        print_html([PrintJob(page, output, (PAGE_W, PAGE_H), (0, 0, 0, 0))], work_dir)
    finally:
        page.unlink(missing_ok=True)
    return output
