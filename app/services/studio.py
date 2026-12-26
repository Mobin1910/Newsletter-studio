"""Application services used by the desktop interface (no UI code here).

``Studio`` owns the local store and implements the administrator workflow:
parish setup, issues, sources, review decisions, corrections, palettes,
cover, generation, export history, backup and restore.

Rules enforced here:
* Uploaded files are read, never modified; extracted content is saved with the
  issue so the originals need not be kept (unless the administrator opts in).
* Sections stay unresolved while sources conflict, data is invalid or content
  is missing without an omit decision.
* A palette is recorded in history only after a successful export; a failed
  generation consumes nothing; regenerating an issue reuses its palette and volume.
* Manual edits are kept separately from source content and every change is audited.
"""
from __future__ import annotations

import copy
import datetime as dt
import json
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping

from ..core import house_style
from ..core.issue_metadata import IssueMetadata, suggest_volume
from ..core.parish_profile import complete_onboarding, onboarding_missing_fields, review_reminders
from ..core.section_policy import SectionAssessment, assess_sections, resolve_sections, unresolved_sections
from ..core.theme_rotation import (NoUnusedThemeError, ThemeSelection, ThemeSelectionError, available_theme_ids,
                                   record_successful_issue, recorded_theme, select_theme)
from ..core.themes import Palette, approved_ids, load_palettes, palette_problems
from ..ingestion.documents import extract_document, map_document
from ..ingestion.merge import Conflict, SourceContribution, merge_sources
from ..ingestion.template_workbook import build_template
from ..ingestion.workbook_parser import parse_workbook
from ..paths import config_dir, user_data_dir
from ..render.cover import OVERLAYS, CoverCrop, compose, inspect_artwork
from ..render.engine import GenerationRequest, GenerationResult, generate_newsletter
from ..render.fonts import import_template_design
from ..storage.app_store import AppStore, apply_migrations, now_iso
from ..storage.backup import create_backup, restore_backup


class WorkflowError(Exception):
    """A user-facing problem with a plain-language message."""


@dataclass
class ContentState:
    content: dict[str, Any]
    assessments: list[SectionAssessment]
    conflicts: list[Conflict]
    messages: list[dict[str, Any]]
    style_changes: list[house_style.StyleChange]
    provenance: dict[str, list[str]]

    @property
    def unresolved(self) -> list[SectionAssessment]:
        return unresolved_sections(self.assessments)

    @property
    def ready(self) -> bool:
        return not self.unresolved and not self.conflicts


@dataclass
class PaletteStatus:
    palette: Palette
    approved: bool
    problems: list[str]
    used_by: list[str] = field(default_factory=list)
    available_now: bool = False


def _clean(value: Any) -> Any:
    """Content without bookkeeping keys (row numbers), for comparisons and audit."""
    if isinstance(value, Mapping):
        return {k: _clean(v) for k, v in value.items() if not str(k).startswith("_")}
    if isinstance(value, list):
        return [_clean(v) for v in value]
    return value


def _diff(before: Any, after: Any, path: str = "") -> list[tuple[str, Any, Any]]:
    if isinstance(before, Mapping) and isinstance(after, Mapping):
        out = []
        for key in dict.fromkeys([*before, *after]):
            out += _diff(before.get(key), after.get(key), f"{path}.{key}" if path else str(key))
        return out
    if isinstance(before, list) and isinstance(after, list):
        out = []
        for i in range(max(len(before), len(after))):
            out += _diff(before[i] if i < len(before) else None, after[i] if i < len(after) else None,
                         f"{path}[{i + 1}]")
        return out
    return [] if before == after else [(path, before, after)]


