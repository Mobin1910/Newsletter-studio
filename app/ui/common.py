"""Shared widgets and helpers for the desktop interface."""
from __future__ import annotations

import traceback
from pathlib import Path
from typing import Any, Callable, Sequence

from PySide6.QtCore import QObject, QThread, Qt, Signal, Slot
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QMessageBox,
                               QPlainTextEdit, QPushButton, QStyledItemDelegate, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

ACCENT = "#7030A0"
APP_QSS = f"""
QWidget {{ font-size: 13px; }}
QMainWindow, QDialog {{ background: #faf8fc; }}
QLabel#h1 {{ font-size: 24px; font-weight: 600; color: {ACCENT}; }}
QLabel#h2 {{ font-size: 17px; font-weight: 600; color: #2b2233; margin-top: 6px; }}
QLabel#muted {{ color: #6b6473; }}
QLabel#warn {{ color: #8a5300; }}
QLabel#error {{ color: #b00020; }}
QLabel#ok {{ color: #1d6b38; }}
QPushButton {{ padding: 6px 14px; border: 1px solid #cfc6d8; border-radius: 6px; background: #fff; }}
QPushButton:hover {{ border-color: {ACCENT}; }}
QPushButton#primary {{ background: {ACCENT}; color: #fff; border: none; font-weight: 600; }}
QPushButton#primary:disabled {{ background: #bfa8d2; }}
QPushButton#big {{ padding: 16px 22px; font-size: 15px; text-align: left; }}
QListWidget#steps {{ background: #f1ebf6; border: none; font-size: 14px; }}
QListWidget#steps::item {{ padding: 10px 12px; }}
QListWidget#steps::item:selected {{ background: {ACCENT}; color: #fff; }}
QTableWidget {{ background: #fff; gridline-color: #e3dce9; }}
QHeaderView::section {{ background: #ece3f4; padding: 4px; border: none; font-weight: 600; }}
QGroupBox {{ font-weight: 600; border: 1px solid #e3dce9; border-radius: 8px; margin-top: 10px; padding: 10px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; }}
"""


def heading(text: str, level: int = 1) -> QLabel:
    label = QLabel(text)
    label.setObjectName("h1" if level == 1 else "h2")
    label.setWordWrap(True)
    return label


def note(text: str, kind: str = "muted") -> QLabel:
    label = QLabel(text)
    label.setObjectName(kind)
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


def button(text: str, slot: Callable | None = None, primary: bool = False, name: str = "") -> QPushButton:
    b = QPushButton(text)
    if primary:
        b.setObjectName("primary")
    if name:
        b.setObjectName(name)
    if slot:
        b.clicked.connect(lambda *_: slot())
    return b


def show_error(parent: QWidget | None, title: str, exc: BaseException | str) -> None:
    QMessageBox.warning(parent, title, str(exc))


def confirm(parent: QWidget | None, title: str, text: str) -> bool:
    return QMessageBox.question(parent, title, text) == QMessageBox.StandardButton.Yes


def clear_layout(layout) -> None:
    """Remove everything from a layout immediately (hidden and detached, then deleted)."""
    while layout.count():
        item = layout.takeAt(0)
        widget, child = item.widget(), item.layout()
        if widget is not None:
            widget.hide()
            widget.setParent(None)
            widget.deleteLater()
        elif child is not None:
            clear_layout(child)
            child.setParent(None)
            child.deleteLater()


class MultilineDelegate(QStyledItemDelegate):
    """Edit table cells with a multi-line box (addresses, family members, names)."""

    def createEditor(self, parent, option, index):  # noqa: N802
        editor = QPlainTextEdit(parent)
        editor.setTabChangesFocus(True)
        return editor

    def setEditorData(self, editor, index):  # noqa: N802
        editor.setPlainText(index.data() or "")

    def setModelData(self, editor, model, index):  # noqa: N802
        model.setData(index, editor.toPlainText().strip("\n"))

    def updateEditorGeometry(self, editor, option, index):  # noqa: N802
        rect = option.rect
        rect.setHeight(max(rect.height(), 90))
        editor.setGeometry(rect)


class RecordTable(QWidget):
    """Edit a list of records (dicts). Keys starting with '_' are preserved but hidden."""
    changed = Signal()

    def __init__(self, columns: Sequence[tuple[str, str]], multiline: Sequence[str] = (), parent=None):
        super().__init__(parent)
        self.columns = list(columns)
        self.hidden: list[dict[str, Any]] = []
        self.table = QTableWidget(0, len(self.columns))
        self.table.setHorizontalHeaderLabels([label for _key, label in self.columns])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setWordWrap(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        delegate = MultilineDelegate(self.table)
        for i, (key, _label) in enumerate(self.columns):
            self.table.setColumnWidth(i, 170)
            if key in multiline:
                self.table.setItemDelegateForColumn(i, delegate)
        self.table.itemChanged.connect(lambda *_: (self.table.resizeRowsToContents(), self.changed.emit()))
        add, remove = QPushButton("Add row"), QPushButton("Remove selected")
        up, down = QPushButton("Move up"), QPushButton("Move down")
        add.clicked.connect(self.add_row)
        remove.clicked.connect(self.remove_rows)
        up.clicked.connect(lambda: self.move(-1))
        down.clicked.connect(lambda: self.move(1))
        bar = QHBoxLayout()
        for b in (add, remove, up, down):
            bar.addWidget(b)
        bar.addStretch()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.table)
        layout.addLayout(bar)

    def set_records(self, records: Sequence[dict[str, Any]]) -> None:
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        self.hidden = []
        for record in records:
            self._append(record)
        self.table.blockSignals(False)
        self.table.resizeRowsToContents()

    def _append(self, record: dict[str, Any]) -> None:
        row = self.table.rowCount()
        self.table.insertRow(row)
        for col, (key, _label) in enumerate(self.columns):
            self.table.setItem(row, col, QTableWidgetItem(str(record.get(key, "") or "")))
        self.hidden.append({k: v for k, v in record.items() if k.startswith("_") or k not in dict(self.columns)})

    def add_row(self) -> None:
        self._append({})
        self.table.scrollToBottom()
        self.changed.emit()

    def remove_rows(self) -> None:
        rows = sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True)
        for row in rows:
            self.table.removeRow(row)
            del self.hidden[row]
        self.changed.emit()

    def move(self, step: int) -> None:
        row = self.table.currentRow()
        target = row + step
        if row < 0 or not 0 <= target < self.table.rowCount():
            return
        records = self.records()
        records[row], records[target] = records[target], records[row]
        self.set_records(records)
        self.table.selectRow(target)
        self.changed.emit()

    def records(self) -> list[dict[str, Any]]:
        out = []
        for row in range(self.table.rowCount()):
            record = dict(self.hidden[row]) if row < len(self.hidden) else {}
            for col, (key, _label) in enumerate(self.columns):
                item = self.table.item(row, col)
                record[key] = item.text().strip() if item else ""
            if any(str(v).strip() for k, v in record.items() if not k.startswith("_")):
                out.append(record)
        return out


