"""The yearly office-bearer handover on 1 April.

The parish's office bearers change every year on 1 April. Newsletter Studio cannot
know who was elected, so it reminds the secretary instead:

* **Countdown.** A notice on the home page 30, 15, 5, 2 and 1 days before 1 April.
  Each step appears once; dismissing it hides it until the next step.
* **On or after 1 April.** A message each time the application opens, until the
  secretary confirms the office bearers for the new year (in the message itself,
  or with *Mark as reviewed* in Settings › Office bearers).

A confirmation counts for the coming year from 1 March, so a secretary who enters
the newly elected office bearers in March is not reminded again in April. Nothing
is changed or hidden automatically: the current office bearers stay in use.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Any, Mapping

HANDOVER_MONTH, HANDOVER_DAY = 4, 1
MILESTONES = (30, 15, 5, 2, 1)       # days before 1 April at which the countdown appears
CONFIRM_FROM_DAYS = 31               # a review from 1 March on counts for the coming year


@dataclass(frozen=True)
class Handover:
    kind: str            # "countdown" (before 1 April) or "due" (on or after it, not yet confirmed)
    date: dt.date        # the 1 April concerned
    days: int            # days left (countdown); days since (due)
    milestone: int = 0   # countdown step: 30, 15, 5, 2 or 1

    @property
    def key(self) -> str:
        """Identifies this step, so a dismissed countdown stays hidden until the next one."""
        return f"{self.date.year}-{self.milestone}" if self.kind == "countdown" else f"{self.date.year}-due"

    @property
    def term(self) -> str:
        """The parish year that starts on this 1 April, e.g. "2027–28"."""
        return f"{self.date.year}–{(self.date.year + 1) % 100:02d}"

    @property
    def headline(self) -> str:
        if self.kind == "due":
            return "The office bearers may have changed"
        if self.days == 1:
            return "Office bearers change tomorrow, 1 April"
        return f"Office bearers change on 1 April — {self.days} days to go"

    @property
    def message(self) -> str:
        when = self.date.strftime("1 April %Y")
        if self.kind == "due":
            return (f"A new parish year began on {when}. If new office bearers were elected, update them before "
                    f"the next issue: the newsletter prints the names and phone numbers in Settings › Office bearers.")
        return (f"A new parish year begins on {when}. When the new office bearers are known, update them in "
                f"Settings › Office bearers and mark them as reviewed.")


def handover_date(year: int) -> dt.date:
    return dt.date(year, HANDOVER_MONTH, HANDOVER_DAY)


def confirmed_for(profile: Mapping[str, Any], year: int) -> bool:
    """Whether the office bearers were reviewed for the parish year starting 1 April ``year``."""
    stamp = profile.get("review", {}).get("office_bearers", "")
    try:
        reviewed = dt.date.fromisoformat(str(stamp))
    except ValueError:
        return False
    return reviewed >= handover_date(year) - dt.timedelta(days=CONFIRM_FROM_DAYS)


def current_handover(profile: Mapping[str, Any], today: dt.date | None = None) -> Handover | None:
    """The notice to show today, if any."""
    today = today or dt.date.today()
    term = today.year if today >= handover_date(today.year) else today.year - 1   # the year now running
    upcoming = handover_date(term + 1)
    days = (upcoming - today).days
    if days <= MILESTONES[0]:   # the next handover is near: count down to it (unless already confirmed)
        if confirmed_for(profile, upcoming.year):
            return None
        return Handover("countdown", upcoming, days, min(m for m in MILESTONES if days <= m))
    if not confirmed_for(profile, term):
        started = handover_date(term)
        return Handover("due", started, (today - started).days)
    return None


def countdown_visible(handover: Handover | None, settings: Mapping[str, Any]) -> bool:
    """A countdown step shows until it is dismissed; the 1 April message is a dialog, not this notice."""
    return bool(handover and handover.kind == "countdown"
                and settings.get("handover_dismissed") != handover.key)


def review_line(profile: Mapping[str, Any], today: dt.date | None = None) -> str:
    """The sentence Settings › Office bearers shows about the yearly review."""
    today = today or dt.date.today()
    year = today.year if today >= handover_date(today.year) else today.year - 1
    stamp = profile.get("review", {}).get("office_bearers", "")
    try:
        reviewed = f"Last reviewed {dt.date.fromisoformat(str(stamp)):%d %b %Y}"
    except ValueError:
        reviewed = "Not reviewed yet"
    if confirmed_for(profile, year + 1):
        return f"{reviewed}  ·  confirmed for {year + 1}–{(year + 2) % 100:02d}"
    if confirmed_for(profile, year):
        return f"{reviewed}  ·  confirmed for {year}–{(year + 1) % 100:02d}  ·  they change again on 1 April {year + 1}"
    return (f"{reviewed}. Office bearers change every year on 1 April; please confirm they are current for "
            f"{year}–{(year + 1) % 100:02d}. They stay in use until you do.")
