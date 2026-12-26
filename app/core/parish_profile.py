"""Versioned, local parish profile storage, onboarding checks and review reminders.

The profile is persistent parish information carried from issue to issue:
identity, addresses and contacts, office bearers, organisations, prayer groups,
fellowships, payment details, Parish Directory App details and reusable assets.
Asset fields hold *managed* file names inside the application's asset store,
never paths to arbitrary locations on the user's computer.
"""
from __future__ import annotations

import copy
import datetime as dt
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Mapping

PROFILE_SCHEMA_VERSION = 2

# Column definitions shared by Settings editors, onboarding and the renderer.
LIST_FIELDS: dict[str, tuple[tuple[str, str], ...]] = {
    "office_bearers": (("role", "Role"), ("name", "Name"), ("email", "Email"), ("phones", "Phone number(s)"),
                       ("tenure_start", "Tenure start"), ("tenure_end", "Tenure end"),
                       ("last_reviewed", "Last reviewed")),
    "organisations": (("name", "Organisation"), ("coordinator", "Coordinator"), ("phone", "Phone"),
                      ("notes", "Notes"), ("last_reviewed", "Last reviewed")),
    "prayer_groups": (("name", "Prayer group"), ("contact", "Contact person"), ("er_number", "ER number"),
                      ("phone", "Phone"), ("notes", "Notes"), ("last_reviewed", "Last reviewed")),
    "fellowships": (("name", "Fellowship"), ("coordinator", "Coordinator"), ("phone", "Phone"),
                    ("meeting", "Meeting information"), ("last_reviewed", "Last reviewed")),
}

# How long information is trusted before Settings asks the administrator to review it.
# None = retain until changed. Nothing is ever deleted or hidden automatically.
REVIEW_POLICY_MONTHS: dict[str, int | None] = {
    "identity": None, "contacts": None, "publication_assets": None,
    "office_bearers": 12, "organisations": 12, "prayer_groups": 12, "fellowships": 12,
    "payments": 6, "directory_app": 12, "vicar_assets": 12,
}

REVIEW_LABELS = {
    "office_bearers": "Office bearers", "organisations": "Organisations", "prayer_groups": "Prayer groups",
    "fellowships": "Fellowships", "payments": "UPI and bank details",
    "directory_app": "Parish Directory App", "vicar_assets": "Vicar's photo and signature",
}


def empty_profile() -> dict[str, Any]:
    return {
        "schema_version": PROFILE_SCHEMA_VERSION,
        "setup_complete": False,
        "identity": {
            "church_name": "",
            "short_name": "",
            "publication_title": "Stephanian Koinonia",
            "seal_ring_top": "",
            "seal_ring_bottom": "",
            "church_seal_asset": "",
            "logo_asset": "",
            "fixed_details": "",
        },
        "contacts": {
            "church_address": "",
            "parsonage_address": "",
            "phone_numbers": [],
            "official_email": "",
            "website": "",
        },
        "leadership": {"office_bearers": [], "last_reviewed": ""},
        "organisations": [],
        "prayer_groups": [],
        "fellowships": [],
        "payments": {
            "intro_text": "", "upi_id": "", "bank_name": "", "branch": "", "account_name": "",
            "account_number": "", "ifsc": "", "qr_asset": "", "last_confirmed": "",
        },
        "directory_app": {
            "app_name": "", "member_login_url": "", "instructions": "", "panel_asset": "",
            "qr_assets": [], "store_links": [],
        },
        "publication_assets": {
            "vicar_name": "", "vicar_photo": "", "vicar_signature": "", "background_artwork": "",
            "background_placement": "cover",
        },
        "review": {},
    }


