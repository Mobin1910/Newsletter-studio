"""Password-protected backup and restore of local application data.

The backup is a ZIP of the data directory (profile, assets, settings, theme and
issue history, structured issue data), encrypted with AES-256-GCM. The key is
derived from the password with scrypt (``cryptography`` library; no custom
cryptography). Temporary working files are never included. Exported PDFs are
included only when requested.

The backup contains sensitive parish information. It is written only where the
administrator chooses and is never uploaded anywhere.
"""
from __future__ import annotations

import datetime as dt
import io
import json
import os
import shutil
import zipfile
from pathlib import Path

from ..version import APP_VERSION

MAGIC = b"KOINONIA-BACKUP\x01"
MIN_PASSWORD_LENGTH = 8
BACKUP_SUFFIX = ".kbackup"


class BackupError(Exception):
    pass


def _crypto():
    """Imported only when a backup is made or restored, so it can never stop the app starting."""
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    return InvalidTag, AESGCM, Scrypt


def _key(password: str, salt: bytes) -> bytes:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise BackupError(f"Use a password of at least {MIN_PASSWORD_LENGTH} characters.")
    _invalid, _aesgcm, Scrypt = _crypto()
    return Scrypt(salt=salt, length=32, n=2 ** 15, r=8, p=1).derive(password.encode("utf-8"))


def _included(rel: Path, include_exports: bool) -> bool:
    parts = rel.parts
    if not parts or parts[0] == "work" or parts[-1].startswith("."):
        return False
    if len(parts) >= 3 and parts[0] == "issues" and parts[2] == "exports" and not include_exports:
        return False
    return True


def create_backup(data_dir: Path, destination: Path, password: str, include_exports: bool = False) -> Path:
    data_dir, destination = Path(data_dir), Path(destination)
    if destination.suffix != BACKUP_SUFFIX:
        destination = destination.with_suffix(BACKUP_SUFFIX)
    buffer = io.BytesIO()
    files = 0
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("backup-manifest.json", json.dumps({
            "format": 1, "app_version": APP_VERSION, "created": dt.datetime.now().isoformat(timespec="seconds"),
            "include_exports": include_exports}))
        for path in sorted(data_dir.rglob("*")):
            rel = path.relative_to(data_dir)
            if path.is_file() and _included(rel, include_exports):
                archive.write(path, rel.as_posix())
                files += 1
    salt, nonce = os.urandom(16), os.urandom(12)
    _invalid, AESGCM, _scrypt = _crypto()
    ciphertext = AESGCM(_key(password, salt)).encrypt(nonce, buffer.getvalue(), MAGIC)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp = destination.with_name(destination.name + ".tmp")
    temp.write_bytes(MAGIC + salt + nonce + ciphertext)
    temp.replace(destination)
    return destination


def read_backup(backup_file: Path, password: str) -> zipfile.ZipFile:
    blob = Path(backup_file).read_bytes()
    if not blob.startswith(MAGIC):
        raise BackupError("This file is not a Stephanian Koinonia backup.")
    salt = blob[len(MAGIC):len(MAGIC) + 16]
    nonce = blob[len(MAGIC) + 16:len(MAGIC) + 28]
    InvalidTag, AESGCM, _scrypt = _crypto()
    try:
        plain = AESGCM(_key(password, salt)).decrypt(nonce, blob[len(MAGIC) + 28:], MAGIC)
    except InvalidTag as exc:
        raise BackupError("Wrong password, or the backup file is damaged.") from exc
    archive = zipfile.ZipFile(io.BytesIO(plain))
    if "backup-manifest.json" not in archive.namelist():
        raise BackupError("Backup manifest missing.")
    return archive


def restore_backup(backup_file: Path, password: str, data_dir: Path) -> Path | None:
    """Replace the data directory with the backup contents.

    The current data directory is kept alongside as ``<name>.before-restore-<time>``
    so nothing is lost. Returns that folder (None if there was no data).
    """
    data_dir = Path(data_dir)
    archive = read_backup(backup_file, password)
    staging = data_dir.with_name(data_dir.name + ".restoring")
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    for member in archive.namelist():
        target = (staging / member).resolve()
        if staging.resolve() not in target.parents and target != staging.resolve():
            raise BackupError(f"Unsafe path in backup: {member}")
    archive.extractall(staging)
    (staging / "backup-manifest.json").unlink()
    for sub in ("assets", "issues", "work"):
        (staging / sub).mkdir(exist_ok=True)
    previous = None
    if data_dir.exists():
        previous = data_dir.with_name(f"{data_dir.name}.before-restore-{dt.datetime.now():%Y%m%d-%H%M%S}")
        data_dir.rename(previous)
    staging.rename(data_dir)
    return previous


