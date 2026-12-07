"""Fonts for the Koinonia design, and importing the design from a previous issue.

Typographic roles and their template fonts:

    body       Aptos Regular / Bold     (fallback: Noto Sans)
    title      Agency FB                (fallback: Oswald Light)
    footer     Daytona                  (fallback: Noto Sans)
    signature  Rastanty Cortez          (fallback: Great Vibes)
    quote      Candara Bold Italic      (fallback: Noto Sans Bold Italic)
    malayalam  Noto Sans Malayalam      (bundled, open licence)

The template fonts are not open-licence, so they are not bundled. They are
imported from the parish's own previous Koinonia PDF (embedded subsets), which
is how the Oct-Dec 2026 issue was produced. Glyphs missing from a subset fall
back, character by character, to Noto Sans.
"""
from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from ..paths import assets_dir

FALLBACK_DIR = assets_dir() / "fonts"
FALLBACKS: dict[str, list[tuple[str, int, str]]] = {
    "KBody": [("NotoSans-Regular.ttf", 400, "normal"), ("NotoSans-Bold.ttf", 700, "normal"),
              ("NotoSans-Italic.ttf", 400, "italic"), ("NotoSans-BoldItalic.ttf", 700, "italic")],
    "KTitle": [("Oswald[wght].ttf", 400, "normal")],
    "KFooter": [("NotoSans-Regular.ttf", 400, "normal")],
    "KSign": [("GreatVibes-Regular.ttf", 400, "normal")],
    "KQuote": [("NotoSans-BoldItalic.ttf", 700, "italic")],
    "KFallback": [("NotoSans-Regular.ttf", 400, "normal"), ("NotoSans-Bold.ttf", 700, "normal"),
                  ("NotoSans-Italic.ttf", 400, "italic"), ("NotoSans-BoldItalic.ttf", 700, "italic")],
    "KCoverTitle": [("Cinzel[wght].ttf", "400 900", "normal")],  # variable font: real weights, never synthesised bold
    "KCover": [("Poppins-Regular.ttf", 400, "normal"), ("Poppins-Medium.ttf", 500, "normal"),
               ("Poppins-SemiBold.ttf", 600, "normal")],
}
MALAYALAM = [("NotoSansMalayalam-Regular.ttf", 400), ("NotoSansMalayalam-Bold.ttf", 700)]

# Template font (PDF BaseFont without subset prefix) -> (role key stored in the profile, family, weight, style)
TEMPLATE_FONTS = {
    "Aptos": ("body_regular", "KBody", 400, "normal"),
    "Aptos,Bold": ("body_bold", "KBody", 700, "normal"),
    "AgencyFB-Reg": ("title", "KTitle", 400, "normal"),
    "Daytona": ("footer", "KFooter", 400, "normal"),
    "Rastanty Cortez": ("signature", "KSign", 400, "normal"),
    "Candara-BoldItalic": ("quote", "KQuote", 700, "italic"),
}
# Measured placement of the page-background artwork in the 2026 template (points).
TEMPLATE_BACKGROUND_PLACEMENT = {"left": -15.9, "top": 0.55, "width": 627.85, "height": 895.43}


@dataclass(frozen=True)
class FontFace:
    family: str
    path: Path
    weight: int | str  # a range such as "400 900" for a variable font
    style: str
    unicode_range: str = ""


def resolve_font_faces(template_fonts: Mapping[str, str], asset_path) -> tuple[list[FontFace], bool]:
    """Faces for every role. Returns (faces, uses_template_fonts)."""
    faces: list[FontFace] = []
    imported_families = set()
    for _base, (role, family, weight, style) in TEMPLATE_FONTS.items():
        path = asset_path(template_fonts.get(role, "")) if template_fonts.get(role) else None
        if path:
            faces.append(FontFace(family, path, weight, style))
            imported_families.add((family, weight, style))
    for family, files in FALLBACKS.items():
        for file, weight, style in files:
            if (family, weight, style) in imported_families:
                continue
            if family in {f for f, _w, _s in imported_families} and family not in ("KBody",):
                continue
            faces.append(FontFace(family, FALLBACK_DIR / file, weight, style))
    for file, weight in MALAYALAM:
        faces.append(FontFace("Mal", FALLBACK_DIR / file, weight, "normal", "U+0D00-0D7F, U+200C-200D"))
    return faces, bool(imported_families)


def font_face_css(faces: list[FontFace]) -> str:
    rules = []
    for f in faces:
        rng = f"unicode-range: {f.unicode_range};" if f.unicode_range else ""
        rules.append(f"@font-face {{ font-family: '{f.family}'; src: url('{f.path.resolve().as_uri()}'); "
                     f"font-weight: {f.weight}; font-style: {f.style}; {rng} }}")
    return "\n".join(rules)


# --------------------------------------------------------------------- template import
def _add_glyph(font, name, codepoint, parts, advance):
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    from fontTools.pens.reverseContourPen import ReverseContourPen
    from fontTools.pens.transformPen import TransformPen
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    gs = font.getGlyphSet()
    pen = TTGlyphPen(gs)
    for src, xform, reverse in parts:
        target = ReverseContourPen(pen) if reverse else pen
        rec = DecomposingRecordingPen(gs)
        gs[src].draw(rec)
        rec.replay(TransformPen(target, xform))
    glyph = pen.glyph()
    order = font.getGlyphOrder() + [name]
    font.setGlyphOrder(order)
    font["glyf"].glyphs[name] = glyph
    font["glyf"].glyphOrder = order
    glyph.recalcBounds(font["glyf"])
    font["hmtx"].metrics[name] = (advance, getattr(glyph, "xMin", 0))
    font["maxp"].numGlyphs = len(order)
    for table in font["cmap"].tables:
        if table.isUnicode():
            table.cmap[codepoint] = name


