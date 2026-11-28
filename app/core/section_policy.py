"""Dynamic newsletter section assessment and administrator decisions.

Every section in the catalogue is assessed for each issue:

* ``available`` – content found; included unless the administrator excludes it.
* ``partial``   – some subsections have content, others are missing and still
                  need a decision (e.g. Secretary's Desk with Baptisms only).
* ``missing``   – no content; the administrator must supply it or omit it.
* ``invalid``   – content exists but has blocking validation errors.
* ``omitted``   – missing content the administrator chose to leave out.
* ``excluded``  – available content the administrator chose to leave out.

Generation is blocked until nothing is ``missing``, ``partial`` or ``invalid``.
The resolved result lists only the sections (and subsections) to print, so
omitted material never produces headings, empty tables or blank pages.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

DECISIONS = ("include", "omit", "exclude")


@dataclass(frozen=True)
class SubsectionAssessment:
    subsection_id: str
    title: str
    status: str
    record_count: int
    decision_required: bool


@dataclass(frozen=True)
class SectionAssessment:
    section_id: str
    title: str
    source: str
    status: str
    record_count: int
    decision_required: bool
    reason: str | None = None
    subsections: tuple[SubsectionAssessment, ...] = ()
    sources_checked: str = ""
    optional: bool = True
    errors: tuple[str, ...] = ()

    @property
    def missing_subsections(self) -> tuple[str, ...]:
        return tuple(s.title for s in self.subsections if s.status == "missing")


@dataclass(frozen=True)
class ResolvedSection:
    section_id: str
    subsections: tuple[str, ...] = field(default_factory=tuple)


def _is_present(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, Mapping):
        return any(_is_present(item) for key, item in value.items() if not str(key).startswith("_"))
    if isinstance(value, (list, tuple, set)):
        return any(_is_present(item) for item in value)
    return True


def _record_count(value: Any) -> int:
    if not _is_present(value):
        return 0
    if isinstance(value, (list, tuple, set)):
        return sum(1 for item in value if _is_present(item))
    if isinstance(value, Mapping):
        return sum(_record_count(item) for key, item in value.items() if not str(key).startswith("_"))
    return 1


def _lookup(data: Mapping[str, Any], dotted_key: str) -> Any:
    value: Any = data
    for part in dotted_key.split("."):
        if not isinstance(value, Mapping):
            return None
        value = value.get(part)
    return value


def _subset(value: Any, keys: Sequence[str] | None) -> Any:
    """Restrict a mapping to the keys that constitute printable content."""
    if keys and isinstance(value, Mapping):
        return {k: value.get(k) for k in keys}
    return value


def assess_sections(
    catalog: Sequence[Mapping[str, Any]],
    issue_data: Mapping[str, Any],
    parish_profile: Mapping[str, Any],
    decisions: Mapping[str, str] | None = None,
    errors: Mapping[str, Sequence[str]] | None = None,
) -> list[SectionAssessment]:
    """Assess every configured section in publication order.

    ``decisions`` maps a section id (or ``"<section>/<subsection>"``) to
    ``include``, ``omit`` (leave out missing content) or ``exclude`` (leave out
    available content). ``errors`` maps a section id to blocking errors found
    while reading its sources.
    """
    decisions = decisions or {}
    errors = errors or {}
    for key, decision in decisions.items():
        if decision not in DECISIONS:
            raise ValueError(f"Invalid decision for '{key}': {decision!r}")
    result: list[SectionAssessment] = []
    for section in sorted(catalog, key=lambda item: int(item.get("order", 0))):
        section_id = str(section["id"])
        title = str(section["title"])
        source = str(section["source"])
        if source not in {"issue", "parish"}:
            raise ValueError(f"Unknown source '{source}' for section '{section_id}'.")
        source_data = issue_data if source == "issue" else parish_profile
        value = _subset(_lookup(source_data, str(section["data_key"])), section.get("content_keys"))
        decision = decisions.get(section_id)
        section_errors = tuple(errors.get(section_id, ()))
        common = dict(sources_checked=str(section.get("sources_checked", "")),
                      optional=bool(section.get("optional", True)), errors=section_errors)

        subsections: list[SubsectionAssessment] = []
        for sub in section.get("subsections", ()):
            sub_key = f"{section_id}/{sub['id']}"
            sub_value = value.get(sub["data_key"]) if isinstance(value, Mapping) else None
            sub_present = _is_present(sub_value)
            sub_decision = decisions.get(sub_key)
            if sub_decision == "include" and not sub_present:
                raise ValueError(f"Cannot include '{sub_key}': no content was found.")
            if sub_present:
                sub_status = "excluded" if sub_decision in ("exclude", "omit") else "available"
            else:
                sub_status = "omitted" if sub_decision in ("omit", "exclude") else "missing"
            subsections.append(SubsectionAssessment(
                str(sub["id"]), str(sub["title"]), sub_status, _record_count(sub_value),
                sub_status == "missing"))

        present = _is_present(value)
        if decision == "include" and not present:
            raise ValueError(f"Cannot include '{section_id}': no content was found.")
        count = _record_count(value)
        if decision in ("omit", "exclude"):
            status = "excluded" if present else "omitted"
            reason = "Excluded by administrator." if present else "Omitted by administrator."
            result.append(SectionAssessment(section_id, title, source, status, count, False, reason,
                                            tuple(subsections), **common))
            continue
        if section_errors:
            result.append(SectionAssessment(
                section_id, title, source, "invalid", count, True,
                "The source contains errors that must be corrected, or the section excluded.",
                tuple(subsections), **common))
            continue
        if not present:
            result.append(SectionAssessment(
                section_id, title, source, "missing", 0, True,
                "No information found in the uploaded sources or saved parish profile.",
                tuple(subsections), **common))
            continue
        if subsections:
            printable = [s for s in subsections if s.status == "available"]
            unresolved = [s for s in subsections if s.status == "missing"]
            if unresolved:
                result.append(SectionAssessment(
                    section_id, title, source, "partial", count, True,
                    "No information for: " + ", ".join(s.title for s in unresolved)
                    + ". Supply it or omit the subsection(s).", tuple(subsections), **common))
                continue
            if not printable:
                result.append(SectionAssessment(
                    section_id, title, source, "excluded", count, False,
                    "Every subsection was left out.", tuple(subsections), **common))
                continue
        result.append(SectionAssessment(section_id, title, source, "available", count, False, None,
                                        tuple(subsections), **common))
    return result


def unresolved_sections(assessments: Sequence[SectionAssessment]) -> list[SectionAssessment]:
    return [a for a in assessments if a.status in ("missing", "partial", "invalid")]


def resolve_sections(assessments: Sequence[SectionAssessment]) -> tuple[ResolvedSection, ...]:
    """Sections (with their printable subsections) to render, in publication order."""
    pending = unresolved_sections(assessments)
    if pending:
        raise ValueError(
            "Administrator must review these sections before generation: "
            + ", ".join(f"{a.title} ({a.status})" for a in pending))
    return tuple(
        ResolvedSection(a.section_id, tuple(s.subsection_id for s in a.subsections if s.status == "available"))
        for a in assessments if a.status == "available")


def included_section_ids(assessments: Sequence[SectionAssessment]) -> tuple[str, ...]:
    """Return only printable section ids after every missing section is reviewed."""
    return tuple(r.section_id for r in resolve_sections(assessments))
