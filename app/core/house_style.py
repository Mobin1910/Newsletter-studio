"""Approved house-style rules (from the Oct-Dec 2026 issue), as explicit, switchable rules.

The parish approved these formatting conventions for printed text. They change
presentation only (spacing, capitalisation, ER number and time formats), never
names, dates or wording. Each rule can be turned off in Settings, and every
change is logged so the administrator can see it before generating.
"""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass
from typing import Any, Callable, Mapping

RULES: dict[str, str] = {
    "er_three_digits": "Write ER numbers with three digits, e.g. (ER 66) → (ER 066)",
    "space_before_bracket": "Add a missing space before '(' and remove repeated spaces",
    "titles_with_full_stop": "Write titles as 'Mr.', 'Mrs.', 'Dr.'",
    "family_capitalised": "Write '& family' as '& Family'",
    "uncap_names": "Convert names and addresses typed entirely in capitals to normal case",
    "meeting_time_format": "Write prayer meeting times as '(6:30PM)'",
}
DEFAULT_RULES = tuple(RULES)

ER_RE = re.compile(r"\(\s*E[Rr]\s*(?:No\.?)?\s*(\d+)\s*(/[^)]*)?\)")
TIME_RE = re.compile(r"\((\d{1,2}):(\d{2})\s*([AaPp][Mm])\)")
TITLE_RE = re.compile(r"\b(Mr|Mrs|Ms|Dr)\.?[ \t]*(?=[A-Z])")
SHORT_WORDS = {"NEO", "SRI", "ANN", "OFF", "THE", "AND"}

# Malayalam typed with legacy sequences shapes as dotted circles in Unicode fonts;
# display the single letter intended. Applied at render time only.
MALAYALAM_DISPLAY = {"ഇൗ": "ഈ", "എെ": "ഐ"}


def malayalam_display(text: str) -> str:
    for old, new in MALAYALAM_DISPLAY.items():
        text = text.replace(old, new)
    return text


def _er(match: re.Match) -> str:
    rest = match.group(2) or ""
    if rest:
        rest = "/" + rest[1:].strip()
    return f"(ER {int(match.group(1)):03d}{rest})"


def _uncap_segment(segment: str) -> str:
    """Re-case text typed in capitals; bracketed parts (ER numbers, group codes) are kept."""
    parts = re.split(r"(\([^)]*\))", segment)
    outside = "".join(p for p in parts if not p.startswith("("))
    letters = [ch for ch in outside if ch.isalpha() and ch.isascii()]
    if len(letters) < 4 or sum(ch.isupper() for ch in letters) / len(letters) < 0.7:
        return segment

    def word(m: re.Match) -> str:
        w = m.group(0)
        if w in ("ER",) or (len(w) <= 3 and w.upper() not in SHORT_WORDS):
            return w
        return w.capitalize()
    def fix(part: str) -> str:
        if part.startswith("("):
            return part
        text = re.sub(r"(?<![A-Za-z0-9])[A-Za-z]{2,}(?![A-Za-z])", word, part)
        text = re.sub(r"(\d)(ST|ND|RD|TH)\b", lambda m: m.group(1) + m.group(2).lower(), text)
        return re.sub(r"\bNO(?=[.:])", "No", text)
    return "".join(fix(p) for p in parts)


def apply_text(text: str, kind: str, rules: tuple[str, ...] | list[str]) -> str:
    """kind: 'people' (names, ER numbers, addresses), 'text', 'group' (group + time), 'er'."""
    if not isinstance(text, str) or not text:
        return text
    t = text
    if kind == "er":
        stripped = t.strip()
        if "er_three_digits" in rules and stripped.isdigit():
            return f"{int(stripped):03d}"
        return t
    if "er_three_digits" in rules:
        t = ER_RE.sub(_er, t)
    if "space_before_bracket" in rules:
        t = re.sub(r"(?<=[^\s(\[\n])\((?!\))", " (", t)
        t = re.sub(r"[^\S\n]{2,}", " ", t)
        t = re.sub(r" ,", ",", t)
        t = "\n".join(line.strip() for line in t.split("\n"))
    if kind == "people":
        if "titles_with_full_stop" in rules:
            t = TITLE_RE.sub(lambda m: m.group(1) + ". ", t)
        if "family_capitalised" in rules:
            t = re.sub(r"(&|\band) family\b", r"\1 Family", t)
        if "uncap_names" in rules:
            t = "\n".join(" - ".join(_uncap_segment(s) for s in line.split(" - ")) for line in t.split("\n"))
    if kind == "group" and "meeting_time_format" in rules:
        t = TIME_RE.sub(lambda m: f"({int(m.group(1))}:{m.group(2)}{m.group(3).upper()})", t)
    return t


# Field kinds per section (fields not listed are printed exactly as supplied).
FIELD_KINDS: dict[str, dict[str, str]] = {
    "lectionary": {k: "people" for k in ("first_lesson", "second_lesson", "worship_assistance",
                                          "kiss_of_peace", "offertory", "prayer")} | {"theme": "text"},
    "area_wise_prayer_meetings": {"member_name": "people", "address": "people", "member_details": "people",
                                  "er_number": "er", "prayer_group": "group"},
    "newborn_babies": {"parent_1": "people", "parent_2": "people", "er_number": "er"},
    "new_members": {"head_of_family": "people", "family_members": "people", "address": "people", "er_number": "er"},
    "secretary_desk": {"name": "people", "details": "people", "er_number": "er"},
    "birthdays": {"name": "people", "er_number": "er"},
    "marriage_anniversaries": {"names": "people", "er_number": "er"},
    "major_upcoming_events": {"event": "text", "description": "text"},
}


@dataclass(frozen=True)
class StyleChange:
    section: str
    record: int
    field: str
    before: str
    after: str


def apply_section(section: str, content: Any, rules: tuple[str, ...] | list[str]) -> tuple[Any, list[StyleChange]]:
    kinds = FIELD_KINDS.get(section)
    if not kinds or not rules or content is None:
        return content, []
    styled = copy.deepcopy(content)
    changes: list[StyleChange] = []

    def walk(records: list, prefix: str = "") -> None:
        for i, record in enumerate(records, start=1):
            if not isinstance(record, dict):
                continue
            for key, kind in kinds.items():
                value = record.get(key)
                if isinstance(value, str) and value:
                    new = apply_text(value, kind, rules)
                    if new != value:
                        record[key] = new
                        changes.append(StyleChange(section, i, prefix + key, value, new))
    if isinstance(styled, list):
        walk(styled)
    elif isinstance(styled, dict):
        for group, records in styled.items():
            if isinstance(records, list):
                walk(records, f"{group}.")
    return styled, changes