class AssetField(QWidget):
    """Pick an image; it is copied into the application's managed asset store."""
    changed = Signal(str)

    def __init__(self, studio, kind: str, caption: str, filters: str = "Images (*.png *.jpg *.jpeg *.webp *.bmp)",
                 preview_size: int = 90, parent=None):
        super().__init__(parent)
        self.studio, self.kind, self.filters = studio, kind, filters
        self.value = ""
        self.preview = QLabel()
        self.preview.setFixedSize(preview_size, preview_size)
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setStyleSheet("background:#fff;border:1px solid #ddd;")
        self.caption = note(caption)
        choose, clear = QPushButton("Choose file…"), QPushButton("Remove")
        choose.clicked.connect(self.choose)
        clear.clicked.connect(lambda: self.set_value(""))
        right = QVBoxLayout()
        right.addWidget(self.caption)
        row = QHBoxLayout()
        row.addWidget(choose)
        row.addWidget(clear)
        row.addStretch()
        right.addLayout(row)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.preview)
        layout.addLayout(right, 1)

    def choose(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose file", "", self.filters)
        if path:
            try:
                self.set_value(self.studio.import_asset(path, self.kind))
            except OSError as exc:
                show_error(self, "Could not import the file", exc)

    def set_value(self, name: str) -> None:
        self.value = name or ""
        path = self.studio.store.asset_path(self.value) if self.value else None
        pix = QPixmap(str(path)) if path else QPixmap()
        if path and not pix.isNull():
            self.preview.setPixmap(pix.scaled(self.preview.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                              Qt.TransformationMode.SmoothTransformation))
        else:
            self.preview.setPixmap(QPixmap())
            self.preview.setText("No image" if not self.value else Path(self.value).suffix)
        self.changed.emit(self.value)


class _Runner(QObject):
    progress = Signal(int, int, str)
    done = Signal(object)
    failed = Signal(str, str)

    def __init__(self, fn: Callable[..., Any], with_progress: bool):
        super().__init__()
        self.fn, self.with_progress = fn, with_progress

    def run(self) -> None:
        try:
            result = self.fn(lambda i, n, s: self.progress.emit(i, n, s)) if self.with_progress else self.fn()
            self.done.emit(result)
        except BaseException as exc:  # reported to the user, never swallowed
            self.failed.emit(str(exc), traceback.format_exc())


class _Bridge(QObject):
    """Lives on the main thread, so results from the worker are delivered there (queued)."""

    def __init__(self, parent, on_done, on_failed, on_progress):
        super().__init__(parent)
        self.on_done, self.on_failed, self.on_progress = on_done, on_failed, on_progress

    @Slot(object)
    def done(self, result):
        self.on_done(result)

    @Slot(str, str)
    def failed(self, message, details):
        self.on_failed(message, details)

    @Slot(int, int, str)
    def progress(self, i, n, stage):
        if self.on_progress:
            self.on_progress(i, n, stage)


def run_in_background(parent: QObject, fn: Callable[..., Any], on_done: Callable[[Any], None],
                      on_failed: Callable[[str, str], None], on_progress: Callable[[int, int, str], None] | None = None):
    """Run ``fn`` on a worker thread so the window stays responsive.

    Callbacks always run on the main (UI) thread.
    """
    thread = QThread(parent)
    runner = _Runner(fn, on_progress is not None)
    bridge = _Bridge(parent, on_done, on_failed, on_progress)
    runner.moveToThread(thread)
    thread.started.connect(runner.run)
    runner.progress.connect(bridge.progress, Qt.ConnectionType.QueuedConnection)
    runner.done.connect(bridge.done, Qt.ConnectionType.QueuedConnection)
    runner.failed.connect(bridge.failed, Qt.ConnectionType.QueuedConnection)
    runner.done.connect(thread.quit)
    runner.failed.connect(thread.quit)
    thread.finished.connect(runner.deleteLater)
    thread.finished.connect(bridge.deleteLater)
    thread.finished.connect(thread.deleteLater)
    thread._runner = runner  # keep references alive while running
    thread._bridge = bridge
    thread.start()
    return thread
