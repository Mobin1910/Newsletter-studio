"""The publication library: the home of the application.

A shelf of the parish's issues. The issue in progress leads with its cover;
below it the whole collection as covers (or as a list), filtered by where each
issue stands and searchable by quarter, year or volume. Every issue's actions
live with the issue, on its cover.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

from PySide6.QtCore import QMimeData, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QDialog, QFileDialog, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QMenu, QMessageBox, QProgressBar, QPushButton,
                               QScrollArea, QSizePolicy, QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from ..core.section_policy import unresolved_sections
from ..services.studio import WorkflowError
from ..version import APP_NAME, APP_VERSION
from . import motion
from .common import clear_layout, show_error
from .covers import RATIO, cover_pixmap
from .icons import icon, icon_size
from .theme import MOTION, SANS, SERIF_MEDIUM, T

STATE_LABEL = {"draft": "Draft", "ready": "Ready to export", "exported": "Exported", "shared": "Shared",
               "archived": "Archived"}
STATE_GLYPH = {"draft": ("circle-dashed", T["fg.subtle"]), "ready": ("check-circle", T["accent.solid"]),
               "exported": ("file-pdf", T["fg.muted"]), "shared": ("share-network", T["success"]),
               "archived": ("archive", T["fg.subtle"])}
FILTERS = (("all", "All issues"), ("draft", "Drafts"), ("ready", "Ready to export"), ("exported", "Exported"),
           ("shared", "Shared"), ("archived", "Archived"))


def issue_name(meta) -> str:
    """'January – March 2027': how people name an issue."""
    return f"{meta.months[0]} – {meta.months[-1]} {meta.year}"


def when(stamp: str) -> str:
    try:
        t = dt.datetime.fromisoformat(stamp)
    except (TypeError, ValueError):
        return ""
    today = dt.date.today()
    if t.date() == today:
        return f"today, {t:%H:%M}"
    if (today - t.date()).days == 1:
        return f"yesterday, {t:%H:%M}"
    return f"{t.day} {t:%b %Y}"


class Entry:
    """One issue as the library sees it."""

    def __init__(self, studio, record: dict[str, Any]):
        self.studio = studio
        self.record = record
        self.id = record["issue_id"]
        self.meta = studio.meta(record)
        self.name = issue_name(self.meta)
        self.state = studio.library_state(record)
        self.historical = record.get("status") == "historical"
        exports = record.get("exports", [])
        if self.state in ("exported", "shared") and exports:
            self.date_label = f"Exported {when(exports[-1].get('time', ''))}"
        elif self.historical:
            self.date_label = "Published before Newsletter Studio"
        else:
            self.date_label = f"Edited {when(record.get('updated') or record.get('created', ''))}"

    def matches(self, text: str) -> bool:
        text = text.strip().lower()
        if not text:
            return True
        hay = " ".join([self.name, self.id, f"vol {self.meta.volume}", f"vol. {self.meta.volume}",
                        str(self.meta.volume), self.meta.cover_period, STATE_LABEL[self.state]]).lower()
        return all(part in hay for part in text.split())


# ===================================================================== cover card
class CoverCard(QWidget):
    """A publication on the shelf: the cover dominates; quarter, volume, state and date sit beneath it."""
    activated = Signal(str)

    def __init__(self, library, entry: Entry, width: int, bare: bool = False):
        super().__init__()
        self.library, self.entry, self.bare = library, entry, bare
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"{entry.name} · {entry.meta.cover_volume}")
        self.hover = 0.0
        self.driver = motion.Driver(self, self._on_hover, "base")
        self.pixmap = None
        self.actions_bar = QWidget(self)
        bar = QHBoxLayout(self.actions_bar)
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(6)
        self.open_btn = QPushButton("Continue editing" if entry.state in ("draft", "ready") else "Open")
        self.open_btn.setObjectName("primary")
        self.open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.library.wire_open(self.open_btn, entry, self)
        self.more_btn = QToolButton()
        self.more_btn.setObjectName("coveraction")
        self.more_btn.setIcon(icon("dots-three", T["fg.default"]))
        self.more_btn.setToolTip("More actions")
        self.more_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.more_btn.setMenu(self.library.actions_menu(entry, self.more_btn))
        bar.addWidget(self.open_btn)
        bar.addStretch()
        bar.addWidget(self.more_btn)
        self.opacity = motion.QGraphicsOpacityEffect(self.actions_bar)
        self.opacity.setOpacity(0.0)
        self.actions_bar.setGraphicsEffect(self.opacity)
        self.actions_bar.hide()
        self.set_card_width(width)

    def set_card_width(self, width: int) -> None:
        self.card_w = width
        self.cover_h = round(width * RATIO)
        self.setFixedSize(width + 24, self.cover_h + MOTION["lift"] + (30 if self.bare else 74))
        self.pixmap = cover_pixmap(self.entry.studio, self.entry.record, width)
        self.actions_bar.setGeometry(24, MOTION["lift"] + self.cover_h - 50, width - 24, 36)

    # -- hover
    def enterEvent(self, event):  # noqa: N802
        self.actions_bar.show()
        self.driver.to(1.0)

    def leaveEvent(self, event):  # noqa: N802
        if not self.more_btn.menu().isVisible():
            self.driver.to(0.0)

    def _on_hover(self, value: float) -> None:
        self.hover = value
        self.opacity.setOpacity(value)
        self.actions_bar.setVisible(value > 0.01)
        self.actions_bar.move(24, round(MOTION["lift"] + self.cover_h - 50 - MOTION["lift"] * value))
        self.update()

    def mouseReleaseEvent(self, event):  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() < self.cover_h + MOTION["lift"]:
            self.library.open_entry(self.entry)

    # -- paint
    def paintEvent(self, event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        lift = MOTION["lift"] * self.hover
        top = MOTION["lift"] - lift
        rect = QRectF(12.5, top, self.card_w - 1, self.cover_h)
        # soft contact shadow, built from many faint layers so it falls off smoothly; it spreads as the cover lifts
        p.setPen(Qt.PenStyle.NoPen)
        layers = 16
        spread = 0.9 + 0.9 * self.hover
        for i in range(layers, 0, -1):
            grow = i * spread
            alpha = (5.5 if i < 3 else 2.2) * (0.75 + 0.6 * self.hover)
            shadow = rect.adjusted(-grow * 0.55, grow * 0.35 + 1 + lift * 0.5, grow * 0.55, grow * 0.8 + 1 + lift * 0.8)
            p.setBrush(QColor(41, 33, 20, round(alpha)))
            p.drawRoundedRect(shadow, 2 + grow, 2 + grow)
        clip = QPainterPath()
        clip.addRoundedRect(rect, 2.5, 2.5)
        p.save()
        p.setClipPath(clip)
        if self.pixmap:
            p.drawPixmap(rect.toRect(), self.pixmap)
        if self.entry.state == "archived":
            p.fillRect(rect, QColor(246, 244, 239, 110))
        p.restore()
        p.setPen(QPen(QColor(29, 26, 35, 30), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect, 2.5, 2.5)
        if self.bare:
            p.end()
            return
        # metadata
        y = MOTION["lift"] + self.cover_h + 14
        p.translate(12, 0)
        p.setPen(QColor(T["fg.default"]))
        f = QFont(SERIF_MEDIUM)
        f.setPixelSize(17)
        p.setFont(f)
        p.drawText(QRectF(0, y, self.card_w, 24), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(self.entry.name, Qt.TextElideMode.ElideRight, self.card_w))
        glyph, colour = STATE_GLYPH[self.entry.state]
        p.drawPixmap(QRectF(0, y + 29, 13, 13).toRect(), icon(glyph, colour, 13).pixmap(13, 13))
        f = QFont(SANS)
        f.setPixelSize(12)
        p.setFont(f)
        p.setPen(QColor(T["fg.muted"]))
        line = f"{self.entry.meta.cover_volume}  ·  {STATE_LABEL[self.entry.state]}"
        p.drawText(QRectF(18, y + 26, self.card_w - 18, 18), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, line)
        p.setPen(QColor(T["fg.subtle"]))
        p.drawText(QRectF(0, y + 44, self.card_w, 18), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(self.entry.date_label, Qt.TextElideMode.ElideRight, self.card_w))
        p.end()


def studio_has_pdf(entry: Entry) -> bool:
    try:
        return entry.studio.final_pdf(entry.id) is not None
    except WorkflowError:  # the issue's folder was removed since the library was listed
        return False


class CoverGrid(QWidget):
    """A responsive shelf: as many columns as fit (3–4 on a desktop window)."""
    MIN_W, GAP_X, GAP_Y = 222, 22, 26

    def __init__(self, library):
        super().__init__()
        self.library = library
        self.cards: list[CoverCard] = []
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 4, 0, 8)
        self.grid.setHorizontalSpacing(self.GAP_X)
        self.grid.setVerticalSpacing(self.GAP_Y)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self._cols = 0

    def columns(self, width: int) -> tuple[int, int]:
        cols = max(2, min(5, (width + self.GAP_X) // (self.MIN_W + 24 + self.GAP_X)))
        card_w = min(262, (width - (self.GAP_X + 24) * (cols - 1)) // cols - 24)
        return cols, card_w

    def _justify(self, width: int, cols: int, card_w: int) -> None:
        gap = (width - cols * (card_w + 24)) // max(1, cols - 1) if cols > 1 else self.GAP_X
        self.grid.setHorizontalSpacing(max(self.GAP_X, min(64, gap)))

    def set_entries(self, entries: list[Entry], width: int, reveal: bool = True) -> None:
        clear_layout(self.grid)
        cols, card_w = self.columns(width)
        self._cols = cols
        self._justify(width, cols, card_w)
        self.cards = [CoverCard(self.library, e, card_w) for e in entries]
        for i, card in enumerate(self.cards):
            self.grid.addWidget(card, i // cols, i % cols)
        if reveal:
            QTimer.singleShot(0, lambda: motion.stagger(self.cards, "slow"))

    def relayout(self, width: int) -> None:
        cols, card_w = self.columns(width)
        if not self.cards:
            return
        self._justify(width, cols, card_w)
        if cols == self._cols and self.cards[0].card_w == card_w:
            return
        self._cols = cols
        for card in self.cards:
            self.grid.removeWidget(card)
            card.set_card_width(card_w)
        for i, card in enumerate(self.cards):
            self.grid.addWidget(card, i // cols, i % cols)


class IssueRow(QFrame):
    """List view: for parishes with many issues."""

    def __init__(self, library, entry: Entry):
        super().__init__()
        self.setObjectName("issuerow")
        self.entry = entry
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 10, 8, 10)
        lay.setSpacing(16)
        thumb = QLabel()
        thumb.setPixmap(cover_pixmap(entry.studio, entry.record, 34))
        thumb.setFixedSize(34, round(34 * RATIO))
        lay.addWidget(thumb)
        title = QLabel(entry.name)
        title.setObjectName("rowtitle")
        title.setMinimumWidth(230)
        lay.addWidget(title)
        vol = QLabel(entry.meta.cover_volume)
        vol.setObjectName("mono")
        vol.setFixedWidth(70)
        lay.addWidget(vol)
        glyph, colour = STATE_GLYPH[entry.state]
        state = QLabel()
        state.setPixmap(icon(glyph, colour, 14).pixmap(14, 14))
        lay.addWidget(state)
        label = QLabel(STATE_LABEL[entry.state])
        label.setObjectName("muted")
        label.setFixedWidth(120)
        lay.addWidget(label)
        date = QLabel(entry.date_label)
        date.setObjectName("faint")
        lay.addWidget(date, 1)
        open_btn = QPushButton("Open")
        open_btn.setObjectName("rowaction")
        library.wire_open(open_btn, entry, self)
        lay.addWidget(open_btn)
        more = QToolButton()
        more.setIcon(icon("dots-three", T["fg.muted"]))
        more.setToolTip("More actions")
        more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        more.setMenu(library.actions_menu(entry, more))
        lay.addWidget(more)


# ===================================================================== dialogs
class ShareDialog(QDialog):
    """Local-first sharing: put the final PDF where the parish's own apps can send it. Nothing is uploaded."""

    def __init__(self, library, entry: Entry, pdf: Path):
        super().__init__(library)
        self.library, self.entry, self.pdf = library, entry, pdf
        self.setWindowTitle(f"Share {entry.name}")
        self.setMinimumWidth(520)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 24, 26, 20)
        lay.setSpacing(10)
        title = QLabel(f"Share {entry.name}")
        title.setObjectName("pagetitle")
        lay.addWidget(title)
        intro = QLabel("The final PDF stays on this computer. Send it with the apps you already use — email, "
                       "messaging or a shared drive. Newsletter Studio never uploads it.")
        intro.setObjectName("pageintro")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        path = QLabel(str(pdf))
        path.setObjectName("mono")
        path.setWordWrap(True)
        path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addSpacing(6)
        lay.addWidget(path)
        lay.addSpacing(6)
        for text, glyph, slot in (("Copy the PDF (paste into an email or chat)", "copy", self._copy_file),
                                  ("Show in folder", "folder-open", self._reveal),
                                  ("Save a copy for sharing…", "download-simple", self._save_copy)):
            b = QPushButton(text)
            b.setIcon(icon(glyph, T["fg.muted"]))
            b.setIconSize(icon_size(16))
            b.setStyleSheet("text-align: left; padding-left: 12px;")
            b.clicked.connect(slot)
            lay.addWidget(b)
        self.feedback = QLabel("")
        self.feedback.setObjectName("ok")
        lay.addWidget(self.feedback)
        lay.addSpacing(4)
        self.mark = QCheckBox("Mark this issue as shared / published")
        self.mark.setChecked(entry.state == "shared")
        lay.addWidget(self.mark)
        row = QHBoxLayout()
        row.addStretch()
        done = QPushButton("Done")
        done.setObjectName("primary")
        done.clicked.connect(self.accept)
        row.addWidget(done)
        lay.addLayout(row)

    def _say(self, text: str) -> None:
        self.feedback.setText(text)
        motion.fade_in(self.feedback, "base")

    def _copy_file(self) -> None:
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(str(self.pdf))])
        data.setText(str(self.pdf))
        QApplication.clipboard().setMimeData(data)
        self._say("Copied. Paste it into an email, a message or a folder.")

    def _reveal(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.pdf.parent)))
        self._say("Opened the folder that holds the PDF.")

    def _save_copy(self) -> None:
        dest, _ = QFileDialog.getSaveFileName(self, "Save a copy for sharing", str(self.pdf.name), "PDF (*.pdf)")
        if dest:
            try:
                self.library.studio.export_copy(self.entry.id, dest, overwrite=Path(dest).exists())
            except (WorkflowError, FileExistsError, OSError) as exc:
                show_error(self, "Could not save a copy", exc)
                return
            self._say(f"Saved a copy to {dest}.")

    def accept(self) -> None:
        studio = self.library.studio
        if self.mark.isChecked() and self.entry.state != "shared":
            studio.mark_shared(self.entry.id, "local")
        elif not self.mark.isChecked() and self.entry.state == "shared":
            studio.unmark_shared(self.entry.id)
        super().accept()


