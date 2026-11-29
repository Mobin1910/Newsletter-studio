"""Generated cover, modelled on the Oct-Dec 2026 Koinonia cover.

The administrator supplies only the artwork. Everything else is generated:
the seal (from Parish Settings), volume, title, quarter, addresses and contact
line. The artwork fills the page; its crop is controlled by ``CoverCrop``
(scale >= 1 zooms in; offsets move the visible area). The uploaded file is
never modified.
"""
from __future__ import annotations

import html
import math
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Mapping

from PIL import Image

from ..core.issue_metadata import IssueMetadata

e = html.escape
PAGE_W, PAGE_H = 595.32, 841.92
MIN_PRINT_DPI = 150  # below this the artwork may look soft when printed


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


def inspect_artwork(path: Path, crop: CoverCrop | None = None) -> ArtworkCheck:
    """Validate the uploaded image without changing it."""
    try:
        with Image.open(path) as im:
            im.verify()
        with Image.open(path) as im:
            w, h = im.size
    except Exception as exc:
        raise ValueError(f"{Path(path).name} is not a readable image ({exc}).") from exc
    crop = (crop or CoverCrop()).clamped()
    cover_scale = max(PAGE_W / w, PAGE_H / h) * crop.scale  # points per pixel
    dpi = 72 / cover_scale
    warnings = []
    if dpi < MIN_PRINT_DPI:
        warnings.append(f"The artwork is {w}×{h} pixels, about {dpi:.0f} dpi at A4 with this crop. "
                        f"For sharp printing use an image of at least {math.ceil(PAGE_W / 72 * MIN_PRINT_DPI)}×"
                        f"{math.ceil(PAGE_H / 72 * MIN_PRINT_DPI)} pixels.")
    if w > h * 1.05:
        warnings.append("The artwork is landscape; the sides will be cropped to fit the portrait cover.")
    return ArtworkCheck(w, h, dpi, tuple(warnings))


def artwork_geometry(width_px: int, height_px: int, crop: CoverCrop) -> tuple[float, float, float, float]:
    """(left, top, width, height) in points of the artwork placed on the page."""
    crop = crop.clamped()
    scale = max(PAGE_W / width_px, PAGE_H / height_px) * crop.scale
    w, h = width_px * scale, height_px * scale
    left = (PAGE_W - w) / 2 - crop.offset_x * (w - PAGE_W) / 2
    top = (PAGE_H - h) / 2 - crop.offset_y * (h - PAGE_H) / 2
    return left, top, w, h


ICONS = {
    "church": "<path d='M12 2v4M10 4h4M12 6l-7 6v10h14V12z M9 22v-5h6v5' fill='none' stroke='#fff' stroke-width='1.6'/>",
    "house": "<path d='M3 11l9-8 9 8v11H3z M9 22v-7h6v7' fill='none' stroke='#fff' stroke-width='1.6'/>",
    "globe": "<circle cx='12' cy='12' r='9' fill='none' stroke='#fff' stroke-width='1.6'/><path d='M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18' fill='none' stroke='#fff' stroke-width='1.4'/>",
    "mail": "<rect x='3' y='5' width='18' height='14' rx='2' fill='none' stroke='#fff' stroke-width='1.6'/><path d='M3 7l9 6 9-6' fill='none' stroke='#fff' stroke-width='1.6'/>",
    "phone": "<path d='M6 3h4l2 5-3 2a11 11 0 005 5l2-3 5 2v4a2 2 0 01-2 2A17 17 0 014 5a2 2 0 012-2z' fill='none' stroke='#fff' stroke-width='1.6'/>",
}


def icon(name: str, size: float) -> str:
    return (f"<svg viewBox='0 0 24 24' style='width:{size}pt;height:{size}pt;vertical-align:-{size * 0.18:.1f}pt'>"
            f"{ICONS[name]}</svg>")


def _ring_text(top: str, bottom: str) -> str:
    """Lettering around the seal disc (SVG text on a circle), as on the 2026 cover."""
    if not (top or bottom):
        return ""
    return ("<svg class='ring' viewBox='0 0 160 160'><defs>"
            "<path id='rt' d='M 18,80 A 62,62 0 0 1 142,80'/><path id='rb' d='M 22,80 A 58,58 0 0 0 138,80'/></defs>"
            f"<text><textPath href='#rt' startOffset='50%' text-anchor='middle'>{e(top.upper())}</textPath></text>"
            f"<text><textPath href='#rb' startOffset='50%' text-anchor='middle' dominant-baseline='hanging'>"
            f"{e(bottom.upper())}</textPath></text></svg>")


