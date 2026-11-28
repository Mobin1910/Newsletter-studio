"""Dynamic newsletter section assessment and administrator decisions."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

@dataclass(frozen=True)
class SectionAssessment:
    section_id: str
    title: str
    source: str
    status: str  # available | missing | omitted
    record_count: int
    decision_required: bool
    reason: str | None = None

def _is_present(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, Mapping):
        return any(_is_present(item) for item in value.values())
    if isinstance(value, (list, tuple, set)):
        return any(_is_present(item) for item in value)
    return True

def _record_count(value: Any) -> int:
    if not _is_present(value):
        return 0
    if isinstance(value, (list, tuple, set)):
        return sum(1 for item in value if _is_present(item))
    if isinstance(value, Mapping):
        return sum(_record_count(item) for item in value.values())
    return 1

def assess_sections(
    catalog: Sequence[Mapping[str, Any]],
    issue_data: Mapping[str, Any],
    parish_profile: Mapping[str, Any],
    decisions: Mapping[str, str] | None = None,
) -> list[SectionAssessment]:
    """Assess every configured section in publication order.

    Missing sections require an explicit administrator decision to omit.
    Available sections are included by default but can also be excluded.
    """
    decisions = decisions or {}
    result: list[SectionAssessment] = []
    for section in sorted(catalog, key=lambda item: int(item.get("order", 0))):
        section_id = str(section["id"])
        title = str(section["title"])
        source = str(section["source"])
        if source not in {"issue", "parish"}:
            raise ValueError(f"Unknown source '{source}' for section '{section_id}'.")
        key = str(section["data_key"])
        source_data = issue_data if source == "issue" else parish_profile
        value = source_data.get(key)
        present = _is_present(value)
        decision = decisions.get(section_id)
        if decision not in (None, "include", "omit"):
            raise ValueError(f"Invalid decision for '{section_id}': {decision!r}")
        if decision == "include" and not present:
            raise ValueError(f"Cannot include '{section_id}': no content was found.")
        if decision == "omit":
            status, required, reason = "omitted", False, "Omitted by administrator."
        elif present:
            status, required, reason = "available", False, None
        else:
            status, required = "missing", True
            reason = "No information found in the uploaded sources or saved parish profile."
        result.append(SectionAssessment(
            section_id, title, source, status, _record_count(value), required, reason
        ))
    return result

def included_section_ids(assessments: Sequence[SectionAssessment]) -> tuple[str, ...]:
    """Return only available sections after every missing section is reviewed."""
    unresolved = [item.section_id for item in assessments if item.status == "missing"]
    if unresolved:
        raise ValueError(
            "Administrator must review or omit missing sections before generation: "
            + ", ".join(unresolved)
        )
    return tuple(item.section_id for item in assessments if item.status == "available")
