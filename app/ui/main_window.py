"""Main window: the start page (issues) and the document workspace."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRectF, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (QApplication, QFileDialog, QFrame, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
                               QProgressBar, QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget)

from ..core.section_policy import unresolved_sections
from ..services.studio import WorkflowError
from ..version import APP_NAME, APP_VERSION
from .common import clear_layout, show_error
from .icons import icon, icon_size, install_design_system
from .settings import OnboardingDialog, SettingsDialog
from .theme import T
from .workspace import NewIssueDialog, Workspace

def issue_name(meta) -> str:
    """'January – March 2027': how people name an issue."""
    return f"{meta.months[0]} – {meta.months[-1]} {meta.year}"


STATUS_LABEL = {"draft": "In progress", "exported": "Exported", "historical": "Before the app"}


def cover_thumb(path: Path | None, w: int, h: int, mark: str = "K") -> QPixmap:
    """The issue's cover artwork as a rounded thumbnail, or a quiet branded placeholder."""
    ratio = 2.0
    pix = QPixmap(int(w * ratio), int(h * ratio))
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    clip = QPainterPath()
    clip.addRoundedRect(QRectF(0, 0, w * ratio, h * ratio), 8 * ratio, 8 * ratio)
    p.setClipPath(clip)
    art = QPixmap(str(path)) if path and path.exists() else QPixmap()
    if not art.isNull():
        scaled = art.scaled(int(w * ratio), int(h * ratio), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                            Qt.TransformationMode.SmoothTransformation)
        p.drawPixmap(int((w * ratio - scaled.width()) / 2), int((h * ratio - scaled.height()) / 2), scaled)
    else:
        p.fillRect(QRectF(0, 0, w * ratio, h * ratio), QColor(T["accent.subtle"]))
        p.setPen(QColor(T["accent.border"]))
        font = p.font()
        font.setPixelSize(int(min(w, h) * 0.42 * ratio))
        font.setWeight(font.Weight.DemiBold)
        p.setFont(font)
        p.drawText(QRectF(0, 0, w * ratio, h * ratio), Qt.AlignmentFlag.AlignCenter, mark)
    p.end()
    pix.setDevicePixelRatio(ratio)
    return pix


