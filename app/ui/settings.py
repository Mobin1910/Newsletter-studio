"""Settings and first-run Parish Setup.

Settings is organised by how long information lives:

* Parish profile  — permanent details: church and publication identity, addresses and contacts.
* Annual review   — people, groups, giving and app details that are confirmed every year.
* Publication design — template and typography, colour palettes, formatting conventions.
* Local data      — backup and restore, storage, and this computer's preferences.

A focused navigation on the left, one category at a time on the right. Profile
edits collect in a save bar; palettes, formatting and local options apply at once.
"""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QInputDialog, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QScrollArea,
                               QStackedWidget, QVBoxLayout, QWidget)

from ..core.house_style import RULES
from ..services.studio import WorkflowError
from . import motion
from .common import confirm, show_error
from .icons import icon
from .profile_forms import PROFILE_GROUPS, ProfileEditor
from .theme import T

SECTION_TO_PAGE = {"contact_details": "contacts", "office_bearers": "office_bearers", "organisations": "organisations",
                   "prayer_groups_directory": "prayer_groups", "fellowships": "fellowships",
                   "giving_details": "payments", "parish_directory_app": "directory_app", "vicar_message": "vicar"}
LEGACY_TABS = {"Parish details": "church", "Colour palettes": "palettes", "Formatting": "formatting",
               "Backup and restore": "backup", "Storage": "storage"}


def swatch(colour: str, w: int = 22, h: int = 22) -> QFrame:
    frame = QFrame()
    frame.setFixedSize(w, h)
    frame.setStyleSheet(f"background:{colour}; border-radius:{w // 2}px; border:1px solid rgba(29,26,35,0.12);")
    return frame


def palette_preview(tokens) -> QWidget:
    """Miniature of a section bar, a month bar and a lavender strip in this palette."""
    w = QWidget()
    w.setFixedWidth(250)
    layout = QVBoxLayout(w)
    layout.setSpacing(0)
    layout.setContentsMargins(0, 0, 0, 0)
    for text, bg, fg in (("NEW MEMBERS", tokens["primary"], "#fff"), ("OCTOBER", tokens["primary"], "#fff"),
                         ("SUNDAY 4TH OCTOBER AT 08:30 AM", tokens["light"], tokens["accent"])):
        label = QLabel(text)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter if bg == tokens["primary"] else Qt.AlignmentFlag.AlignLeft)
        label.setStyleSheet(f"background:{bg}; color:{fg}; font-family:'Inter SemiBold'; font-size:10px; padding:2px 5px;")
        layout.addWidget(label)
    body = QLabel("Body text stays black on white.")
    body.setStyleSheet("background:#fff; color:#000; font-size:10px; padding:2px 5px; border:1px solid #e3ded4;")
    layout.addWidget(body)
    return w


def _scroll(widget: QWidget) -> QScrollArea:
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setWidget(widget)
    return area


def _page_shell(title: str, intro: str) -> tuple[QWidget, QVBoxLayout]:
    inner = QWidget()
    inner.setObjectName("settingspage")
    outer = QHBoxLayout(inner)
    outer.setContentsMargins(44, 34, 44, 30)
    column = QWidget()
    column.setMaximumWidth(760)
    lay = QVBoxLayout(column)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(0)
    heading = QLabel(title)
    heading.setObjectName("pagetitle")
    lead = QLabel(intro)
    lead.setObjectName("pageintro")
    lead.setWordWrap(True)
    lay.addWidget(heading)
    lay.addSpacing(4)
    lay.addWidget(lead)
    lay.addSpacing(24)
    body = QVBoxLayout()
    body.setSpacing(14)
    lay.addLayout(body)
    lay.addStretch(1)
    outer.addWidget(column, 1)
    outer.addStretch(1)
    return inner, body


