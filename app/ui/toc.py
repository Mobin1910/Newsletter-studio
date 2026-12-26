"""The workspace's table of contents and its slim progress header.

The section list reads like a publication's contents page: quiet italic
group headings, section titles with their page numbers in the margin,
subsections on a fine guide line, and a status glyph whose shape (not only
colour) says ready / partial / needs information / left out. The active
section is marked by a soft highlight that glides to it.
"""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QRect, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QStyle, QStyledItemDelegate,
                               QToolButton, QTreeWidget, QVBoxLayout, QWidget)

from . import motion
from .icons import icon
from .theme import MONO, SANS, SANS_MEDIUM, SERIF, T

ROLE_ID = Qt.ItemDataRole.UserRole
ROLE_KIND = Qt.ItemDataRole.UserRole + 1     # "header" for group headings
ROLE_PAGE = Qt.ItemDataRole.UserRole + 2
ROLE_STATUS = Qt.ItemDataRole.UserRole + 3

GLYPH = {"ready": ("check-circle", T["success.dot"]), "missing": ("circle-dashed", T["error.dot"]),
         "partial": ("warning-circle", T["warning.dot"]), "review": ("warning-circle", T["warning.dot"]),
         "excluded": ("minus-circle", T["excluded.dot"])}


class ContentsDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index):  # noqa: N802
        if index.data(ROLE_KIND) == "header":
            return QSize(10, 36 if index.row() else 28)
        return QSize(10, 29 if index.parent().isValid() else 32)

    def paint(self, painter: QPainter, option, index) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = option.rect
        if index.data(ROLE_KIND) == "header":
            f = QFont(SERIF)
            f.setItalic(True)
            f.setPixelSize(14)
            painter.setFont(f)
            painter.setPen(QColor(T["fg.subtle"]))
            painter.drawText(r.adjusted(10, 0, -8, -5), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom,
                             index.data(Qt.ItemDataRole.DisplayRole))
            painter.restore()
            return
        sub = index.parent().isValid()
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        if hovered and not selected:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(29, 26, 35, 9))
            painter.drawRoundedRect(QRectF(r).adjusted(4, 1, -4, -1), 6, 6)
        x = r.left() + 12
        if sub:
            painter.setPen(QPen(QColor(T["border.outline"]), 1))
            painter.drawLine(x + 7, r.top(), x + 7, r.bottom())
            x += 18
        status = index.data(ROLE_STATUS) or "ready"
        glyph, colour = GLYPH.get(status, GLYPH["ready"])
        size = 13 if sub else 14
        pix = icon(glyph, colour, size).pixmap(size, size)
        painter.drawPixmap(x, r.center().y() - size // 2, pix)
        x += size + 9
        page = index.data(ROLE_PAGE) or ""
        f = QFont(MONO)
        f.setPixelSize(11)
        f.setFeature(QFont.Tag("tnum"), 1)  # page numbers line up
        painter.setFont(f)
        painter.setPen(QColor(T["fg.subtle"]))
        page_rect = QRect(r.right() - 44, r.top(), 34, r.height())
        painter.drawText(page_rect, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, page)
        f = QFont(SANS_MEDIUM if selected else SANS)
        f.setPixelSize(13 if sub else 14)
        painter.setFont(f)
        excluded = status == "excluded"
        painter.setPen(QColor(T["accent.text"] if selected else T["fg.subtle"] if excluded else
                              T["fg.muted"] if sub else T["fg.default"]))
        text_rect = QRect(x, r.top(), page_rect.left() - x - 6, r.height())
        text = painter.fontMetrics().elidedText(index.data(Qt.ItemDataRole.DisplayRole), Qt.TextElideMode.ElideRight,
                                                text_rect.width())
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)
        painter.restore()


class ContentsTree(QTreeWidget):
    """Section navigation with a gliding highlight under the active row."""

    def __init__(self):
        super().__init__()
        self.setObjectName("sections")
        self.setHeaderHidden(True)
        self.setRootIsDecorated(False)
        self.setIndentation(0)
        self.setAnimated(not motion.reduced())
        self.setMouseTracking(True)
        self.setItemDelegate(ContentsDelegate(self))
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setVerticalScrollMode(QTreeWidget.ScrollMode.ScrollPerPixel)
        self._hl = QRectF()
        self._anim = QVariantAnimation(self)
        self._anim.setEasingCurve(QEasingCurve(QEasingCurve.Type.OutCubic))
        self._anim.valueChanged.connect(self._move_highlight)
        self.currentItemChanged.connect(lambda *_: self.glide())
        self.verticalScrollBar().valueChanged.connect(lambda *_: self.glide(instant=True))

    def _target(self) -> QRectF:
        item = self.currentItem()
        if item is None or item.data(0, ROLE_KIND) == "header":
            return QRectF()
        return QRectF(self.visualItemRect(item)).adjusted(4, 1, -4, -1)

    def glide(self, instant: bool = False) -> None:
        target = self._target()
        self._anim.stop()
        if instant or self._hl.isNull() or target.isNull() or motion.reduced():
            self._move_highlight(target)
            return
        self._anim.setDuration(motion.duration("base"))
        self._anim.setStartValue(self._hl)
        self._anim.setEndValue(target)
        self._anim.start()

    def _move_highlight(self, rect) -> None:
        self._hl = QRectF(rect)
        self.viewport().update()

    def paintEvent(self, event):  # noqa: N802
        if not self._hl.isNull():
            p = QPainter(self.viewport())
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(T["accent.subtle"]))
            p.drawRoundedRect(self._hl, 6, 6)
            p.end()
        super().paintEvent(event)

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self.glide(instant=True)


