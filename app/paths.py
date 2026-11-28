"""Locations of bundled resources and per-user application data.

Bundled resources (config, open-licence fonts, sample files) live next to the
code, or inside the PyInstaller bundle when frozen. Parish data lives in the
operating system's per-user data directory and never inside the install folder.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from .version import APP_SHORT_NAME


def resource_root() -> Path:
    """Directory holding `config/`, `assets/` and `samples/`."""
    frozen = getattr(sys, "_MEIPASS", None)
    if frozen:
        return Path(frozen)
    return Path(__file__).resolve().parent.parent


def config_dir() -> Path:
    return resource_root() / "config"


def assets_dir() -> Path:
    return resource_root() / "assets"


def user_data_dir() -> Path:
    """Per-user data directory. `KOINONIA_DATA_DIR` overrides it (tests, portable use)."""
    override = os.environ.get("KOINONIA_DATA_DIR")
    if override:
        return Path(override)
    if sys.platform.startswith("win"):
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / APP_SHORT_NAME