class Studio:
    def __init__(self, data_dir: str | Path | None = None):
        self.store = AppStore(data_dir or user_data_dir())
        self.schema = json.loads((config_dir() / "workbook_schema.json").read_text(encoding="utf-8"))
        self.catalog = json.loads((config_dir() / "section_catalog.json").read_text(encoding="utf-8"))["sections"]
        self.rotation = json.loads((config_dir() / "theme_rotation.json").read_text(encoding="utf-8"))
        self.palettes = load_palettes(config_dir() / "themes")
        apply_migrations(self.store, self.rotation)

    # ================================================================ profile and settings
    def profile(self) -> dict[str, Any]:
        return self.store.load_profile()

    def save_profile(self, profile: Mapping[str, Any]) -> None:
        self.store.save_profile(profile)

    def needs_onboarding(self) -> bool:
        return not self.profile().get("setup_complete")

    def onboarding_missing(self, profile: Mapping[str, Any] | None = None) -> list[str]:
        return onboarding_missing_fields(profile or self.profile())

    def finish_onboarding(self, profile: Mapping[str, Any]) -> dict[str, Any]:
        try:
            done = complete_onboarding(profile)
        except ValueError as exc:
            raise WorkflowError(str(exc)) from exc
        self.save_profile(done)
        return done

    def review_reminders(self) -> list[str]:
        return review_reminders(self.profile(), self.today())

    # ---------------------------------------------------------------- the 1 April office-bearer handover
    today_override = None  # tests and screenshots pin the date

    def today(self):
        import datetime as dt
        return self.today_override or dt.date.today()

    def handover(self):
        """The office-bearer reminder due today, if any (see ``app/core/handover.py``)."""
        from ..core.handover import current_handover
        if self.needs_onboarding():
            return None
        return current_handover(self.profile(), self.today())

    def handover_countdown(self):
        from ..core.handover import countdown_visible
        handover = self.handover()
        return handover if countdown_visible(handover, self.settings()) else None

    def dismiss_handover(self, key: str) -> None:
        self.update_settings(handover_dismissed=key)

    def confirm_office_bearers(self) -> None:
        from ..core.parish_profile import mark_reviewed
        self.save_profile(mark_reviewed(self.profile(), "office_bearers", self.today()))

    def confirm_vicar(self) -> None:
        from ..core.parish_profile import mark_reviewed
        self.save_profile(mark_reviewed(self.profile(), "vicar_assets", self.today()))

    def start_vicar_change(self) -> None:
        """A new Vicar: the previous photo, signature and name stay, flagged, and block the PDF until replaced."""
        from ..core.handover import start_vicar_change
        self.save_profile(start_vicar_change(self.profile(), self.today()))

    def import_asset(self, path: str | Path, kind: str) -> str:
        return self.store.import_asset(path, kind)

    def import_template_design(self, pdf_path: str | Path) -> list[str]:
        """Fonts and page background from a previous Koinonia PDF, saved into the profile."""
        result = import_template_design(pdf_path, self.store)
        profile = self.profile()
        assets = profile.setdefault("publication_assets", {})
        if result.fonts:
            assets["template_fonts"] = result.fonts
        if result.background_asset:
            assets["background_artwork"] = result.background_asset
            assets["background_placement"] = result.background_placement
        self.save_profile(profile)
        found = [f"Imported {len(result.fonts)} template font(s)."] if result.fonts else []
        if result.background_asset:
            found.append("Imported the page-background artwork.")
        return found + result.messages

    def settings(self) -> dict[str, Any]:
        settings = self.store.load_settings()
        settings.setdefault("house_style_rules", list(house_style.DEFAULT_RULES))
        return settings

    def update_settings(self, **changes: Any) -> dict[str, Any]:
        settings = self.settings()
        settings.update(changes)
        self.store.save_settings(settings)
        return settings

    # ================================================================ palettes
    def approved_palette_ids(self) -> tuple[str, ...]:
        return approved_ids(self.palettes, self.rotation.get("palette_order", []), self.store.load_settings())

    def set_palette_approval(self, palette_id: str, approved: bool) -> None:
        if palette_id not in self.palettes:
            raise WorkflowError(f"Unknown palette '{palette_id}'.")
        problems = palette_problems(self.palettes[palette_id])
        if approved and problems:
            raise WorkflowError("This palette cannot be approved: " + " ".join(problems))
        current = list(self.approved_palette_ids())
        if approved and palette_id not in current:
            current.append(palette_id)
        if not approved and palette_id in current:
            current.remove(palette_id)
        self.update_settings(approved_palettes=current)

    def palette_overview(self) -> tuple[int, list[PaletteStatus], str | None]:
        """(current cycle, every palette with status, next automatic choice or None)."""
        history = self.store.load_theme_history()
        approved = self.approved_palette_ids()
        try:
            cycle, available = available_theme_ids(approved, history) if approved else (1, ())
            next_choice = available[0] if available else None
        except NoUnusedThemeError:
            cycle, available, next_choice = max([int(r.get("cycle", 1)) for r in history["issues"]] or [1]), (), None
        rows = []
        for pid in [p for p in self.rotation.get("palette_order", []) if p in self.palettes] + \
                   sorted(set(self.palettes) - set(self.rotation.get("palette_order", []))):
            used = [f"{r['issue_id']} (cycle {r.get('cycle', 1)})" for r in history["issues"] if r.get("theme_id") == pid]
            rows.append(PaletteStatus(self.palettes[pid], pid in approved, palette_problems(self.palettes[pid]),
                                      used, pid in available))
        return cycle, rows, next_choice

    # ================================================================ issues
    def history(self) -> list[dict[str, Any]]:
        return self.store.list_issues()

    def suggest_volume(self, year: int, quarter: int) -> int | None:
        return suggest_volume(self.history(), year, quarter)

    def create_issue(self, year: int, quarter: int, volume: int, title: str = "") -> dict[str, Any]:
        meta = IssueMetadata(year, quarter, volume)
        existing = self.store.load_issue(meta.issue_id)
        if existing:
            if int(existing.get("volume", volume)) != volume and existing.get("status") in ("exported", "historical"):
                raise WorkflowError(f"{meta.issue_id} was already published as Vol. {existing['volume']}. "
                                    "Reopen it from Previous Issues to regenerate it.")
            existing.update(volume=volume, title=title or existing.get("title", ""))
            for key, default in (("sources", []), ("decisions", {}), ("resolutions", {}), ("manual_content", {}),
                                 ("corrections", []), ("cover", {}), ("exports", [])):
                existing.setdefault(key, copy.deepcopy(default))  # e.g. a seeded historical issue
            self.store.save_issue(existing)
            return existing
        record = {"issue_id": meta.issue_id, "year": year, "quarter": quarter, "volume": volume, "title": title,
                  "status": "draft", "created": now_iso(), "sources": [], "decisions": {}, "resolutions": {},
                  "manual_content": {}, "corrections": [], "cover": {}, "theme": None, "exports": []}
        self.store.save_issue(record)
        return record

    def prepare_for_editing(self, issue_id: str) -> dict[str, Any]:
        """Make any issue editable in the workspace, including one published before the app (a PDF record):
        its working fields are created empty; its PDF, palette history and status are kept."""
        record = self.issue(issue_id)
        return self.create_issue(int(record["year"]), int(record["quarter"]), int(record["volume"]),
                                 record.get("title", ""))

    def issue(self, issue_id: str) -> dict[str, Any]:
        record = self.store.load_issue(issue_id)
        if record is None:
            raise WorkflowError(f"Issue {issue_id} not found.")
        return record

    def meta(self, record: Mapping[str, Any]) -> IssueMetadata:
        return IssueMetadata(int(record["year"]), int(record["quarter"]), int(record["volume"]))

    def _retain(self, record: dict[str, Any], path: Path) -> str:
        if not self.settings().get("retain_source_files"):
            return ""
        folder = self.store.issue_dir(record["issue_id"]) / "sources"
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / path.name
        shutil.copyfile(path, target)
        return target.name

    def add_workbook(self, issue_id: str, path: str | Path) -> dict[str, Any]:
        path = Path(path)
        record = self.issue(issue_id)
        parsed = parse_workbook(path, self.schema, record["year"])
        details = parsed.issue_details
        warnings = []
        if details.get("year") and details.get("quarter") and \
                (details["year"], details["quarter"]) != (record["year"], record["quarter"]):
            warnings.append(f"The workbook says {details['year']} Q{details['quarter']} but this issue is "
                            f"{record['year']} Q{record['quarter']}.")
        record["sources"] = [s for s in record["sources"] if s["kind"] != "workbook"]
        record["sources"].insert(0, {
            "source_id": "workbook", "kind": "workbook", "label": path.name, "added": now_iso(),
            "retained_copy": self._retain(record, path), "issue_details": details,
            "sheets": [vars(s) for s in parsed.sheets], "sections": parsed.sections,
            "messages": [vars(m) for m in parsed.messages] + [{"level": "warning", "text": w, "sheet": "Issue Details",
                                                                "row": None, "field": "", "section": ""} for w in warnings]})
        self.store.save_issue(record)
        return record["sources"][0]

    def add_document(self, issue_id: str, path: str | Path, section: str) -> dict[str, Any]:
        path = Path(path)
        record = self.issue(issue_id)
        if path.suffix.lower() in (".xlsx", ".xlsm"):
            parsed = parse_workbook(path, self.schema, record["year"])
            sections = {section: parsed.sections[section]} if section in parsed.sections else {}
            messages = [vars(m) for m in parsed.messages if m.section in ("", section)]
            if not sections:
                messages.append({"level": "error", "text": "This workbook has no content for the chosen section.",
                                 "sheet": path.name, "row": None, "field": "", "section": section})
        else:
            mapped = map_document(extract_document(path), section, self.schema)
            sections = {section: mapped.content} if mapped.content else {}
            messages = [vars(m) for m in mapped.messages]
        source_id = f"doc-{len([s for s in record['sources'] if s['kind'] != 'workbook']) + 1}"
        while any(s["source_id"] == source_id for s in record["sources"]):
            source_id += "b"
        entry = {"source_id": source_id, "kind": path.suffix.lower().lstrip("."), "label": path.name,
                 "section": section, "added": now_iso(), "retained_copy": self._retain(record, path),
                 "sections": sections, "messages": messages}
        record["sources"].append(entry)
        self.store.save_issue(record)
        return entry

    def remove_source(self, issue_id: str, source_id: str) -> None:
        record = self.issue(issue_id)
        record["sources"] = [s for s in record["sources"] if s["source_id"] != source_id]
        record["resolutions"] = {k: v for k, v in record.get("resolutions", {}).items() if v != source_id}
        self.store.save_issue(record)

    def cover_check(self, record: Mapping[str, Any], artwork: Path | None = None):
        """Resolution and legibility of the cover artwork as it is placed now (the image is never changed)."""
        cover = record.get("cover") or {}
        path = artwork or (self.store.asset_path(cover["artwork"]) if cover.get("artwork") else None)
        if path is None:
            return None
        comp = compose(self.meta(record), self.profile())
        check = inspect_artwork(Path(path), CoverCrop.from_dict(cover.get("crop")), cover.get("overlay", "none"),
                                text_top=comp.top)
        return check, comp

    def set_cover(self, issue_id: str, artwork: str | Path, crop: CoverCrop | None = None) -> list[str]:
        crop = crop or CoverCrop()
        record = self.issue(issue_id)
        overlay = (record.get("cover") or {}).get("overlay", "none")
        check = inspect_artwork(Path(artwork), crop, overlay)  # unreadable images are refused here
        record["cover"] = {"artwork": self.store.import_asset(artwork, "cover"), "label": Path(artwork).name,
                           "crop": crop.clamped().to_dict(), "width_px": check.width_px, "height_px": check.height_px,
                           "overlay": overlay}
        self.store.save_issue(record)
        check, comp = self.cover_check(record)
        return list(check.warnings) + comp.warnings

    def set_cover_crop(self, issue_id: str, crop: CoverCrop) -> list[str]:
        record = self.issue(issue_id)
        if not record.get("cover", {}).get("artwork"):
            raise WorkflowError("Upload the cover artwork first.")
        record["cover"]["crop"] = crop.clamped().to_dict()
        self.store.save_issue(record)
        check, comp = self.cover_check(record)
        return list(check.warnings) + comp.warnings

    def set_cover_overlay(self, issue_id: str, overlay: str) -> list[str]:
        """The optional readability overlay behind the lower text: "none" (default) or "subtle"."""
        if overlay not in OVERLAYS:
            raise WorkflowError(f"Unknown cover overlay '{overlay}'.")
        record = self.issue(issue_id)
        record.setdefault("cover", {})["overlay"] = overlay
        self.store.save_issue(record)
        found = self.cover_check(record)
        return (list(found[0].warnings) + found[1].warnings) if found else []

    def cover_preview(self, issue_id: str) -> Path:
        """Render the complete cover with the current crop (for the Theme and cover screen)."""
        from ..render.engine import render_cover_preview
        record = self.issue(issue_id)
        cover = record.get("cover", {})
        if not cover.get("artwork"):
            raise WorkflowError("Upload the cover artwork first.")
        folder = self.store.issue_dir(issue_id) / "drafts"
        folder.mkdir(parents=True, exist_ok=True)
        work = self.store.new_work_dir("cover")
        try:
            return render_cover_preview(self.meta(record), self.profile(), self.store.asset_path(cover["artwork"]),
                                        CoverCrop.from_dict(cover.get("crop")), self.store.asset_path,
                                        folder / "cover-preview.pdf", work, cover.get("overlay", "none"))
        finally:
            shutil.rmtree(work, ignore_errors=True)

    # ================================================================ review
    def set_decision(self, issue_id: str, key: str, decision: str | None) -> None:
        record = self.issue(issue_id)
        if decision is None:
            record["decisions"].pop(key, None)
        else:
            record["decisions"][key] = decision
        self.store.save_issue(record)

    def resolve_conflict(self, issue_id: str, section: str, choice: str) -> None:
        record = self.issue(issue_id)
        record.setdefault("resolutions", {})[section] = choice
        self.store.save_issue(record)

    def content_state(self, issue_id: str, record: Mapping[str, Any] | None = None) -> ContentState:
        record = record or self.issue(issue_id)
        contributions = [SourceContribution(s["source_id"], s["label"], s["kind"], s.get("sections", {}))
                         for s in record.get("sources", [])]
        merged = merge_sources(contributions, record.get("resolutions", {}))
        content = merged.sections
        manual = record.get("manual_content", {})
        for section, value in manual.items():
            content[section] = copy.deepcopy(value)
        conflicts = [c for c in merged.conflicts if c.section not in manual]
        rules = self.settings().get("house_style_rules", [])
        changes: list[house_style.StyleChange] = []
        for section in list(content):
            content[section], section_changes = house_style.apply_section(section, content[section], rules)
            changes += section_changes
        errors: dict[str, list[str]] = {}
        messages: list[dict[str, Any]] = []
        for source in record.get("sources", []):
            for m in source.get("messages", []):
                messages.append(dict(m, source=source["label"]))
                section = m.get("section")
                used = section and section not in manual and (
                    not merged.provenance.get(section) or source["source_id"] in merged.provenance.get(section, []))
                if m.get("level") == "error" and used:
                    errors.setdefault(section, []).append(self._message_text(m))
        for c in conflicts:
            errors.setdefault(c.section, []).append(
                "Different content was found in " + " and ".join(x.label for x in c.candidates)
                + ". Choose which to use.")
        try:
            assessments = assess_sections(self.catalog, content, self.profile(), record.get("decisions", {}), errors)
        except ValueError as exc:
            raise WorkflowError(str(exc)) from exc
        return ContentState(content, assessments, conflicts, messages, changes, merged.provenance)

    @staticmethod
    def _message_text(m: Mapping[str, Any]) -> str:
        where = m.get("sheet") or ""
        if m.get("row"):
            where += f" row {m['row']}"
        if m.get("field"):
            where += f", {m['field']}"
        return f"{where}: {m.get('text')}" if where else str(m.get("text"))

    def save_section_content(self, issue_id: str, section: str, content: Any, note: str = "") -> int:
        """Save an administrator's entry/correction for a section. Returns the number of audited changes."""
        record = self.issue(issue_id)
        before = self.content_state(issue_id, record).content.get(section)
        record.setdefault("manual_content", {})[section] = copy.deepcopy(content)
        changes = _diff(_clean(before), _clean(content))
        stamp = now_iso()
        for path, old, new in changes:
            record.setdefault("corrections", []).append(
                {"time": stamp, "section": section, "field": path, "before": old, "after": new, "note": note})
        self.store.save_issue(record)
        return len(changes)

    def save_profile_part(self, issue_id: str | None, key: str, value: Any, note: str = "") -> int:
        """Replace one top-level part of the parish profile (e.g. ``payments``) from the workspace.

        The change is recorded in the open issue's audit trail as ``parish:<key>``.
        """
        profile = self.profile()
        before = copy.deepcopy(profile.get(key))
        profile[key] = copy.deepcopy(value)
        changes = _diff(_clean(before), _clean(value))
        if not changes:
            return 0
        self.save_profile(profile)
        if issue_id:
            record = self.issue(issue_id)
            stamp = now_iso()
            for path, old, new in changes:
                record.setdefault("corrections", []).append(
                    {"time": stamp, "section": f"parish:{key}", "field": path, "before": old, "after": new,
                     "note": note or "Parish profile"})
            self.store.save_issue(record)
        return len(changes)

    def mark_profile_reviewed(self, category: str) -> None:
        from ..core.parish_profile import mark_reviewed
        self.save_profile(mark_reviewed(self.profile(), category))

    def clear_section_content(self, issue_id: str, section: str) -> None:
        """Return a section to its uploaded source content (the audit trail is kept)."""
        record = self.issue(issue_id)
        if record.get("manual_content", {}).pop(section, None) is not None:
            record.setdefault("corrections", []).append(
                {"time": now_iso(), "section": section, "field": "*", "before": "manual entry",
                 "after": "uploaded source content", "note": "Reverted to source"})
            self.store.save_issue(record)

    # ================================================================ theme
    def theme_choice(self, issue_id: str) -> ThemeSelection | None:
        recorded = recorded_theme(self.store.load_theme_history(), issue_id)
        if recorded:
            return recorded
        chosen = self.issue(issue_id).get("theme")
        return ThemeSelection(chosen["id"], int(chosen["cycle"])) if chosen else None

    def choose_theme(self, issue_id: str, mode: str = "automatic", theme_id: str | None = None) -> ThemeSelection:
        recorded = recorded_theme(self.store.load_theme_history(), issue_id)
        if recorded:  # regenerating a published issue keeps its palette
            if mode == "manual" and theme_id and theme_id != recorded.theme_id:
                raise WorkflowError(f"This issue was published in {self.palettes[recorded.theme_id].name}; "
                                    "regenerating it keeps that palette.")
            return recorded
        approved = self.approved_palette_ids()
        if not approved:
            raise WorkflowError("No palette is approved. Approve a palette in Settings > Colour palettes.")
        try:
            selection = select_theme(approved, self.store.load_theme_history(), mode=mode,
                                     requested_theme_id=theme_id if mode == "manual" else None)
        except NoUnusedThemeError as exc:
            raise WorkflowError("Every approved palette has been used in this cycle, and a new cycle cannot start "
                                "with the previous issue's colour. Approve another palette in Settings > "
                                "Colour palettes.") from exc
        except ThemeSelectionError as exc:
            raise WorkflowError(str(exc)) from exc
        record = self.issue(issue_id)
        record["theme"] = {"id": selection.theme_id, "cycle": selection.cycle, "mode": mode}
        self.store.save_issue(record)
        return selection

    # ================================================================ generation
    def default_export_path(self, issue_id: str, folder: Path) -> Path:
        stem = self.meta(self.issue(issue_id)).file_stem
        candidate = folder / f"{stem}.pdf"
        version = 2
        while candidate.exists():
            candidate = folder / f"{stem}_v{version}.pdf"
            version += 1
        return candidate

    def generation_blockers(self, issue_id: str) -> list[str]:
        record = self.issue(issue_id)
        state = self.content_state(issue_id, record)
        blockers = [f"{a.title}: {a.reason}" for a in state.unresolved]
        if not record.get("cover", {}).get("artwork"):
            blockers.append("Cover artwork has not been uploaded.")
        if not self.theme_choice(issue_id):
            blockers.append("Choose a colour palette.")
        if self.needs_onboarding():
            blockers.append("Complete Parish Setup first.")
        from ..core.handover import vicar_change_problems
        missing = vicar_change_problems(self.profile())
        if missing:
            blockers.append("A new Vicar: replace the previous Vicar's " + ", ".join(m.replace("the ", "") for m in missing)
                            + " in Settings › Vicar's photo and signature.")
        return blockers

    def _fingerprint(self, issue_id: str) -> str:
        """Identifies everything that affects the printed result, to detect stale previews."""
        import hashlib
        record = self.issue(issue_id)
        state = self.content_state(issue_id, record)
        selection = self.theme_choice(issue_id)
        payload = json.dumps({"content": _clean(state.content), "sections": [
            (r.section_id, r.subsections) for r in resolve_sections(state.assessments)],
            "profile": self.profile(), "cover": record.get("cover"), "volume": record.get("volume"),
            "theme": selection.theme_id if selection else None, "settings": self.settings()},
            sort_keys=True, default=str, ensure_ascii=False)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def generate_preview(self, issue_id: str,
                         progress: Callable[[int, int, str], None] | None = None) -> GenerationResult:
        """Generate the newsletter into the issue folder for preview. Nothing is committed yet."""
        blockers = self.generation_blockers(issue_id)
        if blockers:
            raise WorkflowError("Not ready to generate:\n• " + "\n• ".join(blockers))
        record = self.issue(issue_id)
        state = self.content_state(issue_id, record)
        selection = self.theme_choice(issue_id)
        cover = record["cover"]
        drafts = self.store.issue_dir(issue_id) / "drafts"
        drafts.mkdir(parents=True, exist_ok=True)
        draft = drafts / "preview.pdf"
        request = GenerationRequest(
            issue=self.meta(record), content=state.content, sections=resolve_sections(state.assessments),
            catalog=self.catalog, profile=self.profile(), asset_path=self.store.asset_path,
            tokens=self.palettes[selection.theme_id].tokens, cover_artwork=self.store.asset_path(cover["artwork"]),
            cover_crop=CoverCrop.from_dict(cover.get("crop")), cover_overlay=cover.get("overlay", "none"),
            output_path=draft,
            work_dir=self.store.new_work_dir(f"generate-{issue_id}"), settings=self.settings(), overwrite=True)
        result = generate_newsletter(request, progress)  # raises on failure: nothing is recorded
        record = self.issue(issue_id)
        record["last_preview"] = {
            "path": str(draft), "time": now_iso(), "pages": result.page_count, "theme": selection.theme_id,
            "cycle": selection.cycle, "checks_passed": len(result.checks.passed), "checks_failed": result.checks.failed,
            "sections": [s.section_id for s in request.sections], "section_pages": result.section_pages,
            "template_fonts": result.uses_template_fonts, "fingerprint": self._fingerprint(issue_id)}
        self.store.save_issue(record)
        return result

    def export_preview(self, issue_id: str, destination: str | Path, *, overwrite: bool = False) -> Path:
        """Save the previewed PDF to the chosen location and record the issue as published."""
        record = self.issue(issue_id)
        preview = record.get("last_preview")
        if not preview or not Path(preview["path"]).exists():
            raise WorkflowError("Generate the newsletter before exporting it.")
        if preview.get("checks_failed"):
            raise WorkflowError("The newsletter failed its checks and cannot be exported:\n• "
                                + "\n• ".join(preview["checks_failed"]))
        if preview.get("fingerprint") != self._fingerprint(issue_id):
            raise WorkflowError("The content, cover, palette or parish details changed after this preview was "
                                "generated. Generate it again before exporting.")
        destination = Path(destination)
        if destination.exists() and not overwrite:
            raise FileExistsError(f"{destination} already exists. Choose another name or confirm replacing it.")
        selection = ThemeSelection(preview["theme"], int(preview["cycle"]))
        history = self.store.load_theme_history()
        if not recorded_theme(history, issue_id):
            allowed = tuple(dict.fromkeys(self.approved_palette_ids() + (selection.theme_id,)))
            try:
                history = record_successful_issue(history, allowed, issue_id=issue_id, selection=selection)
            except ThemeSelectionError as exc:
                raise WorkflowError(f"The palette {self.palettes[selection.theme_id].name} is no longer "
                                    "available for this issue (another issue used it meanwhile). Choose the "
                                    "palette again and regenerate.") from exc
        destination.parent.mkdir(parents=True, exist_ok=True)
        temp = destination.with_name(f".{destination.name}.tmp")
        shutil.copyfile(preview["path"], temp)
        temp.replace(destination)
        self.store.save_theme_history(history)  # committed only once the PDF is safely exported
        record["status"] = "exported"
        record["theme"] = {"id": selection.theme_id, "cycle": selection.cycle,
                           "mode": (record.get("theme") or {}).get("mode", "automatic")}
        record["validation"] = {"passed": preview["checks_passed"], "failed": [], "time": preview["time"]}
        record.setdefault("exports", []).append({
            "path": str(destination), "time": now_iso(), "pages": preview["pages"], "theme": selection.theme_id,
            "sections": preview["sections"], "template_fonts": preview["template_fonts"]})
        self.store.save_issue(record)
        return destination

    def generate(self, issue_id: str, output_path: str | Path, *, overwrite: bool = False,
                 progress: Callable[[int, int, str], None] | None = None) -> GenerationResult:
        """Generate and export in one step (command line and tests)."""
        if Path(output_path).exists() and not overwrite:
            raise FileExistsError(f"{output_path} already exists. Choose another name or confirm replacing it.")
        result = self.generate_preview(issue_id, progress)
        if not result.checks.ok:
            raise WorkflowError("The newsletter failed its checks:\n• " + "\n• ".join(result.checks.failed))
        result.output_path = self.export_preview(issue_id, output_path, overwrite=overwrite)
        return result

    # ================================================================ library (issue collection)
    LIBRARY_STATES = ("draft", "ready", "exported", "shared", "archived")

    def library_state(self, record: Mapping[str, Any]) -> str:
        """Where an issue stands in the library. Exporting never implies sharing.

        draft     an editable issue project still being prepared
        ready     generated, all checks passed and unchanged since: ready to export
        exported  a final PDF has been saved (or the issue was published before the app)
        shared    the administrator shared or published the final PDF
        archived  put away; still kept, still counts for palette history
        """
        if record.get("archived"):
            return "archived"
        if record.get("shared"):
            return "shared"
        if record.get("status") in ("exported", "historical"):
            return "exported"
        preview = record.get("last_preview") or {}
        if preview and not preview.get("checks_failed") and Path(preview.get("path", "")).exists():
            try:
                if preview.get("fingerprint") == self._fingerprint(record["issue_id"]):
                    return "ready"
            except (WorkflowError, ValueError, KeyError):
                pass
        return "draft"

    def final_pdf(self, issue_id: str) -> Path | None:
        """The latest exported PDF that still exists on this computer."""
        for export in reversed(self.issue(issue_id).get("exports", [])):
            path = Path(export.get("path", ""))
            if path.is_file():
                return path
        return None

    def export_copy(self, issue_id: str, destination: str | Path, *, overwrite: bool = False) -> Path:
        """Save another copy of the final PDF (the issue's history and palette are not touched)."""
        source = self.final_pdf(issue_id)
        if source is None:
            raise WorkflowError("This issue has no exported PDF on this computer. Open it and generate the PDF first.")
        destination = Path(destination)
        if destination.exists() and not overwrite:
            raise FileExistsError(f"{destination} already exists. Choose another name or confirm replacing it.")
        destination.parent.mkdir(parents=True, exist_ok=True)
        temp = destination.with_name(f".{destination.name}.tmp")
        shutil.copyfile(source, temp)
        temp.replace(destination)
        return destination

    def mark_shared(self, issue_id: str, method: str, note: str = "") -> None:
        """Record that the final PDF was shared or published (by the administrator, outside the app)."""
        record = self.issue(issue_id)
        if record.get("status") not in ("exported", "historical"):
            raise WorkflowError("Export the final PDF before marking the issue as shared.")
        record.setdefault("shared", []).append({"time": now_iso(), "method": method, "note": note})
        self.store.save_issue(record)

    def unmark_shared(self, issue_id: str) -> None:
        record = self.issue(issue_id)
        record["shared"] = []
        self.store.save_issue(record)

    def set_archived(self, issue_id: str, archived: bool) -> None:
        record = self.issue(issue_id)
        record["archived"] = bool(archived)
        self.store.save_issue(record)

    def delete_issue(self, issue_id: str) -> None:
        """Delete an issue project and its drafts. Exported PDFs saved elsewhere and palette history are kept."""
        record = self.issue(issue_id)
        if record.get("status") == "historical":
            raise WorkflowError("This is the record of an issue published before the application; it is kept "
                                "for the palette history. Archive it instead.")
        shutil.rmtree(self.store.issue_dir(issue_id), ignore_errors=False)

    def duplicate_issue(self, source_id: str, year: int, quarter: int, volume: int) -> dict[str, Any]:
        """Start a new draft from an earlier issue's structure.

        Carried over: the title and deliberate structural choices (sections the parish chose to exclude,
        and decisions about parish-profile sections). Not carried over: sources, entered content,
        corrections, cover artwork, palette, conflict resolutions or omissions of quarterly sections
        that simply had no information, so no old events, birthdays or baptisms reach the new issue.
        """
        source = self.issue(source_id)
        meta = IssueMetadata(year, quarter, volume)
        if self.store.load_issue(meta.issue_id):
            raise WorkflowError(f"{meta.issue_id} already exists. Open it from the library instead.")
        parish = {c["id"] for c in self.catalog if c["source"] == "parish"}
        decisions = {k: v for k, v in source.get("decisions", {}).items()
                     if v == "exclude" or k.split("/")[0] in parish}
        record = self.create_issue(year, quarter, volume, source.get("title", ""))
        record["decisions"] = decisions
        record["duplicated_from"] = source_id
        self.store.save_issue(record)
        return record

    # ================================================================ templates, backup, housekeeping
    def save_workbook_template(self, destination: str | Path) -> Path:
        return build_template(self.schema, destination)

    def backup(self, destination: str | Path, password: str, include_exports: bool = False) -> Path:
        return create_backup(self.store.root, Path(destination), password, include_exports)

    def restore(self, backup_file: str | Path, password: str) -> Path | None:
        previous = restore_backup(Path(backup_file), password, self.store.root)
        self.store = AppStore(self.store.root)
        apply_migrations(self.store, self.rotation)
        return previous

    def latest_published_issue(self) -> str:
        for record in self.history():
            if record.get("status") in ("exported", "historical"):
                return str(record["issue_id"])
        return ""

    def create_parish_setup(self, destination: str | Path, password: str) -> Path:
        """The parish's details for a new computer (see ``app/storage/backup.py``)."""
        from ..storage.backup import create_parish_setup
        profile = self.profile()
        latest = self.latest_published_issue()
        summary = {"church_name": profile.get("identity", {}).get("church_name", ""),
                   "office_bearers": len(profile.get("leadership", {}).get("office_bearers", [])),
                   "latest_issue": latest}
        return create_parish_setup(self.store.root, Path(destination), password, [latest] if latest else [], summary)

    def install_parish_setup(self, setup_file: str | Path, password: str) -> tuple[dict, Path | None]:
        from ..storage.backup import install_parish_setup
        manifest, previous = install_parish_setup(Path(setup_file), password, self.store.root)
        self.store = AppStore(self.store.root)
        apply_migrations(self.store, self.rotation)
        return manifest, previous

    def clear_temporary_files(self) -> int:
        return self.store.clear_work()