class ProgressHeader(QFrame):
    """'15 of 17 sections ready' with a hairline bar; expands to list what is outstanding."""
    go = Signal(str)

    def __init__(self):
        super().__init__()
        self.setObjectName("progresshead")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 10, 12)
        lay.setSpacing(7)
        top = QHBoxLayout()
        top.setSpacing(4)
        self.title = QLabel("")
        self.title.setObjectName("progresstitle")
        top.addWidget(self.title, 1)
        self.toggle = QToolButton()
        self.toggle.setIcon(icon("caret-down", T["fg.subtle"], 14))
        self.toggle.setToolTip("Show what is outstanding")
        self.toggle.setCheckable(True)
        self.toggle.toggled.connect(self._expand)
        top.addWidget(self.toggle)
        lay.addLayout(top)
        self.bar = QProgressBar()
        self.bar.setObjectName("issueprogress")
        self.bar.setTextVisible(False)
        self.bar.setRange(0, 1000)
        lay.addWidget(self.bar)
        self.next_btn = QPushButton("")
        self.next_btn.setObjectName("nextstep")
        self.next_btn.setIcon(icon("arrow-right", T["accent.fg"], 14))
        self.next_btn.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.next_btn.clicked.connect(lambda: self.go.emit(self.next_id))
        lay.addWidget(self.next_btn, 0, Qt.AlignmentFlag.AlignAbsolute | Qt.AlignmentFlag.AlignLeft)
        self.note = QLabel("")
        self.note.setObjectName("progressnote")
        self.note.setWordWrap(True)
        lay.addWidget(self.note)
        self.detail = QWidget()
        self.detail_lay = QVBoxLayout(self.detail)
        self.detail_lay.setContentsMargins(0, 2, 0, 0)
        self.detail_lay.setSpacing(2)
        self.detail.setMaximumHeight(0)
        lay.addWidget(self.detail)
        self.next_id = ""
        self._value = 0
        self._bar_anim = None

    def _expand(self, open_: bool) -> None:
        self.toggle.setIcon(icon("caret-up" if open_ else "caret-down", T["fg.subtle"], 14))
        target = self.detail.sizeHint().height() if open_ else 0
        motion.animate(self.detail, b"maximumHeight", target, "slow", start=self.detail.maximumHeight())

    def update_state(self, ready: int, total: int, todo: list, active: str, provisional: bool) -> None:
        """``todo`` is a list of (section_id, title, reason); ``active`` the section being viewed."""
        if todo:
            self.title.setText(f"<span style='color:{T['fg.default']}'>{ready}</span> of {total} sections ready"
                               f"  ·  {len(todo)} to do")
        else:
            self.title.setText(f"<span style='color:{T['success']}'>All {total} sections ready</span>")
        value = round(1000 * ready / max(1, total))
        if value != self._value:
            motion.animate(self.bar, b"value", value, "slow", start=self.bar.value())
            self._value = value
        # the next action never points at the section already in view
        others = [t for t in todo if t[0] != active]
        if others:
            self.next_id = others[0][0]
            self.next_btn.setText(f"Next: {others[0][1]}")
            self.next_btn.setToolTip(others[0][2])
            self.next_btn.show()
        else:
            self.next_id = ""
            self.next_btn.hide()
        here = next((t for t in todo if t[0] == active), None)
        if here:
            self.note.setText(f"This section needs attention: {here[2]}" if here[2] else "This section needs attention.")
            self.note.setProperty("tone", "warn")
        elif provisional:
            self.note.setText("Page breaks are provisional until every section is completed or left out.")
            self.note.setProperty("tone", "")
        else:
            self.note.setText("Ready to generate." if not todo else "")
            self.note.setProperty("tone", "")
        self.note.setVisible(bool(self.note.text()))
        self.note.style().unpolish(self.note)
        self.note.style().polish(self.note)
        from .common import clear_layout
        clear_layout(self.detail_lay)
        for sid, title, reason in todo:
            b = QPushButton(title)
            b.setObjectName("quiet")
            b.setToolTip(reason)
            b.setStyleSheet("text-align:left; padding-left:4px; min-height:26px;")
            b.clicked.connect(lambda *_, s=sid: self.go.emit(s))
            self.detail_lay.addWidget(b)
        self.toggle.setVisible(bool(todo))
        if self.toggle.isChecked():
            self.detail.setMaximumHeight(self.detail.sizeHint().height())
