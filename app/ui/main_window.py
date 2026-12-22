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
            install_design_system(app)  # tokens, Inter + Newsreader, Phosphor icons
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

    def first_run(self) -> None:
        """A new computer: open the parish setup file if there is one, otherwise set up by hand."""
        from ..storage.backup import find_parish_setup_files
        from .parish_setup import WelcomeDialog, open_setup_file
        dialog = WelcomeDialog(find_parish_setup_files(), self)
        dialog.exec()
        if dialog.choice == WelcomeDialog.FILE and open_setup_file(self, dialog.path):
            self.show_dashboard()
            self.check_handover()
        elif dialog.choice == WelcomeDialog.BY_HAND:
            self.onboarding()

    def open_parish_setup(self) -> None:
        from .parish_setup import open_setup_file
        if open_setup_file(self):
            self.show_dashboard()
            self.check_handover()

    def onboarding(self) -> None:
        OnboardingDialog(self.studio, self).exec()
        self.start.refresh()

    def check_handover(self) -> int | None:
        """On opening, on or after 1 April: remind that the office bearers may have changed (until confirmed)."""
        handover = self.studio.handover()
        if handover is None or handover.kind != "due":
            return None
        from .handover import HandoverDialog
        dialog = HandoverDialog(handover, self.studio.profile().get("leadership", {}).get("office_bearers", []), self)
        dialog.exec()
        if dialog.choice == HandoverDialog.SAME:
            self.studio.confirm_office_bearers()
            self.start.refresh()
            self.start.flash("Office bearers confirmed for " + handover.term + ".")
        elif dialog.choice == HandoverDialog.UPDATE:
            self.settings("Parish details:office_bearers")
        return dialog.choice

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