def _subheading(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("sectiontitle")
    return label


def _para(text: str, kind: str = "muted") -> QLabel:
    label = QLabel(text)
    label.setObjectName(kind)
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


class SettingsNav(QListWidget):
    """Grouped vertical navigation: group names are quiet italic headings, categories are items."""

    def __init__(self, groups):
        super().__init__()
        self.setObjectName("settingsnav")
        self.setIconSize(QSize(17, 17))
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.keys: list[str | None] = []
        for group, items in groups:
            header = QListWidgetItem()
            header.setFlags(Qt.ItemFlag.NoItemFlags)
            label = QLabel(group)
            label.setObjectName("navgroup")
            label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom)
            header.setSizeHint(QSize(10, 40))
            self.addItem(header)
            self.setItemWidget(header, label)
            self.keys.append(None)
            for key, title, glyph in items:
                item = QListWidgetItem(icon(glyph, T["fg.muted"], 17), title)
                item.setSizeHint(QSize(10, 33))
                item.setData(Qt.ItemDataRole.UserRole, key)
                self.addItem(item)
                self.keys.append(key)

    def select(self, key: str) -> None:
        if key in self.keys:
            self.setCurrentRow(self.keys.index(key))

    def current_key(self) -> str:
        item = self.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else ""


# ===================================================================== first-run Parish Setup
class OnboardingDialog(QDialog):
    """Guided Parish Setup shown on first launch: the profile pages as steps."""

    def __init__(self, studio, parent=None):
        super().__init__(parent)
        self.studio = studio
        self.setWindowTitle("Parish Setup")
        self.resize(1160, 760)
        self.editor = ProfileEditor(studio)
        self.editor.load(studio.profile())
        self.step_keys = [key for _g, items in PROFILE_GROUPS for key, _t, _i in items]
        side = QFrame()
        side.setObjectName("settingsside")
        side.setFixedWidth(260)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(16, 26, 16, 16)
        title = QLabel("Parish Setup")
        title.setObjectName("h1")
        sl.addWidget(title)
        lead = _para("Saved on this computer and reused for every issue. Only the church's name is needed to "
                     "start; everything else can follow.")
        sl.addWidget(lead)
        sl.addSpacing(8)
        self.steps = SettingsNav(PROFILE_GROUPS)
        self.steps.currentRowChanged.connect(self._show)
        sl.addWidget(self.steps, 1)
        self.status = QLabel("")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        back = self.back_btn = QPushButton("Back")
        back.clicked.connect(lambda: self._go(-1))
        nxt = self.next_btn = QPushButton("Next")
        nxt.clicked.connect(lambda: self._go(1))
        later = QPushButton("Save and finish later")
        later.setObjectName("quiet")
        later.clicked.connect(self._save_later)
        finish = QPushButton("Finish setup")
        finish.setObjectName("primary")
        finish.clicked.connect(self._finish)
        bar = QFrame()
        bar.setObjectName("savebar")
        nav = QHBoxLayout(bar)
        nav.setContentsMargins(24, 12, 24, 12)
        nav.addWidget(self.status, 1)
        for b in (later, back, nxt, finish):
            nav.addWidget(b)
        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        right.addWidget(self.editor, 1)
        right.addWidget(bar)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(side)
        layout.addLayout(right, 1)
        self.steps.select(self.step_keys[0])

    def _show(self, _row: int) -> None:
        key = self.steps.current_key()
        if key:
            self.editor.show_page(key)
            motion.fade_in(self.editor.currentWidget(), "slow")
            index = self.step_keys.index(key) if key in self.step_keys else 0
            self.back_btn.setEnabled(index > 0)  # nothing before the first step
            self.next_btn.setEnabled(index < len(self.step_keys) - 1)

    def _go(self, step: int) -> None:
        index = self.step_keys.index(self.steps.current_key()) if self.steps.current_key() in self.step_keys else 0
        self.steps.select(self.step_keys[max(0, min(len(self.step_keys) - 1, index + step))])

    def _save_later(self) -> None:
        self.studio.save_profile(self.editor.collect())
        self.reject()

    def _finish(self) -> None:
        profile = self.editor.collect()
        missing = self.studio.onboarding_missing(profile)
        if missing:
            self.studio.save_profile(profile)
            self.status.setObjectName("error")
            self.status.setStyleSheet(f"color:{T['error']};")
            self.status.setText("Still needed: " + "; ".join(missing))
            return
        try:
            self.studio.finish_onboarding(profile)
        except WorkflowError as exc:
            show_error(self, "Parish Setup", exc)
            return
        self.accept()


