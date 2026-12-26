"""First run on a new computer: start from the parish setup file, or set the parish up by hand.

The setup file (``.kparish``) is made on the computer that produced the last issue
(Settings › Backup and restore › *Create parish setup file*). It carries the church's
details, office bearers, groups, giving details, church images and the latest
published issue, encrypted with a password the two people agree on.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QFileDialog, QFrame, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QVBoxLayout)

from ..storage.backup import SETUP_SUFFIX, BackupError, find_parish_setup_files
from .common import show_error
from .icons import icon
from .theme import T

FILTER = f"Parish setup file (*{SETUP_SUFFIX})"


class WelcomeDialog(QDialog):
    """Two ways to begin. A setup file found in Downloads, Desktop or Documents is offered by name."""

    FILE, BY_HAND = 1, 2

    def __init__(self, found: list[Path], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Welcome")
        self.setMinimumWidth(560)
        self.choice = 0
        self.path: Path | None = found[0] if found else None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 20)
        lay.setSpacing(10)
        title = QLabel("Welcome to Newsletter Studio")
        title.setObjectName("pagetitle")
        lay.addWidget(title)
        lead = QLabel("If you were given a parish setup file, open it: the church's details, the office bearers "
                      "and the last issue are filled in for you. You can change anything afterwards.")
        lead.setObjectName("lead")
        lead.setWordWrap(True)
        lay.addWidget(lead)
        card = QFrame()
        card.setObjectName("reviewline")
        cl = QHBoxLayout(card)
        cl.setContentsMargins(14, 12, 14, 12)
        badge = QLabel()
        badge.setPixmap(icon("church", T["accent.text"], 22).pixmap(22, 22))
        cl.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
        self.found_label = QLabel(self._describe(self.path))
        self.found_label.setWordWrap(True)
        cl.addWidget(self.found_label, 1)
        lay.addWidget(card)
        lay.addSpacing(6)
        row = QHBoxLayout()
        self.hand_btn = QPushButton("Set up by hand")
        self.hand_btn.setObjectName("quiet")
        self.other_btn = QPushButton("Choose another file…" if self.path else "Choose the file…")
        self.open_btn = QPushButton("Open parish setup file")
        self.open_btn.setObjectName("primary")
        self.open_btn.setDefault(True)
        self.open_btn.setEnabled(self.path is not None)
        self.hand_btn.clicked.connect(lambda *_: self._done(self.BY_HAND))
        self.other_btn.clicked.connect(lambda *_: self._choose())
        self.open_btn.clicked.connect(lambda *_: self._done(self.FILE))
        row.addWidget(self.hand_btn)
        row.addStretch(1)
        row.addWidget(self.other_btn)
        row.addWidget(self.open_btn)
        lay.addLayout(row)

    @staticmethod
    def _describe(path: Path | None) -> str:
        if path is None:
            return ("No parish setup file was found in Downloads, Desktop or Documents. Choose it, or set the "
                    "parish up by hand.")
        return f"Found <b>{path.name}</b> in {path.parent.name}."

    def _choose(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Parish setup file", str(Path.home()), FILTER)
        if path:
            self.path = Path(path)
            self.found_label.setText(self._describe(self.path))
            self.open_btn.setEnabled(True)

    def _done(self, choice: int) -> None:
        self.choice = choice
        self.accept()


def ask_password(parent, title: str, label: str) -> str | None:
    text, ok = QInputDialog.getText(parent, title, label, QLineEdit.EchoMode.Password)
    return text if ok else None


def open_setup_file(window, path: Path | None = None) -> bool:
    """Install a parish setup file into this computer's data. Returns True when installed."""
    if path is None:
        chosen, _ = QFileDialog.getOpenFileName(window, "Parish setup file", str(Path.home()), FILTER)
        if not chosen:
            return False
        path = Path(chosen)
    while True:
        password = ask_password(window, "Parish setup file", f"Password for {path.name}:")
        if password is None:
            return False
        try:
            manifest, _previous = window.studio.install_parish_setup(path, password)
            break
        except BackupError as exc:
            if "Wrong password" in str(exc):
                QMessageBox.warning(window, "Parish setup file", str(exc))
                continue
            show_error(window, "Parish setup file", exc)
            return False
        except Exception as exc:  # noqa: BLE001 - reported to the secretary
            show_error(window, "Parish setup file", exc)
            return False
    profile = window.studio.profile()
    church = profile.get("identity", {}).get("church_name", "") or "The parish"
    bearers = len(profile.get("leadership", {}).get("office_bearers", []))
    latest = manifest.get("latest_issue", "")
    lines = [f"{church} is set up on this computer.",
             f"{bearers} office bearer(s), as printed in the last issue." if bearers else "",
             f"The last issue ({latest}) is in the library." if latest else "",
             "Office bearers change every year on 1 April: Newsletter Studio will remind you."]
    QMessageBox.information(window, "Parish setup file", "\n".join(x for x in lines if x))
    return True
