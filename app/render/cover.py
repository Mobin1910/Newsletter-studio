"""The cover: the administrator's artwork with the publication composed on top, in code.

Two independent layers:

1. **Artwork**: one full-page image supplied by the administrator, placed with
   ``CoverCrop`` (zoom and reposition). The uploaded file is never modified and
   carries no text or branding.
2. **Composition**: the church seal (from Parish Settings), volume, publication
   title, quarter and year (issue metadata), church and parsonage addresses and
   the contact strip (parish profile), with the cover's own icons drawn as vectors.

``LAYOUT`` is the one specification of the composition, in PDF points on the
A4 page (595.32 × 841.92, origin top-left, as the print pipeline uses).
``compose()`` turns it plus the data into absolute positions, measuring text
with the bundled fonts' own metrics: the title shrinks to fit (and wraps only
if it must), addresses wrap within their columns, and contact items move onto
another row rather than shrinking. The stack is anchored at the bottom, so
longer content grows upwards instead of overlapping. ``cover_parts()`` emits
that geometry as HTML; the same markup is shown in the editor (scaled to fit
the screen) and printed into the PDF, so the two cannot drift apart.

The initial geometry was measured on page 1 of the Oct–Dec 2026 issue.
"""
from __future__ import annotations

import functools
import html
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Mapping

from PIL import Image

from ..core.issue_metadata import IssueMetadata
from ..core.vector_image import image_size
from ..paths import assets_dir

e = html.escape
PAGE_W, PAGE_H = 595.32, 841.92
MIN_PRINT_DPI = 150  # below this the artwork may look soft when printed

# ---------------------------------------------------------------------------- the one layout specification
LAYOUT: dict[str, Any] = {
    "margin": 20.0,                 # left and right safe margin
    "top_limit": 140.0,             # the composition never rises above this (keeps clear of the seal)
    "seal": {"left": 25.0, "top": 25.0, "disc": 97.0, "inner": 69.0, "fit": 0.70, "ring_size": 6.9},
    "vol": {"family": "KCover", "weight": 500, "size": 20.5},
    "title": {"family": "KCoverTitle", "weight": 700, "size": 32.0, "min": 22.0, "wrap_min": 18.0,
              "leading": 1.12},
    "period": {"family": "KCover", "weight": 400, "size": 20.5},
    "label": {"family": "KCover", "weight": 400, "size": 18.0, "badge": 23.0, "gap": 9.0},
    "address": {"family": "KCover", "weight": 400, "size": 13.0, "leading": 18.0},
    "columns": {"right_x": 297.5, "gutter": 18.0},
    "contact": {"family": "KCover", "weight": 400, "size": 11.0, "badge": 15.5, "gap": 4.5,
                "row": 21.0, "min_space": 16.0},
    "contact_baseline": 791.0,      # baseline of the bottom contact row
    # baseline-to-baseline distances, measured on the reference cover
    "gaps": {"contact_to_address": 45.0, "address_to_label": 30.0, "label_to_period": 57.0,
             "period_to_title": 37.0, "title_to_vol": 40.0, "no_address_period_to_contact": 70.0},
    "colours": {"text": "#ffffff", "seal_disc": "rgba(255,255,255,0.32)",
                "seal_inner": "#ffffff", "page": "#0b0a1a"},
}

# Optional readability overlay. Off by default: the artwork is expected to carry its own
# dark gradient towards the bottom. "subtle" eases in below the upper picture, never as a band.
OVERLAYS = ("none", "subtle")

FONT_FILES = {  # (family, weight) -> bundled file used for measuring
    ("KCover", 400): "Poppins-Regular.ttf", ("KCover", 500): "Poppins-Medium.ttf",
    ("KCover", 600): "Poppins-SemiBold.ttf", ("KCoverTitle", 700): "Cinzel[wght].ttf",
}
# The cover's own icon set (assets/cover/icons): each SVG includes its translucent badge.
ICON_DIR = assets_dir() / "cover" / "icons"
LABEL_ICONS = {"church": "church", "parsonage": "parsonage"}
CONTACT_ICONS = {"website": "website", "email": "email", "phone": "phone"}


