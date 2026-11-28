"""First-run Parish Setup and the Settings window."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QFormLayout, QFrame, QGridLayout, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QListWidget, QMessageBox, QScrollArea, QTabWidget,
                               QVBoxLayout, QWidget)

from ..core.house_style import RULES
from ..services.studio import WorkflowError
from .common import button, confirm, heading, note, show_error
from .profile_forms import ProfileEditor


class OnboardingDialog(QDialog):
    """Guided Parish Setup shown on first launch."""

    def __init__(self, studio, parent=None):
        super().__init__(parent)
        self.studio = studio
        self.setWindowTitle("Parish Setup")
        self.resize(1080, 720)
        self.editor = ProfileEditor(studio)
        self.editor.tabBar().hide()
        self.editor.load(studio.profile())
        self.steps = QListWidget()
        self.steps.setObjectName("steps")
        self.steps.setFixedWidth(230)
        for i, name in enumerate(ProfileEditor.TABS):
            self.steps.addItem(f"{chr(65 + i)}. {name}")
        self.steps.currentRowChanged.connect(self.editor.setCurrentIndex)
        self.steps.setCurrentRow(0)
        self.status = note("")
        back, nxt = button("Back", lambda: self._go(-1)), button("Next", lambda: self._go(1))
        finish = button("Finish setup", self._finish, primary=True)
        later = button("Save and finish later", self._save_later)
        nav = QHBoxLayout()
        nav.addWidget(self.status, 1)
        for b in (later, back, nxt, finish):
            nav.addWidget(b)
        body = QHBoxLayout()
        body.addWidget(self.steps)
        body.addWidget(self.editor, 1)
        layout = QVBoxLayout(self)
        layout.addWidget(heading("Welcome — let's set up your parish"))
        layout.addWidget(note("These details are saved on this computer and reused for every issue. You can change "
                              "them later in Parish Settings. Only the items marked as required in the last step "
                              "are needed to start; everything else can be added later."))
        layout.addLayout(body, 1)
        layout.addLayout(nav)

    def _go(self, step: int) -> None:
        self.steps.setCurrentRow(max(0, min(self.steps.count() - 1, self.steps.currentRow() + step)))

    def _save_later(self) -> None:
        self.studio.save_profile(self.editor.collect())
        self.reject()

    def _finish(self) -> None:
        profile = self.editor.collect()
        missing = self.studio.onboarding_missing(profile)
        if missing:
            self.studio.save_profile(profile)
            self.status.setObjectName("error")
            self.status.setText("Still needed: " + "; ".join(missing))
            self.status.setStyleSheet("color:#b00020")
            return
        try:
            self.studio.finish_onboarding(profile)
        except WorkflowError as exc:
            show_error(self, "Parish Setup", exc)
            return
        self.accept()


def swatch(colour: str, w: int = 26, h: int = 18) -> QFrame:
    frame = QFrame()
    frame.setFixedSize(w, h)
    frame.setStyleSheet(f"background:{colour}; border:1px solid #999;")
    return frame


def palette_preview(tokens) -> QWidget:
    """Miniature of a section bar, a month bar and a lavender strip in this palette."""
    w = QWidget()
    w.setFixedWidth(260)
    layout = QVBoxLayout(w)
    layout.setSpacing(0)
    layout.setContentsMargins(0, 0, 0, 0)
    for text, bg, fg in (("NEW MEMBERS", tokens["primary"], "#fff"), ("OCTOBER", tokens["primary"], "#fff"),
                         ("SUNDAY 4TH OCTOBER AT 08:30 AM", tokens["light"], tokens["accent"])):
        label = QLabel(text)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter if bg == tokens["primary"] else Qt.AlignmentFlag.AlignLeft)
        label.setStyleSheet(f"background:{bg}; color:{fg}; font-weight:700; font-size:11px; padding:2px 4px;")
        layout.addWidget(label)
    body = QLabel("Body text stays black on white.")
    body.setStyleSheet("background:#fff; color:#000; font-size:11px; padding:2px 4px; border:1px solid #ccc;")
    layout.addWidget(body)
    return w


class SettingsDialog(QDialog):
    def __init__(self, studio, parent=None, start_tab: str = ""):
        super().__init__(parent)
        self.studio = studio
        self.setWindowTitle("Parish Settings")
        self.resize(1120, 760)
        self.tabs = QTabWidget()
        self.editor = ProfileEditor(studio)
        self.editor.load(studio.profile())
        profile_page = QWidget()
        pl = QVBoxLayout(profile_page)
        reminders = studio.review_reminders()
        if reminders:
            pl.addWidget(note("Due for review (still used until you change them):\n• " + "\n• ".join(reminders), "warn"))
        pl.addWidget(self.editor, 1)
        save = QHBoxLayout()
        save.addWidget(note("Changes apply to future editions. Published PDFs are never changed."), 1)
        save.addWidget(button("Save parish details", self._save_profile, primary=True))
        pl.addLayout(save)
        self.tabs.addTab(profile_page, "Parish details")
        self.palette_page = QWidget()
        self.tabs.addTab(self._scroll(self.palette_page), "Colour palettes")
        self._build_palettes()
        self.tabs.addTab(self._formatting(), "Formatting")
        self.tabs.addTab(self._backup(), "Backup and restore")
        self.tabs.addTab(self._storage(), "Storage")
        layout = QVBoxLayout(self)
        layout.addWidget(self.tabs)
        start_tab, _, section = start_tab.partition(":")
        names = [self.tabs.tabText(i) for i in range(self.tabs.count())]
        if start_tab in names:
            self.tabs.setCurrentIndex(names.index(start_tab))
        inner = {"contact_details": "Addresses and contacts", "office_bearers": "Office bearers",
                 "organisations": "Organisations", "prayer_groups_directory": "Prayer groups",
                 "fellowships": "Fellowships", "giving_details": "Payment and giving",
                 "parish_directory_app": "Parish Directory App"}.get(section)
        tabs = [self.editor.tabText(i) for i in range(self.editor.count())]
        if inner in tabs:
            self.editor.setCurrentIndex(tabs.index(inner))

    @staticmethod
    def _scroll(widget: QWidget) -> QScrollArea:
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(widget)
        return area

    def _save_profile(self) -> None:
        self.studio.save_profile(self.editor.collect())
        QMessageBox.information(self, "Saved", "Parish details saved.")

    # ------------------------------------------------------------------ palettes
    def _build_palettes(self) -> None:
        old = self.palette_page.layout()
        if old:
            QWidget().setLayout(old)  # discard previous layout
        layout = QVBoxLayout(self.palette_page)
        cycle, rows, upcoming = self.studio.palette_overview()
        layout.addWidget(heading("Colour palettes", 2))
        layout.addWidget(note("Only the accent colours change between issues. A palette is not used again until "
                              "every other approved palette has been used, and a new cycle never starts with the "
                              "previous issue's colour. Only approved palettes take part."))
        if upcoming:
            name = self.studio.palettes[upcoming].name
            layout.addWidget(note(f"Current cycle: {cycle}. Next automatic palette: {name}.", "ok"))
        else:
            layout.addWidget(note(f"Current cycle: {cycle}. No palette is available for the next issue — approve "
                                  "another palette below.", "error"))
        grid = QGridLayout()
        for c, title in enumerate(("", "Palette", "Preview", "Approved", "Used by")):
            grid.addWidget(QLabel(f"<b>{title}</b>"), 0, c)
        for r, row in enumerate(rows, start=1):
            colours = QHBoxLayout()
            colours.addWidget(swatch(row.palette.primary))
            colours.addWidget(swatch(row.palette.light))
            holder = QWidget()
            holder.setLayout(colours)
            grid.addWidget(holder, r, 0)
            status = "available now" if row.available_now else ("used in this cycle" if row.used_by else "")
            grid.addWidget(QLabel(f"<b>{row.palette.name}</b><br><span style='color:#666'>{status}</span>"), r, 1)
            grid.addWidget(palette_preview(row.palette.tokens), r, 2)
            box = QCheckBox("Approved")
            box.setChecked(row.approved)
            box.setEnabled(not row.problems)
            if row.problems:
                box.setToolTip(" ".join(row.problems))
            box.toggled.connect(lambda checked, pid=row.palette.id: self._approve(pid, checked))
            grid.addWidget(box, r, 3)
            grid.addWidget(note(", ".join(row.used_by) or "—"), r, 4)
        layout.addLayout(grid)
        layout.addStretch()

    def _approve(self, palette_id: str, approved: bool) -> None:
        try:
            self.studio.set_palette_approval(palette_id, approved)
        except WorkflowError as exc:
            show_error(self, "Palette", exc)
        self._build_palettes()

    # ------------------------------------------------------------------ formatting
    def _formatting(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        settings = self.studio.settings()
        layout.addWidget(heading("House style", 2))
        layout.addWidget(note("Approved formatting conventions applied to printed names, ER numbers and times. "
                              "They never change wording; every change is listed on the review screen."))
        self.rule_boxes = {}
        for key, text in RULES.items():
            box = QCheckBox(text)
            box.setChecked(key in settings.get("house_style_rules", []))
            box.toggled.connect(self._save_formatting)
            self.rule_boxes[key] = box
            layout.addWidget(box)
        layout.addWidget(heading("Printing options", 2))
        self.mobile_box = QCheckBox("Print mobile numbers in the New Members table (the 2026 layout does not)")
        self.mobile_box.setChecked(bool(settings.get("print_new_member_mobile")))
        self.mobile_box.toggled.connect(self._save_formatting)
        layout.addWidget(self.mobile_box)
        layout.addWidget(heading("Source files", 2))
        self.retain_box = QCheckBox("Keep a copy of uploaded source files with each issue "
                                    "(otherwise only the extracted content is kept)")
        self.retain_box.setChecked(bool(settings.get("retain_source_files")))
        self.retain_box.toggled.connect(self._save_formatting)
        layout.addWidget(self.retain_box)
        layout.addStretch()
        return page

    def _save_formatting(self) -> None:
        self.studio.update_settings(
            house_style_rules=[k for k, b in self.rule_boxes.items() if b.isChecked()],
            print_new_member_mobile=self.mobile_box.isChecked(), retain_source_files=self.retain_box.isChecked())

    # ------------------------------------------------------------------ backup
    def _backup(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(heading("Backup", 2))
        layout.addWidget(note("A backup contains the parish profile, church assets, palette and issue history and "
                              "issue data. It contains sensitive parish information: it is encrypted with your "
                              "password and saved only where you choose. Nothing is uploaded anywhere. Keep the "
                              "password safe — without it the backup cannot be opened."))
        self.include_exports = QCheckBox("Also include exported newsletter PDFs")
        layout.addWidget(self.include_exports)
        layout.addWidget(button("Create backup…", self._create_backup, primary=True))
        layout.addWidget(heading("Restore", 2))
        layout.addWidget(note("Restoring replaces the data on this computer with the backup's data. The current data "
                              "is kept in a separate folder next to it, so nothing is lost. Works between Windows "
                              "and Mac."))
        layout.addWidget(button("Restore from backup…", self._restore))
        layout.addStretch()
        return page

    def _password(self, title: str, twice: bool) -> str | None:
        first, ok = QInputDialog.getText(self, title, "Password (at least 8 characters):", QLineEdit.EchoMode.Password)
        if not ok:
            return None
        if twice:
            second, ok = QInputDialog.getText(self, title, "Type the password again:", QLineEdit.EchoMode.Password)
            if not ok:
                return None
            if first != second:
                show_error(self, title, "The passwords do not match.")
                return None
        return first

    def _create_backup(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Save backup", "Koinonia-backup.kbackup", "Backup (*.kbackup)")
        if not path:
            return
        password = self._password("Backup password", twice=True)
        if password is None:
            return
        try:
            saved = self.studio.backup(path, password, self.include_exports.isChecked())
        except Exception as exc:
            show_error(self, "Backup failed", exc)
            return
        QMessageBox.information(self, "Backup created", f"Saved to {saved}")

    def _restore(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose backup", "", "Backup (*.kbackup)")
        if not path or not confirm(self, "Restore", "Replace this computer's parish data with the backup?"):
            return
        password = self._password("Backup password", twice=False)
        if password is None:
            return
        try:
            previous = self.studio.restore(path, password)
        except Exception as exc:
            show_error(self, "Restore failed", exc)
            return
        self.editor.load(self.studio.profile())
        self._build_palettes()
        QMessageBox.information(self, "Restored", "The backup was restored."
                                + (f"\nPrevious data kept in: {previous}" if previous else ""))

    # ------------------------------------------------------------------ storage
    def _storage(self) -> QWidget:
        page = QWidget()
        layout = QFormLayout(page)
        root = self.studio.store.root
        layout.addRow(heading("Local storage", 2))
        layout.addRow(note("All parish data stays on this computer in:"))
        layout.addRow(note(str(root)), button("Open folder", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(root)))))
        layout.addRow(note("Temporary working files are deleted after each generation. If a generation was "
                           "interrupted, leftovers can be cleared here. Uploaded files and exported PDFs are not "
                           "touched."))
        layout.addRow(button("Clear temporary files", self._clear))
        return page

    def _clear(self) -> None:
        removed = self.studio.clear_temporary_files()
        QMessageBox.information(self, "Temporary files", f"Removed {removed} temporary item(s).")