# ===================================================================== Settings
class SettingsDialog(QDialog):
    def __init__(self, studio, parent=None, start_tab: str = ""):
        super().__init__(parent)
        self.studio = studio
        self.setWindowTitle("Settings")
        self.resize(1180, 780)
        self.dirty = False
        self.editor = ProfileEditor(studio)
        self.editor.load(studio.profile())
        self.editor.changed.connect(lambda: self._set_dirty(True))
        self.editor.reviewed.connect(self._reviewed)
        groups = [(g, items) for g, items in PROFILE_GROUPS]
        design = list(groups[2][1]) + [("palettes", "Colour palettes", "swatches"),
                                       ("formatting", "Formatting conventions", "paragraph")]
        groups[2] = (groups[2][0], tuple(design))
        groups.append(("Local data", (("backup", "Backup and restore", "floppy-disk"),
                                      ("storage", "Storage and this computer", "hard-drives"))))
        self.stack = QStackedWidget()
        self.stack.addWidget(self.editor)
        self.other: dict[str, QWidget] = {}
        self.palette_page = QWidget()
        self._build_palettes()
        for key, page in (("palettes", _scroll(self.palette_page)), ("formatting", _scroll(self._formatting())),
                          ("backup", _scroll(self._backup())), ("storage", _scroll(self._storage()))):
            self.other[key] = page
            self.stack.addWidget(page)
        side = QFrame()
        side.setObjectName("settingsside")
        side.setFixedWidth(272)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(16, 26, 16, 16)
        title = QLabel("Settings")
        title.setObjectName("h1")
        sl.addWidget(title)
        sl.addSpacing(6)
        self.nav = SettingsNav(groups)
        self.nav.currentRowChanged.connect(self._show)
        sl.addWidget(self.nav, 1)
        reminders = studio.review_reminders()
        if reminders:
            due = _para(f"{len(reminders)} item(s) due for their yearly review.", "warn")
            sl.addWidget(due)
        self.savebar = QFrame()
        self.savebar.setObjectName("savebar")
        bl = QHBoxLayout(self.savebar)
        bl.setContentsMargins(24, 12, 24, 12)
        self.save_state = QLabel("")
        self.save_state.setObjectName("muted")
        bl.addWidget(self.save_state, 1)
        self.discard_btn = QPushButton("Discard changes")
        self.discard_btn.setObjectName("quiet")
        self.discard_btn.clicked.connect(self._discard)
        self.save_btn = QPushButton("Save changes")
        self.save_btn.setObjectName("primary")
        self.save_btn.clicked.connect(self._save_profile)
        bl.addWidget(self.discard_btn)
        bl.addWidget(self.save_btn)
        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        right.addWidget(self.stack, 1)
        right.addWidget(self.savebar)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(side)
        layout.addLayout(right, 1)
        self._set_dirty(False)
        page, _, section = start_tab.partition(":")
        key = (SECTION_TO_PAGE.get(section) or (section if section in self.nav.keys else None) or LEGACY_TABS.get(page)
               or (page if page in self.nav.keys else "church"))
        self.nav.select(key)

    # -- navigation
    def _show(self, _row: int) -> None:
        key = self.nav.current_key()
        if not key:
            return
        if key in self.other:
            self.stack.setCurrentWidget(self.other[key])
        else:
            self.stack.setCurrentWidget(self.editor)
            self.editor.show_page(key)
        self.savebar.setVisible(key not in self.other or self.dirty)
        motion.fade_in(self.stack.currentWidget() if key in self.other else self.editor.currentWidget(), "slow")

    def current_page(self) -> str:
        return self.nav.current_key()

    # -- profile saving
    def _set_dirty(self, dirty: bool) -> None:
        self.dirty = dirty
        self.save_btn.setEnabled(dirty)
        self.discard_btn.setVisible(dirty)
        self.save_state.setText("Unsaved changes to the parish profile." if dirty
                                else "Parish profile saved on this computer.")
        self.save_state.setObjectName("warn" if dirty else "muted")
        self.save_state.setStyleSheet(f"color:{T['warning']};" if dirty else "")
        if dirty:
            self.savebar.show()

    def _save_profile(self) -> None:
        self.studio.save_profile(self.editor.collect())
        self.editor.profile = self.studio.profile()
        self._set_dirty(False)
        self.save_state.setText("Saved.")
        motion.fade_in(self.save_state, "base")

    def _reviewed(self, category: str) -> None:
        self._save_profile()
        self.save_state.setText("Marked as reviewed today and saved.")

    def _discard(self) -> None:
        self.editor.load(self.studio.profile())
        self._set_dirty(False)

    def done(self, result: int) -> None:
        if self.dirty:
            box = QMessageBox(self)
            box.setWindowTitle("Unsaved changes")
            box.setText("Save the changes to the parish profile?")
            save = box.addButton("Save", QMessageBox.ButtonRole.AcceptRole)
            box.addButton("Don't save", QMessageBox.ButtonRole.DestructiveRole)
            cancel = box.addButton(QMessageBox.StandardButton.Cancel)
            box.exec()
            if box.clickedButton() is cancel:
                return
            if box.clickedButton() is save:
                self._save_profile()
        super().done(result)

    # ------------------------------------------------------------------ palettes
    def _build_palettes(self) -> None:
        old = self.palette_page.layout()
        if old:
            QWidget().setLayout(old)  # discard previous layout
        outer = QVBoxLayout(self.palette_page)
        outer.setContentsMargins(0, 0, 0, 0)
        inner, body = _page_shell("Colour palettes",
                                  "Only the accent colours change between issues. A palette is not used again until "
                                  "every other approved palette has been used, and a new cycle never starts with the "
                                  "previous issue's colour. Only approved palettes take part.")
        self.palette_page.setObjectName("settingspage")
        outer.addWidget(inner)
        cycle, rows, upcoming = self.studio.palette_overview()
        if upcoming:
            body.addWidget(_para(f"Cycle {cycle}. The next issue will use {self.studio.palettes[upcoming].name} "
                                 "unless you choose another unused palette.", "muted"))
        else:
            body.addWidget(_para(f"Cycle {cycle}. No palette is available for the next issue — approve another "
                                 "palette below.", "error"))
        body.addSpacing(6)
        for row in rows:
            line = QFrame()
            line.setObjectName("issuerow")
            lay = QHBoxLayout(line)
            lay.setContentsMargins(0, 14, 0, 14)
            lay.setSpacing(16)
            dots = QHBoxLayout()
            dots.setSpacing(4)
            dots.addWidget(swatch(row.palette.primary))
            dots.addWidget(swatch(row.palette.light))
            lay.addLayout(dots)
            text = QVBoxLayout()
            text.setSpacing(2)
            name = QLabel(row.palette.name)
            name.setObjectName("recordtitle")
            status = ("Available for the next issue" if row.available_now else
                      ("Used this cycle by " + ", ".join(row.used_by)) if row.used_by else
                      "Not approved" if not row.approved else "")
            if row.problems:
                status = " ".join(row.problems)
            sub = QLabel(status)
            sub.setObjectName("recordsub")
            sub.setWordWrap(True)
            text.addWidget(name)
            text.addWidget(sub)
            lay.addLayout(text, 1)
            lay.addWidget(palette_preview(row.palette.tokens))
            box = QCheckBox("Approved")
            box.setChecked(row.approved)
            box.setEnabled(not row.problems)
            box.toggled.connect(lambda checked, pid=row.palette.id: self._approve(pid, checked))
            lay.addWidget(box)
            body.addWidget(line)

    def _approve(self, palette_id: str, approved: bool) -> None:
        try:
            self.studio.set_palette_approval(palette_id, approved)
        except WorkflowError as exc:
            show_error(self, "Palette", exc)
        self._build_palettes()

    # ------------------------------------------------------------------ formatting
    def _formatting(self) -> QWidget:
        inner, body = _page_shell("Formatting conventions",
                                  "Approved house style applied to printed names, ER numbers and times. These never "
                                  "change wording, and every change they make is listed where the content is reviewed.")
        settings = self.studio.settings()
        self.rule_boxes = {}
        for key, text in RULES.items():
            box = QCheckBox(text)
            box.setChecked(key in settings.get("house_style_rules", []))
            box.toggled.connect(self._save_formatting)
            self.rule_boxes[key] = box
            body.addWidget(box)
        body.addSpacing(10)
        body.addWidget(_subheading("Printing"))
        self.mobile_box = QCheckBox("Print mobile numbers in the New Members table (the 2026 layout does not)")
        self.mobile_box.setChecked(bool(settings.get("print_new_member_mobile")))
        self.mobile_box.toggled.connect(self._save_formatting)
        body.addWidget(self.mobile_box)
        body.addSpacing(10)
        body.addWidget(_subheading("Source files"))
        self.retain_box = QCheckBox("Keep a copy of uploaded source files with each issue "
                                    "(otherwise only the extracted content is kept)")
        self.retain_box.setChecked(bool(settings.get("retain_source_files")))
        self.retain_box.toggled.connect(self._save_formatting)
        body.addWidget(self.retain_box)
        return inner

    def _save_formatting(self) -> None:
        self.studio.update_settings(
            house_style_rules=[k for k, b in self.rule_boxes.items() if b.isChecked()],
            print_new_member_mobile=self.mobile_box.isChecked(), retain_source_files=self.retain_box.isChecked())

    # ------------------------------------------------------------------ backup
    def _backup(self) -> QWidget:
        inner, body = _page_shell("Backup and restore",
                                  "Move the parish's data to another computer, or keep a safe copy. Nothing is "
                                  "uploaded anywhere.")
        body.addWidget(_subheading("Backup"))
        body.addWidget(_para("A backup holds the parish profile, church images, palette and issue history and every "
                             "issue's data. It contains sensitive parish information, so it is encrypted with your "
                             "password and saved only where you choose. Without the password it cannot be opened."))
        self.include_exports = QCheckBox("Also include exported newsletter PDFs")
        body.addWidget(self.include_exports)
        create = QPushButton("Create backup…")
        create.setObjectName("primary")
        create.setIcon(icon("floppy-disk", "#fdfcfa", 16))
        create.clicked.connect(self._create_backup)
        body.addWidget(create, 0, Qt.AlignmentFlag.AlignLeft)
        body.addSpacing(16)
        body.addWidget(_subheading("Parish setup file for a new computer"))
        body.addWidget(_para("For a new secretary or a new computer: the church's details, office bearers, groups, "
                             "giving details, church images and the latest published issue, in one password-"
                             "protected file. On the new computer, Newsletter Studio offers to open it when it first "
                             "starts (it looks in Downloads, Desktop and Documents). Tell them the password "
                             "separately."))
        make_setup = QPushButton("Create parish setup file…")
        make_setup.setIcon(icon("export", T["fg.default"], 16))
        make_setup.clicked.connect(lambda *_: self._create_setup_file())
        body.addWidget(make_setup, 0, Qt.AlignmentFlag.AlignLeft)
        body.addSpacing(16)
        body.addWidget(_subheading("Restore"))
        body.addWidget(_para("Restoring replaces this computer's data with the backup's. The current data is kept in a "
                             "separate folder next to it, so nothing is lost. Works between Windows and Mac."))
        restore = QPushButton("Restore from backup…")
        restore.clicked.connect(self._restore)
        body.addWidget(restore, 0, Qt.AlignmentFlag.AlignLeft)
        return inner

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
        except Exception as exc:  # noqa: BLE001 - reported to the administrator
            show_error(self, "Backup failed", exc)
            return
        QMessageBox.information(self, "Backup created", f"Saved to {saved}")

    def _create_setup_file(self) -> None:
        church = self.studio.profile().get("identity", {}).get("short_name") or "Koinonia"
        path, _ = QFileDialog.getSaveFileName(self, "Save parish setup file", f"{church}-parish-setup.kparish",
                                              "Parish setup file (*.kparish)")
        if not path:
            return
        password = self._password("Parish setup file password", twice=True)
        if password is None:
            return
        try:
            saved = self.studio.create_parish_setup(path, password)
        except Exception as exc:  # noqa: BLE001 - reported to the administrator
            show_error(self, "Parish setup file", exc)
            return
        QMessageBox.information(self, "Parish setup file", f"Saved to {saved}\n\nSend the file to the new "
                                "secretary, and tell them the password separately (for example by phone).")

    def _restore(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose backup", "", "Backup (*.kbackup)")
        if not path or not confirm(self, "Restore", "Replace this computer's parish data with the backup?"):
            return
        password = self._password("Backup password", twice=False)
        if password is None:
            return
        try:
            previous = self.studio.restore(path, password)
        except Exception as exc:  # noqa: BLE001 - reported to the administrator
            show_error(self, "Restore failed", exc)
            return
        self.editor.load(self.studio.profile())
        self._set_dirty(False)
        self._build_palettes()
        QMessageBox.information(self, "Restored", "The backup was restored."
                                + (f"\nPrevious data kept in: {previous}" if previous else ""))

    # ------------------------------------------------------------------ storage and this computer
    def _storage(self) -> QWidget:
        inner, body = _page_shell("Storage and this computer",
                                  "Where the parish's data lives, and preferences for this computer only.")
        root = self.studio.store.root
        body.addWidget(_subheading("Local data"))
        body.addWidget(_para("All parish data stays on this computer, in:"))
        path = _para(str(root), "mono")
        body.addWidget(path)
        open_btn = QPushButton("Open folder")
        open_btn.setIcon(icon("folder-open", T["fg.default"], 16))
        open_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(root))))
        body.addWidget(open_btn, 0, Qt.AlignmentFlag.AlignLeft)
        body.addSpacing(8)
        body.addWidget(_para("Temporary working files are deleted after each generation. If a generation was "
                             "interrupted, leftovers can be cleared here. Uploaded files and exported PDFs are not "
                             "touched."))
        clear = QPushButton("Clear temporary files")
        clear.clicked.connect(self._clear)
        body.addWidget(clear, 0, Qt.AlignmentFlag.AlignLeft)
        body.addSpacing(16)
        body.addWidget(_subheading("Motion"))
        self.motion_choice = QComboBox()
        for label, value in (("Follow this computer's setting", None), ("Reduce motion", True), ("Full motion", False)):
            self.motion_choice.addItem(label, value)
        current = self.studio.settings().get("reduce_motion")
        self.motion_choice.setCurrentIndex({None: 0, True: 1, False: 2}.get(current, 0))
        self.motion_choice.currentIndexChanged.connect(self._save_motion)
        self.motion_choice.setMaximumWidth(320)
        body.addWidget(self.motion_choice)
        body.addWidget(_para("Reducing motion makes transitions instant everywhere in the application.", "faint"))
        return inner

    def _save_motion(self) -> None:
        value = self.motion_choice.currentData()
        self.studio.update_settings(reduce_motion=value)
        motion.set_reduced(value)

    def _clear(self) -> None:
        removed = self.studio.clear_temporary_files()
        QMessageBox.information(self, "Temporary files", f"Removed {removed} temporary item(s).")