# ---------------------------------------------------------------------------- artwork placement
@dataclass
class CoverCrop:
    scale: float = 1.0      # 1.0 = smallest size that covers the page
    offset_x: float = 0.0   # -1 (show left edge) .. 1 (show right edge)
    offset_y: float = 0.0   # -1 (show top) .. 1 (show bottom)

    def clamped(self) -> "CoverCrop":
        return CoverCrop(min(max(self.scale, 1.0), 4.0), min(max(self.offset_x, -1.0), 1.0),
                         min(max(self.offset_y, -1.0), 1.0))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | None) -> "CoverCrop":
        data = data or {}
        return cls(float(data.get("scale", 1.0)), float(data.get("offset_x", 0.0)), float(data.get("offset_y", 0.0)))

    def to_dict(self) -> dict[str, float]:
        return asdict(self)


@dataclass(frozen=True)
class ArtworkCheck:
    width_px: int
    height_px: int
    effective_dpi: float
    warnings: tuple[str, ...]
    text_area_luminance: float = 0.0   # 0 (black) .. 1 (white), mean behind the lower composition
    text_area_detail: float = 0.0      # spread of luminance there (busy pictures are hard to read over)


def artwork_geometry(width_px: int, height_px: int, crop: CoverCrop) -> tuple[float, float, float, float]:
    """(left, top, width, height) in points of the artwork placed on the page."""
    crop = crop.clamped()
    scale = max(PAGE_W / width_px, PAGE_H / height_px) * crop.scale
    w, h = width_px * scale, height_px * scale
    left = (PAGE_W - w) / 2 - crop.offset_x * (w - PAGE_W) / 2
    top = (PAGE_H - h) / 2 - crop.offset_y * (h - PAGE_H) / 2
    return left, top, w, h


TEXT_AREA_TOP = 520.0   # where the lower composition usually begins (points)
BRIGHT_LIMIT = 0.38     # mean luminance above which white text is hard to read
BUSY_LIMIT = 0.20       # luminance spread above which the picture is too detailed behind text


def inspect_artwork(path: Path, crop: CoverCrop | None = None, overlay: str = "none",
                    text_top: float = TEXT_AREA_TOP) -> ArtworkCheck:
    """Validate the uploaded image without changing it: resolution, and legibility behind the text."""
    try:
        with Image.open(path) as im:
            im.verify()
        with Image.open(path) as im:
            w, h = im.size
            crop = (crop or CoverCrop()).clamped()
            left, top, aw, ah = artwork_geometry(w, h, crop)
            # the part of the picture that sits behind the lower composition, in image pixels
            px = w / aw
            box = (max(0, int((0 - left) * px)), max(0, int((text_top - top) * px)),
                   min(w, int((PAGE_W - left) * px)), min(h, int((PAGE_H - top) * px)))
            lum, detail = _luminance(im, box)
    except Exception as exc:
        raise ValueError(f"{Path(path).name} is not a readable image ({exc}).") from exc
    cover_scale = max(PAGE_W / w, PAGE_H / h) * crop.scale  # points per pixel
    dpi = 72 / cover_scale
    warnings = []
    if dpi < MIN_PRINT_DPI:
        warnings.append(f"The artwork is {w}×{h} pixels, about {dpi:.0f} dpi at A4 with this crop. "
                        f"For sharp printing use an image of at least {math.ceil(PAGE_W / 72 * MIN_PRINT_DPI)}×"
                        f"{math.ceil(PAGE_H / 72 * MIN_PRINT_DPI)} pixels.")
    if w > h * 1.05:
        warnings.append("The artwork is landscape; the sides will be cropped to fit the portrait cover.")
    effective = lum * (0.62 if overlay == "subtle" else 1.0)
    if effective > BRIGHT_LIMIT:
        warnings.append("The lower part of the artwork is bright, so the white title and addresses may be hard "
                        "to read. Use artwork that darkens towards the bottom" +
                        ("." if overlay == "subtle" else ", or turn on the subtle readability overlay."))
    elif detail > BUSY_LIMIT:
        warnings.append("The lower part of the artwork is busy with detail behind the text. A calmer, darker "
                        "area there will make the cover easier to read.")
    return ArtworkCheck(w, h, dpi, tuple(warnings), round(lum, 3), round(detail, 3))


