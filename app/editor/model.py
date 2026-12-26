"""The editing model behind the document workspace (no UI code).

The canvas sends *intents* (change this field, add a row after that record,
put this image in that slot). ``EditorSession`` validates each intent against
the catalogue and the workbook schema, applies it to a copy of the current
content and saves it through the audited paths of ``Studio``:

* issue sections  -> ``Studio.save_section_content`` (``issue.manual_content``,
  every change recorded in ``issue.corrections``);
* parish profile  -> ``Studio.save_profile_part`` (audited as ``parish:<key>``);
* cover artwork   -> ``Studio.set_cover`` / ``set_cover_crop``.

Every change is pushed on an undo stack as a whole-value snapshot of what it
replaced, so undo and redo are exact and are saved the same audited way.

Paths: ``section/…`` addresses issue content (``new_members/2/address``),
``@key/…`` addresses the parish profile (``@payments/upi_id``,
``@leadership/office_bearers/1/phones``).
"""
from __future__ import annotations

import calendar
import copy
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image

from ..core import richtext
from ..core.parish_profile import LIST_FIELDS
from ..core.vector_image import is_svg, svg_problems, svg_size
from ..render.cover import CoverCrop
from ..render.sections import display

# ------------------------------------------------------------------ field definitions
PROFILE_RECORDS: dict[str, tuple[tuple[str, str, str], ...]] = {
    "contacts": (("church_address", "Church address", "multiline"), ("parsonage_address", "Parsonage address", "multiline"),
                 ("phone_numbers", "Phone numbers (one per line)", "list"), ("official_email", "Email", "text"),
                 ("website", "Website", "text")),
    "payments": (("intro_text", "Introduction (blank line between paragraphs)", "multiline"),
                 ("account_name", "Account name", "text"), ("bank_name", "Bank", "text"), ("branch", "Branch", "text"),
                 ("account_number", "Account number", "text"), ("ifsc", "IFSC", "text"), ("upi_id", "UPI ID", "text")),
    "directory_app": (("instructions", "Instructions (blank line between paragraphs)", "multiline"),
                      ("member_login_url", "Member login address", "text")),
}
PROFILE_LISTS = {"leadership/office_bearers": "office_bearers", "organisations": "organisations",
                 "prayer_groups": "prayer_groups", "fellowships": "fellowships"}
VICAR_FIELDS = (("paragraphs", "Message (blank line between paragraphs)", "paragraphs"),
                ("closing", "Closing line", "text"), ("sign_off", "Sign-off name", "text"), ("date", "Date", "text"))
SECRETARY_GROUPS = ("baptism", "holy_matrimony", "obituary")

# lifecycle of each catalogue section (product classification shown in the workspace)
LIFECYCLE = {"contact_details": "permanent", "office_bearers": "annual", "organisations": "annual",
             "prayer_groups_directory": "annual", "fellowships": "annual", "giving_details": "annual",
             "parish_directory_app": "annual"}
REVIEW_CATEGORY = {"office_bearers": "office_bearers", "organisations": "organisations",
                   "prayer_groups_directory": "prayer_groups", "fellowships": "fellowships",
                   "giving_details": "payments", "parish_directory_app": "directory_app"}


@dataclass(frozen=True)
class SlotSpec:
    slot: str
    label: str
    lifecycle: str               # quarterly / annual / permanent
    section: str                 # where it appears
    width_pt: float
    height_pt: float | None
    qr: bool = False


SLOTS = {
    "cover": SlotSpec("cover", "Cover artwork", "quarterly", "cover", 595.32, 841.92),
    "seal": SlotSpec("seal", "Church seal", "permanent", "cover", 70, 70),
    "vicar_photo": SlotSpec("vicar_photo", "Vicar's photo", "annual", "vicar_message", 99.85, 111.5),
    "vicar_signature": SlotSpec("vicar_signature", "Vicar's signature (optional)", "annual", "vicar_message", 160, 56),
    "payment_qr": SlotSpec("payment_qr", "Payment QR code", "annual", "giving_details", 194, 194, qr=True),
    "app_panel": SlotSpec("app_panel", "Directory app panel", "annual", "parish_directory_app", 397, None),
    "app_qr": SlotSpec("app_qr", "Directory app QR code", "annual", "parish_directory_app", 92, 92, qr=True),
}
APP_QR_LABELS = ("App Store", "Google Play")
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".svg")
MIN_DPI = 150


