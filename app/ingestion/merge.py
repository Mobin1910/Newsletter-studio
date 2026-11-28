"""Combine section content from several sources without silently choosing.

A section may come from the workbook and from supporting documents. When only
one source has content, it is used. When several sources agree, the first is
used and all are recorded. When they disagree, a ``Conflict`` lists every
candidate with its file, and the section stays unresolved until the
administrator picks a source (or, for lists of records, chooses to combine
them). Original source content is kept for audit.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

from ..core.section_policy import _is_present


@dataclass
class SourceContribution:
    source_id: str          # stable id, e.g. "workbook" or "doc-2"
    label: str              # file name shown to the administrator
    kind: str               # workbook | docx | pdf | xlsx | manual
    sections: dict[str, Any] = field(default_factory=dict)


@dataclass
class Candidate:
    source_id: str
    label: str
    content: Any
    summary: str


@dataclass
class Conflict:
    section: str
    candidates: list[Candidate]
    can_combine: bool


@dataclass
class MergeResult:
    sections: dict[str, Any] = field(default_factory=dict)
    provenance: dict[str, list[str]] = field(default_factory=dict)
    conflicts: list[Conflict] = field(default_factory=list)


def _strip_meta(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {k: _strip_meta(v) for k, v in value.items() if not str(k).startswith("_")}
    if isinstance(value, list):
        return [_strip_meta(v) for v in value]
    if isinstance(value, str):
        return " ".join(value.split()).casefold()
    return value


def summarise(content: Any) -> str:
    if isinstance(content, list):
        return f"{len([c for c in content if _is_present(c)])} record(s)"
    if isinstance(content, Mapping):
        if "paragraphs" in content:
            words = sum(len(p.split()) for p in content.get("paragraphs", []))
            return f"{len(content.get('paragraphs', []))} paragraph(s), {words} words"
        parts = [f"{k.replace('_', ' ')}: {len(v)}" for k, v in content.items() if isinstance(v, list) and v]
        return ", ".join(parts) or "details"
    return str(content)[:80]


def _combine(contents: Sequence[Any]) -> Any:
    if all(isinstance(c, list) for c in contents):
        out, seen = [], []
        for c in contents:
            for record in c:
                key = _strip_meta(record)
                if key not in seen:
                    seen.append(key)
                    out.append(record)
        return out
    if all(isinstance(c, Mapping) and "paragraphs" not in c for c in contents):
        groups: dict[str, Any] = {}
        for c in contents:
            for k, v in c.items():
                groups[k] = _combine([groups[k], v]) if k in groups else copy.deepcopy(v)
        return groups
    raise ValueError("These contents cannot be combined; choose one source.")


def merge_sources(contributions: Sequence[SourceContribution],
                  resolutions: Mapping[str, str] | None = None) -> MergeResult:
    """``resolutions`` maps section id to a chosen ``source_id`` or ``"combine"``."""
    resolutions = resolutions or {}
    result = MergeResult()
    sections = list(dict.fromkeys(s for c in contributions for s in c.sections))
    for section in sections:
        candidates = [Candidate(c.source_id, c.label, c.sections[section], summarise(c.sections[section]))
                      for c in contributions if section in c.sections and _is_present(c.sections[section])]
        if not candidates:
            continue
        distinct: list[Candidate] = []
        for cand in candidates:
            if all(_strip_meta(cand.content) != _strip_meta(d.content) for d in distinct):
                distinct.append(cand)
        result.provenance[section] = [c.source_id for c in candidates]
        if len(distinct) == 1:
            result.sections[section] = copy.deepcopy(distinct[0].content)
            continue
        choice = resolutions.get(section)
        can_combine = not (isinstance(distinct[0].content, Mapping) and "paragraphs" in distinct[0].content)
        if choice == "combine" and can_combine:
            result.sections[section] = _combine([d.content for d in distinct])
        elif choice and any(d.source_id == choice for d in distinct):
            chosen = next(d for d in distinct if d.source_id == choice)
            result.sections[section] = copy.deepcopy(chosen.content)
            result.provenance[section] = [choice]
        else:
            result.conflicts.append(Conflict(section, distinct, can_combine))
    return result
