"""No-repeat theme selection; history is committed only after success."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Iterable, Mapping

class ThemeSelectionError(ValueError):
    """Requested palette is invalid or unavailable in the active cycle."""

class NoUnusedThemeError(ThemeSelectionError):
    """The approved palette set cannot satisfy the no-repeat rule."""

@dataclass(frozen=True)
class ThemeSelection:
    theme_id: str
    cycle: int

def _normalise_theme_ids(theme_ids: Iterable[str]) -> tuple[str, ...]:
    ids = tuple(theme_ids)
    if not ids:
        raise ThemeSelectionError("At least one approved theme is required.")
    if any(not isinstance(item, str) or not item.strip() for item in ids):
        raise ThemeSelectionError("Theme IDs must be non-empty strings.")
    if len(set(ids)) != len(ids):
        raise ThemeSelectionError("Theme IDs must be unique.")
    return ids

def _history_records(history: Mapping[str, Any]) -> list[dict[str, Any]]:
    records = history.get("issues", [])
    if not isinstance(records, list):
        raise ThemeSelectionError("Theme history 'issues' must be a list.")
    return records

def available_theme_ids(theme_ids: Iterable[str], history: Mapping[str, Any]) -> tuple[int, tuple[str, ...]]:
    """Return available palette IDs. Each palette appears once per cycle.

    When a new cycle starts, exclude the immediately preceding issue's palette.
    """
    ids = _normalise_theme_ids(theme_ids)
    records = _history_records(history)
    cycle = max((int(row.get("cycle", 1)) for row in records), default=1)
    used = {str(row.get("theme_id")) for row in records if int(row.get("cycle", 1)) == cycle}
    remaining = tuple(theme_id for theme_id in ids if theme_id not in used)
    if remaining:
        return cycle, remaining
    previous = str(records[-1].get("theme_id")) if records else None
    next_cycle = cycle + 1
    next_options = tuple(theme_id for theme_id in ids if theme_id != previous)
    if not next_options:
        raise NoUnusedThemeError(
            "Only one approved palette is available. Approve another palette before continuing."
        )
    return next_cycle, next_options

def recorded_theme(history: Mapping[str, Any], issue_id: str) -> ThemeSelection | None:
    """Palette already recorded for an issue. Regenerating an issue reuses it."""
    for row in _history_records(history):
        if row.get("issue_id") == issue_id:
            return ThemeSelection(str(row.get("theme_id")), int(row.get("cycle", 1)))
    return None


def select_theme(
    theme_ids: Iterable[str],
    history: Mapping[str, Any],
    *,
    mode: str = "automatic",
    requested_theme_id: str | None = None,
) -> ThemeSelection:
    cycle, available = available_theme_ids(theme_ids, history)
    if mode == "automatic":
        if requested_theme_id is not None:
            raise ThemeSelectionError("Do not provide a theme ID in automatic mode.")
        return ThemeSelection(available[0], cycle)
    if mode != "manual":
        raise ThemeSelectionError("Theme mode must be 'automatic' or 'manual'.")
    if requested_theme_id is None:
        raise ThemeSelectionError("A theme ID is required in manual mode.")
    if requested_theme_id not in available:
        raise ThemeSelectionError(
            f"Theme '{requested_theme_id}' is unavailable in cycle {cycle}. Choose an unused approved palette."
        )
    return ThemeSelection(requested_theme_id, cycle)

def record_successful_issue(
    history: Mapping[str, Any],
    approved_theme_ids: Iterable[str],
    *,
    issue_id: str,
    selection: ThemeSelection,
) -> dict[str, Any]:
    """Record a palette only after successful generation/export; safe to retry."""
    if not issue_id or not issue_id.strip():
        raise ThemeSelectionError("An issue ID is required.")
    records = list(_history_records(history))
    existing = next((row for row in records if row.get("issue_id") == issue_id), None)
    if existing:
        if existing.get("theme_id") == selection.theme_id and int(existing.get("cycle", 1)) == selection.cycle:
            return {"schema_version": 1, "issues": records}
        raise ThemeSelectionError(f"Issue '{issue_id}' already has a recorded theme.")
    valid = select_theme(
        approved_theme_ids, history, mode="manual", requested_theme_id=selection.theme_id
    )
    if valid.cycle != selection.cycle:
        raise ThemeSelectionError("Theme selection is stale; refresh the available themes.")
    records.append({"issue_id": issue_id, "theme_id": selection.theme_id, "cycle": selection.cycle})
    return {"schema_version": 1, "issues": records}
