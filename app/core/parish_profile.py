"""Versioned, local parish profile storage and first-run onboarding checks."""
from __future__ import annotations
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Mapping

PROFILE_SCHEMA_VERSION = 1

def empty_profile() -> dict[str, Any]:
    return {
        "schema_version": PROFILE_SCHEMA_VERSION,
        "setup_complete": False,
        "identity": {
            "church_name": "",
            "publication_title": "Stephanian Koinonia",
            "church_seal_asset": "",
            "logo_asset": "",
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
            "upi_id": "", "bank_name": "", "account_name": "", "ifsc": "",
            "qr_asset": "", "last_confirmed": "",
        },
        "directory_app": {
            "member_login_url": "", "instructions": "", "qr_asset": "", "store_links": [],
        },
        "publication_assets": {
            "vicar_photo": "", "vicar_signature": "", "background_artwork": "",
        },
    }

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
        version = profile.get("schema_version")
        if version != PROFILE_SCHEMA_VERSION:
            raise ValueError(f"Unsupported parish profile version {version!r}.")
        return profile

    def save(self, profile: Mapping[str, Any]) -> None:
        candidate = dict(profile)
        candidate["schema_version"] = PROFILE_SCHEMA_VERSION
        if not isinstance(candidate.get("identity"), dict) or not isinstance(candidate.get("contacts"), dict):
            raise ValueError("Profile must contain identity and contacts objects.")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary_name = tempfile.mkstemp(
            prefix=f".{self.path.name}.", suffix=".tmp", dir=str(self.path.parent)
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(candidate, handle, ensure_ascii=False, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary_name, self.path)
        except Exception:
            try:
                os.unlink(temporary_name)
            except OSError:
                pass
            raise
