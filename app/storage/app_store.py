"""Local application data: settings, parish profile, assets, issues and histories.

Layout inside the per-user data directory::

    settings.json          approvals, preferences, applied migrations
    parish-profile.json    persistent parish information
    theme-history.json     palettes used by successfully exported issues
    assets/                managed copies of seals, photos, QR codes, artwork, fonts
    issues/<issue_id>/     issue.json, retained source copies (optional), exports/
    work/                  temporary working files (safe to clear)
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any, Mapping

from ..core.parish_profile import ParishProfileStore, atomic_write_json

SETTINGS_VERSION = 1
ISSUE_SCHEMA_VERSION = 1


def now_iso() -> str:
    return dt.datetime.now().replace(microsecond=0).isoformat()


class AppStore:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        for sub in ("assets", "issues", "work"):
            (self.root / sub).mkdir(parents=True, exist_ok=True)
        self.profiles = ParishProfileStore(self.root / "parish-profile.json")

    # ------------------------------------------------------------------ settings
    @property
    def settings_path(self) -> Path:
        return self.root / "settings.json"

    def load_settings(self) -> dict[str, Any]:
        if self.settings_path.exists():
            data = json.loads(self.settings_path.read_text(encoding="utf-8"))
        else:
            data = {}
        data.setdefault("schema_version", SETTINGS_VERSION)
        data.setdefault("migrations_applied", [])
        data.setdefault("retain_source_files", False)
        data.setdefault("print_new_member_mobile", False)
        return data

    def save_settings(self, settings: Mapping[str, Any]) -> None:
        atomic_write_json(self.settings_path, dict(settings))

    # ------------------------------------------------------------------ profile
    def load_profile(self) -> dict[str, Any]:
        return self.profiles.load()

    def save_profile(self, profile: Mapping[str, Any]) -> None:
        self.profiles.save(profile)

    # ------------------------------------------------------------------ assets
    @property
    def assets_dir(self) -> Path:
        return self.root / "assets"

    def import_asset(self, source: str | Path, kind: str = "asset") -> str:
        """Copy a file into the managed store; return its managed name.

        The original file is only read. Identical content is stored once.
        """
        source = Path(source)
        digest = hashlib.sha256(source.read_bytes()).hexdigest()[:20]
        name = f"{kind}-{digest}{source.suffix.lower()}"
        target = self.assets_dir / name
        if not target.exists():
            temp = target.with_name("." + name + ".tmp")
            shutil.copyfile(source, temp)
            temp.replace(target)
        return name

    def store_asset_bytes(self, data: bytes, suffix: str, kind: str = "asset") -> str:
        digest = hashlib.sha256(data).hexdigest()[:20]
        name = f"{kind}-{digest}{suffix.lower()}"
        target = self.assets_dir / name
        if not target.exists():
            target.write_bytes(data)
        return name

    def asset_path(self, name: str) -> Path | None:
        if not name:
            return None
        if Path(name).name != name:
            raise ValueError(f"Asset references must be managed names, not paths: {name!r}")
        path = self.assets_dir / name
        return path if path.is_file() else None

    # ------------------------------------------------------------------ theme history
    @property
    def theme_history_path(self) -> Path:
        return self.root / "theme-history.json"

    def load_theme_history(self) -> dict[str, Any]:
        if self.theme_history_path.exists():
            return json.loads(self.theme_history_path.read_text(encoding="utf-8"))
        return {"schema_version": 1, "issues": []}

    def save_theme_history(self, history: Mapping[str, Any]) -> None:
        atomic_write_json(self.theme_history_path, dict(history))

    # ------------------------------------------------------------------ issues
    def issue_dir(self, issue_id: str) -> Path:
        if not issue_id or Path(issue_id).name != issue_id:
            raise ValueError(f"Invalid issue id {issue_id!r}")
        return self.root / "issues" / issue_id

    def load_issue(self, issue_id: str) -> dict[str, Any] | None:
        path = self.issue_dir(issue_id) / "issue.json"
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def save_issue(self, record: Mapping[str, Any]) -> None:
        data = dict(record)
        data.setdefault("schema_version", ISSUE_SCHEMA_VERSION)
        data["updated"] = now_iso()
        atomic_write_json(self.issue_dir(str(data["issue_id"])) / "issue.json", data)

    def list_issues(self) -> list[dict[str, Any]]:
        rows = []
        for path in sorted((self.root / "issues").glob("*/issue.json")):
            try:
                rows.append(json.loads(path.read_text(encoding="utf-8")))
            except (OSError, json.JSONDecodeError):
                continue
        return sorted(rows, key=lambda r: (int(r.get("year", 0)), int(r.get("quarter", 0))), reverse=True)

    # ------------------------------------------------------------------ temporary files
    @property
    def work_dir(self) -> Path:
        return self.root / "work"

    def new_work_dir(self, label: str) -> Path:
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        path = self.work_dir / f"{label}-{stamp}"
        path.mkdir(parents=True)
        return path

    def clear_work(self) -> int:
        """Delete temporary working files only. Returns the number of entries removed."""
        removed = 0
        for entry in self.work_dir.iterdir():
            if entry.is_dir():
                shutil.rmtree(entry, ignore_errors=True)
            else:
                entry.unlink(missing_ok=True)
            removed += 1
        return removed


def apply_migrations(store: AppStore, rotation_config: Mapping[str, Any]) -> list[str]:
    """Idempotent first-run / upgrade migrations. Returns the ids applied now."""
    settings = store.load_settings()
    applied_now = []
    if "seed-historical-issues-v1" not in settings["migrations_applied"]:
        history = store.load_theme_history()
        known = {row.get("issue_id") for row in history.get("issues", [])}
        for row in rotation_config.get("historical_issues", []):
            if row["issue_id"] not in known:
                history.setdefault("issues", []).append(
                    {"issue_id": row["issue_id"], "theme_id": row["theme_id"], "cycle": int(row.get("cycle", 1))})
            if store.load_issue(row["issue_id"]) is None:
                store.save_issue({
                    "issue_id": row["issue_id"], "year": row["year"], "quarter": row["quarter"],
                    "volume": row["volume"], "status": "historical",
                    "theme": {"id": row["theme_id"], "cycle": int(row.get("cycle", 1))},
                    "note": row.get("note", ""), "exports": [], "created": now_iso(),
                })
        store.save_theme_history(history)
        settings["migrations_applied"].append("seed-historical-issues-v1")
        applied_now.append("seed-historical-issues-v1")
    if applied_now:
        store.save_settings(settings)
    return applied_now
