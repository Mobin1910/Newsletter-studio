"""Screenshots of Newsletter Studio with a fictional parish (for review and documentation).

    QT_QPA_PLATFORM=offscreen python tools/workspace_screenshots.py OUTPUT_FOLDER [SAMPLE_DATA_FOLDER]

Builds (or reuses) the sample library from tools/sample_library.py — real
exported issues, a draft and the historical record — and captures the scenes at
1440 × 900 and 1280 × 800 into OUTPUT_FOLDER/1440x900 and OUTPUT_FOLDER/1280x800.
Interactions go through the application's own handlers.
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
from PySide6.QtCore import QEventLoop, QPointF, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.services.studio import Studio  # noqa: E402

DRAFT = "2027-Q4"
SIZES = ((1440, 900), (1280, 800))


def wait(condition=lambda: False, ms: int = 30000) -> bool:
    waited = 0
    while not condition() and waited < ms:
        loop = QEventLoop()
        QTimer.singleShot(50, loop.quit)
        loop.exec()
        waited += 50
    return condition()


class Shots:
    def __init__(self, studio: Studio, out: Path, size: tuple[int, int]):
        self.studio, self.out, self.size = studio, out, size
        out.mkdir(parents=True, exist_ok=True)
        self.window = MainWindow(studio)
        self.window.resize(*size)
        self.window.show()
        self.ws = self.window.workspace
        self.made: list[Path] = []

    def js(self, code: str):
        box = {}
        self.ws.canvas.page().runJavaScript(code, 0, lambda r: box.setdefault("r", r))
        wait(lambda: "r" in box, 10000)
        return box.get("r")

    def rendered(self, pause: int = 700) -> None:
        self.ws.page_count = 0
        wait(lambda: self.ws.page_count > 0, 30000)
        wait(ms=pause)

    def shot(self, name: str, widget=None) -> None:
        wait(ms=350)
        path = self.out / f"{name}.png"
        (widget or self.window).grab().save(str(path))
        self.made.append(path)

    def scroll_canvas_to(self, selector: str, offset: int = 60) -> None:
        self.js(f"(function(){{var n=document.querySelector({selector!r}); if(!n) return;"
                f"window.scrollTo(0, window.scrollY + n.getBoundingClientRect().top - {offset});}})()")
        wait(ms=500)

    # ------------------------------------------------------------------ scenes
    def library(self) -> None:
        w = self.window
        w.show_dashboard()
        wait(ms=1200)
        self.shot("01-home-library")
        w.start.scroll.verticalScrollBar().setValue(w.start.scroll.verticalScrollBar().maximum())
        wait(ms=500)
        card = w.start.grid.cards[1]
        card.enterEvent(None)
        wait(ms=500)
        self.shot("02-cover-gallery")
        card.leaveEvent(None)
        w.start.set_filter("exported")
        w.start.search.setText("2027")
        w.start.populate()
        w.start.scroll.verticalScrollBar().setValue(w.start.scroll.verticalScrollBar().maximum())
        wait(ms=800)
        self.shot("03-library-filters")
        w.start.search.setText("")
        w.start.set_filter("all")

    def workspace(self) -> None:
        w, ws = self.window, self.ws
        w.open_issue(DRAFT)
        wait(lambda: ws.page_count > 0)
        wait(ms=1200)
        ws.canvas.scroll_to("vicar_message")
        ws.sidebar_follow("vicar_message")
        wait(ms=900)
        self.shot("04-workspace-100")
        ws.zoom.setCurrentText("Fit page")
        wait(ms=900)
        ws.canvas.scroll_to("lectionary")
        wait(ms=900)
        self.shot("05-workspace-fit-page")
        ws.zoom.setCurrentText("100%")
        wait(ms=700)
        # navigation: progress expanded and a section collapsed; then the contents hidden
        ws.progress_head.toggle.setChecked(True)
        ws._find_item("secretary_desk").setExpanded(False)
        ws.canvas.scroll_to("lectionary")
        ws.sidebar_follow("lectionary")
        wait(ms=900)
        self.shot("06a-navigation-expanded")
        ws.progress_head.toggle.setChecked(False)
        ws._find_item("secretary_desk").setExpanded(True)
        ws.toggle_sidebar(False)
        wait(ms=900)
        self.shot("06b-navigation-collapsed")
        ws.toggle_sidebar(True)
        wait(ms=700)
        # rich text: select two words in the Vicar's Message
        ws.canvas.scroll_to("vicar_message")
        ws.sidebar_follow("vicar_message")
        wait(ms=900)
        self.js("""(function(){var n=document.querySelector("[data-f='vicar_message/paragraphs/0']");
            n.dispatchEvent(new MouseEvent('mousedown',{bubbles:true})); n.focus();
            var t=n.firstChild, r=document.createRange(); r.setStart(t,0); r.setEnd(t,12);
            var s=getSelection(); s.removeAllRanges(); s.addRange(r); return 1;})()""")
        wait(ms=500)
        self.shot("07-rich-text-toolbar")
        self.js("ED.finishEditing()")
        self.rendered()
        # inline cover upload: remove the artwork (undone afterwards) to show the empty cover slot
        ws.session.remove_slot("cover")
        ws.after_change(None, "Cover artwork removed for the screenshot.")
        self.rendered(900)
        ws.canvas.scroll_to("cover")
        ws.sidebar_follow("cover")
        wait(ms=900)
        self.shot("08-inline-cover-upload")
        ws.undo()
        self.rendered(900)
        # image replacement and crop: cover tools, then a selected image with its actions
        ws.canvas.scroll_to("cover")
        wait(ms=700)
        self.js("document.querySelector('.cover-sheet').classList.add('ed-force')")
        self.js("document.querySelector(\"img[data-slot='seal']\").click()")
        wait(ms=400)
        self.shot("09-image-replace-and-crop")
        self.js("document.querySelector('.cover-sheet').classList.remove('ed-force')")
        # missing content
        ws.canvas.scroll_to("secretary_desk")
        ws.sidebar_follow("secretary_desk")
        wait(ms=900)
        self.scroll_canvas_to(".ed-ph", 180)
        self.shot("10-missing-content")

    def settings(self) -> None:
        from app.ui.settings import OnboardingDialog, SettingsDialog
        for name, key, row in (("11-settings-office-bearers", "office_bearers", 1),
                               ("12-settings-parish-identity", "church", None),
                               ("13-settings-publication-design", "template", None),
                               ("13b-settings-colour-palettes", "palettes", None)):
            d = SettingsDialog(self.studio, self.window, key)
            d.resize(*self.size)
            d.show()
            wait(ms=600)
            if row is not None:
                d.editor.tables["office_bearers"].list.setCurrentRow(row)
                wait(ms=400)
            self.shot(name, d)
            d.dirty = False
            d.close()
        o = OnboardingDialog(Studio(Path(tempfile.mkdtemp(prefix="onboarding-")) / "data"), self.window)
        o.resize(*self.size)
        o.show()
        wait(ms=600)
        self.shot("14-onboarding", o)
        o.close()

    def generated_pdf(self) -> None:
        from app.ui.workspace import ExportDialog
        for a in self.studio.content_state(DRAFT).assessments:
            if a.status == "missing":
                self.ws.session.decide(a.section_id, "omit")
            for sub in a.subsections:
                if sub.status == "missing":
                    self.ws.session.decide(f"{a.section_id}/{sub.subsection_id}", "omit")
        result = {}
        self.ws.generate(on_result=lambda r: result.setdefault("r", r))
        wait(lambda: "r" in result, 240000)
        dialog = ExportDialog(self.ws, result["r"])
        dialog.resize(min(960, self.size[0] - 200), self.size[1] - 60)
        dialog.show()
        wait(ms=800)
        from PySide6.QtPdfWidgets import QPdfView
        dialog.view.setZoomMode(QPdfView.ZoomMode.FitInView)
        dialog.view.pageNavigator().jump(5, QPointF(), 0)
        wait(ms=1200)
        self.shot("15-generated-pdf", dialog)
        dialog.close()
        while self.ws.session.can_undo:  # put the decisions back
            self.ws.session.undo()


def main(out: Path, data: Path | None = None) -> list[Path]:
    data = data or Path(tempfile.mkdtemp(prefix="sample-library-"))
    if not (data / "data").exists():
        from tools.sample_library import build
        build(data)
    made = []
    for size in SIZES:
        studio = Studio(data / "data")
        shots = Shots(studio, out / f"{size[0]}x{size[1]}", size)
        shots.library()
        shots.workspace()
        shots.settings()
        shots.generated_pdf()
        shots.window.close()
        made += shots.made
    return made


if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    for p in main(Path(sys.argv[1] if len(sys.argv) > 1 else "screenshots"),
                  Path(sys.argv[2]) if len(sys.argv) > 2 else None):
        print(p)
