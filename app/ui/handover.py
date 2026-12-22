"""The 1 April office-bearer reminders: a countdown on the home page and a message on opening.

The rules (when each appears and what confirms the new year) live in
``app/core/handover.py``; this module only shows them.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QToolButton, QVBoxLayout,
                               QWidget)

from ..core.handover import Handover
from .icons import icon, icon_size
from .theme import SANS_SEMI, SERIF_MEDIUM, T


class CountdownBanner(QFrame):
    """'Office bearers change on 1 April — N days to go', with the number large, like a countdown."""

    review = Signal()
    dismissed = Signal()

    def __init__(self, handover: Handover, parent: QWidget | None = None):
        super().__init__(parent)
        self.handover = handover
        self.setObjectName("handover")
        urgent = handover.days <= 2
        self.setProperty("tone", "urgent" if urgent else "")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 12, 12, 12)
        lay.setSpacing(16)
        tile = QFrame()
        tile.setObjectName("handovertile")
        tile.setFixedSize(64, 58)
        tl = QVBoxLayout(tile)
        tl.setContentsMargins(0, 4, 0, 5)
        tl.setSpacing(0)
        self.number = QLabel(str(handover.days))
        self.number.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.number.setStyleSheet(f"font-family:'{SERIF_MEDIUM}'; font-size:28px; color:{T['accent.text']};"
                                  "background:transparent;")
        unit = QLabel("day left" if handover.days == 1 else "days left")
        unit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        unit.setStyleSheet(f"font-size:11px; color:{T['fg.muted']}; background:transparent;")
        tl.addWidget(self.number)
        tl.addWidget(unit)
        lay.addWidget(tile)
        text = QVBoxLayout()
        text.setSpacing(2)
        self.title = QLabel(handover.headline)
        self.title.setStyleSheet(f"font-family:'{SANS_SEMI}'; font-size:15px; background:transparent;")
        self.body = QLabel(handover.message)
        self.body.setWordWrap(True)
        self.body.setStyleSheet(f"color:{T['fg.muted']}; background:transparent;")
        text.addWidget(self.title)
        text.addWidget(self.body)
        lay.addLayout(text, 1)
        self.review_btn = QPushButton("Update office bearers")
        self.review_btn.setIcon(icon("users-three", T["fg.default"], 16))
        self.review_btn.setIconSize(icon_size(16))
        self.review_btn.clicked.connect(lambda *_: self.review.emit())
        lay.addWidget(self.review_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        self.close_btn = QToolButton()
        self.close_btn.setIcon(icon("x", T["fg.muted"], 16))
        self.close_btn.setToolTip("Hide until the next reminder")
        self.close_btn.clicked.connect(lambda *_: self.dismissed.emit())
        lay.addWidget(self.close_btn, 0, Qt.AlignmentFlag.AlignTop)


class HandoverDialog(QDialog):
    """Shown when the application opens on or after 1 April, until the new year's office bearers are confirmed."""

    UPDATE, SAME, LATER = 1, 2, 0

    def __init__(self, handover: Handover, office_bearers: list[dict], parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Office bearers")
        self.setMinimumWidth(640)
        self.choice = self.LATER
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 18)
        lay.setSpacing(10)
        head = QHBoxLayout()
        badge = QLabel()
        badge.setPixmap(icon("users-three", T["accent.text"], 26).pixmap(26, 26))
        head.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
        title = QLabel(handover.headline)
        title.setObjectName("pagetitle")
        title.setWordWrap(True)
        head.addWidget(title, 1)
        lay.addLayout(head)
        body = QLabel(handover.message)
        body.setWordWrap(True)
        body.setObjectName("lead")
        lay.addWidget(body)
        rows = [r for r in office_bearers if str(r.get("name", "")).strip() or str(r.get("role", "")).strip()]
        if rows:
            listing = QFrame()
            listing.setObjectName("reviewline")
            ll = QVBoxLayout(listing)
            ll.setContentsMargins(14, 10, 14, 10)
            ll.setSpacing(3)
            caption = QLabel("Printed in the newsletter now")
            caption.setObjectName("fieldlabel")
            ll.addWidget(caption)
            for r in rows[:12]:
                line = QLabel(f"{r.get('role', '').strip() or '—'}  ·  {r.get('name', '').strip()}")
                ll.addWidget(line)
            if len(rows) > 12:
                ll.addWidget(QLabel(f"and {len(rows) - 12} more"))
            lay.addWidget(listing)
        lay.addSpacing(6)
        buttons = QHBoxLayout()
        self.later_btn = QPushButton("Remind me next time")
        self.later_btn.setObjectName("quiet")
        self.same_btn = QPushButton("They are still the same")
        self.update_btn = QPushButton("Update office bearers")
        self.update_btn.setObjectName("primary")
        self.update_btn.setDefault(True)
        self.later_btn.clicked.connect(lambda *_: self._choose(self.LATER))
        self.same_btn.clicked.connect(lambda *_: self._choose(self.SAME))
        self.update_btn.clicked.connect(lambda *_: self._choose(self.UPDATE))
        buttons.addWidget(self.later_btn)
        buttons.addStretch(1)
        buttons.addWidget(self.same_btn)
        buttons.addWidget(self.update_btn)
        for b in (self.later_btn, self.same_btn, self.update_btn):
            b.setMinimumWidth(b.sizeHint().width() + 8)
        lay.addLayout(buttons)

    def _choose(self, choice: int) -> None:
        self.choice = choice
        self.accept() if choice else self.reject()
