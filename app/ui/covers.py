"""Cover thumbnails for the publication library, made locally and cached.

Order of truth, so a fabricated cover is never shown when a real one exists:

1. An exported issue: the first page of its final PDF.
2. A generated draft: the first page of its preview PDF (the real cover).
3. A draft with cover artwork: the cover composed from the artwork, its crop and
   position, the seal, title, volume and quarter, using the cover's own geometry.
4. No artwork yet: a typographic cover in the issue's palette.

Thumbnails are cached as PNG files in the issue folder, keyed by everything
that affects them, so they are regenerated only when the cover changes.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Mapping

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QFontDatabase, QImage, QLinearGradient, QPainter,
                           QPen, QPixmap)

from ..paths import assets_dir
from ..render.cover import LAYOUT, CoverCrop, artwork_geometry, cap_height, compose

PAGE_W, PAGE_H = 595.32, 841.92
RATIO = PAGE_H / PAGE_W
_FONTS: dict[str, str] = {}


def _family(file: str, fallback: str) -> str:
    if file not in _FONTS:
        fid = QFontDatabase.addApplicationFont(str(assets_dir() / "fonts" / file))
        families = QFontDatabase.applicationFontFamilies(fid) if fid >= 0 else []
        _FONTS[file] = families[0] if families else fallback
    return _FONTS[file]


def _palette_colour(studio, record: Mapping[str, Any]) -> str:
    theme = (record.get("theme") or {}).get("id")
    if not theme:
        try:
            choice = studio.theme_choice(record["issue_id"])
            theme = choice.theme_id if choice else None
        except Exception:  # noqa: BLE001 - a missing palette only changes the placeholder tint
            theme = None
    palette = studio.palettes.get(theme or "purple") or studio.palettes.get("purple")
    return palette.tokens["primary"] if palette else "#7030A0"


def _source(studio, record: Mapping[str, Any]) -> tuple[str, Any]:
    """(kind, detail) of the best available cover for this issue."""
    for export in reversed(record.get("exports", [])):
        path = Path(export.get("path", ""))
        if path.is_file():
            return "pdf", path
    preview = record.get("last_preview") or {}
    if preview.get("path") and Path(preview["path"]).is_file():
        return "pdf", Path(preview["path"])
    cover = record.get("cover") or {}
    art = studio.store.asset_path(cover["artwork"]) if cover.get("artwork") else None
    if art and art.is_file():
        return "artwork", art
    return "type", None


def cover_pixmap(studio, record: Mapping[str, Any], width: int, ratio: float = 2.0) -> QPixmap:
    """The issue's cover at ``width`` logical pixels (portrait A4), from the cache when possible."""
    kind, detail = _source(studio, record)
    profile = studio.profile()
    ident = profile.get("identity", {})
    key_data = {"kind": kind, "w": width, "r": ratio, "v": 3, "vol": record.get("volume"),
                "year": record.get("year"), "q": record.get("quarter"), "title": ident.get("publication_title"),
                "seal": ident.get("church_seal_asset"), "palette": _palette_colour(studio, record)}
    if kind == "pdf":
        key_data.update(path=str(detail), mtime=detail.stat().st_mtime)
    elif kind == "artwork":
        key_data.update(art=detail.name, crop=(record.get("cover") or {}).get("crop"))
    key = hashlib.sha1(json.dumps(key_data, sort_keys=True, default=str).encode()).hexdigest()[:16]
    folder = studio.store.issue_dir(record["issue_id"]) / "thumbs"
    cached = folder / f"cover-{key}.png"
    if cached.is_file():
        pix = QPixmap(str(cached))
        if not pix.isNull():
            pix.setDevicePixelRatio(ratio)
            return pix
    px_w, px_h = round(width * ratio), round(width * ratio * RATIO)
    if kind == "pdf":
        image = _render_pdf_page(detail, QSize(px_w, px_h))
    elif kind == "artwork":
        image = _compose(studio, record, detail, px_w, px_h)
    else:
        image = _typographic(studio, record, px_w, px_h)
    if image is None or image.isNull():
        image = _typographic(studio, record, px_w, px_h)
    try:
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob("cover-*.png"):
            old.unlink(missing_ok=True)  # only the current thumbnail is kept
        image.save(str(cached), "PNG")
    except OSError:
        pass  # a read-only data folder just means no cache
    pix = QPixmap.fromImage(image)
    pix.setDevicePixelRatio(ratio)
    return pix


def _render_pdf_page(path: Path, size: QSize) -> QImage | None:
    from PySide6.QtPdf import QPdfDocument
    doc = QPdfDocument()
    if doc.load(str(path)) != QPdfDocument.Error.None_ or doc.pageCount() < 1:
        return None
    image = doc.render(0, size)
    doc.close()
    return image.convertToFormat(QImage.Format.Format_ARGB32) if not image.isNull() else None


def _canvas(px_w: int, px_h: int) -> tuple[QImage, QPainter, float]:
    image = QImage(px_w, px_h, QImage.Format.Format_ARGB32)
    image.fill(QColor("#0b0a1a"))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    return image, painter, px_w / PAGE_W  # pixels per point


def _font(family: str, size_pt: float, scale: float, weight: int = 400, spacing: float = 0) -> QFont:
    font = QFont(family)
    font.setPixelSize(max(1, round(size_pt * scale)))
    font.setWeight(QFont.Weight(weight))
    if spacing:
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing * scale)
    return font


