"""Main window: dashboard, previous issues, and the issue workflow."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QHeaderView, QMainWindow, QMessageBox, QStackedWidget,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QAbstractItemView)

from ..version import APP_NAME, APP_VERSION
from .common import button, heading, note, show_error
from .issue_flow import IssueFlow
from .settings import OnboardingDialog, SettingsDialog


class Dashboard(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.layout_ = QVBoxLayout(self)
        self.refresh()

    def refresh(self) -> None:
        from .common import clear_layout
        clear_layout(self.layout_)
        studio = self.window.studio
        profile = studio.profile()
        title = profile["identity"].get("publication_title") or "Stephanian Koinonia"
        self.layout_.addWidget(heading(title))
        church = profile["identity"].get("church_name")
        self.layout_.addWidget(note((church + " • " if church else "") + "Newsletter Generator"))
        if studio.needs_onboarding():
            self.layout_.addWidget(note("Parish Setup is not finished yet.", "warn"))
            self.layout_.addWidget(button("Continue Parish Setup", self.window.onboarding, primary=True),
                                   0, Qt.AlignmentFlag.AlignLeft)
        reminders = studio.review_reminders() if not studio.needs_onboarding() else []
        if reminders:
            self.layout_.addWidget(note("Please review in Parish Settings: " + " ".join(reminders), "warn"))
        grid = QHBoxLayout()
        for text, slot in (("Create new newsletter\nStart the next quarterly issue", self.window.new_issue),
                           ("Previous issues\nOpen, check or regenerate earlier issues", self.window.show_history),
                           ("Parish settings\nChurch details, directory, palettes, backup", self.window.settings),
                           ("Excel template\nDownload the standard quarterly workbook", self.window.save_template)):
            b = button(text, slot, name="big")
            b.setMinimumHeight(90)
            grid.addWidget(b)
        self.layout_.addLayout(grid)
        issues = studio.history()
        if issues:
            latest = issues[0]
            theme = (latest.get("theme") or {}).get("id")
            self.layout_.addWidget(note(f"Latest issue: {latest['issue_id']} • Vol. {latest['volume']} • "
                                        f"{latest.get('status')}" + (f" • {studio.palettes[theme].name}" if theme else "")))
        self.layout_.addStretch()
        self.layout_.addWidget(note(f"{APP_NAME} • version {APP_VERSION} • works offline; parish data stays on "
                                    f"this computer ({studio.store.root})"))


class HistoryPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(button("◀ Dashboard", window.show_dashboard))
        top.addWidget(heading("Previous issues"), 1)
        layout.addLayout(top)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["Issue", "Quarter", "Volume", "Palette", "Status", "Pages",
                                              "Latest export"])
        self.table.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        layout.addWidget(self.table, 1)
        row = QHBoxLayout()
        row.addWidget(button("Open exported PDF", self._open_pdf))
        row.addWidget(button("Reopen issue data", lambda: self._reopen(1)))
        row.addWidget(button("Regenerate", lambda: self._reopen(5), primary=True))
        row.addStretch()
        layout.addLayout(row)
        layout.addWidget(note("Regenerating keeps the issue's volume number, palette, omissions and corrections. "
                              "Earlier exported PDFs are never replaced without your confirmation."))

    def refresh(self) -> None:
        issues = self.window.studio.history()
        self.issues = issues
        self.table.setRowCount(len(issues))
        for r, issue in enumerate(issues):
            theme = (issue.get("theme") or {}).get("id")
            exports = issue.get("exports", [])
            values = (issue["issue_id"], f"Q{issue['quarter']} {issue['year']}", str(issue["volume"]),
                      self.window.studio.palettes[theme].name if theme in self.window.studio.palettes else "—",
                      issue.get("status", ""), str(exports[-1]["pages"]) if exports else "",
                      exports[-1]["path"] if exports else issue.get("note", ""))
            for c, value in enumerate(values):
                self.table.setItem(r, c, QTableWidgetItem(value))
        self.table.resizeColumnsToContents()
        self.table.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)

    def _selected(self):
        row = self.table.currentRow()
        return self.issues[row] if 0 <= row < len(self.issues) else None

    def _open_pdf(self) -> None:
        issue = self._selected()
        if not issue or not issue.get("exports"):
            show_error(self, "Previous issues", "This issue has no exported PDF recorded in this application.")
            return
        path = Path(issue["exports"][-1]["path"])
        if not path.exists():
            show_error(self, "Previous issues", f"The file is no longer at {path}.")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _reopen(self, step: int) -> None:
        issue = self._selected()
        if not issue:
            return
        if issue.get("status") == "historical":
            show_error(self, "Previous issues", "This issue was produced before the application and has no "
                                                "stored content to reopen.")
            return
        self.window.open_issue(issue["issue_id"], step)


class MainWindow(QMainWindow):
    def __init__(self, studio):
        super().__init__()
        self.studio = studio
        self.setWindowTitle(APP_NAME)
        self.resize(1280, 840)
        self.stack = QStackedWidget()
        self.dashboard = Dashboard(self)
        self.history_page = HistoryPage(self)
        self.flow = IssueFlow(studio, self.settings)
        self.flow.back_to_dashboard.connect(self.show_dashboard)
        for page in (self.dashboard, self.history_page, self.flow):
            self.stack.addWidget(page)
        self.setCentralWidget(self.stack)

    def show_dashboard(self) -> None:
        self.dashboard.refresh()
        self.stack.setCurrentWidget(self.dashboard)

    def show_history(self) -> None:
        self.history_page.refresh()
        self.stack.setCurrentWidget(self.history_page)

    def new_issue(self) -> None:
        if self.studio.needs_onboarding():
            QMessageBox.information(self, "Parish Setup", "Please finish Parish Setup first.")
            self.onboarding()
            return
        self.flow.new_issue()
        self.stack.setCurrentWidget(self.flow)

    def open_issue(self, issue_id: str, step: int = 1) -> None:
        self.stack.setCurrentWidget(self.flow)
        self.flow.open_issue(issue_id, step)

    def onboarding(self) -> None:
        OnboardingDialog(self.studio, self).exec()
        self.dashboard.refresh()

    def settings(self) -> None:
        SettingsDialog(self.studio, self).exec()
        self.dashboard.refresh()

    def save_template(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Save workbook template", "Koinonia_Quarterly_Template.xlsx",
                                              "Excel (*.xlsx)")
        if path:
            self.studio.save_workbook_template(path)
            QMessageBox.information(self, "Template saved", f"Saved to {path}")