def confirm_delete(parent, entry: Entry) -> bool:
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setWindowTitle("Delete issue")
    box.setText(f"Delete {entry.name} ({entry.meta.cover_volume})?")
    box.setInformativeText("The issue project, its content, corrections and drafts are removed from this computer. "
                           "Exported PDFs saved elsewhere and the palette history are kept. This cannot be undone "
                           "— archive the issue instead if you may need it again.")
    delete = box.addButton("Delete issue", QMessageBox.ButtonRole.DestructiveRole)
    box.addButton(QMessageBox.StandardButton.Cancel)
    box.setDefaultButton(QMessageBox.StandardButton.Cancel)
    box.exec()
    return box.clickedButton() is delete


# ===================================================================== the library page
class LibraryPage(QWidget):
    """Home: continue the issue in progress, or browse the collection."""

    def __init__(self, window):
        super().__init__()
        self.window = window
        self.studio = window.studio
        self.setObjectName("library")
        self.filter = "all"
        self.view = "gallery"
        self.entries: list[Entry] = []
        self.rows: list[str] = []
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll = scroll
        holder = QWidget()
        holder.setObjectName("library")
        scroll.setWidget(holder)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(scroll)
        page = QHBoxLayout(holder)
        page.setContentsMargins(40, 0, 40, 28)
        column = QWidget()
        column.setMaximumWidth(1180)
        page.addStretch(1)
        page.addWidget(column, 100)
        page.addStretch(1)
        self.body = QVBoxLayout(column)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(0)
        self._header()
        self.feature_host = QVBoxLayout()
        self.body.addLayout(self.feature_host)
        self._collection_head()
        self.views = QStackedWidget()
        self.grid = CoverGrid(self)
        self.list_host = QWidget()
        self.list_layout = QVBoxLayout(self.list_host)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(0)
        self.list_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.views.addWidget(self.grid)
        self.views.addWidget(self.list_host)
        self.empty = QLabel("")
        self.empty.setObjectName("empty")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setMinimumHeight(160)
        self.body.addWidget(self.views)
        self.body.addWidget(self.empty)
        self.body.addStretch(1)
        self.body.addSpacing(30)
        self.foot = QLabel()
        self.foot.setObjectName("faint")
        self.foot.setWordWrap(True)
        self.body.addWidget(self.foot)

    # ------------------------------------------------------------------ structure
    def _header(self) -> None:
        head = QFrame()
        head.setObjectName("libraryhead")
        lay = QHBoxLayout(head)
        lay.setContentsMargins(0, 26, 0, 20)
        lay.setSpacing(14)
        mark = QLabel("K")
        mark.setFixedSize(34, 34)
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark.setStyleSheet(f"background:{T['fg.default']};color:{T['canvas']};border-radius:8px;"
                           f"font-family:'Newsreader SemiBold';font-size:20px;")
        lay.addWidget(mark)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        self.title = QLabel()
        self.title.setObjectName("pubtitle")
        self.sub = QLabel()
        self.sub.setObjectName("pubsub")
        titles.addWidget(self.title)
        titles.addWidget(self.sub)
        lay.addLayout(titles, 1)
        for text, glyph, slot in (("Parish profile", "church", lambda: self.window.settings("Parish details")),
                                  ("Settings", "gear-six", lambda: self.window.settings(""))):
            b = QPushButton(text)
            b.setObjectName("quiet")
            b.setIcon(icon(glyph, T["fg.muted"]))
            b.setIconSize(icon_size(16))
            b.clicked.connect(lambda *_, f=slot: f())
            lay.addWidget(b)
        more = QToolButton()
        more.setIcon(icon("dots-three", T["fg.muted"]))
        more.setToolTip("More")
        more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(more)
        menu.addAction(icon("download-simple", T["fg.muted"], 16), "Save the quarterly workbook template…",
                       self.window.save_template)
        more.setMenu(menu)
        lay.addWidget(more)
        self.body.addWidget(head)
        self.notice = QLabel()
        self.notice.setObjectName("warn")
        self.notice.setWordWrap(True)
        self.notice.setContentsMargins(0, 12, 0, 0)
        self.body.addWidget(self.notice)
        self.handover_host = QVBoxLayout()
        self.handover_host.setContentsMargins(0, 14, 0, 0)
        self.body.addLayout(self.handover_host)
        self.countdown = None

    def _collection_head(self) -> None:
        self.body.addSpacing(30)
        top = QHBoxLayout()
        heading = QLabel("The collection")
        heading.setObjectName("sectiontitle")
        top.addWidget(heading)
        top.addStretch()
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText("Search quarter, year or volume")
        self.search.addAction(icon("magnifying-glass", T["fg.subtle"], 16), QLineEdit.ActionPosition.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.setFixedWidth(260)
        self.search.textChanged.connect(lambda *_: self._debounce.start())
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(140)
        self._debounce.timeout.connect(lambda: self.populate(reveal=True))
        top.addWidget(self.search)
        top.addSpacing(8)
        self.view_group = QButtonGroup(self)
        for key, glyph, tip in (("gallery", "squares-four", "Covers"), ("list", "rows", "List")):
            b = QToolButton()
            b.setObjectName("segment")
            b.setCheckable(True)
            b.setChecked(key == self.view)
            b.setIcon(icon(glyph, T["fg.muted"], 17))
            b.setToolTip(tip)
            b.clicked.connect(lambda *_, k=key: self.set_view(k))
            self.view_group.addButton(b)
            top.addWidget(b)
        top.addSpacing(10)
        self.new_btn = QPushButton("New issue")
        self.new_btn.setIcon(icon("plus", T["fg.default"], 16))
        self.new_btn.clicked.connect(self.window.new_issue)
        top.addWidget(self.new_btn)
        self.body.addLayout(top)
        self.body.addSpacing(10)
        bar = QHBoxLayout()
        bar.setSpacing(4)
        self.filter_group = QButtonGroup(self)
        self.filter_buttons: dict[str, QToolButton] = {}
        for key, label in FILTERS:
            b = QToolButton()
            b.setObjectName("filter")
            b.setCheckable(True)
            b.setChecked(key == self.filter)
            b.clicked.connect(lambda *_, k=key: self.set_filter(k))
            self.filter_group.addButton(b)
            self.filter_buttons[key] = b
            bar.addWidget(b)
        bar.addStretch()
        self.body.addLayout(bar)
        self.body.addSpacing(22)

    # ------------------------------------------------------------------ data
    def refresh(self) -> None:
        studio = self.studio
        ident = studio.profile().get("identity", {})
        self.title.setText(ident.get("publication_title") or "Stephanian Koinonia")
        self.sub.setText(" · ".join(x for x in (ident.get("church_name"), "Newsletter Studio") if x))
        setup_needed = studio.needs_onboarding()
        reminders = [] if setup_needed else studio.review_reminders()
        self.notice.setText("Parish Setup is not finished yet." if setup_needed else
                            ("Due for yearly review in the parish profile: " + " ".join(reminders)) if reminders else "")
        self.notice.setVisible(bool(self.notice.text()))
        self._show_countdown()
        self.entries = [Entry(studio, r) for r in studio.history()]
        working = [e for e in self.entries if e.state in ("draft", "ready")]
        self.latest = working[0] if working else None
        clear_layout(self.feature_host)
        if setup_needed:
            self.feature_host.addWidget(self._setup_feature())
        elif self.latest:
            self.feature_host.addWidget(self._feature(self.latest))
        else:
            self.feature_host.addWidget(self._start_feature())
        counts = {k: 0 for k, _ in FILTERS}
        for e in self.entries:
            counts[e.state] += 1
            if e.state != "archived":
                counts["all"] += 1
        for key, label in FILTERS:
            self.filter_buttons[key].setText(f"{label}  {counts[key]}")
        self.foot.setText(f"{APP_NAME} {APP_VERSION}  ·  works offline  ·  parish data stays on this computer "
                          f"({studio.store.root})")
        self.populate(reveal=False)

    def _show_countdown(self) -> None:
        """The 1 April office-bearer countdown (30, 15, 5, 2 and 1 days before), until dismissed."""
        clear_layout(self.handover_host)
        self.countdown = None
        handover = self.studio.handover_countdown()
        if handover is None:
            return
        from .handover import CountdownBanner
        self.countdown = CountdownBanner(handover)
        self.countdown.review.connect(lambda: self.window.settings("Parish details:office_bearers"))
        self.countdown.dismissed.connect(lambda: (self.studio.dismiss_handover(handover.key), self._show_countdown()))
        self.handover_host.addWidget(self.countdown)

    def visible_entries(self) -> list[Entry]:
        text = self.search.text()
        if self.filter == "all":
            rows = [e for e in self.entries if e.state != "archived"]
        else:
            rows = [e for e in self.entries if e.state == self.filter]
        return [e for e in rows if e.matches(text)]

    def populate(self, reveal: bool = True) -> None:
        if any(self.studio.store.load_issue(e.id) is None for e in self.entries):
            self.refresh()  # an issue disappeared since the list was read (e.g. removed outside the app)
            return
        rows = self.visible_entries()
        self.rows = [e.id for e in rows]
        width = self._content_width()
        if self.view == "gallery":
            self.grid.set_entries(rows, width, reveal)
        else:
            clear_layout(self.list_layout)
            items = [IssueRow(self, e) for e in rows]
            for item in items:
                self.list_layout.addWidget(item)
            if reveal:
                motion.stagger(items, "base")
        label = dict(FILTERS)[self.filter].lower()
        self.empty.setText((f"Nothing matches “{self.search.text().strip()}”." if self.search.text().strip() else
                            "No archived issues." if self.filter == "archived" else
                            f"No {label} yet." if self.filter != "all" else "No issues yet."))
        self.empty.setVisible(not rows)
        self.views.setVisible(bool(rows))

    def _content_width(self) -> int:
        return max(400, min(1180, self.scroll.viewport().width() - 80))

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        if self.view == "gallery":
            self.grid.relayout(self._content_width())

    def set_filter(self, key: str) -> None:
        self.filter = key
        self.filter_buttons[key].setChecked(True)
        self.populate(reveal=True)

    def set_view(self, view: str) -> None:
        if view == self.view:
            return
        self.view = view
        for b, k in zip(self.view_group.buttons(), ("gallery", "list")):
            b.setChecked(k == view)
        self.populate(reveal=False)
        motion.crossfade(self.views, self.grid if view == "gallery" else self.list_host, "base")

    # ------------------------------------------------------------------ feature area
    def _progress(self, entry: Entry) -> tuple[int, int, str]:
        ready, total, todo = self._todo(entry)
        return ready, total, todo[0][0] if todo else ""

    def _todo(self, entry: Entry) -> tuple[int, int, list[tuple[str, str, str]]]:
        """(ready, total, [(title, status, reason)]) for the issue's outstanding parts."""
        try:
            state = self.studio.content_state(entry.id)
        except Exception:  # noqa: BLE001 - an unreadable issue simply shows no progress
            return 0, 0, []
        counted = [a for a in state.assessments if a.status not in ("omitted", "excluded")]
        todo = unresolved_sections(state.assessments)
        has_cover = bool((entry.record.get("cover") or {}).get("artwork"))
        total = len(counted) + 1
        ready = len(counted) - len(todo) + (1 if has_cover else 0)
        items = ([("Cover artwork", "missing", "Add this quarter's picture.")] if not has_cover else [])
        items += [(a.title, a.status, a.reason or "") for a in todo]
        return ready, total, items

    def _feature_frame(self) -> tuple[QFrame, QHBoxLayout]:
        frame = QFrame()
        frame.setObjectName("feature")
        lay = QHBoxLayout(frame)
        lay.setContentsMargins(0, 28, 0, 36)
        lay.setSpacing(34)
        return frame, lay

    def _feature(self, entry: Entry) -> QFrame:
        frame, lay = self._feature_frame()
        cover = CoverCard(self, entry, 214, bare=True)
        cover.open_btn.setText("Open")
        self.feature_cover = cover
        lay.addWidget(cover, 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        text = QVBoxLayout()
        text.setSpacing(6)
        lead = QLabel("Continue where you left off")
        lead.setObjectName("serifnote")
        title = QLabel(entry.name)
        title.setObjectName("featuretitle")
        theme = (entry.record.get("theme") or {}).get("id")
        palette = self.studio.palettes[theme].name.replace("Koinonia ", "") if theme in self.studio.palettes else ""
        meta = QLabel("  ·  ".join(x for x in (entry.meta.cover_volume, STATE_LABEL[entry.state], entry.date_label,
                                               f"{palette} palette" if palette else "") if x))
        meta.setObjectName("meta")
        ready, total, nxt = self._progress(entry)
        bar = QProgressBar()
        bar.setObjectName("issueprogress")
        bar.setTextVisible(False)
        bar.setRange(0, max(1, total))
        bar.setValue(ready)
        bar.setFixedWidth(320)
        progress = QLabel(f"{ready} of {total} sections ready" + (f"  ·  next: {nxt}" if nxt else "  ·  ready to generate"))
        progress.setObjectName("muted")
        self.continue_btn = QPushButton("Continue editing")
        self.continue_btn.setObjectName("primary")
        self.continue_btn.setIcon(icon("arrow-right", "#fdfcfa", 16))
        self.continue_btn.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.continue_btn.setMinimumHeight(38)
        self.continue_btn.clicked.connect(lambda: self.open_entry(entry))
        text.addSpacing(8)
        text.addWidget(lead)
        text.addWidget(title)
        text.addWidget(meta)
        text.addSpacing(22)
        text.addWidget(bar)
        text.addWidget(progress)
        text.addSpacing(22)
        text.addWidget(self.continue_btn, 0, Qt.AlignmentFlag.AlignAbsolute | Qt.AlignmentFlag.AlignLeft)
        text.addStretch()
        holder = QWidget()
        holder.setLayout(text)
        holder.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        lay.addWidget(holder, 1)
        _r, _t, items = self._todo(entry)
        if items:
            side = QVBoxLayout()
            side.setSpacing(10)
            head = QLabel("Still to do")
            head.setObjectName("fieldlabel")
            side.addSpacing(10)
            side.addWidget(head)
            glyphs = {"missing": ("circle-dashed", T["error.dot"]), "partial": ("warning-circle", T["warning.dot"]),
                      "invalid": ("warning-circle", T["warning.dot"])}
            for title, status, reason in items[:5]:
                row = QHBoxLayout()
                row.setSpacing(8)
                mark = QLabel()
                g, c = glyphs.get(status, glyphs["missing"])
                mark.setPixmap(icon(g, c, 14).pixmap(14, 14))
                mark.setFixedWidth(16)
                label = QLabel(title)
                label.setToolTip(reason)
                row.addWidget(mark, 0, Qt.AlignmentFlag.AlignTop)
                row.addWidget(label, 1)
                side.addLayout(row)
            if len(items) > 5:
                more = QLabel(f"and {len(items) - 5} more")
                more.setObjectName("faint")
                side.addWidget(more)
            side.addStretch()
            box = QWidget()
            box.setLayout(side)
            box.setFixedWidth(250)
            lay.addWidget(box, 0, Qt.AlignmentFlag.AlignTop)
        return frame

    def _start_feature(self) -> QFrame:
        frame, lay = self._feature_frame()
        text = QVBoxLayout()
        title = QLabel("Begin this quarter’s issue")
        title.setObjectName("featuretitle")
        lead = QLabel("Choose the quarter and volume, import the workbook, then finish the issue on its pages.")
        lead.setObjectName("lead")
        self.continue_btn = QPushButton("New issue")
        self.continue_btn.setObjectName("primary")
        self.continue_btn.setMinimumHeight(38)
        self.continue_btn.clicked.connect(self.window.new_issue)
        text.addWidget(title)
        text.addWidget(lead)
        text.addSpacing(18)
        text.addWidget(self.continue_btn, 0, Qt.AlignmentFlag.AlignLeft)
        lay.addLayout(text, 1)
        return frame

    def _setup_feature(self) -> QFrame:
        frame, lay = self._feature_frame()
        text = QVBoxLayout()
        text.setSpacing(6)
        lead = QLabel("First, the parish")
        lead.setObjectName("serifnote")
        title = QLabel("Set up the parish once")
        title.setObjectName("featuretitle")
        steps = QLabel("Church name, seal and addresses  ·  office bearers, groups and giving details  ·  "
                       "the typefaces and page background from a previous issue")
        steps.setObjectName("lead")
        steps.setWordWrap(True)
        self.continue_btn = QPushButton("Start parish setup")
        self.continue_btn.setObjectName("primary")
        self.continue_btn.setMinimumHeight(38)
        self.continue_btn.clicked.connect(self.window.onboarding)
        self.setup_file_btn = QPushButton("Open a parish setup file…")
        self.setup_file_btn.setMinimumHeight(38)
        self.setup_file_btn.clicked.connect(lambda *_: self.window.open_parish_setup())
        for w in (lead, title, steps):
            text.addWidget(w)
        text.addSpacing(18)
        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        buttons.addWidget(self.continue_btn)
        buttons.addWidget(self.setup_file_btn)
        buttons.addStretch(1)
        text.addLayout(buttons)
        lay.addLayout(text, 1)
        return frame

    # ------------------------------------------------------------------ actions
    def actions_menu(self, entry: Entry, parent: QWidget) -> QMenu:
        menu = QMenu(parent)
        menu.aboutToHide.connect(lambda: QTimer.singleShot(0, lambda: self._menu_closed(parent)))
        pdf_ok = studio_has_pdf(entry)
        a = lambda glyph, text, slot, enabled=True: (menu.addAction(icon(glyph, T["fg.muted"], 16), text, slot)
                                                    .setEnabled(enabled))
        a("pencil-simple", "Continue editing" if entry.state in ("draft", "ready") else "Edit in Newsletter Studio",
          lambda: self.open_entry(entry))
        a("eye", "View final PDF", lambda: self._view_pdf(entry), pdf_ok)
        if pdf_ok:
            a("copy", "Copy PDF file path", lambda: self.copy_location(entry, folder=False))
            a("folder-open", "Copy folder path", lambda: self.copy_location(entry, folder=True))
        a("download-simple", "Export another copy…", lambda: self._export_copy(entry), pdf_ok)
        a("share-network", "Share…", lambda: self._share(entry), pdf_ok)
        menu.addSeparator()
        a("copy", "Duplicate as a new draft…", lambda: self._duplicate(entry))
        if entry.state == "archived":
            a("archive", "Return to the collection", lambda: self._archive(entry, False))
        else:
            a("archive", "Archive", lambda: self._archive(entry, True))
        menu.addSeparator()
        a("trash", "Delete…", lambda: self._delete(entry), not entry.historical)
        return menu

    def _menu_closed(self, parent: QWidget) -> None:
        card = parent.parent()
        while card is not None and not isinstance(card, CoverCard):
            card = card.parent()
        if isinstance(card, CoverCard) and not card.underMouse():
            card.driver.to(0.0)

    def open_menu(self, entry: Entry, parent: QWidget) -> QMenu:
        """Open, for an issue with a final PDF: edit it in the workspace, or view the PDF; or copy where it is."""
        menu = QMenu(parent)
        menu.addAction(icon("pencil-simple", T["fg.muted"], 16), "Edit in Newsletter Studio",
                       lambda: self.open_entry(entry))
        menu.addAction(icon("eye", T["fg.muted"], 16), "View PDF", lambda: self._view_pdf(entry))
        menu.addSeparator()
        menu.addAction(icon("copy", T["fg.muted"], 16), "Copy PDF file path",
                       lambda: self.copy_location(entry, folder=False))
        menu.addAction(icon("folder-open", T["fg.muted"], 16), "Copy folder path",
                       lambda: self.copy_location(entry, folder=True))
        return menu

    def wire_open(self, button: QPushButton, entry: Entry, owner: QWidget) -> None:
        """Drafts open straight into the editor; an issue with a final PDF asks: edit, or view."""
        if studio_has_pdf(entry):
            button.clicked.connect(lambda *_: self.open_menu(entry, owner).popup(
                button.mapToGlobal(button.rect().bottomLeft())))
        else:
            button.clicked.connect(lambda *_: self.open_entry(entry))

    def open_entry(self, entry: Entry) -> None:
        """Edit the issue in the workspace (an issue published before the app becomes editable first)."""
        if entry.historical:
            self.studio.prepare_for_editing(entry.id)
        self.window.open_issue(entry.id)

    def copy_location(self, entry: Entry, folder: bool) -> None:
        pdf = self.studio.final_pdf(entry.id)
        if pdf is None:
            return
        text = str(pdf.parent if folder else pdf)
        clipboard = QApplication.clipboard()
        clipboard.setText(text)
        if clipboard.text() == text:
            self.flash(("Folder path copied: " if folder else "PDF path copied: ") + text)
        else:
            show_error(self, "Could not copy", f"The clipboard did not accept the path. It is:\n\n{text}")

    def flash(self, text: str) -> None:
        """A short confirmation at the foot of the library."""
        if not hasattr(self, "_flash"):
            self._flash = QLabel(self)
            self._flash.setObjectName("flash")
            self._flash.setStyleSheet(f"QLabel#flash {{ background:{T['fg.default']}; color:#ffffff; "
                                      "border-radius:6px; padding:8px 14px; }")
            self._flash_timer = QTimer(self)
            self._flash_timer.setSingleShot(True)
            self._flash_timer.timeout.connect(self._flash.hide)
        self._flash.setText(text)
        self._flash.adjustSize()
        self._flash.setMaximumWidth(self.width() - 80)
        self._flash.move((self.width() - self._flash.width()) // 2, self.height() - self._flash.height() - 28)
        self._flash.show()
        self._flash.raise_()
        self._flash_timer.start(3200)

    def _view_pdf(self, entry: Entry) -> None:
        pdf = self.studio.final_pdf(entry.id)
        if pdf is None:
            show_error(self, entry.name, "There is no exported PDF for this issue on this computer.")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(pdf)))

    def _export_copy(self, entry: Entry) -> None:
        pdf = self.studio.final_pdf(entry.id)
        dest, _ = QFileDialog.getSaveFileName(self, "Export another copy", str(pdf.name if pdf else ""), "PDF (*.pdf)")
        if not dest:
            return
        try:
            self.studio.export_copy(entry.id, dest, overwrite=Path(dest).exists())
        except (WorkflowError, FileExistsError, OSError) as exc:
            show_error(self, "Could not export", exc)

    def _share(self, entry: Entry) -> None:
        pdf = self.studio.final_pdf(entry.id)
        if pdf is None:
            return
        if ShareDialog(self, entry, pdf).exec():
            self.refresh()

    def _duplicate(self, entry: Entry) -> None:
        from .workspace import NewIssueDialog
        dialog = NewIssueDialog(self.studio, self, title="Duplicate as a new draft",
                                note=f"Starts from {entry.name}'s structure. Quarterly content (events, birthdays, "
                                     "baptisms, the cover) is not copied.",
                                after=(entry.meta.year, entry.meta.quarter))
        if not dialog.exec():
            return
        try:
            record = self.studio.duplicate_issue(entry.id, dialog.year.value(), dialog.quarter.currentData(),
                                                 dialog.volume.value())
        except WorkflowError as exc:
            show_error(self, "Duplicate", exc)
            return
        self.window.open_issue(record["issue_id"])

    def _archive(self, entry: Entry, archived: bool) -> None:
        self.studio.set_archived(entry.id, archived)
        self.refresh()

    def _delete(self, entry: Entry) -> None:
        if not confirm_delete(self, entry):
            return
        try:
            self.studio.delete_issue(entry.id)
        except (WorkflowError, OSError) as exc:
            show_error(self, "Could not delete", exc)
            return
        self.refresh()
