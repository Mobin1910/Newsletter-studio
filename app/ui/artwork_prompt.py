"""The ChatGPT prompt for cover artwork: copy it, preview it, or copy it by hand.

The prompt is one static Markdown file bundled with the application
(``assets/prompts/church-newsletter-cover-artwork.md``). The copy button and the
preview both read that file, and nothing here contacts the network: the
administrator pastes the prompt into ChatGPT themselves, outside the application,
then uploads the image through the ordinary cover slot.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QDialog, QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QTextBrowser,
                               QVBoxLayout)

from ..paths import assets_dir
from .icons import icon
from .theme import T

PROMPT_FILE = assets_dir() / "prompts" / "church-newsletter-cover-artwork.md"

COPIED_MESSAGE = "Prompt copied. Paste it into ChatGPT to create your artwork."
NEXT_STEPS = (
    "Open ChatGPT.",
    "Start a new conversation and paste the copied prompt.",
    "Answer the questions about the quarterly theme and Bible passage.",
    "Save the generated image.",
    "Return to Newsletter Studio and upload it.",
)


def read_prompt(path: Path = PROMPT_FILE) -> str:
    """The complete prompt, exactly as bundled."""
    return Path(path).read_text(encoding="utf-8")


def copy_prompt(clipboard=None) -> str:
    """Put the complete prompt on the system clipboard. Returns "" on success, else the reason it failed.

    Success is reported only after reading the clipboard back and finding the exact text there.
    """
    try:
        text = read_prompt()
    except OSError as exc:
        return f"The prompt file could not be read ({exc})."
    try:
        clipboard = clipboard or QGuiApplication.clipboard()
        clipboard.setText(text)
        if clipboard.text() != text:
            return "The clipboard did not accept the prompt."
    except Exception as exc:  # noqa: BLE001 - any clipboard failure falls back to copying by hand
        return f"The clipboard is not available ({exc})."
    return ""


def _breathe(document) -> None:
    """Paragraph spacing for reading (Qt's Markdown import sets none); the text itself is untouched."""
    from PySide6.QtGui import QTextCursor
    block = document.begin()
    while block.isValid():
        fmt = block.blockFormat()
        heading = fmt.headingLevel()
        fmt.setTopMargin(14 if heading in (1, 2) else 8 if heading == 3 else fmt.topMargin())
        fmt.setBottomMargin(4 if heading else 2 if block.textList() else 7)
        fmt.setLineHeight(135, 1)  # QTextBlockFormat.ProportionalHeight
        cursor = QTextCursor(block)
        cursor.setBlockFormat(fmt)
        block = block.next()


class PromptDialog(QDialog):
    """The exact bundled prompt: rendered for reading, or as plain text to copy by hand when the clipboard failed."""

    def __init__(self, parent=None, error: str = "", clipboard=None):
        super().__init__(parent)
        self.clipboard = clipboard
        self.text = read_prompt()
        self.setWindowTitle("ChatGPT prompt for cover artwork")
        self.resize(760, 720)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 16)
        lay.setSpacing(8)
        title = QLabel("Prompt for your cover artwork")
        title.setObjectName("pagetitle")
        lay.addWidget(title)
        lead = QLabel("This is the exact text that Copy prompt puts on your clipboard. Paste it into a new "
                      "ChatGPT conversation; the image is created there, not in Newsletter Studio.")
        lead.setObjectName("pageintro")
        lead.setWordWrap(True)
        lay.addWidget(lead)
        self.error = QLabel(error)
        self.error.setWordWrap(True)
        self.error.setStyleSheet(f"color:{T['error']}; background:{T['error.bg']}; border-radius:6px; padding:8px 10px;")
        self.error.setVisible(bool(error))
        lay.addWidget(self.error)
        # rendered for reading; the raw Markdown, selectable, for copying by hand when the clipboard fails
        self.browser = QTextBrowser()
        self.browser.setOpenLinks(False)
        self.browser.document().setDocumentMargin(6)
        self.browser.setMarkdown(self.text)
        _breathe(self.browser.document())
        self.browser.setFrameShape(QFrame.Shape.NoFrame)
        self.browser.setStyleSheet(f"QTextBrowser {{ background:{T['surface']}; border:1px solid {T['border']};"
                                   " border-radius:6px; padding:10px 14px; }")
        self.manual = QPlainTextEdit(self.text)
        self.manual.setReadOnly(True)
        self.manual.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse |
                                            Qt.TextInteractionFlag.TextSelectableByKeyboard)
        lay.addWidget(self.browser, 1)
        lay.addWidget(self.manual, 1)
        row = QHBoxLayout()
        self.status = QLabel("")
        self.status.setObjectName("muted")
        row.addWidget(self.status, 1)
        self.select_btn = QPushButton("Select all")
        self.select_btn.clicked.connect(lambda *_: (self.manual.setFocus(), self.manual.selectAll()))
        row.addWidget(self.select_btn)
        close = QPushButton("Close")
        close.clicked.connect(lambda *_: self.reject())
        self.copy_btn = QPushButton(icon("copy", "#ffffff", 15), " Copy prompt")
        self.copy_btn.setObjectName("primary")
        self.copy_btn.clicked.connect(lambda *_: self.copy())
        row.addWidget(close)
        row.addWidget(self.copy_btn)
        lay.addLayout(row)
        self.show_manual(bool(error))

    @property
    def view(self):
        return self.manual if self.manual.isVisibleTo(self) else self.browser

    def show_manual(self, manual: bool) -> None:
        self.browser.setVisible(not manual)
        self.manual.setVisible(manual)
        self.select_btn.setVisible(manual)

    def copy(self) -> bool:
        problem = copy_prompt(self.clipboard)
        if problem:
            self.error.setText(problem + " Select the text below and copy it with Ctrl+C (⌘C on a Mac).")
            self.error.setVisible(True)
            self.status.setText("")
            self.show_manual(True)
            return False
        self.error.setVisible(False)
        self.status.setText(COPIED_MESSAGE)
        return True