def _cover_text(painter: QPainter, studio, record, scale: float, colour: str = "#ffffff") -> None:
    """The composed text, placed exactly where cover.py puts it on the printed page (same layout result)."""
    families = {("KCover", 400): _family("Poppins-Regular.ttf", "Sans Serif"),
                ("KCover", 500): _family("Poppins-Medium.ttf", "Sans Serif"),
                ("KCover", 600): _family("Poppins-SemiBold.ttf", "Sans Serif"),
                ("KCoverTitle", 700): _family("Cinzel[wght].ttf", "Serif")}
    painter.setPen(QColor(colour))
    for line in compose(studio.meta(record), studio.profile()).lines:
        if line.icon:  # the icon badge, as a quiet tile (icons are too small to read in a thumbnail)
            spec = LAYOUT["label"] if line.role == "label" else LAYOUT["contact"]
            b = spec["badge"]
            centre = line.baseline - cap_height(line.family, line.weight) * line.size / 2
            painter.save()
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 56))
            painter.drawRoundedRect(QRectF(line.icon_x * scale, (centre - b / 2) * scale, b * scale, b * scale),
                                    b * 0.22 * scale, b * 0.22 * scale)
            painter.restore()
        painter.setFont(_font(families.get((line.family, line.weight), "Sans Serif"), line.size, scale, line.weight))
        painter.drawText(QPointF(line.x * scale, line.baseline * scale), line.text)


def _seal(painter: QPainter, studio, scale: float) -> None:
    """The seal disc and the parish's own seal image, contained (never stretched or cropped)."""
    ident = studio.profile().get("identity", {})
    seal = studio.store.asset_path(ident.get("church_seal_asset", "")) if ident.get("church_seal_asset") else None
    if not seal:
        return
    image = QImage(str(seal))
    if image.isNull():
        return
    s = LAYOUT["seal"]
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(255, 255, 255, 82))
    painter.drawEllipse(QRectF(s["left"] * scale, s["top"] * scale, s["disc"] * scale, s["disc"] * scale))
    inset = (s["disc"] - s["inner"]) / 2
    painter.setBrush(QColor("#ffffff"))
    painter.drawEllipse(QRectF((s["left"] + inset) * scale, (s["top"] + inset) * scale, s["inner"] * scale,
                               s["inner"] * scale))
    box = s["inner"] * s["fit"]
    k = min(box / image.width(), box / image.height())
    w, h = image.width() * k, image.height() * k
    painter.drawImage(QRectF((s["left"] + (s["disc"] - w) / 2) * scale, (s["top"] + (s["disc"] - h) / 2) * scale,
                             w * scale, h * scale), image)


def _compose(studio, record, artwork: Path, px_w: int, px_h: int) -> QImage | None:
    """The cover as cover.py lays it out: artwork crop, optional overlay, seal and the composed text."""
    art = QImage(str(artwork))
    if art.isNull():
        return None
    image, painter, scale = _canvas(px_w, px_h)
    cover = record.get("cover") or {}
    crop = CoverCrop.from_dict(cover.get("crop"))
    left, top, w, h = artwork_geometry(art.width(), art.height(), crop)
    painter.drawImage(QRectF(left * scale, top * scale, w * scale, h * scale), art)
    if cover.get("overlay") == "subtle":  # the same gentle overlay as the printed cover
        comp_top = compose(studio.meta(record), studio.profile()).top
        shade_top = max(comp_top - 90, PAGE_H * 0.45) * scale
        gradient = QLinearGradient(0, shade_top, 0, px_h)
        for stop, alpha in ((0.0, 0), (0.22, 20), (0.45, 56), (0.7, 92), (1.0, 115)):
            gradient.setColorAt(stop, QColor(11, 10, 26, alpha))
        painter.fillRect(QRectF(0, shade_top, px_w, px_h - shade_top), QBrush(gradient))
    _seal(painter, studio, scale)
    _cover_text(painter, studio, record, scale)
    painter.end()
    return image


def _typographic(studio, record, px_w: int, px_h: int) -> QImage:
    """A quiet typographic cover in the issue's palette, for issues without artwork yet."""
    image, painter, scale = _canvas(px_w, px_h)
    base = QColor(_palette_colour(studio, record))
    ink = QColor("#17141d")
    bg = QColor(round(base.red() * 0.32 + ink.red() * 0.68), round(base.green() * 0.32 + ink.green() * 0.68),
                round(base.blue() * 0.32 + ink.blue() * 0.68))
    painter.fillRect(QRectF(0, 0, px_w, px_h), bg)
    # a fine frame and rule, like a printed title page
    painter.setPen(QPen(QColor(255, 255, 255, 46), max(1.0, 0.75 * scale)))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRect(QRectF(18 * scale, 18 * scale, (PAGE_W - 36) * scale, (PAGE_H - 36) * scale))
    _seal(painter, studio, scale)
    accent = QColor(base)
    accent = accent.lighter(170)
    painter.setPen(QPen(accent, max(1.0, 1.2 * scale)))
    painter.drawLine(QPointF(21 * scale, 515 * scale), QPointF(120 * scale, 515 * scale))
    _cover_text(painter, studio, record, scale, "#f4f1ea")
    painter.end()
    return image
