"""Screenshots of the cover composition, from the running application (synthetic data).

    QT_QPA_PLATFORM=offscreen python tools/cover_screenshots.py OUTPUT_FOLDER

Scenes: the complete cover in the editor; replacing and repositioning the artwork;
the exported PDF cover; a cover with longer-than-reference information (editor and
PDF); the missing-seal state; the legibility warning for bright artwork; and
creating artwork with ChatGPT (the two options, the prompt preview, the steps after
copying, and the uploaded artwork composed).
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.ui.main_window import MainWindow  # noqa: E402  (imports QtWebEngine before the application)
from PySide6.QtCore import QEventLoop, QSize, QTimer  # noqa: E402
from PySide6.QtPdf import QPdfDocument  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.render.cover import CoverCrop  # noqa: E402
from app.services.studio import Studio  # noqa: E402

DRAFT = "2027-Q4"


def wait(condition=lambda: False, ms: int = 30000) -> bool:
    waited = 0
    while not condition() and waited < ms:
        loop = QEventLoop()
        QTimer.singleShot(50, loop.quit)
        loop.exec()
        waited += 50
    return condition()


class Shots:
    def __init__(self, out: Path, data: Path):
        self.out = out
        out.mkdir(parents=True, exist_ok=True)
        self.studio = Studio(data / "data")
        self.window = MainWindow(self.studio)
        self.window.resize(1440, 900)
        self.window.show()
        self.ws = self.window.workspace
        self.made: list[Path] = []

    def js(self, code: str):
        box = {}
        self.ws.canvas.page().runJavaScript(code, 0, lambda r: box.setdefault("r", r))
        wait(lambda: "r" in box, 10000)
        return box.get("r")

    def rendered(self, action=None, pause: int = 900) -> None:
        self.ws.page_count = 0
        if action:
            action()
        else:
            self.ws.refresh_canvas()
        wait(lambda: self.ws.page_count > 0)
        wait(ms=pause)

    def shot(self, name: str, show_tools: bool = False) -> None:
        self.ws.canvas.scroll_to("cover")
        wait(ms=600)
        if show_tools:
            self.js("document.querySelector('.cover-sheet').classList.add('ed-force')")
        wait(ms=300)
        path = self.out / f"{name}.png"
        self.window.grab().save(str(path))
        if show_tools:
            self.js("document.querySelector('.cover-sheet').classList.remove('ed-force')")
        self.made.append(path)
        print(path, flush=True)

    def pdf_shot(self, name: str) -> None:
        pdf = self.studio.cover_preview(DRAFT)
        doc = QPdfDocument()
        doc.load(str(pdf))
        size = doc.pagePointSize(0)
        image = doc.render(0, QSize(round(size.width() * 2), round(size.height() * 2)))
        path = self.out / f"{name}.png"
        image.save(str(path))
        self.made.append(path)
        print(path, flush=True)

    def chatgpt(self, scratch: Path) -> None:
        """No artwork yet: create it in ChatGPT (copy or preview the prompt) or upload a picture."""
        from tools.sample_art import cover_art
        self.rendered(lambda: self.ws.after_change(self.ws.session.remove_slot("cover")), 1200)
        self.shot("11-no-artwork-two-ways-to-supply-it")
        self.ws.show_artwork_prompt()
        dialog = self.ws.prompt_dialog
        dialog.resize(820, 780)
        dialog.move(self.window.mapToGlobal(self.window.rect().center()) - dialog.rect().center())
        wait(ms=900)
        path = self.out / "12-prompt-preview.png"
        base = self.window.grab()
        from PySide6.QtCore import QPoint
        from PySide6.QtGui import QPainter
        painter = QPainter(base)
        painter.drawPixmap(dialog.mapToGlobal(QPoint(0, 0)) - self.window.mapToGlobal(QPoint(0, 0)), dialog.grab())
        painter.end()
        base.save(str(path))
        self.made.append(path)
        print(path, flush=True)
        dialog.close()
        self.js("document.querySelector(\"[data-act='prompt-copy']\").click()")
        wait(ms=900)
        self.shot("13-prompt-copied-next-steps")
        art = cover_art(scratch / "from-chatgpt.png", "dawn")
        self.rendered(lambda: self.ws.browse_slot("cover", path=str(art)), 1400)
        self.shot("14-artwork-uploaded-and-composed", show_tools=True)

    def run(self, scratch: Path) -> list[Path]:
        from tools.sample_art import cover_art
        self.window.open_issue(DRAFT)
        wait(lambda: self.ws.page_count > 0)
        self.ws.zoom.setCurrentText("Fit page")
        wait(ms=1200)
        if os.environ.get("ONLY_CHATGPT"):
            self.chatgpt(scratch)
            self.window.close()
            return self.made
        self.shot("01-cover-in-the-editor")
        self.shot("02-cover-editing-tools", show_tools=True)
        # replace the artwork with another picture, then move it
        new_art = cover_art(scratch / "replacement.png", "evening")
        self.rendered(lambda: self.ws.browse_slot("cover", path=str(new_art)), 1400)
        self.shot("03-artwork-replaced", show_tools=True)
        self.rendered(lambda: self.ws.after_change(self.ws.session.set_crop(CoverCrop(1.6, 0.8, -0.6))), 1200)
        self.shot("04-artwork-zoomed-and-repositioned", show_tools=True)
        self.rendered(lambda: self.ws.after_change(self.ws.session.set_crop(CoverCrop())), 900)
        self.pdf_shot("05-exported-pdf-cover")
        # longer than the reference: title, addresses and contact numbers
        profile = self.studio.profile()
        original = {k: dict(v) if isinstance(v, dict) else v for k, v in profile.items()}
        profile["identity"]["publication_title"] = "The Quarterly Newsletter of St. Example and All Saints"
        profile["contacts"]["church_address"] = ("Flat 1204, Tower B, Example Gardens Residential Complex, Sample "
                                                 "Outer Ring Road, Behind the Sample Metro Station, Sampletown 000001")
        profile["contacts"]["parsonage_address"] = ("The Parsonage, 18th Cross, Example Layout 3rd Stage, Near Sample "
                                                    "Public School, Sampletown 000002")
        profile["contacts"]["phone_numbers"] = [f"+91 00000 {n:05d}" for n in range(1, 7)]
        profile["contacts"]["website"] = "www.example-parish-church-of-sampletown.org"
        self.studio.save_profile(profile)
        self.rendered(pause=1400)
        self.shot("06-longer-information-in-the-editor")
        self.pdf_shot("07-longer-information-pdf")
        # missing seal: shown in place in the editor, never invented
        profile["identity"]["church_seal_asset"] = ""
        profile["identity"]["publication_title"] = original["identity"]["publication_title"]
        profile["contacts"] = original["contacts"]
        self.studio.save_profile(profile)
        self.rendered(pause=1200)
        self.shot("08-missing-seal-in-the-editor")
        profile["identity"] = original["identity"]
        self.studio.save_profile(profile)
        # bright artwork: the legibility warning (the image is never changed)
        from PIL import Image, ImageDraw
        bright = scratch / "bright.png"
        im = Image.new("RGB", (1300, 1838), (226, 220, 204))
        d = ImageDraw.Draw(im)
        for y in range(0, 1838, 6):
            d.line([(0, y), (1300, y)], fill=(236 - y // 60, 230 - y // 70, 214 - y // 80))
        im.save(bright)
        self.rendered(lambda: self.ws.browse_slot("cover", path=str(bright)), 1400)
        self.shot("09-legibility-warning-for-bright-artwork", show_tools=True)
        self.rendered(lambda: self.js("(function(){var c=document.querySelector('#ed-overlay'); c.checked=true;"
                                      "c.dispatchEvent(new Event('change',{bubbles:true})); return 1;})()"), 1400)
        self.shot("10-subtle-readability-overlay", show_tools=True)
        self.chatgpt(scratch)
        self.window.close()
        return self.made


def main(out: Path) -> list[Path]:
    from tools.sample_library import build
    data = Path(tempfile.mkdtemp(prefix="cover-shots-"))
    build(data)
    return Shots(out, data).run(data)


if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "cover-screenshots"))