def _luminance(im: Image.Image, box: tuple[int, int, int, int]) -> tuple[float, float]:
    if box[2] <= box[0] or box[3] <= box[1]:
        return 0.0, 0.0
    from PIL import ImageStat
    area = im.convert("L").crop(box)
    area.thumbnail((200, 200))
    stat = ImageStat.Stat(area)
    return stat.mean[0] / 255, stat.stddev[0] / 255


# ---------------------------------------------------------------------------- measuring text
@functools.lru_cache(maxsize=None)
def _metrics(family: str, weight: int):
    """(advance widths by code point in em, ascent em, descent em) for a bundled cover font."""
    from fontTools.ttLib import TTFont
    font = TTFont(assets_dir() / "fonts" / FONT_FILES[(family, weight)])
    if "fvar" in font:
        from fontTools.varLib.instancer import instantiateVariableFont
        font = instantiateVariableFont(font, {"wght": weight})
    upm = font["head"].unitsPerEm
    hmtx, cmap = font["hmtx"], font.getBestCmap()
    widths = {cp: hmtx[g][0] / upm for cp, g in cmap.items()}
    os2 = font["OS/2"]
    use_typo = bool(os2.fsSelection & 128)
    asc = (os2.sTypoAscender if use_typo else font["hhea"].ascent) / upm
    desc = -(os2.sTypoDescender if use_typo else font["hhea"].descent) / upm
    return widths, asc, desc, widths.get(ord("n"), 0.55)


@functools.lru_cache(maxsize=None)
def cap_height(family: str, weight: int) -> float:
    from fontTools.ttLib import TTFont
    font = TTFont(assets_dir() / "fonts" / FONT_FILES[(family, weight)])
    return getattr(font["OS/2"], "sCapHeight", 0) / font["head"].unitsPerEm or 0.7


def text_width(text: str, family: str, weight: int, size: float, tracking: float = 0.0) -> float:
    widths, _a, _d, fallback = _metrics(family, weight)
    return sum(widths.get(ord(c), fallback) for c in text) * size + tracking * max(len(text) - 1, 0)


def baseline_offset(family: str, weight: int, size: float) -> float:
    """Distance from the top of a one-line box (line-height = font size) to its baseline."""
    _w, asc, desc, _f = _metrics(family, weight)
    return size * (1 + asc - desc) / 2


def wrap(text: str, family: str, weight: int, size: float, width: float) -> list[str]:
    """Greedy word wrap; explicit newlines are kept; a single over-long word is broken at the column."""
    lines: list[str] = []
    for para in str(text).replace("\r", "").split("\n"):
        words = para.split()
        if not words:
            continue
        line = ""
        for word in words:
            trial = f"{line} {word}".strip()
            if not line or text_width(trial, family, weight, size) <= width:
                line = trial
                continue
            lines.append(line)
            line = word
        while text_width(line, family, weight, size) > width and len(line) > 1:  # e.g. a very long e-mail
            cut = len(line)
            while cut > 1 and text_width(line[:cut], family, weight, size) > width:
                cut -= 1
            lines.append(line[:cut])
            line = line[cut:]
        lines.append(line)
    return lines


# ---------------------------------------------------------------------------- composing
@dataclass
class TextLine:
    role: str            # vol | title | period | label | address | contact
    text: str
    x: float
    baseline: float
    size: float
    family: str
    weight: int
    width: float
    icon: str = ""       # cover icon (with its badge) drawn before the text (labels, contacts)
    icon_x: float = 0.0
    data: str = ""       # what this line shows, for the editor (e.g. "identity.publication_title")

    @property
    def top(self) -> float:
        return self.baseline - baseline_offset(self.family, self.weight, self.size)

    @property
    def box(self) -> tuple[float, float, float, float]:
        """(left, top, right, bottom) of the inked area, icons included (points)."""
        _w, asc, desc, _f = _metrics(self.family, self.weight)
        left = self.icon_x if self.icon else self.x
        if self.text.isupper() and not any(c in self.text for c in "QJ,;"):  # capitals only: cap height, no descent
            top, bottom = cap_height(self.family, self.weight) * 1.06, 0.02
        else:
            top, bottom = asc, desc
        return left, self.baseline - top * self.size, self.x + self.width, self.baseline + bottom * self.size


