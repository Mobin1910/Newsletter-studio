"""Main window: the publication library and the document workspace."""
from __future__ import annotations

from PySide6.QtWidgets import QApplication, QFileDialog, QMainWindow, QMessageBox, QStackedWidget

from ..services.studio import WorkflowError
from ..version import APP_NAME
from . import motion
from .common import show_error
from .icons import install_design_system
from .library import LibraryPage
from .settings import OnboardingDialog, SettingsDialog
from .workspace import NewIssueDialog, Workspace


class MainWindow(QMainWindow):
    def __init__(self, studio):
        super().__init__()
        self.studio = studio
        self.setWindowTitle(APP_NAME)
        self.resize(1400, 900)
        app = QApplication.instance()
        if app is not None:
            install_design_system(app)  # tokens, Geist + Newsreader, Phosphor icons
        motion.set_reduced(studio.settings().get("reduce_motion"))  # None follows the operating system
        self.stack = QStackedWidget()
        self.start = LibraryPage(self)
        self.workspace = Workspace(studio)
        self.workspace.home_requested.connect(self.show_dashboard)
        self.workspace.open_settings.connect(self.settings)
        self.stack.addWidget(self.start)
        self.stack.addWidget(self.workspace)
        self.setCentralWidget(self.stack)

    def show_dashboard(self) -> None:
        self.start.refresh()
        motion.crossfade(self.stack, self.start, "slow")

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
        motion.crossfade(self.stack, self.workspace, "emphasis")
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
