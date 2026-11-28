"""Quarter and volume metadata helpers."""
from __future__ import annotations
from dataclasses import dataclass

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
        if self.year < 1900:
            raise ValueError("Year must be 1900 or later.")
        if self.volume < 1:
            raise ValueError("Volume must be a positive integer.")

    @property
    def months(self) -> tuple[str, str, str]:
        return QUARTER_MONTHS[self.quarter]

    @property
    def issue_id(self) -> str:
        return f"{self.year}-Q{self.quarter}"

    @property
    def cover_period(self) -> str:
        return f"{self.months[0]} – {self.months[-1]} {self.year}"

    @property
    def cover_volume(self) -> str:
        return f"VOL. {self.volume}"
