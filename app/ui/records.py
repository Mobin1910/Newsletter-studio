"""Record management for the parish profile: people and groups as readable records.

A list on the left shows each record the way it reads (name, role, contact,
tenure or review note); selecting one opens it in a focused panel where every
field is edited, with labels above the fields. Changes apply as you type.
Fields this panel does not show are preserved untouched.
"""
from __future__ import annotations

import copy
import datetime as dt
from typing import Any, Sequence

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (QCompleter, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QToolButton, QVBoxLayout,
                               QWidget)

from . import motion
from .icons import icon
from .theme import T

COMMON_ROLES = ("Vicar & President", "Vice President", "Secretary", "Trustee (Finance)", "Trustee (Accounts)",
                "Treasurer", "Lay Leader", "Accountant", "Choir Leader", "Sunday School Headmaster",
                "Youth Fellowship Secretary", "Sevika Sanghom Secretary", "Edavaka Mission Secretary")


def initials(text: str) -> str:
    words = [w for w in (text or "").replace(".", " ").split() if w[:1].isalpha() and w.lower() not in
             ("rev", "mr", "mrs", "ms", "dr", "fr", "sri", "smt", "st", "the", "and", "of")]
    return ("".join(w[0] for w in words[:2]) or "·").upper()


def _date(value: str) -> dt.date | None:
    try:
        return dt.date.fromisoformat(str(value).strip())
    except ValueError:
        return None


class Field(QWidget):
    """A labelled field: label above, input below, optional help underneath."""
    edited = Signal()

    def __init__(self, key: str, label: str, kind: str = "text", help_text: str = "", studio=None,
                 completions: Sequence[str] = ()):
        super().__init__()
        self.key, self.kind = key, kind
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(5)
        title = QLabel(label)
        title.setObjectName("fieldlabel")
        lay.addWidget(title)
        if kind == "multiline":
            self.input = QPlainTextEdit()
            # the application stylesheet's min-height would otherwise win over a fixed height
            self.input.setStyleSheet("QPlainTextEdit { min-height: 54px; max-height: 54px; }")
            self.input.setTabChangesFocus(True)
            self.input.textChanged.connect(lambda *_: self.edited.emit())
        elif kind == "asset":
            from .common import AssetField
            self.input = AssetField(studio, "qr", "", preview_size=64)
            self.input.changed.connect(lambda *_: self.edited.emit())
        else:
            self.input = QLineEdit()
            if kind == "date":
                self.input.setPlaceholderText("YYYY-MM-DD")
                self.input.setMaximumWidth(180)
            if completions:
                completer = QCompleter(list(completions), self.input)
                completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
                completer.setFilterMode(Qt.MatchFlag.MatchContains)
                self.input.setCompleter(completer)
            self.input.textChanged.connect(lambda *_: self.edited.emit())
        lay.addWidget(self.input)
        if help_text:
            hint = QLabel(help_text)
            hint.setObjectName("faint")
            hint.setWordWrap(True)
            lay.addWidget(hint)

    def value(self) -> str:
        if self.kind == "multiline":
            return self.input.toPlainText().strip("\n")
        if self.kind == "asset":
            return self.input.value
        return self.input.text().strip()

    def set_value(self, value: Any) -> None:
        self.blockSignals(True)
        if self.kind == "asset":
            self.input.set_value(str(value or ""))
        elif self.kind == "multiline":
            self.input.blockSignals(True)
            self.input.setPlainText(str(value or ""))
            self.input.blockSignals(False)
        else:
            self.input.blockSignals(True)
            self.input.setText(str(value or ""))
            self.input.blockSignals(False)
        self.blockSignals(False)


class RecordRow(QWidget):
    """How a record reads in the list."""

    def __init__(self, owner: "RecordList", record: dict[str, Any]):
        super().__init__()
        self.owner = owner
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 9, 10, 9)
        lay.setSpacing(12)
        self.mono = QLabel()
        self.mono.setObjectName("monogram")
        self.mono.setFixedSize(34, 34)
        self.mono.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.mono, 0, Qt.AlignmentFlag.AlignTop)
        text = QVBoxLayout()
        text.setSpacing(1)
        self.title = QLabel()
        self.title.setObjectName("recordtitle")
        self.sub = QLabel()
        self.sub.setObjectName("recordsub")
        self.note = QLabel()
        self.note.setObjectName("recordnote")
        for w in (self.title, self.sub, self.note):
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            text.addWidget(w)
        lay.addLayout(text, 1)
        self.update_from(record)

    def update_from(self, record: dict[str, Any]) -> None:
        o = self.owner
        title = record.get(o.title_key, "") or ""
        sub = " · ".join(str(record.get(k, "")).split("\n")[0] for k in o.subtitle_keys if record.get(k))
        self.mono.setText(initials(title))
        self.title.setText(title or f"New {o.noun}")
        self.title.setStyleSheet("" if title else f"color:{T['fg.subtle']};")
        self.sub.setText(sub)
        self.sub.setVisible(bool(sub))
        note, tone = o.note_for(record)
        self.note.setText(note)
        self.note.setVisible(bool(note))
        self.note.setProperty("tone", tone)
        self.note.style().unpolish(self.note)
        self.note.style().polish(self.note)