class EditError(ValueError):
    """An intent that cannot be applied, with a plain-language reason."""


@dataclass
class Change:
    label: str
    target: tuple[str, ...]
    before: Any
    after: Any
    warnings: list[str] = field(default_factory=list)


def _split_path(path: str) -> tuple[str, list[str]]:
    if not path:
        raise EditError("Nothing was selected.")
    profile = path.startswith("@")
    parts = [p for p in path.lstrip("@").split("/") if p != ""]
    return ("profile" if profile else "issue"), parts


def _get(container: Any, parts: list[str]) -> Any:
    value = container
    for part in parts:
        if isinstance(value, list):
            value = value[int(part)]
        elif isinstance(value, dict):
            value = value.get(part)
        else:
            raise EditError("That item no longer exists. The page has been refreshed.")
    return value


def _set(container: Any, parts: list[str], value: Any) -> None:
    target = _get(container, parts[:-1])
    last = parts[-1]
    if isinstance(target, list):
        target[int(last)] = value
    elif isinstance(target, dict):
        target[last] = value
    else:
        raise EditError("That item no longer exists. The page has been refreshed.")


def image_warnings(path: Path, spec: SlotSpec) -> tuple[int, int, list[str]]:
    """Validate an image for a slot; return (width px, height px, warnings). Raises EditError if unreadable."""
    if path.suffix.lower() not in IMAGE_SUFFIXES:
        raise EditError(f"{path.name} is not a supported image. Use PNG, JPEG, WebP, BMP or SVG.")
    if is_svg(path):  # a vector: sharp at any size, so only safety and proportions matter
        problems = svg_problems(path)
        if problems:
            raise EditError(f"{path.name} cannot be used: " + "; ".join(problems) + ".")
        try:
            w, h = svg_size(path)
        except ValueError as exc:
            raise EditError(str(exc)) from exc
        warnings = []
        if spec.qr and abs(w - h) > max(w, h) * 0.08:
            warnings.append("A QR code should be square; this image will be letter-boxed.")
        return round(w), round(h), warnings
    try:
        with Image.open(path) as im:
            im.verify()
        with Image.open(path) as im:
            w, h = im.size
    except Exception as exc:  # noqa: BLE001 - any decoding problem is reported to the user
        raise EditError(f"{path.name} could not be read as an image ({exc}).") from exc
    warnings = []
    if spec.height_pt:
        dpi = min(w / (spec.width_pt / 72), h / (spec.height_pt / 72))
    else:
        dpi = w / (spec.width_pt / 72)
    if dpi < MIN_DPI:
        need_w = round(spec.width_pt / 72 * MIN_DPI)
        warnings.append(f"Low resolution: {w}×{h} px prints at about {dpi:.0f} dpi here. "
                        f"Use at least {need_w} px wide for sharp printing.")
    if spec.qr and abs(w - h) > max(w, h) * 0.08:
        warnings.append("A QR code should be square; this image will be letter-boxed.")
    return w, h, warnings


def validate_field(key: str, kind: str, value: str) -> str | None:
    """Light checks for hand-entered values (the workbook parser does the full checks on import)."""
    value = (value or "").strip()
    if not value:
        return None
    if kind == "month" and value.capitalize() not in calendar.month_name:
        return f"'{value}' is not a month name (for example: January)."
    if kind == "day_of_month":
        m = re.match(r"^(\d{1,2})(st|nd|rd|th)?$", value, re.I)
        if not m or not 1 <= int(m.group(1)) <= 31:
            return f"'{value}' is not a day of the month (1–31)."
    if kind == "er" and not re.match(r"^[\w /-]{1,12}$", value):
        return f"'{value}' does not look like an ER number."
    return None


