"""The application's motion language (native Qt).

One small set of primitives, all driven by the tokens in ``theme.MOTION``:
fast, decelerating, never bouncing, never idle. When reduced motion is on
(the operating system's preference where it can be read, or Settings > Local
data > This computer) every primitive jumps straight to its end state.

The document canvas uses the same tokens as CSS variables and honours the
browser's ``prefers-reduced-motion``.
"""
from __future__ import annotations

import os
import subprocess
import sys
from typing import Callable

from PySide6.QtCore import (QAbstractAnimation, QEasingCurve, QObject, QPropertyAnimation, QTimer, QVariantAnimation,
                            Qt)
from PySide6.QtWidgets import QGraphicsOpacityEffect, QLabel, QStackedWidget, QWidget

from .theme import MOTION

_override: bool | None = None
_system: bool | None = None


def set_reduced(value: bool | None) -> None:
    """Application setting: True / False, or None to follow the operating system."""
    global _override
    _override = value


def _system_reduced() -> bool:
    global _system
    if _system is not None:
        return _system
    reduced = False
    try:
        if os.environ.get("KOINONIA_REDUCE_MOTION"):
            reduced = os.environ["KOINONIA_REDUCE_MOTION"] not in ("0", "false", "")
        elif sys.platform.startswith("win"):
            import ctypes
            enabled = ctypes.c_bool(True)
            # SPI_GETCLIENTAREAANIMATION = 0x1042: off means the user asked for less motion
            if ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(enabled), 0):
                reduced = not enabled.value
        elif sys.platform == "darwin":
            out = subprocess.run(["defaults", "read", "com.apple.universalaccess", "reduceMotion"],
                                 capture_output=True, text=True, timeout=2)
            reduced = out.stdout.strip() == "1"
    except Exception:  # noqa: BLE001 - an unreadable preference means normal motion
        reduced = False
    _system = reduced
    return reduced


def reduced() -> bool:
    return _override if _override is not None else _system_reduced()


def duration(name: str) -> int:
    return 0 if reduced() else int(MOTION[name])


def easing(name: str = "ease") -> QEasingCurve:
    return QEasingCurve(getattr(QEasingCurve.Type, MOTION[name]))


def animate(target: QObject, prop: bytes, end, ms: str = "base", start=None, curve: str = "ease",
            on_done: Callable[[], None] | None = None) -> QPropertyAnimation | None:
    """Animate a Qt property; with reduced motion, set it immediately."""
    if reduced():
        target.setProperty(prop.decode(), end)
        if on_done:
            on_done()
        return None
    anim = QPropertyAnimation(target, prop, target)
    anim.setDuration(duration(ms))
    anim.setEasingCurve(easing(curve))
    if start is not None:
        anim.setStartValue(start)
    anim.setEndValue(end)
    if on_done:
        anim.finished.connect(on_done)
    anim.start(QAbstractAnimation.DeletionPolicy.DeleteWhenStopped)
    return anim


class Driver(QObject):
    """A 0..1 value that eases towards a target (hover, expansion, selection). Calls ``update(value)``."""

    def __init__(self, parent: QObject, update: Callable[[float], None], ms: str = "base"):
        super().__init__(parent)
        self.value = 0.0
        self.update_cb = update
        self.ms = ms
        self.anim = QVariantAnimation(self)
        self.anim.valueChanged.connect(self._step)

    def _step(self, v) -> None:
        self.value = float(v)
        self.update_cb(self.value)

    def to(self, target: float) -> None:
        self.anim.stop()
        if reduced():
            self._step(target)
            return
        self.anim.setStartValue(self.value)
        self.anim.setEndValue(float(target))
        # shorter when only part of the way is left
        self.anim.setDuration(max(60, round(duration(self.ms) * abs(target - self.value))))
        self.anim.setEasingCurve(easing("ease" if target > self.value else "ease.exit"))
        self.anim.start()


def fade_in(widget: QWidget, ms: str = "slow", delay: int = 0, rise: int = 0) -> None:
    """Fade a widget in (optionally rising a few pixels). The widget is visible at once if motion is reduced."""
    if reduced():
        return
    effect = QGraphicsOpacityEffect(widget)
    effect.setOpacity(0.0)
    widget.setGraphicsEffect(effect)

    def start():
        from shiboken6 import isValid
        if not (isValid(widget) and isValid(effect)):
            return  # the item was replaced before its turn came (e.g. a quick filter change)
        anim = QPropertyAnimation(effect, b"opacity", widget)
        anim.setDuration(duration(ms))
        anim.setEasingCurve(easing())
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.finished.connect(lambda: widget.setGraphicsEffect(None))
        anim.start(QAbstractAnimation.DeletionPolicy.DeleteWhenStopped)
        if rise:
            pos = widget.pos()
            move = QPropertyAnimation(widget, b"pos", widget)
            move.setDuration(duration(ms))
            move.setEasingCurve(easing())
            move.setStartValue(pos + type(pos)(0, rise))
            move.setEndValue(pos)
            move.start(QAbstractAnimation.DeletionPolicy.DeleteWhenStopped)

    if delay:
        QTimer.singleShot(delay, start)
    else:
        start()


def stagger(widgets: list[QWidget], ms: str = "slow") -> None:
    """Reveal items one after another (at most the first six are staggered; the rest arrive together)."""
    step = int(MOTION["stagger"])
    for i, w in enumerate(widgets):
        fade_in(w, ms, delay=min(i, 6) * step)


def crossfade(stack: QStackedWidget, new: QWidget, ms: str = "slow") -> None:
    """Switch pages: the old page fades out above the new one."""
    old = stack.currentWidget()
    if old is new or old is None or reduced() or not stack.isVisible():
        stack.setCurrentWidget(new)
        return
    snapshot = QLabel(stack)
    snapshot.setPixmap(old.grab())
    snapshot.setGeometry(old.geometry())
    snapshot.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    stack.setCurrentWidget(new)
    snapshot.show()
    snapshot.raise_()
    effect = QGraphicsOpacityEffect(snapshot)
    snapshot.setGraphicsEffect(effect)
    anim = QPropertyAnimation(effect, b"opacity", snapshot)
    anim.setDuration(duration(ms))
    anim.setEasingCurve(easing("ease"))
    anim.setStartValue(1.0)
    anim.setEndValue(0.0)
    anim.finished.connect(snapshot.deleteLater)
    anim.start(QAbstractAnimation.DeletionPolicy.DeleteWhenStopped)