class RecordList(QWidget):
    """``set_records`` / ``records`` like the old table, presented as records with a detail panel."""
    changed = Signal()

    def __init__(self, fields: Sequence[tuple[str, str, str]], noun: str = "record", title_key: str = "name",
                 subtitle_keys: Sequence[str] = (), plural: str = "", empty: str = "", studio=None,
                 completions: dict[str, Sequence[str]] | None = None):
        super().__init__()
        self.fields = list(fields)
        self.noun, self.plural = noun, plural or noun + "s"
        self.title_key, self.subtitle_keys = title_key, tuple(subtitle_keys)
        self.studio = studio
        self.data: list[dict[str, Any]] = []
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(24)
        left = QVBoxLayout()
        left.setSpacing(8)
        head = QHBoxLayout()
        self.count = QLabel("")
        self.count.setObjectName("muted")
        head.addWidget(self.count)
        head.addStretch()
        self.add_btn = QPushButton(f"Add {noun}")
        self.add_btn.setIcon(icon("plus", T["fg.default"], 15))
        self.add_btn.clicked.connect(self.add)
        head.addWidget(self.add_btn)
        left.addLayout(head)
        self.list = QListWidget()
        self.list.setObjectName("records")
        self.list.setSpacing(1)
        self.list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.list.currentRowChanged.connect(self._select)
        left.addWidget(self.list, 1)
        self.empty = QLabel(empty or f"No {self.plural} yet.")
        self.empty.setObjectName("serifnote")
        self.empty.setWordWrap(True)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        left.addWidget(self.empty)
        holder = QWidget()
        holder.setLayout(left)
        holder.setMinimumWidth(300)
        root.addWidget(holder, 4)
        # detail panel
        self.panel = QFrame()
        self.panel.setObjectName("recordpanel")
        pl = QVBoxLayout(self.panel)
        pl.setContentsMargins(24, 22, 24, 18)
        pl.setSpacing(14)
        top = QHBoxLayout()
        self.panel_mono = QLabel()
        self.panel_mono.setObjectName("monogram")
        self.panel_mono.setFixedSize(40, 40)
        self.panel_mono.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.panel_title = QLabel()
        self.panel_title.setObjectName("sectiontitle")
        self.panel_title.setWordWrap(True)
        top.addWidget(self.panel_mono)
        top.addSpacing(6)
        top.addWidget(self.panel_title, 1)
        pl.addLayout(top)
        self.form = QVBoxLayout()
        self.form.setSpacing(14)
        self.inputs: dict[str, Field] = {}
        completions = completions or {}
        for key, label, kind in self.fields:
            f = Field(key, label, kind, studio=studio, completions=completions.get(key, ()))
            f.edited.connect(lambda k=key: self._edited(k))
            self.inputs[key] = f
            self.form.addWidget(f)
        self.form.addStretch(1)  # spare height goes below the fields, never between a label and its box
        form_holder = QWidget()
        form_holder.setLayout(self.form)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(form_holder)
        form_holder.setObjectName("recordform")
        scroll.setStyleSheet("QScrollArea, QWidget#recordform { background: transparent; }")
        scroll.viewport().setAutoFillBackground(False)
        pl.addWidget(scroll, 1)
        foot = QHBoxLayout()
        self.up_btn = self._tool("arrow-up", "Move up", lambda: self.move(-1))
        self.down_btn = self._tool("arrow-down", "Move down", lambda: self.move(1))
        foot.addWidget(self.up_btn)
        foot.addWidget(self.down_btn)
        foot.addStretch()
        self.delete_btn = QPushButton(f"Remove {noun}")
        self.delete_btn.setObjectName("danger")
        self.delete_btn.setIcon(icon("trash", T["error"], 15))
        self.delete_btn.clicked.connect(lambda *_: self.delete())  # never pass clicked(bool) as confirm
        foot.addWidget(self.delete_btn)
        pl.addLayout(foot)
        self.placeholder = QLabel(f"Select a {noun} to see and edit the details, or add a new one.")
        self.placeholder.setObjectName("serifnote")
        self.placeholder.setWordWrap(True)
        self.placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.detail = QWidget()
        dl = QVBoxLayout(self.detail)
        dl.setContentsMargins(0, 0, 0, 0)
        dl.addWidget(self.panel)
        dl.addWidget(self.placeholder, 1)
        self.detail.setMinimumWidth(340)
        root.addWidget(self.detail, 5)
        self._refresh_chrome()

    @staticmethod
    def _tool(glyph: str, tip: str, slot) -> QToolButton:
        b = QToolButton()
        b.setIcon(icon(glyph, T["fg.muted"], 16))
        b.setToolTip(tip)
        b.clicked.connect(lambda *_: slot())
        return b

    # ------------------------------------------------------------------ data API (compatible with RecordTable)
    def set_records(self, records: list[dict[str, Any]]) -> None:
        self.data = [copy.deepcopy(r) for r in records or []]
        self._rebuild()
        if self.data:
            self.list.setCurrentRow(0)

    def records(self) -> list[dict[str, Any]]:
        keys = [k for k, _l, _kind in self.fields]
        return [copy.deepcopy(r) for r in self.data if any(str(r.get(k, "")).strip() for k in keys)]

    # ------------------------------------------------------------------ display
    def note_for(self, record: dict[str, Any]) -> tuple[str, str]:
        today = dt.date.today()
        end = _date(record.get("tenure_end", ""))
        if end and end < today:
            return f"Tenure ended {end:%d %b %Y}", "warn"
        if end:
            return f"Tenure until {end:%b %Y}", ""
        reviewed = _date(record.get("last_reviewed", ""))
        if reviewed:
            return f"Reviewed {reviewed:%d %b %Y}", ""
        phones = str(record.get("phones") or record.get("phone") or "").split("\n")[0]
        email = record.get("email", "")
        return " · ".join(x for x in (phones, email) if x), ""

    def _rebuild(self) -> None:
        current = self.list.currentRow()
        self.list.blockSignals(True)
        self.list.clear()
        for record in self.data:
            item = QListWidgetItem()
            row = RecordRow(self, record)
            item.setSizeHint(QSize(10, max(58, row.sizeHint().height())))
            self.list.addItem(item)
            self.list.setItemWidget(item, row)
        self.list.blockSignals(False)
        if 0 <= current < len(self.data):
            self.list.setCurrentRow(current)
        self._refresh_chrome()

    def _refresh_chrome(self) -> None:
        n = len(self.data)
        self.count.setText(f"{n} {self.noun if n == 1 else self.plural}" if n else "")
        self.empty.setVisible(n == 0)
        self.list.setVisible(n > 0)
        has = 0 <= self.list.currentRow() < n
        self.panel.setVisible(has)
        self.placeholder.setVisible(n > 0 and not has)
        self.detail.setVisible(n > 0)

    def _select(self, row: int) -> None:
        self._refresh_chrome()
        if not 0 <= row < len(self.data):
            return
        record = self.data[row]
        for key, field in self.inputs.items():
            field.set_value(record.get(key, ""))
        self._update_heading(record)
        self.up_btn.setEnabled(row > 0)
        self.down_btn.setEnabled(row < len(self.data) - 1)
        motion.fade_in(self.panel, "base")

    def _update_heading(self, record: dict[str, Any]) -> None:
        title = record.get(self.title_key, "")
        self.panel_title.setText(title or f"New {self.noun}")
        self.panel_mono.setText(initials(title))

    def _edited(self, key: str) -> None:
        row = self.list.currentRow()
        if not 0 <= row < len(self.data):
            return
        self.data[row][key] = self.inputs[key].value()
        widget = self.list.itemWidget(self.list.item(row))
        if widget:
            widget.update_from(self.data[row])
        if key == self.title_key:
            self._update_heading(self.data[row])
        self.changed.emit()

    # ------------------------------------------------------------------ actions
    def add(self) -> None:
        self.data.append({k: "" for k, _l, _kind in self.fields})
        self._rebuild()
        self.list.setCurrentRow(len(self.data) - 1)
        first = next(iter(self.inputs.values()), None)
        if first is not None and hasattr(first.input, "setFocus"):
            QTimer.singleShot(0, first.input.setFocus)
        self.changed.emit()

    def delete(self, confirm: bool = True) -> None:
        row = self.list.currentRow()
        if not 0 <= row < len(self.data):
            return
        name = self.data[row].get(self.title_key) or f"this {self.noun}"
        if confirm and QMessageBox.question(self, f"Remove {self.noun}", f"Remove {name} from the parish profile?\n\n"
                                            "This takes effect when you save.") != QMessageBox.StandardButton.Yes:
            return
        del self.data[row]
        self._rebuild()
        self.list.setCurrentRow(min(row, len(self.data) - 1))
        self.changed.emit()

    def move(self, step: int) -> None:
        row = self.list.currentRow()
        target = row + step
        if not (0 <= row < len(self.data) and 0 <= target < len(self.data)):
            return
        self.data[row], self.data[target] = self.data[target], self.data[row]
        self._rebuild()
        self.list.setCurrentRow(target)
        self.changed.emit()