@dataclass
class Composition:
    lines: list[TextLine] = field(default_factory=list)
    title_size: float = 0.0
    title_lines: int = 0
    contact_rows: int = 0
    top: float = PAGE_H   # top of the lower composition (for the overlay and the legibility check)
    warnings: list[str] = field(default_factory=list)


def compose(issue: IssueMetadata, profile: Mapping[str, Any]) -> Composition:
    """Every element's position, from the layout specification and the stored data."""
    L = LAYOUT
    ident = profile.get("identity", {})
    contacts = profile.get("contacts", {})
    margin = L["margin"]
    full = PAGE_W - 2 * margin
    out = Composition()

    # contact strip: website, e-mail, telephone numbers, laid out on as few rows as fit
    c = L["contact"]
    phones = ", ".join(p.strip() for p in contacts.get("phone_numbers", []) if str(p).strip())
    items = [(k, v.strip()) for k, v in (("website", contacts.get("website", "")),
                                         ("email", contacts.get("official_email", "")), ("phone", phones)) if v and v.strip()]

    def item_width(text: str) -> float:
        return c["badge"] + c["gap"] + text_width(text, c["family"], c["weight"], c["size"])

    rows: list[list[tuple[str, str]]] = []
    for key, text in items:
        # a single item wider than the page (many phone numbers) is split across rows at its commas
        parts = [text]
        if item_width(text) > full and key == "phone":
            parts, line = [], ""
            for num in [p.strip() for p in text.split(",")]:
                trial = f"{line}, {num}" if line else num
                if line and item_width(trial) > full:
                    parts.append(line)
                    line = num
                else:
                    line = trial
            parts.append(line)
        for i, part in enumerate(parts):
            row = rows[-1] if rows else None
            needed = sum(item_width(t) for _k, t in row) + item_width(part) + c["min_space"] * len(row) if row else 0
            if row is None or i > 0 or needed > full:
                rows.append([(key if i == 0 else "", part)])
            else:
                row.append((key, part))
    baseline = L["contact_baseline"] - c["row"] * max(len(rows) - 1, 0)
    for row in rows:
        widths = [item_width(t) for _k, t in row]
        space = (full - sum(widths)) / (len(row) - 1) if len(row) > 1 else 0
        x = margin
        for (key, text), w in zip(row, widths):
            out.lines.append(TextLine("contact", text, x + c["badge"] + c["gap"], baseline, c["size"], c["family"],
                                      c["weight"], w - c["badge"] - c["gap"], CONTACT_ICONS.get(key, ""), x,
                                      {"website": "contacts.website", "email": "contacts.official_email",
                                       "phone": "contacts.phone_numbers", "": "contacts.phone_numbers"}[key]))
            x += w + space
        baseline += c["row"]
    out.contact_rows = len(rows)
    first_contact = L["contact_baseline"] - c["row"] * max(len(rows) - 1, 0)

    # church and parsonage columns
    a, lab, g = L["address"], L["label"], L["gaps"]
    left_w = L["columns"]["right_x"] - margin - L["columns"]["gutter"]
    right_w = PAGE_W - margin - L["columns"]["right_x"]
    cols = [(key, x, w, wrap(contacts.get(field_key, ""), a["family"], a["weight"], a["size"], w))
            for key, field_key, x, w in (("church", "church_address", margin, left_w),
                                         ("parsonage", "parsonage_address", L["columns"]["right_x"], right_w))]
    cols = [col for col in cols if col[3]]
    if cols:
        n = max(len(col[3]) for col in cols)
        last_address = (first_contact if rows else L["contact_baseline"]) - g["contact_to_address"]
        first_address = last_address - a["leading"] * (n - 1)
        label_base = first_address - g["address_to_label"]
        for key, x, w, lines in cols:
            text = "Church:" if key == "church" else "Parsonage:"
            out.lines.append(TextLine("label", text, x + lab["badge"] + lab["gap"], label_base, lab["size"],
                                      lab["family"], lab["weight"],
                                      text_width(text, lab["family"], lab["weight"], lab["size"]),
                                      LABEL_ICONS[key], x, f"contacts.{key}_address"))
            for i, line in enumerate(lines):
                out.lines.append(TextLine("address", line, x, first_address + i * a["leading"], a["size"],
                                          a["family"], a["weight"],
                                          text_width(line, a["family"], a["weight"], a["size"]),
                                          data=f"contacts.{key}_address"))
        period_base = label_base - g["label_to_period"]
    else:
        period_base = (first_contact if rows else L["contact_baseline"]) - g["no_address_period_to_contact"]

    # quarter and year, title, volume (from the issue and the publication profile)
    p = L["period"]
    out.lines.append(TextLine("period", issue.cover_period, margin, period_base, p["size"], p["family"], p["weight"],
                              text_width(issue.cover_period, p["family"], p["weight"], p["size"]), data="issue.period"))
    t = L["title"]
    title = str(ident.get("publication_title", "")).strip().upper()
    size, lines = t["size"], [title] if title else []
    if title:
        while size > t["min"] and text_width(title, t["family"], t["weight"], size) > full:
            size = round(size - 0.5, 2)
        if text_width(title, t["family"], t["weight"], size) > full:  # still too long: two (or more) lines
            size = t["size"] * 0.875
            lines = wrap(title, t["family"], t["weight"], size, full)
            while size > t["wrap_min"] and (len(lines) > 2 or any(
                    text_width(x, t["family"], t["weight"], size) > full for x in lines)):
                size = round(size - 0.5, 2)
                lines = wrap(title, t["family"], t["weight"], size, full)
    out.title_size, out.title_lines = size, len(lines)
    last_title = period_base - g["period_to_title"] * (size / t["size"] if lines else 0.6)
    for i, line in enumerate(lines):
        base = last_title - (len(lines) - 1 - i) * size * t["leading"]
        out.lines.append(TextLine("title", line, margin, base, size, t["family"], t["weight"],
                                  text_width(line, t["family"], t["weight"], size), data="identity.publication_title"))
    first_title = last_title - (len(lines) - 1) * size * t["leading"]
    v = L["vol"]
    vol_base = first_title - g["title_to_vol"] * (size / t["size"] if lines else 0.8)
    out.lines.append(TextLine("vol", issue.cover_volume, margin, vol_base, v["size"], v["family"], v["weight"],
                              text_width(issue.cover_volume, v["family"], v["weight"], v["size"]), data="issue.volume"))
    out.top = min(ln.box[1] for ln in out.lines)
    if out.top < L["top_limit"]:
        out.warnings.append("The cover text is very long and reaches the seal area. Shorten the title or addresses.")
    return out


