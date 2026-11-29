"""Step-by-step screenshots of every user flow, with a fictional parish.

    QT_QPA_PLATFORM=offscreen python tools/flow_screenshots.py OUTPUT_FOLDER [WORK_FOLDER]

Writes one folder per flow (01-first-run … 06-settings) at 1440 × 900. Every step
goes through the application's own handlers. Dialogs, menus and file pickers that
would wait for a person are shown, captured on top of the window as they appear on
screen, and answered by the script (a chosen file, OK or Cancel). All data is
synthetic: a fresh store for the first-run flows, and the sample library from
tools/sample_library.py for the rest. Nothing is read from or written to real
parish data.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.ui.main_window import MainWindow  # noqa: E402  (imports QtWebEngine before the application)
from PySide6.QtCore import QEventLoop, QPoint, QPointF, QRect, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QColor, QPainter, QPixmap  # noqa: E402
from PySide6.QtWidgets import (QApplication, QDialog, QFileDialog, QInputDialog, QMenu,  # noqa: E402
                               QMessageBox, QWidget)

from app.services.studio import Studio  # noqa: E402

SIZE = (1440, 900)
DRAFT = "2027-Q4"


def wait(condition=lambda: False, ms: int = 30000) -> bool:
    waited = 0
    while not condition() and waited < ms:
        loop = QEventLoop()
        QTimer.singleShot(50, loop.quit)
        loop.exec()
        waited += 50
    return condition()


class Flows:
    """Captures the window, with any dialog or menu composited where it sits on screen."""

    def __init__(self, out: Path):
        self.out = out
        self.made: list[Path] = []
        self.folder = out
        self.step = 0
        self.window: MainWindow | None = None
        self.answers: list = []  # queued answers for dialogs the handlers open
        self.notice_shot = ""  # capture the next warning box under this name
        self._patch()

    # ------------------------------------------------------------------ output
    def flow(self, name: str) -> None:
        self.folder = self.out / name
        self.folder.mkdir(parents=True, exist_ok=True)
        self.step = 0

    def shot(self, name: str, *overlays: QWidget) -> None:
        wait(ms=400)
        base = self.window.grab()
        if overlays:
            painter = QPainter(base)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            origin = self.window.mapToGlobal(QPoint(0, 0))
            for w in overlays:
                if w is None or not w.isVisible():
                    continue
                pix = w.grab()
                pos = w.mapToGlobal(QPoint(0, 0)) - origin
                rect = QRect(pos, pix.size() / pix.devicePixelRatio())
                painter.setPen(Qt.PenStyle.NoPen)
                for i in range(12, 0, -1):  # a soft drop shadow, as a window manager would draw
                    painter.setBrush(QColor(29, 26, 35, 4))
                    painter.drawRoundedRect(rect.adjusted(-i, -i + 4, i, i + 6), 10 + i, 10 + i)
                painter.drawPixmap(rect.topLeft(), pix)
            painter.end()
        self.step += 1
        path = self.folder / f"{self.step:02d}-{name}.png"
        base.save(str(path))
        self.made.append(path)
        print("  ", path.relative_to(self.out), flush=True)

    def place(self, dialog: QWidget) -> None:
        """Centre a dialog over the window (what the window manager does)."""
        dialog.adjustSize()
        size = dialog.size()
        if isinstance(dialog, QDialog) and dialog.layout() is None:
            size = dialog.sizeHint()
        size = size.boundedTo(self.window.size() - type(size)(60, 60))
        dialog.resize(size)
        top_left = self.window.mapToGlobal(QPoint(0, 0)) + QPoint((self.window.width() - size.width()) // 2,
                                                                     (self.window.height() - size.height()) // 2)
        dialog.move(top_left)

    # ------------------------------------------------------------------ dialogs that would wait for a person
    def _patch(self) -> None:
        flows = self

        def dialog_exec(dialog):
            """Show the dialog, let the script capture or drive it, then answer."""
            answer = flows.answers.pop(0) if flows.answers else ("cancel", None)
            kind, action = answer
            if not isinstance(dialog, (QMessageBox,)) and dialog.parent() is not None and dialog.width() < SIZE[0]:
                flows.place(dialog)
            dialog.show()
            wait(ms=500)
            if action:
                action(dialog)
            if kind == "accept":
                dialog.done(QDialog.DialogCode.Accepted)
                return QDialog.DialogCode.Accepted
            if isinstance(kind, QWidget):  # a QMessageBox button to "click"
                dialog._clicked = kind
                dialog.hide()
                return 0
            dialog.done(QDialog.DialogCode.Rejected)
            return QDialog.DialogCode.Rejected

        QDialog.exec = dialog_exec

        def box_exec(box):
            answer = flows.answers.pop(0) if flows.answers else ("cancel", None)
            kind, action = answer
            box.show()
            flows.place(box)
            wait(ms=400)
            if action:
                action(box)
            box._clicked_button = None
            if kind == "accept":
                buttons = [b for b in box.buttons()
                           if box.buttonRole(b) in (QMessageBox.ButtonRole.AcceptRole,
                                                    QMessageBox.ButtonRole.DestructiveRole,
                                                    QMessageBox.ButtonRole.YesRole)]
                box._clicked_button = buttons[0] if buttons else None
            box.hide()
            return 0

        QMessageBox.exec = box_exec
        QMessageBox.clickedButton = lambda box: getattr(box, "_clicked_button", None)
        def notice(kind):
            def answer(parent, title, text, *_a, **_k):
                print(f"   [{kind}] {title}: {text}", flush=True)
                if flows.notice_shot:  # show it as it would appear, and capture it
                    box = QMessageBox(QMessageBox.Icon.Warning if kind in ("warning", "critical")
                                      else QMessageBox.Icon.Information, title, text,
                                      QMessageBox.StandardButton.Ok, parent)
                    box.show()
                    flows.place(box)
                    wait(ms=400)
                    flows.shot(flows.notice_shot, box)
                    flows.notice_shot = ""
                    box.close()
                return QMessageBox.StandardButton.Ok if kind != "question" else QMessageBox.StandardButton.No
            return staticmethod(answer)

        for kind in ("information", "warning", "critical", "question"):
            setattr(QMessageBox, kind, notice(kind))

        def menu_exec(menu, pos=None, *_):
            answer = flows.answers.pop(0) if flows.answers else ("close", None)
            kind, action = answer
            menu.popup(pos if isinstance(pos, QPoint) else QPoint(400, 300))
            wait(ms=400)
            if action:
                action(menu)
            chosen = None
            if isinstance(kind, str) and kind.startswith("choose:"):
                label = kind.split(":", 1)[1]
                chosen = next((a for a in menu.actions() if a.text() == label), None)
            menu.close()
            if chosen:
                chosen.trigger()
            return chosen

        QMenu.exec = menu_exec

        class ScriptedMenu(QMenu):  # assigning QMenu.exec does not reach every call; a subclass always does
            def exec(self, *args):
                return menu_exec(self, *args)

        from app.ui import library as library_module, workspace as workspace_module
        workspace_module.QMenu = ScriptedMenu
        library_module.QMenu = ScriptedMenu

        class ScriptedBox(QMessageBox):
            def exec(self):
                return box_exec(self)

            def clickedButton(self):
                return getattr(self, "_clicked_button", None)

        library_module.QMessageBox = ScriptedBox

        def get_open(*_a, **_k):
            path = flows.answers.pop(0)[1] if flows.answers else ""
            return str(path), ""

        QFileDialog.getOpenFileName = staticmethod(get_open)
        QFileDialog.getSaveFileName = staticmethod(get_open)

        def get_int(parent, title, label, value, lo=0, hi=999, *_a, **_k):
            kind, extra = flows.answers.pop(0) if flows.answers else ("cancel", None)
            dialog = QInputDialog(parent)
            dialog.setWindowTitle(title)
            dialog.setLabelText(label)
            dialog.setInputMode(QInputDialog.InputMode.IntInput)
            dialog.setIntRange(lo, hi)
            dialog.setIntValue(value)
            flows.place(dialog)
            dialog.show()
            wait(ms=400)
            if extra:
                extra(dialog)
            result = dialog.intValue()
            dialog.close()
            return result, kind == "accept"

        QInputDialog.getInt = staticmethod(get_int)

        def get_item(parent, title, label, items, current=0, editable=False, *_a, **_k):
            kind, extra = flows.answers.pop(0) if flows.answers else ("cancel", None)
            dialog = QInputDialog(parent)
            dialog.setWindowTitle(title)
            dialog.setLabelText(label)
            dialog.setComboBoxItems(list(items))
            dialog.setComboBoxEditable(editable)
            flows.place(dialog)
            dialog.show()
            wait(ms=400)
            if extra:
                extra(dialog)
            result = dialog.textValue()
            dialog.close()
            return result, kind == "accept"

        QInputDialog.getItem = staticmethod(get_item)

    def capture(self, name: str):
        """An action for a queued answer: capture the dialog or menu over the window."""
        return lambda w: self.shot(name, w)

    # ------------------------------------------------------------------ helpers
    def new_window(self, studio: Studio) -> MainWindow:
        if self.window is not None:
            self.window.close()
        self.window = MainWindow(studio)
        self.window.resize(*SIZE)
        self.window.show()
        wait(ms=600)
        return self.window

    @property
    def ws(self):
        return self.window.workspace

    def js(self, code: str):
        box = {}
        self.ws.canvas.page().runJavaScript(code, 0, lambda r: box.setdefault("r", r))
        wait(lambda: "r" in box, 10000)
        return box.get("r")

    def rendered(self, pause: int = 800) -> None:
        self.ws.page_count = 0
        wait(lambda: self.ws.page_count > 0, 30000)
        wait(ms=pause)

    def go(self, section: str) -> None:
        self.ws.canvas.scroll_to(section)
        self.ws.sidebar_follow(section)
        wait(ms=900)

    def scroll_canvas(self, selector: str, offset: int = 120) -> None:
        self.js(f"(function(){{var n=document.querySelector({selector!r}); if(!n) return;"
                f"window.scrollTo(0, window.scrollY + n.getBoundingClientRect().top - {offset});}})()")
        wait(ms=500)

    def open_dialog(self, dialog: QDialog) -> QDialog:
        dialog.resize(*SIZE)
        dialog.move(self.window.mapToGlobal(QPoint(0, 0)))
        dialog.show()
        wait(ms=700)
        return dialog

    def shoot_dialog(self, name: str, dialog: QWidget) -> None:
        """A full-window dialog (Settings, Parish Setup) is captured on its own."""
        wait(ms=400)
        self.step += 1
        path = self.folder / f"{self.step:02d}-{name}.png"
        dialog.grab().save(str(path))
        self.made.append(path)
        print("  ", path.relative_to(self.out), flush=True)

    # ================================================================== flows
    def first_run(self, data: Path) -> Studio:
        """01: a new computer: Parish Setup before the first issue."""
        from app.ui.settings import OnboardingDialog
        from tests.fixtures import synthetic_profile
        self.flow("01-first-run")
        studio = Studio(data)
        w = self.new_window(studio)
        w.show_dashboard()
        wait(ms=900)
        self.shot("library-before-setup")
        dialog = self.open_dialog(OnboardingDialog(studio, w))
        ed = dialog.editor
        self.shoot_dialog("setup-church-identity-empty", dialog)
        ed.fields["identity.church_name"].setText("St. Example Parish Church")
        ed.fields["identity.short_name"].setText("St. Example’s")
        self.shoot_dialog("setup-church-identity-filled", dialog)
        for key, name in (("publication", "setup-publication-identity"), ("contacts", "setup-addresses-and-contacts"),
                          ("office_bearers", "setup-office-bearers"), ("payments", "setup-payment-and-giving"),
                          ("vicar", "setup-vicar-photo-and-signature"), ("template", "setup-template")):
            dialog._go(1) if dialog.steps.current_key() != key else None
            dialog.steps.select(key)
            wait(ms=500)
            if key == "office_bearers":
                ed.tables["office_bearers"].add()
                wait(ms=300)
            self.shoot_dialog(name, dialog)
        dialog.status.setText("")
        dialog.dirty = False
        dialog.close()
        # the rest of the fictional parish (seal, people, giving details) as if entered on those pages
        profile = synthetic_profile(studio.store, data.parent)
        studio.finish_onboarding(profile)
        w.show_dashboard()
        wait(ms=900)
        self.shot("library-ready-for-first-issue")
        return studio

    def new_issue(self, studio: Studio, data: Path) -> None:
        """02: a new quarter: create the issue, bring in the workbook, add the cover, see what is left."""
        from tools.sample_art import cover_art
        self.flow("02-new-issue")
        w = self.window
        self.answers = [("accept", self.capture("new-issue-dialog"))]
        w.start.continue_btn.click()
        wait(lambda: self.ws.page_count > 0, 30000)
        wait(ms=1200)
        self.shot("empty-issue-on-the-pages")
        self.ws.toggle_tray(True)
        wait(ms=700)
        self.shot("sources-tray")
        self.answers = [("file", ROOT / "samples" / "Sample_Quarterly_Workbook.xlsx")]
        self.ws.tray.import_btn.click()
        self.rendered(1200)
        self.shot("workbook-imported")
        self.ws.toggle_tray(False)
        wait(ms=600)
        self.go("cover")
        self.shot("cover-waiting-for-artwork")
        art = cover_art(data.parent / "cover-q.png", "evening")
        self.answers = [("file", art)]
        self.js("document.querySelector(\"[data-act='slot-add'][data-slot='cover']\").click()")
        self.rendered(1400)
        self.go("cover")
        self.js("document.querySelector('.cover-sheet').classList.add('ed-force')")
        self.shot("cover-artwork-placed")
        self.js("document.querySelector('.cover-sheet').classList.remove('ed-force')")
        self.ws.progress_head.toggle.setChecked(True)
        wait(ms=600)
        self.shot("what-is-left")
        self.ws.progress_head.toggle.setChecked(False)
        # A new install approves only Purple, which the seeded 2026-Q4 issue used: the first new issue
        # needs a second approved palette before it can be generated.
        self.answers = []
        self.notice_shot = "generate-needs-a-second-palette"
        self.ws.generate()
        wait(ms=600)
        from app.ui.settings import SettingsDialog
        d = self.open_dialog(SettingsDialog(studio, w, "palettes"))
        d._approve("teal", True)
        wait(ms=600)
        self.shoot_dialog("approve-another-palette", d)
        d.dirty = False
        d.close()
        self.ws.refresh_all()
        wait(ms=800)
        self.ws.generate()
        wait(lambda: getattr(self.ws, "blocker_dialog", None) is not None and self.ws.blocker_dialog.isVisible(), 5000)
        d = getattr(self.ws, "blocker_dialog", None)
        if d is not None:
            self.place(d)
            self.shot("generate-shows-what-blocks-it", d)
            d.close()

    def editing(self) -> None:
        """03: correcting the issue on its pages."""
        self.flow("03-editing-on-the-page")
        w, ws = self.window, self.ws
        w.open_issue(DRAFT)
        wait(lambda: ws.page_count > 0)
        wait(ms=1200)
        self.go("vicar_message")
        self.shot("vicars-message")
        self.js("""(function(){var n=document.querySelector("[data-f='vicar_message/paragraphs/0']");
            n.dispatchEvent(new MouseEvent('mousedown',{bubbles:true})); n.focus();
            var t=n.firstChild, r=document.createRange(); r.setStart(t,0); r.setEnd(t,12);
            var s=getSelection(); s.removeAllRanges(); s.addRange(r); return 1;})()""")
        wait(ms=500)
        self.shot("text-selected-format-bar")
        self.js("document.execCommand('bold')")
        wait(ms=300)
        self.shot("bold-applied")
        self.js("ED.finishEditing()")
        self.rendered()
        self.js("document.querySelector(\"img[data-slot='vicar_photo']\").click()")
        wait(ms=400)
        self.shot("photo-selected-replace-or-remove")
        self.js("document.body.click()")
        self.go("new_members")
        self.scroll_canvas("[data-f='new_members/0/address']", 220)
        self.js("""(function(){var r=document.querySelector("[data-rec='new_members/0']"); if(r){
            r.dispatchEvent(new MouseEvent('mouseover',{bubbles:true}));}
            var n=document.querySelector("[data-f='new_members/0/address']");
            n.dispatchEvent(new MouseEvent('mousedown',{bubbles:true})); n.focus(); return 1;})()""")
        wait(ms=500)
        self.shot("table-cell-and-row-tools")
        self.js("ED.finishEditing()")
        wait(ms=400)
        self.go("lectionary")
        self.scroll_canvas("[data-rec='lectionary/1']", 160)
        self.js("document.querySelector(\"[data-rec='lectionary/1'] tr.svc td\").click()")
        wait(lambda: self.js("!!document.querySelector('#ed-pop')"), 5000)
        wait(ms=400)
        self.shot("record-editor")
        self.js("var p=document.querySelector('#ed-pop'); if(p) p.remove();")
        # leave a subsection out from the contents
        self.go("secretary_desk")
        item = ws._find_item("secretary_desk/obituary")
        rect = ws.sidebar.visualItemRect(item)
        self.answers = [("choose:Leave out of this issue", self.capture("section-menu"))]
        ws._section_menu(rect.center())
        self.rendered(900)
        self.go("secretary_desk")
        self.shot("obituary-left-out")
        # the issue menu: palette and volume
        menu = ws.issue_btn.menu()
        menu.popup(ws.issue_btn.mapToGlobal(QPoint(0, ws.issue_btn.height())))
        wait(ms=500)
        self.shot("issue-menu", menu)
        palette_menu = next((a.menu() for a in menu.actions() if a.menu()), None)
        if palette_menu is not None:
            act = next(a for a in menu.actions() if a.menu() is palette_menu)
            menu.setActiveAction(act)
            palette_menu.popup(menu.mapToGlobal(menu.actionGeometry(act).topRight()))
            wait(ms=500)
            self.shot("palette-choices", menu, palette_menu)
            palette_menu.close()
        menu.close()
        self.answers = [("cancel", self.capture("volume-number"))]
        ws.change_volume()
        ws.undo()
        self.rendered()
        self.shot("undo-restores-the-subsection")

    def generate_and_export(self, export_dir: Path) -> None:
        """04: generate, inspect, export."""
        from app.ui.workspace import ExportDialog
        self.flow("04-generate-and-export")
        ws = self.ws
        for a in ws.studio.content_state(DRAFT).assessments:
            if a.status == "missing":
                ws.session.decide(a.section_id, "omit")
            for sub in a.subsections:
                if sub.status == "missing":
                    ws.session.decide(f"{a.section_id}/{sub.subsection_id}", "omit")
        ws.after_change(None, "Every section is complete or left out.")
        self.rendered(1000)
        self.go("cover")
        self.shot("every-section-ready")
        result = {}
        ws.generate(on_result=lambda r: result.setdefault("r", r))
        wait(lambda: ws.progress.isVisible(), 5000)
        wait(ms=800)
        self.shot("generating")
        wait(lambda: "r" in result, 240000)
        dialog = ExportDialog(ws, result["r"])
        dialog.resize(min(1000, SIZE[0] - 160), SIZE[1] - 80)
        self.place(dialog)
        dialog.resize(min(1000, SIZE[0] - 160), SIZE[1] - 80)
        dialog.move(self.window.mapToGlobal(QPoint((SIZE[0] - dialog.width()) // 2, 40)))
        dialog.show()
        wait(ms=1200)
        self.shot("check-the-pdf", dialog)
        from PySide6.QtPdfWidgets import QPdfView
        dialog.view.setZoomMode(QPdfView.ZoomMode.FitInView)
        dialog.view.pageNavigator().jump(0, QPointF(), 0)
        wait(ms=1000)
        self.shot("check-the-pdf-cover", dialog)
        dialog.export(str(export_dir / "Stephanian_Koinonia_2027_Q4.pdf"))
        wait(ms=600)
        self.shot("exported")
        self.window.show_dashboard()
        wait(ms=1200)
        self.shot("library-after-export")

    def library(self) -> None:
        """05: the collection: browse, share, duplicate, archive, delete."""
        from app.ui.library import ShareDialog
        self.flow("05-library")
        w = self.window
        lib = w.start
        sb = lib.scroll.verticalScrollBar()
        sb.setValue(sb.maximum())
        wait(ms=600)
        self.shot("cover-gallery")
        lib.set_view("list")
        wait(ms=700)
        self.shot("list-view")
        lib.set_view("gallery")
        wait(ms=600)
        lib.set_filter("shared")
        wait(ms=600)
        self.shot("filter-shared")
        lib.set_filter("all")
        lib.search.setText("Vol. 65")
        lib.populate()
        wait(ms=700)
        self.shot("search")
        lib.search.setText("")
        lib.populate()
        wait(ms=500)
        sb.setValue(sb.maximum())
        wait(ms=500)
        card = next(c for c in lib.grid.cards if c.entry.id == "2027-Q2")
        card.enterEvent(None)
        wait(ms=500)
        menu = lib.actions_menu(card.entry, card)
        menu.popup(card.mapToGlobal(QPoint(card.width() - 40, card.height() - 120)))
        wait(ms=500)
        self.shot("issue-actions", menu)
        menu.close()
        card.leaveEvent(None)
        pdf = w.studio.final_pdf("2027-Q2")
        share = ShareDialog(lib, card.entry, pdf)
        self.place(share)
        share.show()
        wait(ms=500)
        self.shot("share-dialog", share)
        share.close()
        self.answers = [("cancel", self.capture("duplicate-as-new-draft"))]
        lib._duplicate(card.entry)
        lib._archive(card.entry, True)
        lib.set_filter("archived")
        wait(ms=700)
        self.shot("archived")
        lib._archive(card.entry, False)
        lib.set_filter("all")
        wait(ms=500)
        self.answers = [("cancel", self.capture("delete-asks-first"))]
        lib._delete(card.entry)
        lib.refresh()

    def settings(self) -> None:
        """06: every page of Settings."""
        from app.ui.settings import SettingsDialog
        self.flow("06-settings")
        d = self.open_dialog(SettingsDialog(self.window.studio, self.window, "church"))
        for key in d.nav.keys:
            if not key:
                continue
            d.nav.select(key)
            wait(ms=500)
            if key == "office_bearers":
                d.editor.tables["office_bearers"].list.setCurrentRow(0)
            self.shoot_dialog(key.replace("_", "-"), d)
        d.nav.select("organisations")
        wait(ms=400)
        d.editor.tables["organisations"].add()
        wait(ms=400)
        self.shoot_dialog("adding-a-record-shows-save-bar", d)
        d.dirty = False
        d.close()


def main(out: Path, work: Path | None = None) -> list[Path]:
    from tools.sample_library import build
    work = work or Path(tempfile.mkdtemp(prefix="flows-"))
    only = os.environ.get("FLOWS", "123456")  # e.g. FLOWS=56 while working on the library and settings
    if out.exists():  # only the flows being made again are replaced
        for child in out.iterdir():
            if child.is_dir() and child.name[:2].isdigit() and child.name[1] in only:
                shutil.rmtree(child)
    flows = Flows(out)
    fresh = work / "fresh"
    if "1" in only or "2" in only:
        if fresh.exists():
            shutil.rmtree(fresh)
        fresh.mkdir(parents=True)
        studio = flows.first_run(fresh / "data")
        if "2" in only:
            flows.new_issue(studio, fresh / "data")
    library = work / "library"
    if library.exists():
        shutil.rmtree(library)  # the flows change the library (an export, an archive); start from the same state
    build(library)
    flows.new_window(Studio(library / "data"))
    if "3" in only:
        flows.editing()
    if "4" in only:
        export_dir = work / "exports"
        export_dir.mkdir(exist_ok=True)
        if not ("3" in only):
            flows.window.open_issue(DRAFT)
            wait(lambda: flows.ws.page_count > 0)
        flows.generate_and_export(export_dir)
    if "5" in only:
        flows.window.show_dashboard()
        flows.library()
    if "6" in only:
        flows.settings()
    flows.window.close()
    return flows.made


if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    for p in main(Path(sys.argv[1] if len(sys.argv) > 1 else "flows"),
                  Path(sys.argv[2]) if len(sys.argv) > 2 else None):
        print(p)
