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
            return "The Vicar and office bearers may have changed"
        if self.days == 1:
            return "New parish year tomorrow, 1 April: Vicar and office bearers"
        return f"Vicar and office bearers: new parish year on 1 April — {self.days} days to go"

    @property
    def message(self) -> str:
        when = self.date.strftime("1 April %Y")
        if self.kind == "due":
            return (f"A new parish year began on {when}. Please confirm the Vicar and the office bearers before the "
                    f"next issue: the newsletter prints their names and phone numbers, and the Vicar's photo and "
                    f"signature.")
        return (f"A new parish year begins on {when}. If the Vicar or the office bearers change, update them in "
                f"Settings (the office bearers can be imported from an Excel sheet) and mark them as reviewed.")


def handover_date(year: int) -> dt.date:
    return dt.date(year, HANDOVER_MONTH, HANDOVER_DAY)


HANDOVER_CATEGORIES = ("office_bearers", "vicar_assets")  # both are confirmed each 1 April


def confirmed_for(profile: Mapping[str, Any], year: int, category: str | None = None) -> bool:
    """Whether the office bearers and the Vicar (or just ``category``) were confirmed for the year from 1 April ``year``."""
    if category is None:
        return all(confirmed_for(profile, year, c) for c in HANDOVER_CATEGORIES)
    if category == "vicar_assets" and vicar_change(profile):
        return False
    stamp = profile.get("review", {}).get(category, "")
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


def vicar_name(profile: Mapping[str, Any]) -> str:
    """The Vicar's name: as entered on the Vicar page, otherwise the office bearer whose role starts with Vicar."""
    name = str(profile.get("publication_assets", {}).get("vicar_name", "")).strip()
    if name:
        return name
    for row in profile.get("leadership", {}).get("office_bearers", []):
        if str(row.get("role", "")).strip().lower().startswith("vicar"):
            return str(row.get("name", "")).strip()
    return ""


def vicar_change(profile: Mapping[str, Any]) -> dict:
    """A new Vicar announced but not yet entered: {"since", "name", "photo", "signature"} of the previous one."""
    change = profile.get("vicar_change") or {}
    return dict(change) if isinstance(change, Mapping) and change.get("since") else {}


def start_vicar_change(profile: Mapping[str, Any], today: dt.date) -> dict[str, Any]:
    """Record that the Vicar has changed. The previous photo and signature stay, flagged, until replaced."""
    import copy
    updated = copy.deepcopy(dict(profile))
    assets = updated.get("publication_assets", {})
    updated["vicar_change"] = {"since": today.isoformat(), "name": vicar_name(updated),
                               "photo": assets.get("vicar_photo", ""), "signature": assets.get("vicar_signature", "")}
    return updated


def vicar_change_problems(profile: Mapping[str, Any]) -> list[str]:
    """What is still the previous Vicar's while a change is pending (blocks generating the PDF)."""
    change = vicar_change(profile)
    if not change:
        return []
    assets = profile.get("publication_assets", {})
    problems = []
    if change.get("photo") and assets.get("vicar_photo") == change["photo"]:
        problems.append("the photograph")
    if change.get("signature") and assets.get("vicar_signature") == change["signature"]:
        problems.append("the signature")
    if change.get("name") and vicar_name(profile) == change["name"]:
        problems.append("the name")
    return problems


def finish_vicar_change(profile: Mapping[str, Any]) -> dict[str, Any]:
    import copy
    updated = copy.deepcopy(dict(profile))
    updated.pop("vicar_change", None)
    return updated


def countdown_visible(handover: Handover | None, settings: Mapping[str, Any]) -> bool:
    """A countdown step shows until it is dismissed; the 1 April message is a dialog, not this notice."""
    return bool(handover and handover.kind == "countdown"
                and settings.get("handover_dismissed") != handover.key)


def review_line(profile: Mapping[str, Any], today: dt.date | None = None, category: str = "office_bearers") -> str:
    """The sentence Settings shows about the yearly review of the office bearers or the Vicar."""
    today = today or dt.date.today()
    year = today.year if today >= handover_date(today.year) else today.year - 1
    if category == "vicar_assets" and vicar_change(profile):
        missing = vicar_change_problems(profile)
        still = (" Still the previous Vicar's: " + ", ".join(missing) + ".") if missing else ""
        return ("A new Vicar: enter their name, photograph and signature below, then mark as reviewed. Until then "
                "the newsletter cannot be generated." + still)
    stamp = profile.get("review", {}).get(category, "")
    try:
        reviewed = f"Last reviewed {dt.date.fromisoformat(str(stamp)):%d %b %Y}"
    except ValueError:
        reviewed = "Not reviewed yet"
    if confirmed_for(profile, year + 1, category):
        return f"{reviewed}  ·  confirmed for {year + 1}–{(year + 2) % 100:02d}"
    if confirmed_for(profile, year, category):
        return f"{reviewed}  ·  confirmed for {year}–{(year + 1) % 100:02d}  ·  next check on 1 April {year + 1}"
    who = "The Vicar is" if category == "vicar_assets" else "Office bearers are"
    return (f"{reviewed}. {who} confirmed every year on 1 April; please confirm for "
            f"{year}–{(year + 1) % 100:02d}. Everything stays in use until you do.")
