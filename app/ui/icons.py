"""Interface icons (Phosphor, MIT) and typefaces (Geist, OFL), bundled for offline use."""
from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QFont, QFontDatabase, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from ..paths import assets_dir
from .theme import T, qss

ICON_DIR = assets_dir() / "ui" / "icons"
FONT_DIR = assets_dir() / "fonts" / "ui"
UI_FONT = "Geist"
MONO_FONT = "Geist Mono"


@lru_cache(maxsize=256)
def _pixmap(name: str, colour: str, size: int, ratio: float) -> QPixmap:
    svg = (ICON_DIR / f"{name}.svg").read_text(encoding="utf-8").replace("currentColor", colour)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    px = round(size * ratio)
    pix = QPixmap(px, px)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, px, px))
    painter.end()
    pix.setDevicePixelRatio(ratio)
    return pix


def icon(name: str, colour: str | None = None, size: int = 18, disabled: str | None = None) -> QIcon:
    """A crisp icon in the given colour (default: text colour), with a muted disabled state."""
    result = QIcon()
    for ratio in (1.0, 2.0):
        result.addPixmap(_pixmap(name, colour or T["fg.default"], size, ratio), QIcon.Mode.Normal)
        result.addPixmap(_pixmap(name, disabled or T["fg.subtle"], size, ratio), QIcon.Mode.Disabled)
    return result


def icon_size(size: int = 18) -> QSize:
    return QSize(size, size)


def install_design_system(app) -> None:
    """Register the interface typefaces and apply the stylesheet (once per application)."""
    if app.property("koinonia_design"):
        return
    for file in sorted(FONT_DIR.glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(file))
    font = QFont(UI_FONT)
    font.setPixelSize(14)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    app.setFont(font)
    app.setStyleSheet(qss())
    app.setProperty("koinonia_design", True)