# ---------------------------------------------------------------------------- markup
@functools.lru_cache(maxsize=None)
def _icon_source(name: str) -> str:
    import re
    svg = (ICON_DIR / f"{name}.svg").read_text(encoding="utf-8")
    svg = re.sub(r"<\?xml[^>]*>", "", svg).strip()
    # ids are made unique per icon, so several inline icons on one page never share a clip path
    return re.sub(r"(id=\"|url\(#)([A-Za-z0-9_-]+)", lambda m: f"{m.group(1)}cov-{name}-{m.group(2)}", svg)


def icon_svg(name: str, size: float) -> str:
    """A cover icon (with its badge) as inline SVG at ``size`` points; it prints as vectors."""
    import re
    svg = re.sub(r'\s(width|height)="[^"]*"', "", _icon_source(name), count=2)
    return svg.replace("<svg", f"<svg class='ic' aria-hidden='true' style='width:{size}pt;height:{size}pt'", 1)


def _ring_text(top: str, bottom: str, size: float) -> str:
    """Lettering around the seal disc (SVG text on arcs), from Parish Settings, shrunk to fit its arc."""
    if not (top or bottom):
        return ""
    unit = 160 / LAYOUT["seal"]["disc"]          # SVG units per point inside the 160-unit disc

    def arc(r: float, start: float, end: float, sweep: int) -> tuple[str, float]:
        """Path from angle ``start`` to ``end`` (degrees, 0 = right, counter-clockwise, y up) and its length."""
        x1, y1 = 80 + r * math.cos(math.radians(start)), 80 - r * math.sin(math.radians(start))
        x2, y2 = 80 + r * math.cos(math.radians(end)), 80 - r * math.sin(math.radians(end))
        span = abs(end - start)
        return (f"M {x1:.2f},{y1:.2f} A {r},{r} 0 {1 if span > 180 else 0} {sweep} {x2:.2f},{y2:.2f}",
                r * math.radians(span))

    def fitted(text: str, length: float) -> float:
        px, spacing = size * unit, 1.2
        width = text_width(text, "KCover", 600, px) + spacing * max(len(text) - 1, 0)
        return px * min(1.0, 0.94 * length / width) if width else px

    top_path, top_len = arc(61, 200, -20, 1)      # over the top, 220°
    bottom_path, bottom_len = arc(57, 235, 305, 0)  # along the bottom, reading left to right
    out = [f"<svg class='ring' viewBox='0 0 160 160'><defs><path id='rt' d='{top_path}'/>"
           f"<path id='rb' d='{bottom_path}'/></defs>"]
    if top:
        out.append(f"<text style='font-size:{fitted(top.upper(), top_len):.2f}px'><textPath href='#rt' "
                   f"startOffset='50%' text-anchor='middle'>{e(top.upper())}</textPath></text>")
    if bottom:
        out.append(f"<text style='font-size:{fitted(bottom.upper(), bottom_len):.2f}px'><textPath href='#rb' "
                   f"startOffset='50%' text-anchor='middle' dominant-baseline='hanging'>{e(bottom.upper())}"
                   "</textPath></text>")
    return "".join(out) + "</svg>"


