"""SVG images supplied by the parish (a vector church seal, cover icons).

Vectors print sharp at any size, so they need no resolution check, only two things:
their intrinsic size (to keep proportions) and a safety check. An SVG may carry scripts,
event handlers or references to other files and sites; none of that is accepted, so a
seal can never reach the network or run code, even though browsers would not run
scripts in an <img> anyway.
"""
from __future__ import annotations

import re
from pathlib import Path

_UNSAFE = [
    (re.compile(r"<\s*script", re.I), "a script"),
    (re.compile(r"<\s*foreignObject", re.I), "embedded HTML"),
    (re.compile(r"\son[a-z]+\s*=", re.I), "an event handler"),
    (re.compile(r"(?:xlink:)?href\s*=\s*[\"'](?!#|data:image/)", re.I), "a link to another file or site"),
    (re.compile(r"url\(\s*[\"']?(?!#)", re.I), "a reference to another file or site"),
    (re.compile(r"<!ENTITY", re.I), "an XML entity"),
]


def is_svg(path: Path) -> bool:
    return Path(path).suffix.lower() == ".svg"


def svg_problems(path: Path) -> list[str]:
    """Reasons this SVG is refused (empty when it is a plain drawing)."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return [f"it could not be read ({exc})"]
    if not re.search(r"<\s*svg[\s>]", text, re.I):
        return ["it is not an SVG drawing"]
    return [f"it contains {what}" for pattern, what in _UNSAFE if pattern.search(text)]


def svg_size(path: Path) -> tuple[float, float]:
    """Intrinsic (width, height) from the root element's width/height, else its viewBox."""
    text = Path(path).read_text(encoding="utf-8")
    root = re.search(r"<\s*svg\b[^>]*>", text, re.I | re.S)
    if not root:
        raise ValueError(f"{Path(path).name} is not an SVG drawing.")
    tag = root.group(0)

    def attr(name: str) -> str | None:
        m = re.search(rf"\b{name}\s*=\s*[\"']([^\"']+)[\"']", tag)
        return m.group(1) if m else None

    box = attr("viewBox")
    w, h = attr("width"), attr("height")
    try:
        if w and h and not w.endswith("%") and not h.endswith("%"):
            return float(re.sub(r"[a-z]+$", "", w)), float(re.sub(r"[a-z]+$", "", h))
        if box:
            parts = [float(x) for x in re.split(r"[\s,]+", box.strip())]
            return parts[2], parts[3]
    except (ValueError, IndexError):
        pass
    raise ValueError(f"{Path(path).name} does not say how large it is (no width/height or viewBox).")


def image_size(path: Path) -> tuple[float, float]:
    """(width, height) of a raster image in pixels or of an SVG in its own units."""
    if is_svg(path):
        return svg_size(path)
    from PIL import Image
    with Image.open(path) as im:
        return float(im.width), float(im.height)
