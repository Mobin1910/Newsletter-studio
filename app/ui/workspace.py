"""The document workspace: compact toolbar, section list, canvas and source tray.

    ┌ toolbar: identity · issue · saved · undo/redo · sources · palette · zoom · Generate PDF · profile · settings ┐
    │ sections (catalogue order, status)  │  the issue on A4 pages, edited in place  │  sources (optional) │
    └ status: messages · pages · progress ────────────────────────────────────────────────────────────────────┘
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QBrush, QColor, QFont, QIcon, QKeySequence, QPainter, QPixmap
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout,
                               QInputDialog, QLabel, QListWidget, QListWidgetItem, QMenu, QMessageBox, QProgressBar,
                               QPushButton, QScrollArea, QSizePolicy, QSpinBox, QSplitter, QToolButton, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from ..editor.document import EditorDocument
from ..editor.model import REVIEW_CATEGORY, SLOTS, EditError, EditorSession
from ..services.studio import WorkflowError
from .canvas import DocumentCanvas
from .icons import icon, icon_size
from .common import run_in_background, show_error

from .theme import T

ACCENT = T["accent.solid"]


def status_dot(colour: str, size: int = 10) -> QIcon:
    pix = QPixmap(size * 2, size * 2)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QBrush(QColor(colour)))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(size // 2, size // 2, size, size)
    p.end()
    return QIcon(pix)


STATUS_ICON = {"ready": "check-circle", "missing": "circle-dashed", "partial": "warning-circle",
               "review": "warning-circle", "excluded": "minus-circle"}
STATUS_ICON_COLOUR = {"ready": T["success.dot"], "missing": T["error"], "partial": T["warning.dot"],
                      "review": T["warning.dot"], "excluded": T["excluded.dot"]}


def status_icon(key: str) -> QIcon:
    return icon(STATUS_ICON[key], STATUS_ICON_COLOUR[key], 16)


def icon_button(name: str, tip: str, slot=None, checkable: bool = False, text: str = "") -> QToolButton:
    b = QToolButton()
    b.setObjectName("iconbutton")
    b.setIcon(icon(name, T["fg.muted"]))
    b.setIconSize(icon_size(18))
    b.setToolTip(tip)
    b.setCheckable(checkable)
    if text:
        b.setText(text)
        b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    if slot:
        b.clicked.connect(lambda *_: slot())
    return b


def vline() -> QFrame:
    line = QFrame()
    line.setObjectName("vline")
    return line


def tool(text: str, tip: str = "", slot=None, checkable: bool = False) -> QToolButton:
    b = QToolButton()
    b.setText(text)
    b.setToolTip(tip or text)
    b.setCheckable(checkable)
    b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
    if slot:
        b.clicked.connect(lambda *_: slot())
    return b


# ===================================================================== source tray
class SourceTray(QFrame):
    """Workbook and supporting documents for this issue (kept apart from printed images)."""
    changed = Signal()

    def __init__(self, workspace):
        super().__init__()
        self.ws = workspace
        self.setObjectName("tray")
        self.setMinimumWidth(270)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        head = QHBoxLayout()
        title = QLabel("<b>Sources</b>")
        head.addWidget(title)
        head.addStretch()
        close = tool("✕", "Hide sources", lambda: self.ws.toggle_tray(False))
        head.addWidget(close)
        layout.addLayout(head)
        hint = QLabel("Files this issue was read from. They are never changed and never printed.")
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        layout.addWidget(hint)
        row = QHBoxLayout()
        self.import_btn = QPushButton("Import workbook…")
        self.import_btn.clicked.connect(self.import_workbook)
        self.attach_btn = QPushButton("Attach document…")
        self.attach_btn.clicked.connect(lambda: self.attach_document(None))
        row.addWidget(self.import_btn)
        row.addWidget(self.attach_btn)
        layout.addLayout(row)
        self.list_host = QWidget()
        self.list_layout = QVBoxLayout(self.list_host)
        self.list_layout.setContentsMargins(0, 6, 0, 0)
        self.list_layout.setSpacing(8)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setWidget(self.list_host)
        layout.addWidget(area, 1)
        self.focus_section = ""

    def refresh(self, state=None) -> None:
        from .common import clear_layout
        clear_layout(self.list_layout)
        studio, issue_id = self.ws.studio, self.ws.issue_id
        record = studio.issue(issue_id)
        state = state or self.ws.session.state()
        titles = {c["id"]: c["title"] for c in studio.catalog}
        sources = record.get("sources", [])
        if not sources:
            empty = QLabel("No sources yet. Import the quarterly workbook, or attach a Word, PDF or Excel file to a "
                           "section. You can also type content directly on the pages.")
            empty.setWordWrap(True)
            empty.setObjectName("muted")
            self.list_layout.addWidget(empty)
        for s in sources:
            self.list_layout.addWidget(self._card(s, state, titles))
        self.list_layout.addStretch()
        self.ws.update_sources_button(len(sources))

    def _card(self, s: dict, state, titles: dict) -> QFrame:
        card = QFrame()
        card.setObjectName("source")
        used = [sid for sid, ids in state.provenance.items() if s["source_id"] in ids]
        feeds = bool(self.focus_section) and self.focus_section in used
        card.setProperty("feeds", "true" if feeds else "false")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(3)
        kind = "Workbook" if s["kind"] == "workbook" else s["kind"].upper()
        name = QLabel(f"<b>{s['label']}</b>")
        name.setWordWrap(True)
        lay.addWidget(name)
        mapping = (f"{kind} · {len(s.get('sections', {}))} section(s)" if s["kind"] == "workbook"
                   else f"{kind} → {titles.get(s.get('section', ''), s.get('section', ''))}")
        lay.addWidget(self._muted(mapping))
        errors = [m for m in s.get("messages", []) if m.get("level") == "error"]
        warnings = [m for m in s.get("messages", []) if m.get("level") == "warning"]
        if errors:
            text, colour = f"✕ {len(errors)} problem(s) to correct", T["error"]
        elif warnings:
            text, colour = f"⚠ {len(warnings)} note(s)", T["warning"]
        elif not s.get("sections"):
            text, colour = "Nothing could be read from this file", T["error"]
        else:
            text, colour = "✓ Read", T["success"]
        status = QLabel(text)
        status.setStyleSheet(f"color:{colour};")
        lay.addWidget(status)
        if used:
            lay.addWidget(self._muted("Used for: " + ", ".join(titles.get(u, u) for u in used)))
        for m in (errors + warnings)[:6]:
            lay.addWidget(self._muted("• " + self.ws.studio._message_text(m), wrap=True))
        if len(errors + warnings) > 6:
            lay.addWidget(self._muted(f"… and {len(errors + warnings) - 6} more"))
        row = QHBoxLayout()
        replace = QPushButton("Replace…")
        replace.clicked.connect(lambda *_, src=s: self.replace(src))
        remove = QPushButton("Remove")
        remove.clicked.connect(lambda *_, src=s: self.remove(src))
        row.addWidget(replace)
        row.addWidget(remove)
        row.addStretch()
        lay.addLayout(row)
        return card

    @staticmethod
    def _muted(text: str, wrap: bool = True) -> QLabel:
        label = QLabel(text)
        label.setWordWrap(wrap)
        label.setObjectName("muted")
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        return label

    def set_focus_section(self, section_id: str) -> None:
        if section_id != self.focus_section:
            self.focus_section = section_id
            if self.isVisible():
                self.refresh()

    # -- actions
    def import_workbook(self, path: str | None = None) -> None:
        if path is None:
            path, _ = QFileDialog.getOpenFileName(self, "Import the quarterly workbook", "", "Excel (*.xlsx *.xlsm)")
        if not path:
            return
        try:
            self.ws.studio.add_workbook(self.ws.issue_id, path)
        except (WorkflowError, ValueError, OSError) as exc:
            show_error(self, "Could not read the workbook", exc)
            return
        self.ws.after_change(None, f"Imported {Path(path).name}.")

    def attach_document(self, section: str | None, path: str | None = None) -> None:
        studio = self.ws.studio
        if not section:
            choices = [c for c in studio.catalog if c["source"] == "issue"]
            names = [c["title"] for c in choices]
            name, ok = QInputDialog.getItem(self, "Attach a document", "Which section is this document for?",
                                            names, 0, False)
            if not ok:
                return
            section = choices[names.index(name)]["id"]
        if path is None:
            path, _ = QFileDialog.getOpenFileName(self, "Attach a document", "",
                                                  "Documents (*.docx *.pdf *.xlsx *.xlsm)")
        if not path:
            return
        try:
            entry = studio.add_document(self.ws.issue_id, path, section)
        except (WorkflowError, ValueError, OSError) as exc:
            show_error(self, "Could not read the document", exc)
            return
        problems = [m for m in entry.get("messages", []) if m.get("level") == "error"]
        message = f"Attached {Path(path).name}." + (" It needs attention — see Sources." if problems else "")
        self.ws.toggle_tray(True)
        self.ws.after_change(None, message)

    def replace(self, source: dict) -> None:
        if source["kind"] == "workbook":
            self.import_workbook()
            return
        path, _ = QFileDialog.getOpenFileName(self, "Replace document", "", "Documents (*.docx *.pdf *.xlsx *.xlsm)")
        if not path:
            return
        studio = self.ws.studio
        try:
            studio.add_document(self.ws.issue_id, path, source.get("section", ""))
        except (WorkflowError, ValueError, OSError) as exc:
            show_error(self, "Could not read the document", exc)
            return
        studio.remove_source(self.ws.issue_id, source["source_id"])
        self.ws.after_change(None, f"Replaced {source['label']} with {Path(path).name}.")

    def remove(self, source: dict) -> None:
        if QMessageBox.question(self, "Remove source", f"Stop using {source['label']} for this issue?\n\n"
                                "Content you typed on the pages is kept.") != QMessageBox.StandardButton.Yes:
            return
        self.ws.studio.remove_source(self.ws.issue_id, source["source_id"])
        self.ws.after_change(None, f"Removed {source['label']}.")


# ===================================================================== export dialog
class ExportDialog(QDialog):
    """The generated PDF, page by page, with Export."""

    def __init__(self, workspace, result):
        super().__init__(workspace)
        from PySide6.QtPdf import QPdfDocument
        from PySide6.QtPdfWidgets import QPdfView
        self.ws = workspace
        self.setWindowTitle("Generated newsletter")
        self.resize(900, 900)
        layout = QVBoxLayout(self)
        checks = result.checks
        summary = (f"{result.page_count} pages · all {len(checks.passed)} checks passed" if checks.ok else
                   "Some checks failed:\n• " + "\n• ".join(checks.failed))
        if not result.uses_template_fonts:
            summary += " · printed with the bundled fallback typefaces (import the template fonts in Parish profile)"
        info = QLabel(summary)
        info.setWordWrap(True)
        info.setObjectName("ok" if checks.ok else "error")
        layout.addWidget(info)
        self.doc = QPdfDocument(self)
        self.doc.load(str(result.output_path))
        self.view = QPdfView(self)
        self.view.setDocument(self.doc)
        self.view.setPageMode(QPdfView.PageMode.MultiPage)
        self.view.setZoomMode(QPdfView.ZoomMode.FitToWidth)
        layout.addWidget(self.view, 1)
        buttons = QHBoxLayout()
        open_btn = QPushButton("Open in PDF viewer")
        open_btn.clicked.connect(lambda: self._open(result.output_path))
        self.export_btn = QPushButton("Export PDF…")
        self.export_btn.setObjectName("generate")
        self.export_btn.setEnabled(checks.ok)
        self.export_btn.clicked.connect(self.export)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        buttons.addWidget(open_btn)
        buttons.addStretch()
        buttons.addWidget(close)
        buttons.addWidget(self.export_btn)
        layout.addLayout(buttons)
        self.exported: Path | None = None

    @staticmethod
    def _open(path) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def export(self, destination: str | None = None) -> None:
        studio, issue_id = self.ws.studio, self.ws.issue_id
        if destination is None:
            default = studio.default_export_path(issue_id, Path.home() / "Documents"
                                                 if (Path.home() / "Documents").exists() else Path.home())
            destination, _ = QFileDialog.getSaveFileName(self, "Export the newsletter", str(default), "PDF (*.pdf)")
        if not destination:
            return
        try:
            self.exported = studio.export_preview(issue_id, destination, overwrite=Path(destination).exists())
        except (WorkflowError, FileExistsError, OSError) as exc:
            show_error(self, "Could not export", exc)
            return
        self.ws.after_change(None, f"Exported to {self.exported}.")
        self.accept()


# ===================================================================== workspace
class Workspace(QWidget):
    home_requested = Signal()
    open_settings = Signal(str)

    def __init__(self, studio, parent=None):
        super().__init__(parent)
        self.studio = studio
        self.issue_id = ""
        self.session: EditorSession | None = None
        self.document: EditorDocument | None = None
        self.editing = False
        self.page_count = 0
        self.statuses: dict[str, Any] = {}
        self.setObjectName("workspace")
        self._build()
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.setInterval(0)
        self._refresh_timer.timeout.connect(self._refresh_now)

    # ------------------------------------------------------------------ layout
    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        bar = QFrame()
        bar.setObjectName("toolbar")
        row = QHBoxLayout(bar)
        row.setContentsMargins(14, 8, 14, 8)
        row.setSpacing(4)
        self.home_btn = QToolButton()
        self.home_btn.setObjectName("brandmark")
        self.home_btn.setText("K")
        self.home_btn.setToolTip("All issues")
        self.home_btn.clicked.connect(lambda *_: self.home_requested.emit())
        row.addWidget(self.home_btn)
        row.addSpacing(6)
        crumb = QToolButton()
        crumb.setObjectName("crumb")
        crumb.setText("Issues")
        crumb.setToolTip("All issues")
        crumb.clicked.connect(lambda *_: self.home_requested.emit())
        row.addWidget(crumb)
        slash = QLabel("/")
        slash.setObjectName("crumbsep")
        row.addWidget(slash)
        self.issue_btn = QToolButton()
        self.issue_btn.setObjectName("crumbcurrent")
        self.issue_btn.setToolTip("Issue: quarter, year and volume")
        self.issue_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.issue_btn)
        menu.addAction(icon("calendar-blank"), "Change volume number…", self.change_volume)
        menu.addAction(icon("list"), "All issues", lambda: self.home_requested.emit())
        self.issue_btn.setMenu(menu)
        row.addWidget(self.issue_btn)
        self.identity = QLabel()
        self.identity.setObjectName("chip")
        row.addWidget(self.identity, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addSpacing(10)
        self.saved = QLabel("")
        self.saved.setObjectName("saved")
        row.addWidget(self.saved)
        row.addStretch()
        self.undo_btn = icon_button("arrow-counter-clockwise", "Undo (Ctrl+Z)", self.undo)
        self.redo_btn = icon_button("arrow-clockwise", "Redo (Ctrl+Shift+Z)", self.redo)
        row.addWidget(self.undo_btn)
        row.addWidget(self.redo_btn)
        row.addWidget(vline())
        self.sources_btn = icon_button("files", "Sources: workbook and supporting documents",
                                       lambda: self.toggle_tray(), checkable=True, text="Sources")
        row.addWidget(self.sources_btn)
        self.palette_btn = QToolButton()
        self.palette_btn.setObjectName("chipbutton")
        self.palette_btn.setToolTip("Colour palette for this issue")
        self.palette_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.palette_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.palette_menu = QMenu(self.palette_btn)
        self.palette_menu.aboutToShow.connect(self._fill_palettes)
        self.palette_btn.setMenu(self.palette_menu)
        row.addWidget(self.palette_btn)
        row.addWidget(vline())
        zoom_out = icon_button("magnifying-glass-minus", "Zoom out", lambda: self._step_zoom(-1))
        self.zoom = QComboBox()
        self.zoom.setObjectName("zoom")
        self.zoom.addItems(["Fit width", "50%", "75%", "100%", "125%", "150%"])
        self.zoom.setCurrentIndex(3)
        self.zoom.setToolTip("Zoom")
        self.zoom.setFixedWidth(94)
        self.zoom.currentIndexChanged.connect(lambda *_: self.apply_zoom())
        zoom_in = icon_button("magnifying-glass-plus", "Zoom in", lambda: self._step_zoom(1))
        row.addWidget(zoom_out)
        row.addWidget(self.zoom)
        row.addWidget(zoom_in)
        row.addWidget(vline())
        self.profile_btn = icon_button("church", "Parish profile: church details, directory, payment and app",
                                       lambda: self.open_profile(""))
        self.settings_btn = icon_button("gear-six", "Settings: palettes, formatting, backup and storage",
                                        lambda: self.open_settings.emit(""))
        row.addWidget(self.profile_btn)
        row.addWidget(self.settings_btn)
        row.addSpacing(8)
        self.generate_btn = QPushButton("Generate PDF")
        self.generate_btn.setObjectName("generate")
        self.generate_btn.setIcon(icon("file-pdf", "#ffffff"))
        self.generate_btn.setIconSize(icon_size(18))
        self.generate_btn.clicked.connect(self.generate)
        row.addWidget(self.generate_btn)
        outer.addWidget(bar)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        side = QFrame()
        side.setObjectName("sidepanel")
        side.setMinimumWidth(240)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(12, 14, 12, 8)
        sl.setSpacing(10)
        card = QFrame()
        card.setObjectName("progresscard")
        cl2 = QVBoxLayout(card)
        cl2.setContentsMargins(14, 12, 14, 12)
        cl2.setSpacing(6)
        self.progress_title = QLabel("")
        self.progress_title.setObjectName("progresstitle")
        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setObjectName("issueprogress")
        self.notice = QLabel("")
        self.notice.setObjectName("progressnote")
        self.notice.setWordWrap(True)
        self.next_btn = QPushButton("")
        self.next_btn.setObjectName("nextstep")
        self.next_btn.setIcon(icon("arrow-right", T["accent.fg"]))
        self.next_btn.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.next_btn.clicked.connect(self._go_next)
        cl2.addWidget(self.progress_title)
        cl2.addWidget(self.progress_bar)
        cl2.addWidget(self.notice)
        cl2.addWidget(self.next_btn, 0, Qt.AlignmentFlag.AlignLeft)
        sl.addWidget(card)
        self.sidebar = QTreeWidget()
        self.sidebar.setObjectName("sections")
        self.sidebar.setColumnCount(1)
        self.sidebar.setHeaderHidden(True)
        self.sidebar.setIndentation(16)
        self.sidebar.setRootIsDecorated(False)
        self.sidebar.setIconSize(QSize(16, 16))
        self.sidebar.itemClicked.connect(self._section_clicked)
        self.sidebar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.sidebar.customContextMenuRequested.connect(self._section_menu)
        sl.addWidget(self.sidebar, 1)
        self.canvas = DocumentCanvas(self)
        self.tray = SourceTray(self)
        self.tray.hide()
        self.splitter.addWidget(side)
        self.splitter.addWidget(self.canvas)
        self.splitter.addWidget(self.tray)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([270, 900, 320])
        self.splitter.setCollapsible(1, False)
        outer.addWidget(self.splitter, 1)

        status = QFrame()
        status.setObjectName("statusrow")
        srow = QHBoxLayout(status)
        srow.setContentsMargins(12, 4, 12, 4)
        self.message = QLabel("")
        self.message.setObjectName("status")
        self.message.setWordWrap(False)
        self.message.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        srow.addWidget(self.message, 1)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedWidth(160)
        self.progress.hide()
        srow.addWidget(self.progress)
        self.pages_label = QLabel("")
        self.pages_label.setObjectName("status")
        srow.addWidget(self.pages_label)
        outer.addWidget(status)

        self.undo_action = QAction(self)
        self.undo_action.setShortcut(QKeySequence.StandardKey.Undo)
        self.undo_action.triggered.connect(self.undo)
        self.redo_action = QAction(self)
        self.redo_action.setShortcuts([QKeySequence.StandardKey.Redo, QKeySequence("Ctrl+Y")])
        self.redo_action.triggered.connect(self.redo)
        self.generate_action = QAction(self)
        self.generate_action.setShortcut(QKeySequence("Ctrl+P"))
        self.generate_action.triggered.connect(self.generate)
        for a in (self.undo_action, self.redo_action, self.generate_action):
            a.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            self.addAction(a)

    # ------------------------------------------------------------------ opening an issue
    def open_issue(self, issue_id: str) -> None:
        self.issue_id = issue_id
        self.session = EditorSession(self.studio, issue_id)
        self.document = EditorDocument(self.session)
        record = self.studio.issue(issue_id)
        self.tray.focus_section = ""
        self.toggle_tray(not record.get("sources"))
        self.refresh_all()
        self.set_message("Click any text on the pages to edit it. Drop pictures on the cover or on an image.")
        QTimer.singleShot(400, self._offer_recovery)

    def _offer_recovery(self) -> None:
        draft = self.session.pending_draft() if self.session else None
        if not draft:
            return
        answer = QMessageBox.question(self, "Recover unsaved text",
                                      "An edit that had not been saved when the application closed was found:\n\n"
                                      f"{draft['value'][:300]}\n\nRestore it?")
        if answer == QMessageBox.StandardButton.Yes:
            try:
                change = self.session.commit_field(draft["path"], draft["value"], draft.get("kind", "text"))
            except EditError as exc:
                show_error(self, "Could not restore", exc)
                return
            self.after_change(change, "Recovered the unsaved edit.")
        self.session.clear_draft()

    # ------------------------------------------------------------------ refreshing
    def refresh_all(self) -> None:
        profile = self.studio.profile()
        ident = profile.get("identity", {})
        self.home_btn.setToolTip(f"{ident.get('publication_title') or 'Stephanian Koinonia'} · all issues")
        record = self.studio.issue(self.issue_id)
        meta = self.studio.meta(record)
        months = meta.months
        self.issue_btn.setText(f"{months[0]} – {months[-1]} {meta.year}  ▾")
        self.identity.setText(meta.cover_volume)
        self.identity.setToolTip(ident.get("church_name") or "")
        self.refresh_canvas()

    def refresh_canvas(self) -> None:
        self._refresh_timer.start()

    def _refresh_now(self) -> None:
        if not self.session:
            return
        try:
            payload = self.document.update_payload()
            state = self.session.state()
        except (WorkflowError, ValueError) as exc:
            self.set_message(str(exc), error=True)
            return
        self.canvas.push(payload)
        self.provisional = payload["provisional"]
        name = payload["palette"].replace("Koinonia ", "")
        self.palette_btn.setText(name.replace(" (suggested)", "") + ("  ·  suggested" if "suggested" in name else ""))
        self.palette_btn.setIcon(status_dot(payload["tokens"]["primary"], 12))
        self.palette_btn.setToolTip(f"Colour palette for this issue: {payload['palette']}")
        self.refresh_sidebar(state)
        if self.tray.isVisible():
            self.tray.refresh(state)
        else:
            self.update_sources_button(len(self.studio.issue(self.issue_id).get("sources", [])))
        self._update_undo()

    def refresh_sidebar(self, state=None) -> None:
        statuses = self.document.statuses(state)
        current = self.sidebar.currentItem().data(0, Qt.ItemDataRole.UserRole) if self.sidebar.currentItem() else ""
        source = {c["id"]: c["source"] for c in self.studio.catalog}
        self.sidebar.blockSignals(True)
        self.sidebar.clear()
        self.statuses = {}
        group = None
        for s in statuses:
            g = "parish" if source.get(s.section_id) == "parish" else "issue"
            if g != group:
                group = g
                header = QTreeWidgetItem(["THIS ISSUE" if g == "issue" else "PARISH PROFILE"])
                header.setFlags(Qt.ItemFlag.NoItemFlags)
                header.setData(0, Qt.ItemDataRole.UserRole + 1, "header")
                font = header.font(0)
                font.setPixelSize(11)
                font.setWeight(QFont.Weight.DemiBold)
                font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.6)
                header.setFont(0, font)
                header.setForeground(0, QBrush(QColor(T["fg.subtle"])))
                header.setSizeHint(0, QSize(10, 34 if self.sidebar.topLevelItemCount() else 26))
                self.sidebar.addTopLevelItem(header)
            item = QTreeWidgetItem([s.title])
            item.setData(0, Qt.ItemDataRole.UserRole, s.section_id)
            item.setIcon(0, status_icon(s.key))
            lifecycle = {"quarterly": "This issue", "annual": "Parish profile · reviewed yearly",
                         "permanent": "Parish profile"}[s.lifecycle]
            item.setToolTip(0, f"{s.label}" + (f" — {s.reason}" if s.reason else "") + f"\n{lifecycle}")
            if s.key == "excluded":
                item.setForeground(0, QBrush(QColor(T["fg.subtle"])))
            self.statuses[s.section_id] = s
            for sub_id, title, label, key in s.subsections:
                child = QTreeWidgetItem([title])
                child.setData(0, Qt.ItemDataRole.UserRole, f"{s.section_id}/{sub_id}")
                child.setIcon(0, status_icon(key))
                child.setToolTip(0, label)
                if key == "excluded":
                    child.setForeground(0, QBrush(QColor(T["fg.subtle"])))
                item.addChild(child)
            self.sidebar.addTopLevelItem(item)
            item.setExpanded(True)
        self.sidebar.blockSignals(False)
        if current:
            self.sidebar_follow(current)
        self._refresh_progress(statuses)

    def _refresh_progress(self, statuses) -> None:
        counted = [s for s in statuses if s.key != "excluded"]
        ready = [s for s in counted if s.key == "ready"]
        self.todo = [s for s in statuses if s.key in ("missing", "partial", "review")]
        self.progress_bar.setRange(0, max(1, len(counted)))
        self.progress_bar.setValue(len(ready))
        if self.todo:
            self.progress_title.setText(f"<b>{len(ready)}</b> of {len(counted)} sections ready")
            nxt = self.todo[0]
            self.next_btn.setText(f"Next: {nxt.title}")
            self.next_btn.setToolTip(nxt.reason or nxt.label)
            self.next_btn.show()
        else:
            self.progress_title.setText("<b>Ready to generate</b>")
            self.next_btn.hide()
        pending = getattr(self, "provisional", [])
        self.notice.setText("Page breaks are provisional until the sections marked ○ are completed or left out."
                            if pending else ("Every section is complete or left out." if not self.todo else
                                             "Some sections need review before generating."))
        self.notice.setVisible(True)
        self.notice.setProperty("tone", "warn" if pending else "muted")
        self.notice.style().unpolish(self.notice)
        self.notice.style().polish(self.notice)
        self.generate_btn.setToolTip("Generate the newsletter PDF (Ctrl+P)" if not self.todo else
                                     "Still to do: " + ", ".join(s.title for s in self.todo))

    def _go_next(self) -> None:
        if getattr(self, "todo", None):
            target = self.todo[0].section_id
            self.canvas.scroll_to(target)
            self.sidebar_follow(target)
            self._section_clicked(self._find_item(target))

    def _step_zoom(self, step: int) -> None:
        index = min(max(1, self.zoom.currentIndex() + step), self.zoom.count() - 1)
        self.zoom.setCurrentIndex(index)

    def update_sources_button(self, count: int) -> None:
        self.sources_btn.setText(f"Sources  {count}" if count else "Sources")
        self.sources_btn.setChecked(self.tray.isVisible())

    def _update_undo(self) -> None:
        s = self.session
        can_undo, can_redo = bool(s and s.can_undo) and not self.editing, bool(s and s.can_redo) and not self.editing
        self.undo_btn.setEnabled(can_undo)
        self.redo_btn.setEnabled(can_redo)
        self.undo_action.setEnabled(can_undo)
        self.redo_action.setEnabled(can_redo)
        if s and s.undo_stack:
            self.undo_btn.setToolTip(f"Undo: {s.undo_stack[-1].label} (Ctrl+Z)")
        if s and s.redo_stack:
            self.redo_btn.setToolTip(f"Redo: {s.redo_stack[-1].label} (Ctrl+Shift+Z)")

    # ------------------------------------------------------------------ called by the canvas bridge
    def after_change(self, change, message: str = "") -> None:
        self.saved.setText("✓  Saved " + dt.datetime.now().strftime("%H:%M"))
        warnings = list(getattr(change, "warnings", []) or [])
        if warnings:
            self.set_message("⚠ " + " ".join(warnings), error=True)
        elif message:
            self.set_message(message)
        elif change is not None and getattr(change, "label", ""):
            self.set_message(f"{change.label} — saved.")
        self.refresh_all()

    def canvas_rendered(self, pages: int) -> None:
        self.page_count = pages
        self.pages_label.setText(f"{pages} pages")
        self.pages_label.setToolTip("Including the cover; matches the generated PDF")

    def sidebar_follow(self, section_id: str) -> None:
        it = self._find_item(section_id) or self._find_item(section_id.split("/")[0])
        if it and it is not self.sidebar.currentItem():
            self.sidebar.blockSignals(True)
            self.sidebar.setCurrentItem(it)
            self.sidebar.scrollToItem(it)
            self.sidebar.blockSignals(False)
        self.tray.set_focus_section(section_id.split("/")[0])

    def set_editing(self, editing: bool) -> None:
        self.editing = editing
        self._update_undo()

    def record_title(self, path: str) -> tuple[str, str]:
        titles = {c["id"]: c["title"] for c in self.studio.catalog}
        if path.startswith("@"):
            key = path.lstrip("@").split("/")[0]
            name = {"contacts": "Addresses and contacts", "payments": "UPI and bank details",
                    "directory_app": "Parish Directory App", "leadership": "Office bearer",
                    "organisations": "Organisation", "prayer_groups": "Prayer group",
                    "fellowships": "Fellowship"}.get(key, key)
            permanent = key == "contacts"
            return name, ("Saved in the Parish profile and reused every issue." if permanent else
                          "Saved in the Parish profile, reused every issue and reviewed yearly.")
        parts = path.split("/")
        title = titles.get(parts[0], parts[0])
        if len(parts) > 1 and not parts[1].isdigit():
            title += " · " + parts[1].replace("_", " ").title()
        return title, "This issue only. Your changes are recorded; the uploaded files are not altered."

    def browse_slot(self, slot: str, label: str = "", path: str | None = None) -> None:
        spec = SLOTS.get(slot.split("/")[0])
        if path is None:
            path, _ = QFileDialog.getOpenFileName(self, spec.label if spec else "Choose an image", "",
                                                  "Images (*.png *.jpg *.jpeg *.webp *.bmp)")
        if not path:
            return
        try:
            change = self.session.set_slot(slot, path, label)
        except (EditError, WorkflowError, OSError) as exc:
            show_error(self, "Could not use this image", exc)
            return
        self.after_change(change, f"{spec.label if spec else 'Image'} added from {Path(path).name}.")

    # ------------------------------------------------------------------ toolbar actions
    def set_message(self, text: str, error: bool = False) -> None:
        self.message.setText(text)
        self.message.setToolTip(text)
        self.message.setStyleSheet(f"color:{T['warning']};" if error else "")

    def toggle_tray(self, show: bool | None = None) -> None:
        show = (not self.tray.isVisible()) if show is None else show
        self.tray.setVisible(show)
        if show and self.session:
            self.tray.refresh()
        self.sources_btn.setChecked(show)

    def apply_zoom(self) -> None:
        """Zoom scales the finished pages; layout and page breaks are always computed at 100%."""
        text = self.zoom.currentText()
        value = "fit" if text == "Fit width" else str(int(text.rstrip("%")) / 100)
        self.canvas.page().runJavaScript(f"window.ED && ED.setZoom({value!r})")

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        if self.zoom.currentText() == "Fit width":
            self.apply_zoom()

    def undo(self) -> None:
        if self.session and not self.editing:
            change = self.session.undo()
            if change:
                self.after_change(None, f"Undone: {change.label}.")

    def redo(self) -> None:
        if self.session and not self.editing:
            change = self.session.redo()
            if change:
                self.after_change(None, f"Redone: {change.label}.")

    def change_volume(self) -> None:
        record = self.studio.issue(self.issue_id)
        value, ok = QInputDialog.getInt(self, "Volume number", "Volume number printed on the cover:",
                                        int(record["volume"]), 1, 999)
        if ok and value != int(record["volume"]):
            try:
                self.studio.create_issue(int(record["year"]), int(record["quarter"]), value, record.get("title", ""))
            except WorkflowError as exc:
                show_error(self, "Volume number", exc)
                return
            self.after_change(None, f"Volume changed to {value}.")

    def _fill_palettes(self) -> None:
        self.palette_menu.clear()
        try:
            _cycle, rows, next_choice = self.studio.palette_overview()
        except WorkflowError:
            rows, next_choice = [], None
        current = self.studio.theme_choice(self.issue_id)
        auto = self.palette_menu.addAction("Automatic (next unused palette)", lambda: self._choose_palette("automatic", None))
        auto.setEnabled(next_choice is not None)
        self.palette_menu.addSeparator()
        for r in rows:
            if not r.approved:
                continue
            pid = r.palette.id
            mine = current is not None and current.theme_id == pid
            action = self.palette_menu.addAction(status_dot(r.palette.tokens["primary"], 12),
                                                 r.palette.name + ("  ✓" if mine else "") +
                                                 ("" if r.available_now or mine else "  (used this cycle)"),
                                                 lambda p=pid: self._choose_palette("manual", p))
            action.setEnabled(r.available_now or mine)
        self.palette_menu.addSeparator()
        self.palette_menu.addAction("Manage palettes…", lambda: self.open_settings.emit("Colour palettes"))

    def _choose_palette(self, mode: str, theme_id: str | None) -> None:
        try:
            selection = self.studio.choose_theme(self.issue_id, mode, theme_id)
        except WorkflowError as exc:
            show_error(self, "Palette", exc)
            return
        self.after_change(None, f"Palette: {self.studio.palettes[selection.theme_id].name}.")

    def open_profile(self, section: str) -> None:
        self.open_settings.emit("Parish details" + (f":{section}" if section else ""))

    # ------------------------------------------------------------------ sidebar
    def _find_item(self, section_id: str):
        for i in range(self.sidebar.topLevelItemCount()):
            top = self.sidebar.topLevelItem(i)
            if top.data(0, Qt.ItemDataRole.UserRole) == section_id:
                return top
            for k in range(top.childCount()):
                if top.child(k).data(0, Qt.ItemDataRole.UserRole) == section_id:
                    return top.child(k)
        return None

    def _section_clicked(self, item, _column=0) -> None:
        sid = item.data(0, Qt.ItemDataRole.UserRole) if item else None
        if not sid:
            return
        self.canvas.scroll_to(sid)
        self.tray.set_focus_section(sid.split("/")[0])
        s = self.statuses.get(sid.split("/")[0])
        if s:
            self.set_message(f"{s.title}: {s.label}" + (f" — {s.reason}" if s.reason else ""),
                             error=s.key in ("missing", "partial", "review"))

    def _section_menu(self, pos) -> None:
        item = self.sidebar.itemAt(pos)
        if not item or not item.data(0, Qt.ItemDataRole.UserRole):
            return
        sid = item.data(0, Qt.ItemDataRole.UserRole)
        top = sid.split("/")[0]
        menu = QMenu(self)
        menu.addAction("Go to section", lambda: self.canvas.scroll_to(sid))
        if sid == "cover":
            menu.addAction("Choose cover artwork…", lambda: self.browse_slot("cover"))
            menu.exec(self.sidebar.viewport().mapToGlobal(pos))
            return
        state = self.session.state()
        decision = self.studio.issue(self.issue_id).get("decisions", {}).get(sid)
        assess = next((a for a in state.assessments if a.section_id == top), None)
        if decision in ("omit", "exclude"):
            menu.addAction("Include in this issue", lambda: self._decide(sid, None))
        elif top != "contact_details":
            status = assess.status if assess and "/" not in sid else next(
                (s.status for s in (assess.subsections if assess else ()) if f"{top}/{s.subsection_id}" == sid), "")
            menu.addAction("Leave out of this issue", lambda: self._decide(sid, "omit" if status == "missing" else "exclude"))
        catalog = next(c for c in self.studio.catalog if c["id"] == top)
        if catalog["source"] == "issue":
            menu.addAction("Attach a document…", lambda: self.tray.attach_document(top))
        else:
            menu.addAction("Edit in Parish profile…", lambda: self.open_profile(top))
        if REVIEW_CATEGORY.get(top):
            menu.addAction("Mark as reviewed", lambda: self._reviewed(REVIEW_CATEGORY[top]))
        menu.addAction("Show sources", lambda: (self.toggle_tray(True), self.tray.set_focus_section(top)))
        menu.exec(self.sidebar.viewport().mapToGlobal(pos))

    def _decide(self, key: str, decision: str | None) -> None:
        try:
            change = self.session.decide(key, decision)
        except (EditError, WorkflowError, ValueError) as exc:
            show_error(self, "Section", exc)
            return
        self.after_change(change)

    def _reviewed(self, category: str) -> None:
        self.studio.mark_profile_reviewed(category)
        self.after_change(None, "Marked as reviewed.")

    # ------------------------------------------------------------------ generate
    def generate(self, on_result=None) -> None:
        if self.editing:
            self.canvas.finish_editing()
            QTimer.singleShot(300, lambda: self.generate(on_result))
            return
        if not self.studio.theme_choice(self.issue_id):
            try:
                self.studio.choose_theme(self.issue_id, "automatic")
            except WorkflowError as exc:
                show_error(self, "Palette", exc)
                return
        blockers = self.studio.generation_blockers(self.issue_id)
        if blockers:
            self._show_blockers(blockers)
            return
        self.generate_btn.setEnabled(False)
        self.progress.setRange(0, 7)
        self.progress.setValue(0)
        self.progress.show()

        def progress(i, n, stage):
            self.progress.setRange(0, n)
            self.progress.setValue(i + 1)
            self.set_message(f"Generating: {stage}…")

        def done(result):
            self.generate_btn.setEnabled(True)
            self.progress.hide()
            self.set_message(f"Generated {result.page_count} pages." if result.checks.ok else
                             "The newsletter was generated but failed some checks.", error=not result.checks.ok)
            self.last_result = result
            if on_result:
                on_result(result)
                return
            ExportDialog(self, result).exec()

        def failed(message, _tb):
            self.generate_btn.setEnabled(True)
            self.progress.hide()
            self.set_message("Generation failed: " + message, error=True)
            show_error(self, "Could not generate the newsletter", message)

        self._job = run_in_background(self, lambda cb: self.studio.generate_preview(self.issue_id, cb), done, failed,
                                      progress)

    def _show_blockers(self, blockers: list[str]) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Not ready to generate")
        lay = QVBoxLayout(dialog)
        lay.addWidget(QLabel("Complete these, or leave them out of this issue (double-click to go there):"))
        lst = QListWidget()
        titles = {s.title: sid for sid, s in self.statuses.items()}
        for b in blockers:
            item = QListWidgetItem(b)
            name = b.split(":")[0]
            item.setData(Qt.ItemDataRole.UserRole, titles.get(name, "cover" if "Cover" in b else ""))
            lst.addItem(item)
        lst.itemDoubleClicked.connect(lambda it: (dialog.accept(), self.canvas.scroll_to(it.data(Qt.ItemDataRole.UserRole)))
                                      if it.data(Qt.ItemDataRole.UserRole) else None)
        lay.addWidget(lst)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(dialog.reject)
        lay.addWidget(buttons)
        self.blocker_dialog = dialog
        dialog.open()


# ===================================================================== new issue
class NewIssueDialog(QDialog):
    """Quarter, year and volume for a new issue (also used to duplicate one)."""

    def __init__(self, studio, parent=None, title: str = "New issue", note: str = "",
                 after: tuple[int, int] | None = None):
        super().__init__(parent)
        from ..core.issue_metadata import QUARTER_MONTHS
        self.studio = studio
        self.setWindowTitle(title)
        self.setMinimumWidth(440)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(26, 22, 26, 18)
        outer.setSpacing(6)
        heading = QLabel(title)
        heading.setObjectName("pagetitle")
        outer.addWidget(heading)
        lead = QLabel(note or "The quarter sets the months on the cover; the volume continues from earlier issues.")
        lead.setObjectName("pageintro")
        lead.setWordWrap(True)
        outer.addWidget(lead)
        outer.addSpacing(12)
        form = QFormLayout()
        form.setVerticalSpacing(10)
        today = dt.date.today()
        if after:  # the quarter after the given issue
            year, quarter = after[0] + (1 if after[1] == 4 else 0), after[1] % 4 + 1
        else:
            year = today.year + (1 if today.month >= 10 else 0)
            quarter = ((today.month - 1) // 3 + 1) % 4 + 1
        self.year = QSpinBox()
        self.year.setRange(2020, 2100)
        self.year.setValue(year)
        self.quarter = QComboBox()
        for q, months in QUARTER_MONTHS.items():
            self.quarter.addItem(f"{months[0]} – {months[-1]}", q)
        self.quarter.setCurrentIndex(quarter - 1)
        self.volume = QSpinBox()
        self.volume.setRange(1, 999)
        self.hint = QLabel("")
        self.hint.setObjectName("faint")
        form.addRow("Quarter", self.quarter)
        form.addRow("Year", self.year)
        form.addRow("Volume", self.volume)
        form.addRow("", self.hint)
        outer.addLayout(form)
        outer.addSpacing(10)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok.setText("Create draft" if after else "Create issue")
        ok.setObjectName("primary")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)
        self.year.valueChanged.connect(self._suggest)
        self.quarter.currentIndexChanged.connect(self._suggest)
        self._suggest()

    def _suggest(self) -> None:
        vol = self.studio.suggest_volume(self.year.value(), self.quarter.currentData())
        if vol:
            self.volume.setValue(vol)
            self.hint.setText(f"Suggested from the previous issues: Vol. {vol}")
        else:
            self.hint.setText("Enter the volume number printed on the cover.")

    def create(self) -> str:
        record = self.studio.create_issue(self.year.value(), self.quarter.currentData(), self.volume.value())
        return record["issue_id"]
