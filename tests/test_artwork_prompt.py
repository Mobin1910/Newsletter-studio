"""The ChatGPT prompt for cover artwork: one bundled file, copied whole, previewed whole, never fetched."""
import hashlib
import os
import socket
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.ui.main_window import MainWindow  # noqa: E402,F401  (QtWebEngine before the application exists)
from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.paths import assets_dir  # noqa: E402
from app.ui import artwork_prompt  # noqa: E402
from app.ui.artwork_prompt import COPIED_MESSAGE, PROMPT_FILE, PromptDialog, copy_prompt, read_prompt  # noqa: E402

APP = QApplication.instance() or QApplication([])
ROOT = Path(__file__).resolve().parent.parent


def dispose(dialog):
    """Destroy a parentless dialog now, not at interpreter exit (after Qt's application is gone)."""
    dialog.close()
    dialog.deleteLater()
    QApplication.sendPostedEvents(None, 0)
    QApplication.processEvents()


def pump(ms=200):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


class BrokenClipboard:
    """A clipboard that accepts nothing (as when another program holds it, or there is no session)."""

    def setText(self, _text):  # noqa: N802
        pass

    def text(self):
        return ""


class RaisingClipboard:
    def setText(self, _text):  # noqa: N802
        raise RuntimeError("no clipboard")

    def text(self):
        return ""


class PromptFileTests(unittest.TestCase):
    def test_the_prompt_is_bundled_complete_and_found_without_the_working_directory(self):
        self.assertEqual(PROMPT_FILE, assets_dir() / "prompts" / "church-newsletter-cover-artwork.md")
        self.assertTrue(PROMPT_FILE.is_absolute())
        here = os.getcwd()
        try:
            os.chdir(Path("/"))
            text = read_prompt()
        finally:
            os.chdir(here)
        self.assertTrue(text.startswith("# Church Newsletter Cover Artwork Generator\n"))
        self.assertIn("**1. What is the theme of the quarter?**", text)
        self.assertIn("| 74–100% | Consistent, near-solid deep plum-black background |", text)
        self.assertIn("`#0E0717`", text)
        for heading in ("## 1. First interaction: ask for two things",
                        "## 5. Critical requirement: large, visible bottom gradient",
                        "## 8. Strictly no publication elements", "## 10. Generate the final image"):
            self.assertIn(heading, text)
        self.assertTrue(text.rstrip().endswith("the publication information that will be added separately.**"))

    def test_the_prompt_text_lives_only_in_the_markdown_file(self):
        sample = "Do not generate the image until both have been supplied."
        for folder in ("app", "assets/editor"):
            for path in (ROOT / folder).rglob("*"):
                if path.suffix in (".py", ".js", ".css", ".html") and path.is_file():
                    self.assertNotIn(sample, path.read_text(encoding="utf-8", errors="ignore"), path)

    def test_packaging_includes_the_prompt(self):
        spec = (ROOT / "packaging" / "koinonia.spec").read_text(encoding="utf-8")
        self.assertIn('(str(ROOT / "assets"), "assets")', spec, "the whole assets folder is bundled")
        from app.selftest import _resource_check
        check = _resource_check()  # the same check the built Windows and macOS apps run in CI
        self.assertTrue(check["ok"], check)
        self.assertEqual(check["cover_prompt"]["sha256"],
                         hashlib.sha256(read_prompt().encode("utf-8")).hexdigest())


class CopyTests(unittest.TestCase):
    def test_copy_puts_the_exact_file_on_the_clipboard(self):
        APP.clipboard().setText("something else")
        self.assertEqual(copy_prompt(), "")
        self.assertEqual(APP.clipboard().text(), PROMPT_FILE.read_text(encoding="utf-8"))

    def test_copy_reports_failure_instead_of_success(self):
        self.assertIn("did not accept", copy_prompt(BrokenClipboard()))
        self.assertIn("not available", copy_prompt(RaisingClipboard()))

    def test_no_network_is_used(self):
        def refuse(*_a, **_k):
            raise AssertionError("the prompt feature must not open network connections")
        with mock.patch.object(socket.socket, "connect", refuse), mock.patch.object(socket, "create_connection", refuse):
            self.assertEqual(copy_prompt(), "")
            dialog = PromptDialog()
            dialog.show()
            pump()
            self.assertTrue(dialog.copy())
            dispose(dialog)


class PreviewTests(unittest.TestCase):
    def test_preview_shows_the_whole_file_and_scrolls(self):
        dialog = PromptDialog()
        dialog.resize(760, 640)
        dialog.show()
        pump(300)
        self.assertEqual(dialog.text, PROMPT_FILE.read_text(encoding="utf-8"), "the same file the copy uses")
        shown = dialog.browser.toPlainText()
        for line in ("Church Newsletter Cover Artwork Generator", "Contact zone: approximately 92–99% height",
                     "Image height", "Consistent, near-solid deep plum-black background",
                     "Final output: one full-page portrait background image."):
            self.assertIn(line, shown)
        doc = dialog.browser.document()
        headings = [b.text() for b in self._blocks(doc) if b.blockFormat().headingLevel()]
        self.assertIn("Church Newsletter Cover Artwork Generator", headings)
        self.assertGreaterEqual(len(headings), 18)
        self.assertTrue(any(f for f in self._frames(doc) if f.__class__.__name__ == "QTextTable"), "table rendered")
        bar = dialog.browser.verticalScrollBar()
        self.assertGreater(bar.maximum(), 0, "long enough to scroll")
        bar.setValue(bar.maximum())
        pump()
        self.assertEqual(bar.value(), bar.maximum())
        APP.clipboard().setText("")
        dialog.copy_btn.click()
        self.assertEqual(APP.clipboard().text(), dialog.text)
        self.assertEqual(dialog.status.text(), COPIED_MESSAGE)
        dispose(dialog)

    def test_clipboard_failure_offers_the_text_to_copy_by_hand(self):
        dialog = PromptDialog(clipboard=BrokenClipboard())
        dialog.show()
        pump()
        self.assertFalse(dialog.manual.isVisible())
        dialog.copy_btn.click()
        self.assertTrue(dialog.error.isVisible())
        self.assertTrue(dialog.manual.isVisible(), "the raw prompt is shown, selectable")
        self.assertEqual(dialog.manual.toPlainText(), PROMPT_FILE.read_text(encoding="utf-8"))
        self.assertNotEqual(dialog.status.text(), COPIED_MESSAGE, "no success before the clipboard holds it")
        dialog.select_btn.click()
        self.assertEqual(dialog.manual.textCursor().selectedText().replace(" ", "\n"),
                         dialog.manual.toPlainText())
        dispose(dialog)
        opened = PromptDialog(error="The clipboard did not accept the prompt.")
        opened.show()
        pump()
        self.assertTrue(opened.manual.isVisible())
        dispose(opened)

    @staticmethod
    def _blocks(doc):
        block = doc.begin()
        while block.isValid():
            yield block
            block = block.next()

    @staticmethod
    def _frames(doc):
        stack = [doc.rootFrame()]
        while stack:
            frame = stack.pop()
            yield frame
            stack.extend(frame.childFrames())


class ModuleSurfaceTests(unittest.TestCase):
    def test_no_network_or_ai_code_in_the_feature(self):
        source = Path(artwork_prompt.__file__).read_text(encoding="utf-8")
        for word in ("urllib", "requests", "http://", "https://", "QNetwork", "openai", "api_key", "QDesktopServices"):
            self.assertNotIn(word, source)


if __name__ == "__main__":
    unittest.main()