def patch_body_subset(data: bytes) -> bytes:
    """Synthesise q, en dash and curly quotes when the Aptos subset lacks them (as in 2026)."""
    from fontTools.pens.boundsPen import BoundsPen
    from fontTools.ttLib import TTFont
    font = TTFont(io.BytesIO(data))
    cmap = font.getBestCmap()
    hmtx = font["hmtx"].metrics
    if ord("q") not in cmap and ord("p") in cmap:
        p = cmap[ord("p")]
        _add_glyph(font, "q.synth", ord("q"), [(p, (-1, 0, 0, 1, hmtx[p][0], 0), True)], hmtx[p][0])
    if 0x2013 not in cmap and 0x2014 in cmap:
        em = cmap[0x2014]
        _add_glyph(font, "endash.synth", 0x2013, [(em, (0.5, 0, 0, 1, 0, 0), False)], hmtx[em][0] // 2)
    if 0x2019 in cmap:
        rsquo = cmap[0x2019]
        rw = hmtx[rsquo][0]
        gap = int(rw * 0.55)
        bp = BoundsPen(font.getGlyphSet())
        font.getGlyphSet()[rsquo].draw(bp)
        if bp.bounds:
            x0, y0, x1, y1 = bp.bounds
            cx, cy = x0 + x1, y0 + y1
            if 0x201D not in cmap:
                _add_glyph(font, "rdquo.synth", 0x201D, [(rsquo, (1, 0, 0, 1, 0, 0), False),
                                                         (rsquo, (1, 0, 0, 1, gap, 0), False)], rw + gap)
            if 0x201C not in cmap:
                _add_glyph(font, "ldquo.synth", 0x201C, [(rsquo, (-1, 0, 0, -1, cx, cy), False),
                                                         (rsquo, (-1, 0, 0, -1, cx + gap, cy), False)], rw + gap)
            if 0x2018 not in cmap:
                _add_glyph(font, "lsquo.synth", 0x2018, [(rsquo, (-1, 0, 0, -1, cx, cy), False)], rw)
    for table in ("meta", "STAT", "hdmx", "LTSH", "VDMX"):
        if table in font:
            del font[table]
    out = io.BytesIO()
    font.save(out)
    return out.getvalue()


@dataclass
class TemplateImport:
    fonts: dict[str, str]
    background_asset: str
    background_placement: dict[str, float] | str
    messages: list[str]


def import_template_design(pdf_path: str | Path, store: Any) -> TemplateImport:
    """Read fonts and page-background artwork from a previous Koinonia PDF.

    The PDF is only read. Results are stored as managed assets; nothing else changes
    until the caller saves them into the parish profile.
    """
    import pypdf
    reader = pypdf.PdfReader(str(pdf_path))
    fonts: dict[str, str] = {}
    messages: list[str] = []
    for page in reader.pages:
        resources = page.get("/Resources") or {}
        for ref in (resources.get("/Font") or {}).values():
            font = ref.get_object()
            base = str(font.get("/BaseFont", "")).split("+", 1)[-1]
            if base not in TEMPLATE_FONTS or TEMPLATE_FONTS[base][0] in fonts:
                continue
            descriptor = (font["/DescendantFonts"][0].get_object()["/FontDescriptor"] if "/DescendantFonts" in font
                          else font.get("/FontDescriptor"))
            if descriptor is None or "/FontFile2" not in descriptor.get_object():
                continue
            data = descriptor.get_object()["/FontFile2"].get_object().get_data()
            role = TEMPLATE_FONTS[base][0]
            if role == "body_regular":
                try:
                    data = patch_body_subset(data)
                except Exception as exc:  # keep the unpatched subset; Noto covers gaps
                    messages.append(f"Body font kept unpatched ({exc}).")
            fonts[role] = store.store_asset_bytes(data, ".ttf", f"font-{role.replace('_', '-')}")
    missing = sorted({v[0] for v in TEMPLATE_FONTS.values()} - set(fonts))
    if missing:
        messages.append("Not found in this PDF (fallback fonts will be used): " + ", ".join(missing))
    background, placement = "", "cover"
    best = None
    for page in reader.pages[1:6] or reader.pages[:1]:
        try:
            images = list(page.images)
        except Exception:
            continue
        for image in images:
            try:
                pil = image.image
            except Exception:
                continue
            area = pil.width * pil.height
            if pil.width >= 800 and (best is None or area > best[0]):
                best = (area, pil)
    if best:
        out = io.BytesIO()
        best[1].save(out, "PNG")
        background = store.store_asset_bytes(out.getvalue(), ".png", "background")
        ratio = best[1].width / best[1].height
        target = TEMPLATE_BACKGROUND_PLACEMENT["width"] / TEMPLATE_BACKGROUND_PLACEMENT["height"]
        placement = dict(TEMPLATE_BACKGROUND_PLACEMENT) if abs(ratio - target) < 0.01 else "cover"
    else:
        messages.append("No page-background artwork was found in this PDF.")
    return TemplateImport(fonts, background, placement, messages)
