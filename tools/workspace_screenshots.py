"""Screenshots of the document workspace with synthetic data (for review and documentation).

    QT_QPA_PLATFORM=offscreen python tools/workspace_screenshots.py OUTPUT_FOLDER

Every image uses the fictional parish from tests/fixtures.py. Interactions are
driven the way a user's would be: through the page's own event handlers.
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.ui.main_window import MainWindow  # noqa: E402  (imports QtWebEngine before the application)
from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.paths import resource_root  # noqa: E402
from app.services.studio import Studio  # noqa: E402
from tests.fixtures import make_artwork, synthetic_profile  # noqa: E402

ISSUE = "2027-Q1"


def wait(condition=lambda: False, ms: int = 30000) -> bool:
    waited = 0
    while not condition() and waited < ms:
        loop = QEventLoop()
        QTimer.singleShot(50, loop.quit)
        loop.exec()
        waited += 50
    return condition()


class Driver:
    def __init__(self, window):
        self.window = window
        self.ws = window.workspace

    def js(self, code: str):
        box = {}
        self.ws.canvas.page().runJavaScript(code, 0, lambda r: box.setdefault("r", r))
        wait(lambda: "r" in box, 10000)
        return box.get("r")

    def rendered(self, pause: int = 600) -> None:
        before = self.ws.canvas.bridge.page_count
        self.ws.page_count = 0
        wait(lambda: self.ws.page_count > 0, 30000)
        wait(ms=pause)
        del before

    def hover(self, selector: str) -> None:
        self.js(f"(function(){{var n=document.querySelector({selector!r}); if(!n) return false;"
                "n.dispatchEvent(new MouseEvent('mouseover',{bubbles:true})); return true;})()")

    def scroll_to(self, selector: str, offset: int = 40) -> None:
        self.js(f"(function(){{var n=document.querySelector({selector!r}); if(!n) return;"
                f"window.scrollTo(0, window.scrollY + n.getBoundingClientRect().top - {offset});}})()")
        wait(ms=400)

    def shot(self, path: Path, widget=None) -> Path:
        wait(ms=300)
        (widget or self.window).grab().save(str(path))
        return path


def build(folder: Path) -> tuple[Studio, MainWindow, Driver]:
    data = folder / "data"
    if data.exists():
        shutil.rmtree(data)
    studio = Studio(data)
    profile = synthetic_profile(studio.store, folder)
    studio.finish_onboarding(profile)
    studio.set_palette_approval("teal", True)
    studio.create_issue(2027, 1, 64)
    studio.add_workbook(ISSUE, resource_root() / "samples" / "Sample_Quarterly_Workbook.xlsx")
    window = MainWindow(studio)
    window.resize(1440, 920)
    window.show()
    window.open_issue(ISSUE)
    driver = Driver(window)
    wait(lambda: window.workspace.page_count > 0)
    wait(ms=800)
    return studio, window, driver


def main(out: Path) -> list[Path]:
    import tempfile
    out.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="workspace-shots-"))  # synthetic data, never inside the output folder
    studio, window, d = build(work)
    ws = d.ws
    shots = []

    # 0. start page and settings (secondary windows)
    window.show_dashboard()
    wait(ms=500)
    shots.append(d.shot(out / "00a-start-page.png"))
    from app.ui.settings import SettingsDialog
    settings = SettingsDialog(studio, window, "Parish details:office_bearers")
    settings.resize(1120, 760)
    settings.show()
    wait(ms=600)
    shots.append(d.shot(out / "00b-settings.png", settings))
    settings.close()
    window.open_issue(ISSUE)
    wait(lambda: ws.page_count > 0)
    wait(ms=600)

    # 2a. cover, empty slot
    shots.append(d.shot(out / "02a-cover-empty-slot.png"))
    # 2b. cover with artwork, position/zoom tools showing
    ws.browse_slot("cover", path=str(make_artwork(work / "cover-art.png")))
    d.rendered()
    d.js("document.querySelector('.cover-sheet').classList.add('ed-force')")
    shots.append(d.shot(out / "02b-cover-artwork-position-zoom.png"))

    # 1. full workspace at the Vicar's Message
    ws.sidebar_follow("vicar_message")
    ws.canvas.scroll_to("vicar_message")
    wait(ms=900)
    shots.append(d.shot(out / "01-workspace.png"))

    # 5. empty upload slot (Vicar's photo chip) and populated slot (payment QR with its tools)
    d.js("document.querySelector(\".sec[data-section='vicar_message']\").classList.add('ed-force')")
    d.scroll_to(".sec[data-section='vicar_message']", 120)
    shots.append(d.shot(out / "05a-upload-slot-empty.png"))
    ws.browse_slot("vicar_photo", path=str(make_artwork(work / "vicar.png", (150, 170))))
    d.rendered()
    d.scroll_to("img[data-slot='vicar_photo']", 160)
    d.hover("img[data-slot='vicar_photo']")
    shots.append(d.shot(out / "05b-upload-slot-filled-with-warning.png"))
    d.scroll_to("img[data-slot='payment_qr']", 200)
    d.hover("img[data-slot='payment_qr']")
    shots.append(d.shot(out / "05c-upload-slot-filled-qr.png"))

    # 3. Vicar rich text editing (format bar, a word made bold)
    d.scroll_to("[data-f='vicar_message/paragraphs/0']", 160)
    d.js("""(function(){var n=document.querySelector("[data-f='vicar_message/paragraphs/0']");
        n.dispatchEvent(new MouseEvent('mousedown',{bubbles:true})); n.focus();
        var t=n.firstChild, r=document.createRange(); r.setStart(t,0); r.setEnd(t, Math.min(t.length, 12));
        var s=window.getSelection(); s.removeAllRanges(); s.addRange(r); document.execCommand('bold');})()""")
    shots.append(d.shot(out / "03-vicar-rich-text-editing.png"))
    d.js("ED.finishEditing()")
    d.rendered()

    # 4. a table being edited: a cell in place and the row tools; then the record editor
    d.scroll_to("[data-f='new_members/0/address']", 200)
    d.hover("[data-rec='new_members/0']")
    d.js("""(function(){var n=document.querySelector("[data-f='new_members/0/address']");
        n.dispatchEvent(new MouseEvent('mousedown',{bubbles:true})); n.focus();})()""")
    shots.append(d.shot(out / "04a-table-cell-editing.png"))
    d.js("ED.finishEditing()")
    wait(ms=300)
    d.scroll_to("[data-rec='lectionary/1']", 160)
    d.js("document.querySelector(\"[data-rec='lectionary/1'] tr.svc td\").click()")
    wait(lambda: d.js("!!document.querySelector('#ed-pop')"), 5000)
    shots.append(d.shot(out / "04b-table-record-editor.png"))
    d.js("document.querySelector('#ed-pop').remove()")

    # 6. a section that still needs information (subsection placeholder and a missing section)
    d.scroll_to(".ed-ph", 120)
    shots.append(d.shot(out / "06-missing-content.png"))

    # 7. long newsletter, several pages visible
    for key in ("fellowships", "secretary_desk/holy_matrimony", "secretary_desk/obituary"):
        ws.session.decide(key, "omit")
    lect = ws.session.section_content("lectionary")
    studio.save_section_content(ISSUE, "lectionary", [dict(lect[i % len(lect)], date=str(1 + i % 28),
                                                           month=["January", "February", "March"][i // 10])
                                                      for i in range(30)])
    ws.zoom.setCurrentText("50%")
    ws.after_change(None, "Long issue")
    d.rendered(900)
    d.scroll_to(".body-sheet[data-page='8']", 20)
    shots.append(d.shot(out / "07-long-newsletter.png"))
    ws.zoom.setCurrentText("100%")

    # 8. the generated PDF
    result = {}
    ws.generate(on_result=lambda r: result.setdefault("r", r))
    wait(lambda: "r" in result, 240000)
    from app.ui.workspace import ExportDialog
    dialog = ExportDialog(ws, result["r"])
    dialog.resize(900, 1000)
    dialog.show()
    wait(ms=800)
    from PySide6.QtCore import QPointF
    from PySide6.QtPdfWidgets import QPdfView
    dialog.view.setZoomMode(QPdfView.ZoomMode.FitInView)
    dialog.view.pageNavigator().jump(5, QPointF(), 0)
    wait(ms=1200)
    shots.append(d.shot(out / "08-generated-pdf.png", dialog))
    dialog.close()
    window.close()
    shutil.rmtree(work, ignore_errors=True)
    return shots


if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    for p in main(Path(sys.argv[1] if len(sys.argv) > 1 else "screenshots")):
        print(p)
