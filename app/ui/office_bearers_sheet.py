"""Settings › Office bearers: download the list as an Excel sheet, and upload it back after a preview."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

from ..ingestion.office_bearers_workbook import COLUMNS, OfficeBearerSheetError, read_sheet, write_sheet
from .common import show_error
from .theme import T


def _key(record: dict) -> tuple[str, str]:
    return (str(record.get("role", "")).strip().lower(), str(record.get("name", "")).strip().lower())


def changes(old: list[dict], new: list[dict]) -> tuple[list[dict], list[dict], int]:
    """(added, removed, unchanged) by role and name."""
    old_keys, new_keys = {_key(r) for r in old}, {_key(r) for r in new}
    added = [r for r in new if _key(r) not in old_keys]
    removed = [r for r in old if _key(r) not in new_keys]
    return added, removed, len(new) - len(added)


class ImportPreview(QDialog):
    """What the sheet holds and what changes; nothing is replaced until *Replace office bearers*."""

    def __init__(self, source: Path, old: list[dict], new: list[dict], warnings: list[str], term: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Import office bearers")
        self.resize(1000, 600)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 16)
        lay.setSpacing(10)
        title = QLabel(f"{len(new)} office bearer(s) in {source.name}")
        title.setObjectName("pagetitle")
        lay.addWidget(title)
        added, removed, same = changes(old, new)
        parts = [f"{same} unchanged" if same else "", f"{len(added)} new" if added else "",
                 f"{len(removed)} no longer listed" if removed else ""]
        summary = QLabel("This replaces the office bearers in Newsletter Studio with the sheet: "
                         + ", ".join(p for p in parts if p) + ".")
        summary.setObjectName("lead")
        summary.setWordWrap(True)
        lay.addWidget(summary)
        if removed:
            gone = QLabel("No longer listed: " + "; ".join(f"{r.get('role', '')} · {r.get('name', '')}" for r in removed))
            gone.setWordWrap(True)
            gone.setStyleSheet(f"color:{T['fg.muted']};")
            lay.addWidget(gone)
        if warnings:
            note = QLabel("\n".join(warnings))
            note.setWordWrap(True)
            note.setStyleSheet(f"color:{T['warning']}; background:{T['warning.bg']}; border-radius:6px; padding:8px 10px;")
            lay.addWidget(note)
        self.table = QTableWidget(len(new), len(COLUMNS))
        self.table.setHorizontalHeaderLabels([label for _k, label in COLUMNS])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        new_keys = {_key(r) for r in added}
        for row, record in enumerate(new):
            for col, (key, _label) in enumerate(COLUMNS):
                item = QTableWidgetItem(str(record.get(key, "")).replace("\n", ", "))
                if _key(record) in new_keys:
                    item.setToolTip("New in this sheet")
                    if col == 0:
                        item.setText("● " + item.text())
                self.table.setItem(row, col, item)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(True)
        self.table.setWordWrap(False)
        lay.addWidget(self.table, 1)
        self.mark = QCheckBox(f"These are the office bearers for {term}: mark them as reviewed")
        self.mark.setChecked(True)
        lay.addWidget(self.mark)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(lambda *_: self.reject())
        self.replace_btn = QPushButton("Replace office bearers")
        self.replace_btn.setObjectName("primary")
        self.replace_btn.setDefault(True)
        self.replace_btn.clicked.connect(lambda *_: self.accept())
        row.addWidget(cancel)
        row.addWidget(self.replace_btn)
        lay.addLayout(row)


def current_term(today) -> str:
    """The parish year the sheet is for: from 1 March on, the one starting on the coming 1 April."""
    import datetime as dt
    from ..core.handover import CONFIRM_FROM_DAYS, handover_date
    starts = handover_date(today.year) - dt.timedelta(days=CONFIRM_FROM_DAYS)
    year = today.year if today >= starts else today.year - 1
    return f"{year}–{(year + 1) % 100:02d}"


def download(parent, records: list[dict]) -> Path | None:
    path, _ = QFileDialog.getSaveFileName(parent, "Save office bearers sheet", str(Path.home() / "Office bearers.xlsx"),
                                          "Excel (*.xlsx)")
    if not path:
        return None
    try:
        return write_sheet(path, records)
    except Exception as exc:  # noqa: BLE001 - reported to the administrator
        show_error(parent, "Office bearers sheet", exc)
        return None


def choose_and_read(parent):
    """Ask for the sheet and read it. Returns (path, result), or None when cancelled or unusable."""
    path, _ = QFileDialog.getOpenFileName(parent, "Office bearers sheet", str(Path.home()), "Excel (*.xlsx *.xlsm)")
    if not path:
        return None
    try:
        result = read_sheet(path)
    except OfficeBearerSheetError as exc:
        show_error(parent, "Office bearers sheet", exc)
        return None
    if result.problems:
        show_error(parent, "Office bearers sheet", "Nothing was changed. Please correct the sheet and import it again:\n\n"
                   + "\n".join(result.problems))
        return None
    return Path(path), result