def cover_parts(issue: IssueMetadata, profile: Mapping[str, Any], artwork: Path | None, crop: CoverCrop,
                asset_path, font_css: str, editor: bool = False) -> tuple[str, str]:
    """(stylesheet, page markup) of the cover. ``artwork`` may be None only in the editor."""
    ident = profile.get("identity", {})
    contacts = profile.get("contacts", {})
    if artwork is not None:
        with Image.open(artwork) as im:
            w, h = im.size
        left, top, aw, ah = artwork_geometry(w, h, crop)
    else:
        left, top, aw, ah = 0, 0, PAGE_W, PAGE_H
    seal = asset_path(ident.get("church_seal_asset", "")) if ident.get("church_seal_asset") else None
    phones = ", ".join(p for p in contacts.get("phone_numbers", []) if p)
    church = e(contacts.get("church_address", "")).replace("\n", "<br>")
    parsonage = e(contacts.get("parsonage_address", "")).replace("\n", "<br>")
    css = font_css + f"""
html, body {{ margin: 0; padding: 0; }}
.page {{ position: relative; width: {PAGE_W}pt; height: {PAGE_H}pt; overflow: hidden; background: #0b0a1a;
         font-family: 'KCover', 'KFallback'; color: #fff; }}
.art {{ position: absolute; left: {left:.2f}pt; top: {top:.2f}pt; width: {aw:.2f}pt; height: {ah:.2f}pt; }}
.shade {{ position: absolute; left: 0; right: 0; bottom: 0; height: 470pt;
          background: linear-gradient(to bottom, rgba(11,10,26,0) 0%, rgba(11,10,26,0.55) 28%,
                      rgba(11,10,26,0.9) 46%, #0b0a1a 62%); }}
.seal {{ position: absolute; left: 13pt; top: 11pt; width: 120pt; height: 120pt; border-radius: 50%;
         background: rgba(255,255,255,0.28); }}
.seal img {{ position: absolute; left: 25pt; top: 25pt; width: 70pt; height: 70pt; border-radius: 50%;
             object-fit: contain; background: #fff; }}
.seal .ring {{ position: absolute; left: 0; top: 0; width: 120pt; height: 120pt; }}
.ring text {{ fill: #fff; font-family: 'KCover'; font-weight: 600; font-size: 9.2px; letter-spacing: 1.4px; }}
.vol {{ position: absolute; left: 21pt; top: 531pt; font-weight: 600; font-size: 15pt; }}
.ttl {{ position: absolute; left: 20pt; top: 551pt; font-family: 'KCoverTitle'; font-weight: 700;
        font-size: 29pt; letter-spacing: 0.4pt; }}
.per {{ position: absolute; left: 21pt; top: 600pt; font-size: 18.5pt; font-weight: 400; }}
.addr {{ position: absolute; top: 657pt; width: 245pt; }}
.addr h3 {{ margin: 0 0 9pt; font-weight: 500; font-size: 16pt; }}
.addr p {{ margin: 0; font-size: 10pt; line-height: 13.5pt; }}
.contact {{ position: absolute; top: 781pt; left: 21pt; right: 21pt; display: flex;
            justify-content: space-between; font-size: 8.8pt; }}
"""
    title = ident.get("publication_title") or "Stephanian Koinonia"
    art = (f"<img class='art'{" data-slot='cover'" if editor else ''} src='{Path(artwork).resolve().as_uri()}'>"
           if artwork is not None else "")
    body = [f"<div class='page'>{art}<div class='shade'></div>"]
    if seal:
        body.append(f"<div class='seal'><img{" data-slot='seal'" if editor else ''} src='{seal.resolve().as_uri()}'>"
                    f"{_ring_text(ident.get('seal_ring_top', ''), ident.get('seal_ring_bottom', ''))}</div>")
    body.append(f"<div class='vol'>{e(issue.cover_volume)}</div><div class='ttl'>{e(title.upper())}</div>"
                f"<div class='per'>{e(issue.cover_period)}</div>")
    if church:
        body.append(f"<div class='addr' style='left:21pt'><h3>{icon('church', 15)} Church:</h3><p>{church}</p></div>")
    if parsonage:
        body.append(f"<div class='addr' style='left:300pt'><h3>{icon('house', 15)} Parsonage:</h3><p>{parsonage}</p></div>")
    items = [(icon("globe", 10), contacts.get("website", "")), (icon("mail", 10), contacts.get("official_email", "")),
             (icon("phone", 10), phones)]
    row = "".join(f"<span>{svg} {e(text)}</span>" for svg, text in items if text)
    if row:
        body.append(f"<div class='contact'>{row}</div>")
    body.append("</div>")
    return css, "".join(body)


def cover_html(issue: IssueMetadata, profile: Mapping[str, Any], artwork: Path, crop: CoverCrop,
               asset_path, font_css: str) -> str:
    css, body = cover_parts(issue, profile, artwork, crop, asset_path, font_css)
    return f"<!doctype html><html><head><meta charset='utf-8'><style>{css}</style></head><body>{body}</body></html>"
