"""Main window: a quiet start page (issues) and the document workspace."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QMainWindow,
                               QMessageBox, QPushButton, QStackedWidget, QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from ..services.studio import WorkflowError
from ..version import APP_NAME, APP_VERSION
from .common import show_error
from .settings import OnboardingDialog, SettingsDialog
from .workspace import NewIssueDialog, Workspace

START_QSS = """
QWidget#start { background: #f6f4f8; }
QLabel#title { font-size: 22px; font-weight: 600; color: #2b2233; }
QLabel#sub, QLabel#foot { color: #6b6473; }
QLabel#warn { color: #8a5300; }
QPushButton#primary { background: #7030A0; color: #fff; border: none; border-radius: 4px; padding: 7px 16px; font-weight: 600; }
QPushButton#primary:hover { background: #5e2788; }
QPushButton#plain { background: #fff; border: 1px solid #d9d0e2; border-radius: 4px; padding: 6px 12px; }
QPushButton#plain:hover { border-color: #7030A0; }
QTableWidget { background: #fff; border: 1px solid #e3dde8; gridline-color: #efeaf2; }
QHeaderView::section { background: #faf8fb; border: none; border-bottom: 1px solid #e3dde8; padding: 5px; color: #4a4152; }
"""


class StartPage(QWidget):
    """Create or open an issue. History, settings and the workbook template are secondary."""

    def __init__(self, window):
        super().__init__()
        self.window = window
        self.setObjectName("start")
        self.setStyleSheet(START_QSS)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(48, 36, 48, 20)
        self.title = QLabel()
        self.title.setObjectName("title")
        self.sub = QLabel()
        self.sub.setObjectName("sub")
        outer.addWidget(self.title)
        outer.addWidget(self.sub)
        self.notice = QLabel()
        self.notice.setObjectName("warn")
        self.notice.setWordWrap(True)
        outer.addWidget(self.notice)
        row = QHBoxLayout()
        self.continue_btn = QPushButton()
        self.continue_btn.setObjectName("primary")
        self.continue_btn.clicked.connect(self._continue)
        self.new_btn = QPushButton("New issue…")
        self.new_btn.setObjectName("plain")
        self.new_btn.clicked.connect(window.new_issue)
        row.addWidget(self.continue_btn)
        row.addWidget(self.new_btn)
        row.addStretch()
        for text, slot in (("Parish profile", lambda: window.settings("Parish details")),
                           ("Settings", lambda: window.settings("")),
                           ("Excel template…", window.save_template)):
            b = QPushButton(text)
            b.setObjectName("plain")
            b.clicked.connect(slot)
            row.addWidget(b)
        outer.addSpacing(10)
        outer.addLayout(row)
        outer.addSpacing(18)
        outer.addWidget(QLabel("<b>Issues</b>"))
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Issue", "Volume", "Palette", "Status", "Pages", "Latest export"])
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.doubleClicked.connect(lambda *_: self._open_selected())
        outer.addWidget(self.table, 1)
        row2 = QHBoxLayout()
        open_btn = QPushButton("Open issue")
        open_btn.setObjectName("plain")
        open_btn.clicked.connect(self._open_selected)
        pdf_btn = QPushButton("Open exported PDF")
        pdf_btn.setObjectName("plain")
        pdf_btn.clicked.connect(self._open_pdf)
        row2.addWidget(open_btn)
        row2.addWidget(pdf_btn)
        row2.addStretch()
        outer.addLayout(row2)
        self.foot = QLabel()
        self.foot.setObjectName("foot")
        self.foot.setWordWrap(True)
        outer.addWidget(self.foot)

    def refresh(self) -> None:
        studio = self.window.studio
        profile = studio.profile()
        ident = profile.get("identity", {})
        self.title.setText(ident.get("publication_title") or "Stephanian Koinonia")
        self.sub.setText((ident.get("church_name") + " · " if ident.get("church_name") else "") + "Newsletter Studio")
        notes = []
        if studio.needs_onboarding():
            notes.append("Parish Setup is not finished yet.")
        else:
            notes += studio.review_reminders()
        self.notice.setText(("Please review in the Parish profile: " if not studio.needs_onboarding() and notes else "")
                            + " ".join(notes))
        self.notice.setVisible(bool(notes))
        self.issues = studio.history()
        drafts = [i for i in self.issues if i.get("status") not in ("historical",)]
        self.latest = drafts[0] if drafts else None
        self.continue_btn.setVisible(self.latest is not None)
        if self.latest:
            self.continue_btn.setText(f"Continue {self.latest['issue_id']}")
        self.table.setRowCount(len(self.issues))
        for r, issue in enumerate(self.issues):
            theme = (issue.get("theme") or {}).get("id")
            exports = issue.get("exports", [])
            values = (f"{issue['issue_id']}", str(issue["volume"]),
                      studio.palettes[theme].name if theme in studio.palettes else "—", issue.get("status", ""),
                      str(exports[-1]["pages"]) if exports else "", exports[-1]["path"] if exports else issue.get("note", ""))
            for c, value in enumerate(values):
                self.table.setItem(r, c, QTableWidgetItem(value))
        self.table.resizeColumnsToContents()
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        self.foot.setText(f"{APP_NAME} {APP_VERSION} · works offline · parish data stays on this computer "
                          f"({studio.store.root})")

    def _continue(self) -> None:
        if self.latest:
            self.window.open_issue(self.latest["issue_id"])

    def _selected(self):
        row = self.table.currentRow()
        return self.issues[row] if 0 <= row < len(self.issues) else None

    def _open_selected(self) -> None:
        issue = self._selected()
        if not issue:
            return
        if issue.get("status") == "historical":
            show_error(self, "Issues", "This issue was produced before the application and has no stored content "
                                       "to open.")
            return
        self.window.open_issue(issue["issue_id"])

    def _open_pdf(self) -> None:
        issue = self._selected()
        if not issue or not issue.get("exports"):
            show_error(self, "Issues", "This issue has no exported PDF recorded in this application.")
            return
        path = Path(issue["exports"][-1]["path"])
        if not path.exists():
            show_error(self, "Issues", f"The file is no longer at {path}.")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


class MainWindow(QMainWindow):
    def __init__(self, studio):
        super().__init__()
        self.studio = studio
        self.setWindowTitle(APP_NAME)
        self.resize(1400, 900)
        self.stack = QStackedWidget()
        self.start = StartPage(self)
        self.workspace = Workspace(studio)
        self.workspace.home_requested.connect(self.show_dashboard)
        self.workspace.open_settings.connect(self.settings)
        self.stack.addWidget(self.start)
        self.stack.addWidget(self.workspace)
        self.setCentralWidget(self.stack)

    def show_dashboard(self) -> None:
        self.start.refresh()
        self.stack.setCurrentWidget(self.start)

    def new_issue(self) -> None:
        if self.studio.needs_onboarding():
            QMessageBox.information(self, "Parish Setup", "Please finish Parish Setup first.")
            self.onboarding()
            return
        dialog = NewIssueDialog(self.studio, self)
        if dialog.exec():
            try:
                issue_id = dialog.create()
            except WorkflowError as exc:
                show_error(self, "New issue", exc)
                return
            self.open_issue(issue_id)

    def open_issue(self, issue_id: str) -> None:
        self.workspace.open_issue(issue_id)
        self.stack.setCurrentWidget(self.workspace)
        self.setWindowTitle(f"{issue_id} — {APP_NAME}")

    def onboarding(self) -> None:
        OnboardingDialog(self.studio, self).exec()
        self.start.refresh()

    def settings(self, tab: str = "") -> None:
        SettingsDialog(self.studio, self, tab).exec()
        if self.stack.currentWidget() is self.workspace and self.workspace.issue_id:
            self.workspace.refresh_all()
        else:
            self.start.refresh()

    def save_template(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Save workbook template", "Koinonia_Quarterly_Template.xlsx",
                                              "Excel (*.xlsx)")
        if path:
            self.studio.save_workbook_template(path)
            QMessageBox.information(self, "Template saved", f"Saved to {path}")
