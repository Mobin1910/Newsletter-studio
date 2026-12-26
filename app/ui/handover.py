"""The 1 April office-bearer reminders: a countdown on the home page and a message on opening.

The rules (when each appears and what confirms the new year) live in
``app/core/handover.py``; this module only shows them.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QButtonGroup, QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QRadioButton,
                               QToolButton, QVBoxLayout, QWidget)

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
    """On opening, on or after 1 April: is the Vicar the same, and are the office bearers the same?

    Only the questions not yet answered for the year are asked. *Continue* is enabled once each is answered.
    """

    def __init__(self, handover: Handover, profile: dict, ask_vicar: bool = True, ask_bearers: bool = True,
                 parent: QWidget | None = None):
        super().__init__(parent)
        from ..core.handover import vicar_name
        self.setWindowTitle("New parish year")
        self.setMinimumWidth(660)
        self.answers: dict[str, bool | None] = {}
        self.continued = False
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
        self.radios: dict[str, tuple[QRadioButton, QRadioButton]] = {}
        if ask_vicar:
            name = vicar_name(profile)
            frame, fl = self._question(f"Is {name} still the Vicar?" if name else "Is the Vicar the same as last year?")
            note = QLabel("If a new Vicar has come, their name, photograph and signature are needed. The previous "
                          "Vicar's stay marked in the issue, and the newsletter cannot be generated until they are "
                          "replaced.")
            note.setObjectName("faint")
            note.setWordWrap(True)
            fl.addWidget(note)
            self._choices(fl, "vicar", "Yes, the same Vicar", "No, a new Vicar")
            lay.addWidget(frame)
        if ask_bearers:
            frame, fl = self._question("Are the office bearers the same?")
            rows = [r for r in profile.get("leadership", {}).get("office_bearers", [])
                    if str(r.get("name", "")).strip() or str(r.get("role", "")).strip()]
            for r in rows[:12]:
                line = QLabel(f"{r.get('role', '').strip() or '—'}  ·  {r.get('name', '').strip()}")
                line.setStyleSheet(f"color:{T['fg.muted']}; background:transparent;")
                fl.addWidget(line)
            if len(rows) > 12:
                fl.addWidget(QLabel(f"and {len(rows) - 12} more"))
            self._choices(fl, "bearers", "Yes, the same", "No, they changed")
            lay.addWidget(frame)
        lay.addSpacing(6)
        buttons = QHBoxLayout()
        self.later_btn = QPushButton("Remind me next time")
        self.later_btn.setObjectName("quiet")
        self.continue_btn = QPushButton("Continue")
        self.continue_btn.setObjectName("primary")
        self.continue_btn.setEnabled(False)
        self.later_btn.clicked.connect(lambda *_: self.reject())
        self.continue_btn.clicked.connect(lambda *_: self._continue())
        buttons.addWidget(self.later_btn)
        buttons.addStretch(1)
        buttons.addWidget(self.continue_btn)
        for b in (self.later_btn, self.continue_btn):
            b.setMinimumWidth(b.sizeHint().width() + 16)
        lay.addLayout(buttons)

    @staticmethod
    def _question(text: str) -> tuple[QFrame, QVBoxLayout]:
        frame = QFrame()
        frame.setObjectName("reviewline")
        fl = QVBoxLayout(frame)
        fl.setContentsMargins(14, 10, 14, 12)
        fl.setSpacing(4)
        label = QLabel(text)
        label.setStyleSheet(f"font-family:'{SANS_SEMI}'; font-size:15px; background:transparent;")
        label.setWordWrap(True)
        fl.addWidget(label)
        return frame, fl

    def _choices(self, layout: QVBoxLayout, key: str, yes: str, no: str) -> None:
        row = QHBoxLayout()
        row.setSpacing(18)
        group = QButtonGroup(self)
        same, changed = QRadioButton(yes), QRadioButton(no)
        for button, value in ((same, True), (changed, False)):
            group.addButton(button)
            button.toggled.connect(lambda on, v=value: on and self._answer(key, v))
            row.addWidget(button)
        row.addStretch(1)
        layout.addSpacing(4)
        layout.addLayout(row)
        self.radios[key] = (same, changed)
        self.answers[key] = None

    def _answer(self, key: str, value: bool) -> None:
        self.answers[key] = value
        self.continue_btn.setEnabled(all(v is not None for v in self.answers.values()))

    def _continue(self) -> None:
        self.continued = True
        self.accept()