def _merge_defaults(defaults: dict[str, Any], data: Mapping[str, Any]) -> dict[str, Any]:
    merged = copy.deepcopy(defaults)
    for key, value in data.items():
        if isinstance(value, Mapping) and isinstance(merged.get(key), dict):
            merged[key] = _merge_defaults(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def migrate_profile(profile: Mapping[str, Any]) -> dict[str, Any]:
    """Upgrade an older profile in memory. Unknown keys are preserved."""
    version = profile.get("schema_version")
    if version == PROFILE_SCHEMA_VERSION:
        return _merge_defaults(empty_profile(), profile)
    if version == 1:
        upgraded = _merge_defaults(empty_profile(), {k: v for k, v in profile.items() if k != "schema_version"})
        old_app = profile.get("directory_app", {})
        if old_app.get("qr_asset"):
            upgraded["directory_app"]["qr_assets"] = [{"label": "", "asset": old_app["qr_asset"]}]
        upgraded["directory_app"].pop("qr_asset", None)
        upgraded["schema_version"] = PROFILE_SCHEMA_VERSION
        return upgraded
    raise ValueError(f"Unsupported parish profile version {version!r}.")


def onboarding_missing_fields(profile: Mapping[str, Any]) -> list[str]:
    identity = profile.get("identity", {})
    contacts = profile.get("contacts", {})
    missing: list[str] = []
    required = [
        (identity, "church_name", "Church name"),
        (identity, "publication_title", "Newsletter title"),
        (identity, "church_seal_asset", "Church seal"),
        (contacts, "church_address", "Church address"),
    ]
    for section, key, label in required:
        if not str(section.get(key, "")).strip():
            missing.append(label)
    has_phone = any(str(value).strip() for value in contacts.get("phone_numbers", []))
    has_email = bool(str(contacts.get("official_email", "")).strip())
    if not (has_phone or has_email):
        missing.append("At least one official phone number or email address")
    return missing


def complete_onboarding(profile: Mapping[str, Any], today: dt.date | None = None) -> dict[str, Any]:
    """Mark first-run setup complete once required details exist; stamp review dates."""
    missing = onboarding_missing_fields(profile)
    if missing:
        raise ValueError("Parish setup is incomplete: " + "; ".join(missing))
    done = copy.deepcopy(dict(profile))
    stamp = (today or dt.date.today()).isoformat()
    for key in REVIEW_LABELS:
        done.setdefault("review", {}).setdefault(key, stamp)
    done["setup_complete"] = True
    return done


def mark_reviewed(profile: Mapping[str, Any], category: str, today: dt.date | None = None) -> dict[str, Any]:
    if category not in REVIEW_POLICY_MONTHS:
        raise ValueError(f"Unknown profile category '{category}'.")
    updated = copy.deepcopy(dict(profile))
    updated.setdefault("review", {})[category] = (today or dt.date.today()).isoformat()
    return updated


def _add_months(day: dt.date, months: int) -> dt.date:
    month = day.month - 1 + months
    year = day.year + month // 12
    month = month % 12 + 1
    return dt.date(year, month, min(day.day, 28))


def review_reminders(profile: Mapping[str, Any], today: dt.date | None = None) -> list[str]:
    """Categories due for review. Information stays in use; this is only a reminder."""
    today = today or dt.date.today()
    reminders = []
    for category, months in REVIEW_POLICY_MONTHS.items():
        if months is None or category not in REVIEW_LABELS:
            continue
        stamp = profile.get("review", {}).get(category, "")
        if category in ("office_bearers", "vicar_assets"):  # these follow 1 April, not a rolling year
            from .handover import confirmed_for, current_handover, vicar_change
            due = current_handover(profile, today)
            if category == "vicar_assets" and vicar_change(profile):
                reminders.append("The Vicar: a new Vicar's name, photograph and signature are needed.")
            elif due and due.kind == "due" and not confirmed_for(profile, due.date.year, category):
                reminders.append(f"{REVIEW_LABELS[category]}: a new parish year began on {due.date:%d %B %Y}; "
                                 "please confirm they are current.")
        else:
            try:
                reviewed = dt.date.fromisoformat(stamp)
            except (TypeError, ValueError):
                reminders.append(f"{REVIEW_LABELS[category]}: not yet reviewed.")
                continue
            if _add_months(reviewed, months) <= today:
                reminders.append(f"{REVIEW_LABELS[category]}: last reviewed {stamp}; please confirm they are current.")
        for row in (profile.get("leadership", {}).get("office_bearers", []) if category == "office_bearers" else []):
            end = str(row.get("tenure_end", "")).strip()
            try:
                if end and dt.date.fromisoformat(end) < today:
                    reminders.append(f"Office bearer '{row.get('role', '')}': tenure ended {end}.")
            except ValueError:
                pass
    return reminders


class ParishProfileStore:
    """Read/write JSON atomically at an OS-specific path supplied by the app."""

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def load(self) -> dict[str, Any]:
        if not self.path.exists():
            return empty_profile()
        try:
            profile = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Could not read parish profile: {exc}") from exc
        if not isinstance(profile, dict):
            raise ValueError("Parish profile must be a JSON object.")
        return migrate_profile(profile)

    def save(self, profile: Mapping[str, Any]) -> None:
        candidate = dict(profile)
        candidate["schema_version"] = PROFILE_SCHEMA_VERSION
        if not isinstance(candidate.get("identity"), dict) or not isinstance(candidate.get("contacts"), dict):
            raise ValueError("Profile must contain identity and contacts objects.")
        atomic_write_json(self.path, candidate)


def atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, path)
    except Exception:
        try:
            os.unlink(temporary_name)
        except OSError:
            pass
        raise