def _seal_markup(seal: Path | None, ident: Mapping[str, Any], editor: bool) -> str:
    s = LAYOUT["seal"]
    ring = _ring_text(ident.get("seal_ring_top", ""), ident.get("seal_ring_bottom", ""), s["ring_size"])
    if seal is None:
        if not editor:
            return ""
        return ("<div class='seal ed-only ed-missing' data-slot-missing='seal'><div class='inner'></div>"
                "<span>Church seal missing.<br>Add it in Settings › Publication identity.</span>"
                "<button type='button' class='ed-btn' data-act='profile' data-section='publication'>Open settings</button>"
                "</div>")
    w, h = image_size(seal)  # pixels, or the SVG's own units: only the proportions matter
    box = s["inner"] * s["fit"]
    k = min(box / w, box / h)  # contain: never stretched, never cropped
    iw, ih = w * k, h * k
    slot = " data-slot='seal'" if editor else ""
    return (f"<div class='seal'>{ring}<div class='inner'></div><img{slot} alt='' src='{seal.resolve().as_uri()}' "
            f"style='width:{iw:.2f}pt;height:{ih:.2f}pt;left:{(s['disc'] - iw) / 2:.2f}pt;"
            f"top:{(s['disc'] - ih) / 2:.2f}pt'></div>")


