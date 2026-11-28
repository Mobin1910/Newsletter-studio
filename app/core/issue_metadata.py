"""Quarter and volume metadata helpers."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping, Any

QUARTER_MONTHS = {
    1: ("January", "February", "March"),
    2: ("April", "May", "June"),
    3: ("July", "August", "September"),
    4: ("October", "November", "December"),
}


@dataclass(frozen=True)
class IssueMetadata:
    year: int
    quarter: int
    volume: int

    def __post_init__(self) -> None:
        if not 1 <= self.quarter <= 4:
            raise ValueError("Quarter must be between 1 and 4.")
        if not 1900 <= self.year <= 9999:
            raise ValueError("Year must be a four-digit year.")
        if self.volume < 1:
            raise ValueError("Volume must be a positive integer.")

    @property
    def months(self) -> tuple[str, str, str]:
        return QUARTER_MONTHS[self.quarter]

    @property
    def issue_id(self) -> str:
        return f"{self.year}-Q{self.quarter}"

    @property
    def period_long(self) -> str:
        """e.g. "October – December 2026" (used in headings such as Major Upcoming Events)."""
        return f"{self.months[0]} – {self.months[-1]} {self.year}"

    @property
    def cover_period(self) -> str:
        """Cover wording of the existing Koinonia design, e.g. "Oct - Dec Quarter, 2026"."""
        return f"{self.months[0][:3]} - {self.months[-1][:3]} Quarter, {self.year}"

    @property
    def cover_volume(self) -> str:
        """Cover wording of the existing Koinonia design, e.g. "Vol. 63"."""
        return f"Vol. {self.volume}"

    @property
    def file_stem(self) -> str:
        return f"Stephanian_Koinonia_{self.year}_Q{self.quarter}_Vol{self.volume}"


def suggest_volume(history: Iterable[Mapping[str, Any]], year: int, quarter: int) -> int | None:
    """Suggest the volume for (year, quarter) from recorded issues.

    An issue already in history keeps its volume (regeneration never increments it).
    Otherwise the suggestion is the nearest earlier recorded issue's volume + 1.
    Volumes count published issues, not calendar quarters (Apr-Jun 2026 was Vol. 62
    and Oct-Dec 2026 Vol. 63), so the administrator can always override it.
    Returns None when there is no earlier issue to suggest from.
    """
    rows = [r for r in history if r.get("volume") and r.get("year") and r.get("quarter")]
    for row in rows:
        if int(row["year"]) == year and int(row["quarter"]) == quarter:
            return int(row["volume"])
    target = year * 4 + quarter
    earlier = [r for r in rows if int(r["year"]) * 4 + int(r["quarter"]) < target]
    if not earlier:
        return None
    latest = max(earlier, key=lambda r: int(r["year"]) * 4 + int(r["quarter"]))
    return int(latest["volume"]) + 1