# ---------------------------------------------------------------------------- parish setup file
# The parish's details for a new computer: the profile (church, addresses, office bearers,
# groups, giving), settings, palette history, church images and the latest published issue
# (so the next issue continues its volume number and palette). Encrypted like a backup.
SETUP_MAGIC = b"KOINONIA-PARISH\x01"
SETUP_SUFFIX = ".kparish"
SETUP_FILES = ("parish-profile.json", "settings.json", "theme-history.json")


def _encrypt(payload: bytes, password: str, magic: bytes) -> bytes:
    salt, nonce = os.urandom(16), os.urandom(12)
    _invalid, AESGCM, _scrypt = _crypto()
    return magic + salt + nonce + AESGCM(_key(password, salt)).encrypt(nonce, payload, magic)


def _decrypt(blob: bytes, password: str, magic: bytes, what: str) -> bytes:
    if not blob.startswith(magic):
        raise BackupError(f"This file is not a Stephanian Koinonia {what}.")
    salt = blob[len(magic):len(magic) + 16]
    nonce = blob[len(magic) + 16:len(magic) + 28]
    InvalidTag, AESGCM, _scrypt = _crypto()
    try:
        return AESGCM(_key(password, salt)).decrypt(nonce, blob[len(magic) + 28:], magic)
    except InvalidTag as exc:
        raise BackupError(f"Wrong password, or the {what} is damaged.") from exc


def create_parish_setup(data_dir: Path, destination: Path, password: str, issue_ids: list[str],
                        summary: dict | None = None) -> Path:
    """Write the parish setup file. ``issue_ids``: the issues to carry (normally the latest published one)."""
    data_dir, destination = Path(data_dir), Path(destination)
    if destination.suffix != SETUP_SUFFIX:
        destination = destination.with_suffix(SETUP_SUFFIX)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("parish-setup.json", json.dumps({
            "format": 1, "app_version": APP_VERSION, "created": dt.datetime.now().isoformat(timespec="seconds"),
            "issues": list(issue_ids), **(summary or {})}))
        for name in SETUP_FILES:
            if (data_dir / name).is_file():
                archive.write(data_dir / name, name)
        for folder in ["assets"] + [f"issues/{i}" for i in issue_ids]:
            for path in sorted((data_dir / folder).rglob("*")):
                rel = path.relative_to(data_dir)
                if path.is_file() and not rel.parts[-1].startswith("."):
                    archive.write(path, rel.as_posix())
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp = destination.with_name(destination.name + ".tmp")
    temp.write_bytes(_encrypt(buffer.getvalue(), password, SETUP_MAGIC))
    temp.replace(destination)
    return destination


def read_parish_setup(setup_file: Path, password: str) -> tuple[zipfile.ZipFile, dict]:
    plain = _decrypt(Path(setup_file).read_bytes(), password, SETUP_MAGIC, "parish setup file")
    archive = zipfile.ZipFile(io.BytesIO(plain))
    if "parish-setup.json" not in archive.namelist() or "parish-profile.json" not in archive.namelist():
        raise BackupError("The parish setup file is incomplete.")
    return archive, json.loads(archive.read("parish-setup.json"))


def install_parish_setup(setup_file: Path, password: str, data_dir: Path) -> tuple[dict, Path | None]:
    """Replace this computer's data with the setup file's; the previous data is kept beside it."""
    data_dir = Path(data_dir)
    archive, manifest = read_parish_setup(setup_file, password)
    staging = data_dir.with_name(data_dir.name + ".installing")
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    for member in archive.namelist():
        target = (staging / member).resolve()
        if staging.resolve() not in target.parents:
            raise BackupError(f"Unsafe path in the parish setup file: {member}")
    archive.extractall(staging)
    (staging / "parish-setup.json").unlink()
    for sub in ("assets", "issues", "work"):
        (staging / sub).mkdir(exist_ok=True)
    previous = None
    if data_dir.exists():
        previous = data_dir.with_name(f"{data_dir.name}.before-setup-{dt.datetime.now():%Y%m%d-%H%M%S}")
        data_dir.rename(previous)
    staging.rename(data_dir)
    return manifest, previous


def find_parish_setup_files(home: Path | None = None) -> list[Path]:
    """Setup files in the usual places a secretary saves a download (newest first). Nothing is opened."""
    home = Path(home) if home else Path.home()
    found = []
    for folder in ("Downloads", "Desktop", "Documents"):
        try:
            found += [p for p in (home / folder).glob(f"*{SETUP_SUFFIX}") if p.is_file()]
        except OSError:
            continue
    return sorted(found, key=lambda p: p.stat().st_mtime, reverse=True)