def cover_parts(issue: IssueMetadata, profile: Mapping[str, Any], artwork: Path | None, crop: CoverCrop,
                asset_path, font_css: str, editor: bool = False, overlay: str = "none") -> tuple[str, str]:
    """(stylesheet, page markup) of the cover. ``artwork`` may be None only in the editor."""
    L, C = LAYOUT, LAYOUT["colours"]
    ident = profile.get("identity", {})
    if artwork is not None:
        with Image.open(artwork) as im:
            w, h = im.size
        left, top, aw, ah = artwork_geometry(w, h, crop)
    else:
        left, top, aw, ah = 0, 0, PAGE_W, PAGE_H
    comp = compose(issue, profile)
    s = L["seal"]
    overlay = overlay if overlay in OVERLAYS else "none"
    fade_top = max(comp.top - 90, PAGE_H * 0.45)
    css = font_css + f"""
html, body {{ margin: 0; padding: 0; }}
.page {{ position: relative; width: {PAGE_W}pt; height: {PAGE_H}pt; overflow: hidden; background: {C['page']};
         font-family: 'KCover', 'KFallback'; color: {C['text']}; }}
.art {{ position: absolute; left: {left:.2f}pt; top: {top:.2f}pt; width: {aw:.2f}pt; height: {ah:.2f}pt; }}
.shade {{ position: absolute; left: 0; right: 0; top: {fade_top:.1f}pt; bottom: 0; pointer-events: none;
          background: linear-gradient(to bottom, rgba(11,10,26,0) 0%, rgba(11,10,26,0.08) 22%,
                      rgba(11,10,26,0.22) 45%, rgba(11,10,26,0.36) 70%, rgba(11,10,26,0.45) 100%); }}
.seal {{ position: absolute; left: {s['left']}pt; top: {s['top']}pt; width: {s['disc']}pt; height: {s['disc']}pt;
         border-radius: 50%; background: {C['seal_disc']}; }}
.seal .inner {{ position: absolute; left: {(s['disc'] - s['inner']) / 2}pt; top: {(s['disc'] - s['inner']) / 2}pt;
                width: {s['inner']}pt; height: {s['inner']}pt; border-radius: 50%; background: {C['seal_inner']}; }}
.seal img {{ position: absolute; display: block; }}
.seal .ring {{ position: absolute; left: 0; top: 0; width: {s['disc']}pt; height: {s['disc']}pt; overflow: visible; }}
.ring text {{ fill: {C['text']}; font-family: 'KCover'; font-weight: 600; letter-spacing: 1.2px; }}
.cl {{ position: absolute; white-space: pre; line-height: 1; margin: 0; }}
.cl.title {{ font-family: 'KCoverTitle', 'KCover'; }}
.badge {{ position: absolute; }}
.badge .ic {{ display: block; }}
"""
    parts = ["<div class='page'>"]
    if artwork is not None:
        slot = " data-slot='cover'" if editor else ""
        parts.append(f"<img class='art'{slot} alt='' src='{Path(artwork).resolve().as_uri()}'>")
    if overlay == "subtle":
        parts.append("<div class='shade'></div>")
    seal = asset_path(ident.get("church_seal_asset", "")) if ident.get("church_seal_asset") else None
    parts.append(_seal_markup(seal, ident, editor))
    if editor and not str(ident.get("publication_title", "")).strip():
        parts.append("<div class='ed-only ed-cover-note' style='left:20pt;top:520pt'>Add the newsletter title in "
                     "Settings › Publication identity.</div>")
    for ln in comp.lines:
        cls = "title" if ln.role == "title" else ln.role
        data = f" data-cover='{ln.data}'" if editor and ln.data else ""
        parts.append(f"<div class='cl {cls}'{data} style='left:{ln.x:.2f}pt;top:{ln.top:.2f}pt;font-size:{ln.size}pt;"
                     f"font-family:\"{ln.family}\",\"KCover\",\"KFallback\";font-weight:{ln.weight}'>{e(ln.text)}</div>")
        if ln.icon:
            spec = L["label"] if ln.role == "label" else L["contact"]
            centre = ln.baseline - cap_height(ln.family, ln.weight) * ln.size / 2  # centred on the capitals
            b = spec["badge"]
            parts.append(f"<div class='badge' style='left:{ln.icon_x:.2f}pt;top:{centre - b / 2:.2f}pt;"
                         f"width:{b}pt;height:{b}pt'>{icon_svg(ln.icon, b)}</div>")
    parts.append("</div>")
    return css, "".join(parts)


def cover_html(issue: IssueMetadata, profile: Mapping[str, Any], artwork: Path, crop: CoverCrop,
               asset_path, font_css: str, overlay: str = "none") -> str:
    css, body = cover_parts(issue, profile, artwork, crop, asset_path, font_css, overlay=overlay)
    return f"<!doctype html><html><head><meta charset='utf-8'><style>{css}</style></head><body>{body}</body></html>"