class StartPage(QWidget):
    """Continue the current issue, start a new one, or open an earlier one."""

    def __init__(self, window):
        super().__init__()
        self.window = window
        self.setObjectName("start")
        self.rows: list[str] = []
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        holder = QWidget()
        holder.setObjectName("start")
        scroll.setWidget(holder)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(scroll)
        page = QHBoxLayout(holder)
        page.setContentsMargins(32, 40, 32, 28)
        column = QWidget()
        column.setMaximumWidth(980)
        page.addStretch(1)
        page.addWidget(column, 100)
        page.addStretch(1)
        self.body = QVBoxLayout(column)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(0)

        head = QHBoxLayout()
        mark = QLabel("K")
        mark.setObjectName("bigmark")
        mark.setFixedSize(44, 44)
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark.setStyleSheet(f"background:{T['accent.solid']};color:#fff;border-radius:12px;font-size:22px;font-weight:700;")
        head.addWidget(mark)
        head.addSpacing(14)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        self.title = QLabel()
        self.title.setObjectName("display")
        self.sub = QLabel()
        self.sub.setObjectName("lead")
        titles.addWidget(self.title)
        titles.addWidget(self.sub)
        head.addLayout(titles, 1)
        for text, name, slot in (("Parish profile", "church", lambda: window.settings("Parish details")),
                                 ("Settings", "gear-six", lambda: window.settings("")),
                                 ("Excel template", "download-simple", window.save_template)):
            b = QPushButton(text)
            b.setObjectName("ghost")
            b.setIcon(icon(name if name != "download-simple" else "export", T["fg.muted"]))
            b.setIconSize(icon_size(16))
            b.clicked.connect(lambda *_, f=slot: f())
            head.addWidget(b)
        self.body.addLayout(head)
        self.body.addSpacing(18)
        self.notice = QLabel()
        self.notice.setObjectName("warn")
        self.notice.setWordWrap(True)
        self.body.addWidget(self.notice)
        self.body.addSpacing(14)
        self.hero_host = QVBoxLayout()
        self.body.addLayout(self.hero_host)
        self.body.addSpacing(34)
        list_head = QHBoxLayout()
        heading = QLabel("All issues")
        heading.setObjectName("h2")
        list_head.addWidget(heading)
        list_head.addStretch()
        self.new_btn = QPushButton("New issue")
        self.new_btn.setIcon(icon("plus", T["fg.default"]))
        self.new_btn.setIconSize(icon_size(16))
        self.new_btn.clicked.connect(window.new_issue)
        list_head.addWidget(self.new_btn)
        self.body.addLayout(list_head)
        self.body.addSpacing(8)
        self.list_host = QVBoxLayout()
        self.list_host.setSpacing(0)
        self.body.addLayout(self.list_host)
        self.body.addStretch(1)
        self.body.addSpacing(24)
        self.foot = QLabel()
        self.foot.setObjectName("foot")
        self.foot.setWordWrap(True)
        self.body.addWidget(self.foot)

    # ------------------------------------------------------------------ data
    def _progress(self, issue: dict) -> tuple[int, int, str]:
        """(ready, total, next section title) for an issue that has stored content."""
        try:
            state = self.window.studio.content_state(issue["issue_id"])
        except Exception:  # noqa: BLE001 - an unreadable issue simply shows no progress
            return 0, 0, ""
        counted = [a for a in state.assessments if a.status not in ("omitted", "excluded")]
        todo = unresolved_sections(state.assessments)
        has_cover = bool((issue.get("cover") or {}).get("artwork"))
        total = len(counted) + 1
        ready = len(counted) - len(todo) + (1 if has_cover else 0)
        nxt = "Cover artwork" if not has_cover else (todo[0].title if todo else "")
        return ready, total, nxt

    def _cover_path(self, issue: dict) -> Path | None:
        name = (issue.get("cover") or {}).get("artwork")
        return self.window.studio.store.asset_path(name) if name else None

    def refresh(self) -> None:
        studio = self.window.studio
        profile = studio.profile()
        ident = profile.get("identity", {})
        self.title.setText(ident.get("publication_title") or "Stephanian Koinonia")
        self.sub.setText(ident.get("church_name") or "Quarterly parish newsletter")
        setup_needed = studio.needs_onboarding()
        reminders = [] if setup_needed else studio.review_reminders()
        self.notice.setText("Parish Setup is not finished yet." if setup_needed else
                            ("Due for review in the parish profile: " + " ".join(reminders)) if reminders else "")
        self.notice.setVisible(bool(self.notice.text()))
        self.issues = studio.history()
        drafts = [i for i in self.issues if i.get("status") != "historical"]
        self.latest = drafts[0] if drafts else None
        clear_layout(self.hero_host)
        self.hero_host.addWidget(self._setup_card() if setup_needed else
                                 self._hero(self.latest) if self.latest else self._empty_card())
        clear_layout(self.list_host)
        self.rows = []
        for issue in self.issues:
            self.list_host.addWidget(self._row(issue))
            self.rows.append(issue["issue_id"])
        self.foot.setText(f"{APP_NAME} {APP_VERSION}  ·  works offline  ·  parish data stays on this computer "
                          f"({studio.store.root})")

    # ------------------------------------------------------------------ pieces
    def _card(self) -> tuple[QFrame, QHBoxLayout]:
        card = QFrame()
        card.setObjectName("hero")
        lay = QHBoxLayout(card)
        lay.setContentsMargins(24, 24, 28, 24)
        lay.setSpacing(28)
        return card, lay

    def _hero(self, issue: dict) -> QFrame:
        studio = self.window.studio
        meta = studio.meta(issue)
        card, lay = self._card()
        thumb = QLabel()
        thumb.setPixmap(cover_thumb(self._cover_path(issue), 132, 187))
        thumb.setFixedSize(132, 187)
        lay.addWidget(thumb)
        text = QVBoxLayout()
        text.setSpacing(6)
        kicker = QLabel("Continue where you left off")
        kicker.setObjectName("kicker")
        title = QLabel(issue_name(meta))
        title.setObjectName("herotitle")
        theme = (issue.get("theme") or {}).get("id")
        info = QLabel(f"{meta.cover_volume}  ·  {STATUS_LABEL.get(issue.get('status'), issue.get('status', ''))}"
                      + (f"  ·  {studio.palettes[theme].name.replace('Koinonia ', '')} palette"
                         if theme in studio.palettes else ""))
        info.setObjectName("meta")
        ready, total, nxt = self._progress(issue)
        bar = QProgressBar()
        bar.setObjectName("issueprogress")
        bar.setTextVisible(False)
        bar.setRange(0, max(1, total))
        bar.setValue(ready)
        bar.setMaximumWidth(360)
        progress = QLabel(f"<b>{ready}</b> of {total} parts ready" + (f"  ·  next: {nxt}" if nxt else "  ·  ready to generate"))
        progress.setObjectName("meta")
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.continue_btn = QPushButton("Continue editing")
        self.continue_btn.setObjectName("primary")
        self.continue_btn.setIcon(icon("arrow-right", "#ffffff"))
        self.continue_btn.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.continue_btn.setIconSize(icon_size(16))
        self.continue_btn.setMinimumHeight(40)
        self.continue_btn.clicked.connect(self._continue)
        buttons.addWidget(self.continue_btn)
        buttons.addStretch()
        for w in (kicker, title, info):
            text.addWidget(w)
        text.addSpacing(10)
        text.addWidget(bar)
        text.addWidget(progress)
        text.addStretch()
        text.addLayout(buttons)
        lay.addLayout(text, 1)
        return card

    def _empty_card(self) -> QFrame:
        card, lay = self._card()
        thumb = QLabel()
        thumb.setPixmap(cover_thumb(None, 132, 187))
        lay.addWidget(thumb)
        text = QVBoxLayout()
        title = QLabel("Start this quarter's newsletter")
        title.setObjectName("herotitle")
        lead = QLabel("Choose the quarter, import the workbook, and finish the issue on its pages.")
        lead.setObjectName("meta")
        lead.setWordWrap(True)
        self.continue_btn = QPushButton("New issue")
        self.continue_btn.setObjectName("primary")
        self.continue_btn.setMinimumHeight(40)
        self.continue_btn.clicked.connect(self.window.new_issue)
        text.addWidget(title)
        text.addWidget(lead)
        text.addStretch()
        text.addWidget(self.continue_btn, 0, Qt.AlignmentFlag.AlignLeft)
        lay.addLayout(text, 1)
        return card

    def _setup_card(self) -> QFrame:
        card, lay = self._card()
        text = QVBoxLayout()
        text.setSpacing(8)
        kicker = QLabel("First run")
        kicker.setObjectName("kicker")
        title = QLabel("Set up your parish once")
        title.setObjectName("herotitle")
        steps = QLabel("1.  Church name, seal and addresses\n2.  Office bearers, groups and payment details\n"
                       "3.  Import the typefaces and page background from a previous issue")
        steps.setObjectName("meta")
        self.continue_btn = QPushButton("Start parish setup")
        self.continue_btn.setObjectName("primary")
        self.continue_btn.setMinimumHeight(40)
        self.continue_btn.clicked.connect(self.window.onboarding)
        for w in (kicker, title, steps):
            text.addWidget(w)
        text.addSpacing(8)
        text.addWidget(self.continue_btn, 0, Qt.AlignmentFlag.AlignLeft)
        lay.addLayout(text, 1)
        return card

    def _row(self, issue: dict) -> QFrame:
        studio = self.window.studio
        row = QFrame()
        row.setObjectName("issuerow")
        lay = QHBoxLayout(row)
        lay.setContentsMargins(10, 12, 10, 12)
        lay.setSpacing(16)
        thumb = QLabel()
        thumb.setPixmap(cover_thumb(self._cover_path(issue), 36, 51))
        thumb.setFixedSize(36, 51)
        lay.addWidget(thumb)
        meta = studio.meta(issue)
        text = QVBoxLayout()
        text.setSpacing(2)
        title = QLabel(issue_name(meta))
        title.setObjectName("rowtitle")
        exports = issue.get("exports", [])
        detail = QLabel(meta.cover_volume + (f"  ·  {exports[-1]['pages']} pages" if exports else "")
                        + (f"  ·  {issue.get('note')}" if issue.get("note") else ""))
        detail.setObjectName("meta")
        text.addWidget(title)
        text.addWidget(detail)
        lay.addLayout(text, 1)
        theme = (issue.get("theme") or {}).get("id")
        if theme in studio.palettes:
            swatch = QLabel()
            swatch.setFixedSize(14, 14)
            swatch.setToolTip(studio.palettes[theme].name)
            swatch.setStyleSheet(f"background:{studio.palettes[theme].tokens['primary']};border-radius:7px;")
            lay.addWidget(swatch, 0, Qt.AlignmentFlag.AlignVCenter)
        status = issue.get("status", "draft")
        chip = QLabel(STATUS_LABEL.get(status, status))
        chip.setObjectName("statuschip")
        chip.setProperty("tone", status if status in STATUS_LABEL else "draft")
        lay.addWidget(chip, 0, Qt.AlignmentFlag.AlignVCenter)
        if exports:
            pdf = QPushButton("PDF")
            pdf.setObjectName("rowaction")
            pdf.setIcon(icon("file-pdf", T["fg.muted"]))
            pdf.setToolTip(exports[-1]["path"])
            pdf.clicked.connect(lambda *_, i=issue: self._open_pdf(i))
            lay.addWidget(pdf, 0, Qt.AlignmentFlag.AlignVCenter)
        if status != "historical":
            open_btn = QPushButton("Open")
            open_btn.setObjectName("rowaction")
            open_btn.clicked.connect(lambda *_, i=issue["issue_id"]: self.window.open_issue(i))
            lay.addWidget(open_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        return row

    def _continue(self) -> None:
        if self.latest:
            self.window.open_issue(self.latest["issue_id"])

    def _open_pdf(self, issue: dict) -> None:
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
        app = QApplication.instance()
        if app is not None:
            install_design_system(app)  # Park UI tokens, Geist, Phosphor icons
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
