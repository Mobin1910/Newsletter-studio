"""Colour palette registry.

Palettes are bundled as ``config/themes/<id>.json``. Only colour *tokens* differ
between palettes; typography and geometry never change. The administrator's
approvals are stored in local settings (``approved_palettes``) and override the
bundled default approval status.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Mapping, Any

HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
REQUIRED_TOKENS = ("primary", "light", "accent", "text", "border", "page_background")
MIN_CONTRAST = 4.5  # WCAG AA for normal text; applied to bar and strip text.


@dataclass(frozen=True)
class Palette:
    id: str
    name: str
    tokens: Mapping[str, str]
    default_status: str
    description: str = ""

    @property
    def primary(self) -> str:
        return self.tokens["primary"]

    @property
    def light(self) -> str:
        return self.tokens["light"]


def _luminance(hex_colour: str) -> float:
    value = hex_colour.lstrip("#")
    channels = [int(value[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast_ratio(a: str, b: str) -> float:
    high, low = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def palette_problems(palette: Palette) -> list[str]:
    """Print-readability checks every palette must pass before it can be approved."""
    problems = []
    for token in REQUIRED_TOKENS:
        value = palette.tokens.get(token, "")
        if not HEX.match(value):
            problems.append(f"Token '{token}' must be a #RRGGBB colour.")
    if problems:
        return problems
    if contrast_ratio("#FFFFFF", palette.primary) < MIN_CONTRAST:
        problems.append("White heading text on the main colour is not readable enough.")
    if contrast_ratio(palette.tokens["accent"], palette.light) < MIN_CONTRAST:
        problems.append("Coloured strip text on the light colour is not readable enough.")
    if contrast_ratio(palette.tokens["text"], palette.tokens["page_background"]) < 7:
        problems.append("Body text must be dark on a light page.")
    return problems


def load_palettes(themes_dir: Path) -> dict[str, Palette]:
    palettes: dict[str, Palette] = {}
    for path in sorted(themes_dir.glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        palette = Palette(str(raw["id"]), str(raw.get("name") or raw["id"]), dict(raw["tokens"]),
                          str(raw.get("approval_status", "candidate")), str(raw.get("description", "")))
        palettes[palette.id] = palette
    return palettes


def ordered_ids(palettes: Mapping[str, Palette], order: Iterable[str]) -> list[str]:
    order = list(order)
    return [p for p in order if p in palettes] + sorted(p for p in palettes if p not in order)


def approved_ids(palettes: Mapping[str, Palette], order: Iterable[str],
                 settings: Mapping[str, Any] | None = None) -> tuple[str, ...]:
    """Approved palette ids in rotation order. Settings override bundled defaults."""
    explicit = (settings or {}).get("approved_palettes")
    result = []
    for pid in ordered_ids(palettes, order):
        approved = pid in explicit if explicit is not None else palettes[pid].default_status == "approved"
        if approved and not palette_problems(palettes[pid]):
            result.append(pid)
    return tuple(result)