class EditorSession:
    """Applies workspace intents to one issue. Undo/redo cover every change made in the session."""

    def __init__(self, studio, issue_id: str):
        self.studio = studio
        self.issue_id = issue_id
        self.undo_stack: list[Change] = []
        self.redo_stack: list[Change] = []
        self.sheets = {s["section"]: s for s in studio.schema["sheets"].values() if s.get("section")}

    # ------------------------------------------------------------------ reading
    def state(self):
        return self.studio.content_state(self.issue_id)

    def section_content(self, section: str) -> Any:
        value = self.state().content.get(section)
        if value is None:
            return {} if section in ("vicar_message", "secretary_desk") else []
        return copy.deepcopy(value)

    def record_fields(self, list_path: str) -> list[tuple[str, str, str]]:
        """(key, label, type) for a record list or a single composite record."""
        scope, parts = _split_path(list_path)
        if scope == "profile":
            joined = "/".join(p for p in parts if not p.isdigit())
            if joined in PROFILE_RECORDS:
                return list(PROFILE_RECORDS[joined])
            key = PROFILE_LISTS.get(joined)
            if not key:
                raise EditError(f"'{list_path}' cannot be edited here.")
            multi = ("phones", "notes", "meeting")
            return [(k, label, "multiline" if k in multi else "text") for k, label in LIST_FIELDS[key]]
        section = parts[0]
        if section == "vicar_message":
            return list(VICAR_FIELDS)
        sheet = self.sheets.get(section)
        if not sheet:
            raise EditError(f"'{section}' cannot be edited here.")
        cols = [(c["key"], c["header"], c.get("type") or "text") for c in sheet["columns"] if c["key"] != "category"]
        if section == "area_wise_prayer_meetings":
            content = self.section_content(section)
            if any(isinstance(r, dict) and r.get("member_details") for r in content):
                cols.append(("member_details", "Member details", "multiline"))
        return cols

    # ------------------------------------------------------------------ writing (internal)
    def _snapshot(self, target: tuple[str, ...]) -> Any:
        record = self.studio.issue(self.issue_id)
        kind = target[0]
        if kind == "section":
            return copy.deepcopy(record.get("manual_content", {}).get(target[1]))
        if kind == "profile":
            return copy.deepcopy(self.studio.profile().get(target[1]))
        if kind == "cover":
            return copy.deepcopy(record.get("cover") or {})
        if kind == "decision":
            return record.get("decisions", {}).get(target[1])
        raise EditError(f"Unknown target {target}.")

    def _restore(self, target: tuple[str, ...], value: Any, note: str) -> None:
        kind = target[0]
        if kind == "section":
            if value is None:
                self.studio.clear_section_content(self.issue_id, target[1])
            else:
                self.studio.save_section_content(self.issue_id, target[1], value, note)
        elif kind == "profile":
            self.studio.save_profile_part(self.issue_id, target[1], value, note)
        elif kind == "cover":
            record = self.studio.issue(self.issue_id)
            record["cover"] = copy.deepcopy(value)
            self.studio.store.save_issue(record)
        elif kind == "decision":
            self.studio.set_decision(self.issue_id, target[1], value)

    def _apply(self, label: str, target: tuple[str, ...], new_value: Any, note: str = "") -> Change:
        before = self._snapshot(target)
        self._restore(target, new_value, note or label)
        change = Change(label, target, before, self._snapshot(target))
        self.undo_stack.append(change)
        self.redo_stack.clear()
        return change

    def _save_issue_section(self, section: str, content: Any, label: str) -> Change:
        if section not in {c["id"] for c in self.studio.catalog if c["source"] == "issue"}:
            raise EditError(f"'{section}' is not an issue section.")
        return self._apply(label, ("section", section), content)

    def _save_profile(self, key: str, value: Any, label: str) -> Change:
        return self._apply(label, ("profile", key), value)

    # ------------------------------------------------------------------ intents
    def commit_field(self, path: str, value: str, kind: str = "text") -> Change | None:
        """Text typed directly on the page. Returns None when nothing changed."""
        scope, parts = _split_path(path)
        if kind == "rich":
            value = richtext.sanitise(value)
        elif kind == "lines":
            value = "\n".join(line.rstrip() for line in (value or "").replace("\r", "").split("\n")).strip("\n")
        else:
            value = " ".join((value or "").split())
        if scope == "issue":
            section = parts[0]
            content = self.section_content(section)
            if section == "vicar_message":
                return self._commit_vicar(content, parts[1:], value, kind)
            old = _get(content, parts[1:])
            if isinstance(old, str) and value in (old, display(old)):
                return None
            err = self._validate_issue(section, parts[-1], value)
            if err:
                raise EditError(err)
            _set(content, parts[1:], value)
            return self._save_issue_section(section, content, f"Edit {self._title(section)}")
        top = parts[0]
        profile = self.studio.profile()
        part = copy.deepcopy(profile.get(top))
        old = _get(part, parts[1:]) if len(parts) > 1 else part
        if isinstance(old, list) and kind == "lines":
            value = [v for v in value.split("\n") if v.strip()]
        if old == value or (isinstance(old, str) and value == display(old)):
            return None
        if len(parts) == 1:
            part = value
        else:
            _set(part, parts[1:], value)
        return self._save_profile(top, part, "Edit parish details")

    def _commit_vicar(self, content: dict, parts: list[str], value: str, kind: str) -> Change | None:
        content = content or {}
        if parts[0] in ("sign_off", "date"):
            if value in (content.get(parts[0], ""), display(content.get(parts[0], ""))):
                return None
            content[parts[0]] = value
            return self._save_issue_section("vicar_message", content, "Edit Vicar's Message")
        if parts[0] == "paragraphs":
            old = content.get("paragraphs", [])[int(parts[1])]
        else:
            old = content.get("closing", "")
        old_rich = old if content.get("rich") else richtext.to_fragment(old)
        if value == old_rich or (not re.search(r"<(?!br>)", value) and
                                 richtext.plain_text(value) == display(richtext.plain_text(old_rich))):
            return None
        self._make_rich(content)
        if parts[0] == "paragraphs":
            content["paragraphs"][int(parts[1])] = value
        else:
            content["closing"] = value
        return self._save_issue_section("vicar_message", content, "Edit Vicar's Message")

    @staticmethod
    def _make_rich(content: dict) -> None:
        if not content.get("rich"):
            content["paragraphs"] = [richtext.to_fragment(p) for p in content.get("paragraphs", [])]
            if content.get("closing"):
                content["closing"] = richtext.to_fragment(content["closing"])
            content["rich"] = True

    def split_paragraph(self, path: str, fragments: list[str]) -> Change:
        """Enter in the middle of a paragraph (or Backspace at the start: ``fragments`` empty means merge)."""
        _, parts = _split_path(path)
        if parts[:2] != ["vicar_message", "paragraphs"]:
            raise EditError("Only the Vicar's Message has paragraphs.")
        index = int(parts[2])
        content = self.section_content("vicar_message")
        self._make_rich(content)
        paragraphs = content.setdefault("paragraphs", [])
        if not fragments:  # merge with the previous paragraph
            if index == 0:
                raise EditError("This is the first paragraph.")
            paragraphs[index - 1] = (paragraphs[index - 1] + " " + paragraphs[index]).strip()
            del paragraphs[index]
            content.setdefault("align", {})
            content["align"] = {k: v for k, v in content["align"].items() if k != str(index)}
            return self._save_issue_section("vicar_message", content, "Join paragraphs")
        clean = [richtext.sanitise(f) for f in fragments]
        paragraphs[index:index + 1] = [c if c else "" for c in clean]
        return self._save_issue_section("vicar_message", content, "New paragraph")

    def merge_paragraph(self, path: str, current: str) -> Change:
        """Backspace at the start of a paragraph: keep what was typed and join it to the previous one."""
        _, parts = _split_path(path)
        if parts[:2] != ["vicar_message", "paragraphs"] or int(parts[2]) == 0:
            raise EditError("This is the first paragraph.")
        index = int(parts[2])
        content = self.section_content("vicar_message")
        self._make_rich(content)
        paragraphs = content["paragraphs"]
        paragraphs[index - 1] = (paragraphs[index - 1] + " " + richtext.sanitise(current)).strip()
        del paragraphs[index]
        align = {k: v for k, v in (content.get("align") or {}).items() if k != str(index)}
        content["align"] = {(str(int(k) - 1) if k.isdigit() and int(k) > index else k): v for k, v in align.items()}
        return self._save_issue_section("vicar_message", content, "Join paragraphs")

    def set_alignment(self, path: str, alignment: str) -> Change:
        _, parts = _split_path(path)
        if parts[0] != "vicar_message" or alignment not in richtext.ALIGNMENTS:
            raise EditError("Alignment is available for the Vicar's Message only.")
        content = self.section_content("vicar_message")
        key = parts[2] if parts[1] == "paragraphs" else "closing"
        align = dict(content.get("align") or {})
        if alignment == "justify":
            align.pop(key, None)
        else:
            align[key] = alignment
        content["align"] = align
        return self._save_issue_section("vicar_message", content, "Align paragraph")

    def _validate_issue(self, section: str, key: str, value: str) -> str | None:
        sheet = self.sheets.get(section)
        col = next((c for c in sheet["columns"] if c["key"] == key), None) if sheet else None
        return validate_field(key, col.get("type", "") if col else "", value)

    @staticmethod
    def _title(section: str) -> str:
        return section.replace("_", " ").title().replace("Wise", "wise")

    def record_values(self, path: str) -> dict[str, Any]:
        """Current values of one record (or composite record) for the record editor."""
        scope, parts = _split_path(path)
        if scope == "issue":
            content = self.section_content(parts[0])
            value = _get(content, parts[1:]) if len(parts) > 1 else content
        else:
            value = _get(self.studio.profile(), parts)
        value = copy.deepcopy(value or {})
        if scope == "issue" and parts[0] == "vicar_message":
            paragraphs = value.get("paragraphs", [])
            if value.get("rich"):
                paragraphs = [richtext.plain_text(p) for p in paragraphs]
                value["closing"] = richtext.plain_text(value.get("closing", ""))
            value = {"paragraphs": "\n\n".join(paragraphs), "closing": value.get("closing", ""),
                     "sign_off": value.get("sign_off", ""), "date": value.get("date", "")}
        if isinstance(value.get("phone_numbers"), list):
            value["phone_numbers"] = "\n".join(value["phone_numbers"])
        return {k: v for k, v in value.items() if not str(k).startswith("_")}

    def record_action(self, path: str, action: str, values: dict[str, Any] | None = None) -> Change:
        """Row/record operations: update, add_before, add_after, add (append), delete, move_up, move_down."""
        scope, parts = _split_path(path)
        if scope == "issue" and parts[0] == "vicar_message":
            return self._update_vicar(values or {})
        if scope == "profile" and "/".join(parts) in PROFILE_RECORDS and action == "update":
            return self._update_profile_record(parts[0], values or {})
        is_list_path = action == "add" or not (parts and parts[-1].isdigit())
        list_parts, index = (parts, None) if is_list_path else (parts[:-1], int(parts[-1]))
        list_path = ("@" if scope == "profile" else "") + "/".join(list_parts)
        fields = self.record_fields(list_path)
        clean: dict[str, Any] = {}
        for key, _label, kind in fields:
            if values is not None and key in values:
                text = str(values.get(key) or "")
                text = text.strip("\n") if kind == "multiline" else " ".join(text.split())
                err = validate_field(key, kind, text)
                if err:
                    raise EditError(err)
                clean[key] = text
        if scope == "issue":
            section = list_parts[0]
            content = self.section_content(section)
            records = _get(content, list_parts[1:]) if len(list_parts) > 1 else content
            if records is None and section == "secretary_desk":
                content[list_parts[1]] = records = []
        else:
            top = list_parts[0]
            part = copy.deepcopy(self.studio.profile().get(top))
            records = _get(part, list_parts[1:]) if len(list_parts) > 1 else part
        if not isinstance(records, list):
            raise EditError("These records cannot be edited here.")
        blank = {key: "" for key, _l, _k in fields}
        label = {"update": "Edit", "add_before": "Add", "add_after": "Add", "add": "Add", "delete": "Remove",
                 "move_up": "Move", "move_down": "Move"}.get(action)
        if label is None:
            raise EditError(f"Unknown action '{action}'.")
        if action == "add":
            records.append(dict(blank, **clean))
        elif index is None or not 0 <= index < len(records):
            raise EditError("That record no longer exists. The page has been refreshed.")
        elif action == "update":
            records[index] = dict(records[index], **clean)
        elif action in ("add_before", "add_after"):
            new = dict(blank, **clean)
            if scope == "issue" and list_parts[0] in ("lectionary", "major_upcoming_events", "birthdays",
                                                         "marriage_anniversaries", "area_wise_prayer_meetings"):
                for key in ("month", "date") if list_parts[0] != "area_wise_prayer_meetings" else ("date",):
                    new.setdefault(key, "")
                    if not new[key] and key in records[index]:
                        new[key] = records[index][key]  # a new row starts in the same month/day group
            records.insert(index if action == "add_before" else index + 1, new)
        elif action == "delete":
            del records[index]
        elif action == "move_up" and index > 0:
            records[index - 1], records[index] = records[index], records[index - 1]
        elif action == "move_down" and index < len(records) - 1:
            records[index + 1], records[index] = records[index], records[index + 1]
        else:
            raise EditError("This record cannot move further.")
        what = self._title(list_parts[0]) if scope == "issue" else "parish details"
        if scope == "issue":
            return self._save_issue_section(list_parts[0], content, f"{label} {what}")
        return self._save_profile(list_parts[0], part, f"{label} {what}")

    def _update_vicar(self, values: dict[str, Any]) -> Change:
        content = self.section_content("vicar_message") or {}
        rich = bool(content.get("rich"))
        if "paragraphs" in values:
            blocks = [b.strip() for b in re.split(r"\n\s*\n", str(values["paragraphs"]).replace("\r", "")) if b.strip()]
            old = [richtext.plain_text(p) for p in content.get("paragraphs", [])] if rich else content.get("paragraphs", [])
            if blocks != old:
                content["paragraphs"] = [richtext.to_fragment(b) for b in blocks] if rich else blocks
                content.pop("align", None)
        for key in ("closing", "sign_off", "date"):
            if key in values:
                text = " ".join(str(values[key] or "").split())
                content[key] = richtext.to_fragment(text) if (rich and key == "closing") else text
        return self._save_issue_section("vicar_message", content, "Edit Vicar's Message")

    def _update_profile_record(self, key: str, values: dict[str, Any]) -> Change:
        part = copy.deepcopy(self.studio.profile().get(key) or {})
        for fkey, _label, kind in PROFILE_RECORDS[key]:
            if fkey not in values:
                continue
            text = str(values[fkey] or "").replace("\r", "")
            if kind == "list":
                part[fkey] = [line.strip() for line in text.split("\n") if line.strip()]
            elif kind == "multiline":
                part[fkey] = text.strip("\n")
            else:
                part[fkey] = " ".join(text.split())
        return self._save_profile(key, part, "Edit parish details")

    # ------------------------------------------------------------------ decisions and conflicts
    def decide(self, key: str, decision: str | None) -> Change:
        if decision not in (None, "include", "omit", "exclude"):
            raise EditError(f"Unknown decision '{decision}'.")
        label = {"omit": "Leave out", "exclude": "Leave out", "include": "Include", None: "Include"}[decision]
        return self._apply(f"{label} {key.split('/')[-1].replace('_', ' ')}", ("decision", key), decision)

    # ------------------------------------------------------------------ upload slots
    def slot_target(self, slot: str) -> tuple[str, list[str]]:
        """(profile key, path inside it) of a profile slot."""
        name, _, rest = slot.partition("/")
        return {"seal": ("identity", ["church_seal_asset"]), "vicar_photo": ("publication_assets", ["vicar_photo"]),
                "vicar_signature": ("publication_assets", ["vicar_signature"]),
                "payment_qr": ("payments", ["qr_asset"]), "app_panel": ("directory_app", ["panel_asset"]),
                "app_qr": ("directory_app", ["qr_assets", rest])}[name]

    def set_slot(self, slot: str, source: str | Path, label: str = "") -> Change:
        """Copy an image into the managed asset store and reference it from the issue or profile."""
        name = slot.partition("/")[0]
        spec = SLOTS.get(name)
        if spec is None:
            raise EditError(f"Unknown upload slot '{slot}'.")
        source = Path(source)
        if name == "cover":
            image_warnings(source, spec)  # readable image check (cover has its own crop-aware warnings)
            before = self._snapshot(("cover",))
            crop = CoverCrop.from_dict(before.get("crop")) if before.get("artwork") else CoverCrop()
            warnings = self.studio.set_cover(self.issue_id, source, crop)
            change = Change("Cover artwork", ("cover",), before, self._snapshot(("cover",)), list(warnings))
            self.undo_stack.append(change)
            self.redo_stack.clear()
            return change
        _w, _h, warnings = image_warnings(source, spec)
        asset = self.studio.import_asset(source, {"seal": "seal", "payment_qr": "qr", "app_qr": "qr"}.get(name, name))
        key, inner = self.slot_target(slot)
        part = copy.deepcopy(self.studio.profile().get(key) or {})
        if name == "app_qr":
            qrs = part.setdefault("qr_assets", [])
            index = inner[1]
            if index.isdigit() and int(index) < len(qrs):
                qrs[int(index)]["asset"] = asset
            else:
                qrs.append({"label": label or index or "QR code", "asset": asset})
        else:
            _set(part, inner, asset)
        change = self._save_profile(key, part, spec.label)
        change.warnings = warnings
        return change

    def remove_slot(self, slot: str) -> Change:
        name = slot.partition("/")[0]
        if name == "cover":
            before = self._snapshot(("cover",))
            return self._apply("Remove cover artwork", ("cover",), {k: v for k, v in before.items()
                                                                       if k not in ("artwork", "width_px", "height_px")})
        key, inner = self.slot_target(slot)
        part = copy.deepcopy(self.studio.profile().get(key) or {})
        if name == "app_qr":
            del part.setdefault("qr_assets", [])[int(inner[1])]
        else:
            _set(part, inner, "")
        return self._save_profile(key, part, f"Remove {SLOTS[name].label.lower()}")

    def set_crop(self, crop: CoverCrop) -> Change:
        before = self._snapshot(("cover",))
        warnings = self.studio.set_cover_crop(self.issue_id, crop)
        change = Change("Position cover artwork", ("cover",), before, self._snapshot(("cover",)), list(warnings))
        if change.before != change.after:
            self.undo_stack.append(change)
            self.redo_stack.clear()
        return change

    def set_cover_overlay(self, overlay: str) -> Change:
        before = self._snapshot(("cover",))
        warnings = self.studio.set_cover_overlay(self.issue_id, overlay)
        label = "Turn on the readability overlay" if overlay == "subtle" else "Turn off the readability overlay"
        change = Change(label, ("cover",), before, self._snapshot(("cover",)), list(warnings))
        if change.before != change.after:
            self.undo_stack.append(change)
            self.redo_stack.clear()
        return change

    def slot_warnings(self) -> dict[str, list[str]]:
        """Resolution warnings for every filled slot (shown on the page, never printed)."""
        out: dict[str, list[str]] = {}
        profile = self.studio.profile()
        record = self.studio.issue(self.issue_id)
        cover = record.get("cover") or {}
        if cover.get("artwork"):
            path = self.studio.store.asset_path(cover["artwork"])
            if path and path.exists():
                check, comp = self.studio.cover_check(record, path)
                out["cover"] = list(check.warnings) + comp.warnings
        refs = {"seal": profile.get("identity", {}).get("church_seal_asset"),
                "vicar_photo": profile.get("publication_assets", {}).get("vicar_photo"),
                "vicar_signature": profile.get("publication_assets", {}).get("vicar_signature"),
                "payment_qr": profile.get("payments", {}).get("qr_asset"),
                "app_panel": profile.get("directory_app", {}).get("panel_asset")}
        for i, q in enumerate(profile.get("directory_app", {}).get("qr_assets", [])):
            refs[f"app_qr/{i}"] = q.get("asset")
        for slot, ref in refs.items():
            path = self.studio.store.asset_path(ref) if ref else None
            if path and path.exists():
                try:
                    out[slot] = image_warnings(path, SLOTS[slot.partition("/")[0]])[2]
                except EditError as exc:
                    out[slot] = [str(exc)]
            elif ref:
                out[slot] = ["The image file is missing from the application's data folder. Upload it again."]
        from ..core.handover import vicar_change
        change = vicar_change(profile)
        for slot, key in (("vicar_photo", "photo"), ("vicar_signature", "signature")):
            if change.get(key) and refs.get(slot) == change[key]:
                out.setdefault(slot, []).insert(0, "This is the previous Vicar's. Replace it with the new Vicar's "
                                                   + ("photograph." if key == "photo" else "signature, or remove it."))
        return out

    # ------------------------------------------------------------------ undo / redo
    @property
    def can_undo(self) -> bool:
        return bool(self.undo_stack)

    @property
    def can_redo(self) -> bool:
        return bool(self.redo_stack)

    def undo(self) -> Change | None:
        if not self.undo_stack:
            return None
        change = self.undo_stack.pop()
        self._restore(change.target, change.before, f"Undo: {change.label}")
        self.redo_stack.append(change)
        return change

    def redo(self) -> Change | None:
        if not self.redo_stack:
            return None
        change = self.redo_stack.pop()
        self._restore(change.target, change.after, f"Redo: {change.label}")
        self.undo_stack.append(change)
        return change

    # ------------------------------------------------------------------ typing drafts (crash recovery)
    def _draft_file(self) -> Path:
        return self.studio.store.issue_dir(self.issue_id) / "drafts" / "editing.json"

    def save_draft(self, path: str, kind: str, value: str) -> None:
        target = self._draft_file()
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_suffix(".tmp")
        temp.write_text(json.dumps({"path": path, "kind": kind, "value": value}, ensure_ascii=False), encoding="utf-8")
        temp.replace(target)

    def clear_draft(self) -> None:
        self._draft_file().unlink(missing_ok=True)

    def pending_draft(self) -> dict[str, str] | None:
        """An unsaved edit left by a crash or power cut, if it differs from the saved content."""
        try:
            draft = json.loads(self._draft_file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        try:
            scope, parts = _split_path(draft["path"])
            base = self.section_content(parts[0]) if scope == "issue" else self.studio.profile().get(parts[0])
            current = _get(base, parts[1:])
        except (EditError, KeyError, IndexError, ValueError, TypeError):
            return None
        if isinstance(current, str) and draft.get("value") in (current, display(current)):
            self.clear_draft()
            return None
        return draft
