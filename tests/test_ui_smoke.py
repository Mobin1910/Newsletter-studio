"""The document workspace, driven headlessly (offscreen Qt) with synthetic data.

Interactions go through the canvas page's own event handlers (mouse events,
keyboard input, drag and drop), the same code paths a user's input takes.
"""
import base64
import http.server
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.ui.main_window import MainWindow  # noqa: E402  (imports QtWebEngine before the application exists)
from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import pypdf  # noqa: E402

from app.core import richtext  # noqa: E402
from app.paths import resource_root  # noqa: E402
from app.services.studio import Studio  # noqa: E402
from app.ui.settings import OnboardingDialog  # noqa: E402
from tests.fixtures import make_artwork, make_qr_like, synthetic_profile  # noqa: E402

APP = QApplication.instance() or QApplication([])
SAMPLE = resource_root() / "samples" / "Sample_Quarterly_Workbook.xlsx"
ISSUE = "2027-Q1"


def wait_until(condition, timeout_ms=60000):
    waited = 0
    while not condition() and waited < timeout_ms:
        loop = QEventLoop()
        QTimer.singleShot(50, loop.quit)
        loop.exec()
        waited += 50
    return condition()


class WorkspaceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.studio = Studio(cls.dir / "data")
        cls.studio.finish_onboarding(synthetic_profile(cls.studio.store, cls.dir))
        cls.studio.set_palette_approval("teal", True)
        cls.studio.create_issue(2027, 1, 64)
        cls.window = MainWindow(cls.studio)
        cls.window.resize(1400, 900)
        cls.window.show()
        cls.window.show_dashboard()
        cls.window.open_issue(ISSUE)
        cls.ws = cls.window.workspace
        assert wait_until(lambda: cls.ws.page_count > 0), "canvas did not render"

    @classmethod
    def tearDownClass(cls):
        cls.window.close()
        cls.tmp.cleanup()

    # ------------------------------------------------------------------ helpers
    def js(self, code):
        box = {}
        self.ws.canvas.page().runJavaScript(code, 0, lambda r: box.setdefault("r", r))
        self.assertTrue(wait_until(lambda: "r" in box, 10000), code)
        return box["r"]

    def rerender(self, action):
        self.ws.page_count = 0
        action()
        self.assertTrue(wait_until(lambda: self.ws.page_count > 0), "canvas did not re-render")
        wait_until(lambda: False, 150)

    def content(self, section):
        return self.studio.content_state(ISSUE).content[section]

    def type_into(self, path, text, kind_js="innerText"):
        """Click a field, replace its text by typing, and leave it (commit)."""
        self.assertTrue(self.js(f"""(function(){{var n=document.querySelector("[data-f='{path}']");
            if(!n) return false; n.dispatchEvent(new MouseEvent('mousedown',{{bubbles:true}})); n.focus();
            document.execCommand('selectAll'); document.execCommand('insertText', false, {json.dumps(text)});
            return true;}})()"""))

        def commit():
            self.js("ED.finishEditing()")
        self.rerender(commit)

    # ------------------------------------------------------------------ tests (run in name order)
    def test_01_empty_issue_shows_catalogue_sidebar_and_placeholders(self):
        tops = [self.ws.sidebar.topLevelItem(i) for i in range(self.ws.sidebar.topLevelItemCount())]
        items = [t.text(0) for t in tops if t.data(0, 256)]
        self.assertEqual([t.text(0) for t in tops if not t.data(0, 256)], ["This issue", "Parish profile"])
        catalog = [c["title"] for c in sorted(self.studio.catalog, key=lambda c: c["order"])]
        self.assertEqual(items, ["Cover"] + catalog)  # read from the real catalogue, publication order
        self.assertEqual(self.ws.statuses["cover"].label, "Needs information")
        self.assertEqual(self.ws.statuses["lectionary"].label, "Needs information")
        self.assertTrue(self.js("!!document.querySelector(\".ed-ph[data-section='lectionary']\")"))
        self.assertTrue(self.js("!!document.querySelector('.ed-cover-drop')"))
        # the cover is in view and needs artwork; elsewhere the note explains the provisional layout
        self.assertIn("needs attention", self.ws.notice.text())
        self.ws.sidebar_follow("contact_details")
        self.assertIn("provisional", self.ws.notice.text())
        self.ws.sidebar_follow("cover")
        import re as _re
        self.assertRegex(_re.sub(r"<[^>]+>", "", self.ws.progress_title.text()), r"^\d+ of \d+ sections ready  ·  \d+ to do$")
        self.assertTrue(self.ws.next_btn.text().startswith("Next: "))

    def test_01b_cover_offers_chatgpt_prompt_and_upload(self):
        """No artwork yet: create it with ChatGPT (copy or preview the bundled prompt) or upload a picture."""
        from app.ui.artwork_prompt import PROMPT_FILE
        self.assertTrue(self.js("!!document.querySelector('.cover-sheet .ed-choice-prompt')"))
        self.assertTrue(self.js("!!document.querySelector(\".cover-sheet .ed-cover-drop [data-act='slot-add']\")"))
        texts = self.js("document.querySelector('.cover-sheet .ed-cover-choice').innerText")
        for expected in ("Create your cover artwork", "Copy ChatGPT prompt", "Preview prompt", "Upload artwork",
                         "Image generation availability depends on your ChatGPT account"):
            self.assertIn(expected, texts)
        APP.clipboard().setText("")
        self.js("document.querySelector(\"[data-act='prompt-copy']\").click(); 1")
        self.assertTrue(wait_until(lambda: APP.clipboard().text() != "", 5000))
        self.assertEqual(APP.clipboard().text(), PROMPT_FILE.read_text(encoding="utf-8"))
        self.assertTrue(wait_until(lambda: self.js("!!document.querySelector('.ed-choice-prompt .ed-steps')"), 5000))
        steps = self.js("document.querySelector('.ed-choice-prompt').innerText")
        for step in ("Open ChatGPT.", "Save the generated image.", "Return to Newsletter Studio and upload it."):
            self.assertIn(step, steps)
        self.assertIn("Prompt copied", self.ws.message.text())
        self.js("document.querySelector(\"[data-act='prompt-preview']\").click(); 1")
        self.assertTrue(wait_until(lambda: getattr(self.ws, "prompt_dialog", None) is not None
                                   and self.ws.prompt_dialog.isVisible(), 5000))
        self.assertEqual(self.ws.prompt_dialog.text, PROMPT_FILE.read_text(encoding="utf-8"))
        self.ws.prompt_dialog.close()

    def test_02_import_workbook_through_the_tray(self):
        # click the tray's own button (a regression: clicked(bool) once arrived as the path and nothing happened)
        from unittest import mock
        from app.ui import workspace as ws_module
        self.ws.toggle_tray(True)
        with mock.patch.object(ws_module.QFileDialog, "getOpenFileName", return_value=(str(SAMPLE), "")):
            self.rerender(lambda: self.ws.tray.import_btn.click())
        self.assertTrue(self.ws.tray.isVisible())
        self.assertEqual("Sources  1", self.ws.sources_btn.text())
        self.assertEqual(self.ws.statuses["lectionary"].label, "Ready")
        self.assertEqual(self.ws.statuses["secretary_desk"].label, "Partially complete")
        self.ws.sidebar_follow("lectionary")
        self.assertTrue(any(w.property("feeds") == "true" for w in self.ws.tray.findChildren(type(self.ws.tray))
                            if w.objectName() == "source") or self.ws.tray.focus_section == "lectionary")

    def test_03_cover_upload_by_drag_and_drop_and_crop(self):
        art = make_artwork(self.dir / "cover.png")
        data = base64.b64encode(art.read_bytes()).decode()

        def drop():
            self.js(f"""(function(){{var b=atob('{data}'), u=new Uint8Array(b.length);
                for (var i=0;i<b.length;i++) u[i]=b.charCodeAt(i);
                var dt=new DataTransfer(); dt.items.add(new File([u],'cover.png',{{type:'image/png'}}));
                var t=document.querySelector('.ed-cover-drop');
                t.dispatchEvent(new DragEvent('dragover',{{bubbles:true,cancelable:true,dataTransfer:dt}}));
                t.dispatchEvent(new DragEvent('drop',{{bubbles:true,cancelable:true,dataTransfer:dt}})); return true;}})()""")
        self.rerender(drop)
        cover = self.studio.issue(ISSUE)["cover"]
        self.assertTrue(self.studio.store.asset_path(cover["artwork"]).exists())
        self.assertEqual(self.ws.statuses["cover"].label, "Ready")
        self.assertTrue(self.js("!!document.querySelector(\".cover-sheet img.art[data-slot='cover']\")"))
        # zoom slider: input + change commit the crop
        self.rerender(lambda: self.js("""(function(){var z=document.querySelector('#ed-zoom'); z.value=150;
            z.dispatchEvent(new Event('input')); z.dispatchEvent(new Event('change')); return 1;})()"""))
        self.assertAlmostEqual(self.studio.issue(ISSUE)["cover"]["crop"]["scale"], 1.5)

    def test_03b_cover_composition_is_zoom_independent_and_overlay_is_optional(self):
        """The cover keeps its A4 geometry at every screen zoom; the overlay is the administrator's choice."""
        geometry = """JSON.stringify((function(){var s=document.querySelector('.cover-sheet .page').getBoundingClientRect();
            return Array.from(document.querySelectorAll('.cover-sheet .cl, .cover-sheet .seal, .cover-sheet .badge'))
              .map(function(n){var r=n.getBoundingClientRect();
                return [(r.left-s.left)/s.width, (r.top-s.top)/s.height, r.width/s.width];});})())"""
        self.ws.zoom.setCurrentText("100%")
        wait_until(lambda: False, 400)
        at_100 = json.loads(self.js(geometry))
        self.assertGreater(len(at_100), 10)
        for zoom in ("50%", "Fit page", "150%"):
            self.ws.zoom.setCurrentText(zoom)
            wait_until(lambda: False, 400)
            for a, b in zip(at_100, json.loads(self.js(geometry))):
                for u, v in zip(a, b):
                    self.assertAlmostEqual(u, v, delta=0.002, msg=f"cover geometry changed at {zoom}")
        self.ws.zoom.setCurrentText("100%")
        wait_until(lambda: False, 300)
        self.assertFalse(self.js("!!document.querySelector('.cover-sheet .shade')"), "no overlay by default")
        self.rerender(lambda: self.js("""(function(){var c=document.querySelector('#ed-overlay'); c.checked=true;
            c.dispatchEvent(new Event('change',{bubbles:true})); return 1;})()"""))
        self.assertEqual(self.studio.issue(ISSUE)["cover"].get("overlay"), "subtle")
        self.assertTrue(self.js("!!document.querySelector('.cover-sheet .shade')"))
        self.rerender(self.ws.undo)
        self.assertEqual(self.studio.issue(ISSUE)["cover"].get("overlay", "none"), "none")

    def test_04_vicar_rich_text_editing(self):
        # bold the first two words, then commit
        self.js("""(function(){var n=document.querySelector("[data-f='vicar_message/paragraphs/0']");
            n.dispatchEvent(new MouseEvent('mousedown',{bubbles:true})); n.focus();
            var t=n.firstChild, r=document.createRange(); r.setStart(t,0); r.setEnd(t,12);
            var s=getSelection(); s.removeAllRanges(); s.addRange(r);
            document.dispatchEvent(new KeyboardEvent('keydown',{key:'b',ctrlKey:true,bubbles:true,cancelable:true}));
            return 1;})()""")
        self.assertTrue(self.js("!!document.querySelector('#ed-fmt') && getComputedStyle(document.querySelector('#ed-fmt')).display!=='none'"))
        self.rerender(lambda: self.js("ED.finishEditing()"))
        first = self.content("vicar_message")["paragraphs"][0]
        self.assertTrue(first.startswith("<b>Dear friends</b>"), first)
        self.assertTrue(self.js("!!document.querySelector(\"[data-f='vicar_message/paragraphs/0'] b\")"))

    def test_05_malayalam_typed_in_place(self):
        text = "ക്രിസ്തുവിൽ സ്നേഹപൂർവ്വം, ഈ ക്രിസ്മസ് കാലത്ത് നമുക്ക് പ്രാർത്ഥിക്കാം"
        self.type_into("vicar_message/paragraphs/1", text)
        self.assertEqual(richtext.plain_text(self.content("vicar_message")["paragraphs"][1]), text)
        shown = self.js("document.querySelector(\"[data-f='vicar_message/paragraphs/1']\").innerText")
        self.assertEqual(shown.strip(), text)

    def test_06_enter_splits_a_paragraph(self):
        n = len(self.content("vicar_message")["paragraphs"])
        self.js("""(function(){var n=document.querySelector("[data-f='vicar_message/paragraphs/1']");
            n.dispatchEvent(new MouseEvent('mousedown',{bubbles:true})); n.focus();
            var t=n.firstChild, r=document.createRange(); r.setStart(t,12); r.collapse(true);
            var s=getSelection(); s.removeAllRanges(); s.addRange(r); return 1;})()""")
        self.rerender(lambda: self.js("document.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true,cancelable:true}))"))
        self.assertEqual(len(self.content("vicar_message")["paragraphs"]), n + 1)

    def test_07_table_cell_and_rows(self):
        self.type_into("new_members/0/address", "1 Sample Lane\nSampletown 000009")
        self.assertEqual(self.content("new_members")[0]["address"], "1 Sample Lane\nSampletown 000009")
        n = len(self.content("lectionary"))
        # row tools: hover a service, add a row below through the record editor
        self.js("document.querySelector(\"[data-rec='lectionary/0']\").dispatchEvent(new MouseEvent('mouseover',{bubbles:true}))")
        self.js("document.querySelector(\"#ed-rowtools [data-row='add_after']\").click()")
        self.assertTrue(wait_until(lambda: self.js("!!document.querySelector('#ed-pop')"), 5000))
        self.js("""(function(){var f=document.querySelector('#ed-pop form');
            f.querySelector("[name='date']").value='5'; f.querySelector("[name='theme']").value='Added on the page';
            return 1;})()""")
        self.rerender(lambda: self.js("document.querySelector('#ed-pop form').requestSubmit()"))
        rows = self.content("lectionary")
        self.assertEqual(len(rows), n + 1)
        self.assertEqual(rows[1]["theme"], "Added on the page")
        # move it down, then delete it (confirm dialogs are bypassed in this test)
        self.js("window.confirm = function(){return true;}")
        self.js("document.querySelector(\"[data-rec='lectionary/1']\").dispatchEvent(new MouseEvent('mouseover',{bubbles:true}))")
        self.rerender(lambda: self.js("document.querySelector(\"#ed-rowtools [data-row='move_down']\").click()"))
        self.assertEqual(self.content("lectionary")[2]["theme"], "Added on the page")
        self.js("document.querySelector(\"[data-rec='lectionary/2']\").dispatchEvent(new MouseEvent('mouseover',{bubbles:true}))")
        self.rerender(lambda: self.js("document.querySelector(\"#ed-rowtools [data-row='delete']\").click()"))
        self.assertEqual(len(self.content("lectionary")), n)
        # an invalid month is refused in the record editor and nothing is saved
        self.js("document.querySelector(\"[data-rec='birthdays/0']\").click()")
        self.assertTrue(wait_until(lambda: self.js("!!document.querySelector('#ed-pop')"), 5000))
        self.js("document.querySelector(\"#ed-pop [name='month']\").value='Smarch'")
        self.js("document.querySelector('#ed-pop form').requestSubmit()")
        self.assertTrue(wait_until(lambda: "not a month" in (self.js("document.querySelector('.ed-pop-error') ? document.querySelector('.ed-pop-error').textContent : ''") or ""), 5000))
        self.js("document.querySelector('#ed-pop').remove()")

    def test_08_undo_redo_from_the_toolbar(self):
        before = self.content("new_members")[0]["address"]
        self.type_into("new_members/0/address", "Temporary address")
        self.assertTrue(self.ws.undo_btn.isEnabled())
        self.rerender(self.ws.undo)
        self.assertEqual(self.content("new_members")[0]["address"], before)
        self.rerender(self.ws.redo)
        self.assertEqual(self.content("new_members")[0]["address"], "Temporary address")
        self.rerender(self.ws.undo)

    def test_09_slots_vicar_photo_qr_and_directory_app(self):
        self.assertTrue(self.js("!!document.querySelector(\"[data-act='slot-add'][data-slot='vicar_photo']\")"))
        self.rerender(lambda: self.ws.browse_slot("vicar_photo", path=str(make_artwork(self.dir / "v.png", (420, 470)))))
        self.assertTrue(self.js("!!document.querySelector(\"img.photo[data-slot='vicar_photo']\")"))
        self.assertFalse(self.js("!!document.querySelector(\"[data-act='slot-add'][data-slot='vicar_photo']\")"))
        self.assertEqual(self.ws.statuses["vicar_message"].label, "Ready")
        self.rerender(lambda: self.ws.browse_slot("app_qr/new", "Google Play", str(make_qr_like(self.dir / "g.png", 5))))
        self.assertEqual(self.js("document.querySelectorAll(\"img[data-slot^='app_qr/']\").length"), 2)
        # low-resolution warning on the payment QR is shown on the page
        self.assertTrue(self.js("document.querySelector(\"img[data-slot='payment_qr']\").classList.contains('ed-has-warning')"))
        self.js("document.querySelector(\"img[data-slot='payment_qr']\").click()")
        self.assertTrue(self.js("document.querySelector(\"img[data-slot='payment_qr']\").classList.contains('ed-selected')"))
        self.assertIn("Low resolution", self.js("document.querySelector('#ed-slotbar').textContent"))
        self.js("window.confirm = function(){return true;}")
        self.rerender(lambda: self.js("document.querySelector(\"#ed-slotbar [data-sl='remove']\").click()"))
        self.assertEqual(self.studio.profile()["payments"]["qr_asset"], "")
        self.rerender(self.ws.undo)
        self.assertTrue(self.studio.profile()["payments"]["qr_asset"])

    def test_10a_next_action_never_points_at_the_section_in_view(self):
        todo = [s.section_id for s in self.ws.todo]
        self.assertGreaterEqual(len(todo), 1)
        self.ws.sidebar_follow(todo[0])
        if len(todo) > 1:
            self.assertEqual(self.ws.progress_head.next_id, todo[1])
            self.assertIn(self.ws.statuses[todo[1]].title, self.ws.next_btn.text())
        else:
            self.assertTrue(self.ws.next_btn.isHidden())
            self.assertIn("needs attention", self.ws.notice.text())
        self.ws.sidebar_follow("cover")
        self.assertEqual(self.ws.progress_head.next_id, todo[0])

    def test_10b_contents_show_page_numbers_and_fit_page_zoom(self):
        self.assertTrue(wait_until(lambda: self.ws.page_map.get("lectionary"), 5000))
        item = self.ws._find_item("lectionary")
        self.assertEqual(item.data(0, 256 + 2), str(self.ws.page_map["lectionary"]))
        self.assertEqual(self.ws.page_map["cover"], 1)
        self.ws.zoom.setCurrentText("Fit page")
        self.assertTrue(wait_until(lambda: (self.js("parseFloat(getComputedStyle(document.querySelector('#pages')).transform.split('(')[1] || 1)") or 1) < 1, 5000))
        self.ws.zoom.setCurrentText("100%")
        self.ws.toggle_sidebar(False)
        self.assertTrue(wait_until(lambda: self.ws.splitter.sizes()[0] == 0, 3000))
        self.ws.toggle_sidebar(True)
        self.assertTrue(wait_until(lambda: self.ws.splitter.sizes()[0] > 200, 3000))

    def test_10_navigation_and_scroll_tracking(self):
        self.ws.canvas.scroll_to("area_wise_prayer_meetings")
        self.assertTrue(wait_until(lambda: self.ws.sidebar.currentItem() is not None and
                                   self.ws.sidebar.currentItem().data(0, 256) == "area_wise_prayer_meetings", 8000))
        self.js("window.scrollTo(0, 0)")
        self.assertTrue(wait_until(lambda: self.ws.sidebar.currentItem().data(0, 256) == "cover", 8000))
        self.js("var n=document.querySelector(\"[data-section='lectionary']\"); window.scrollTo(0, window.scrollY+n.getBoundingClientRect().top)")
        self.assertTrue(wait_until(lambda: self.ws.sidebar.currentItem().data(0, 256) == "lectionary", 8000))

    def test_11_missing_sections_resolved_in_place_then_generate(self):
        # leave out from the placeholder button on the page
        self.rerender(lambda: self.js("document.querySelector(\".ed-ph[data-section='fellowships'] [data-decision='omit']\").click()"))
        self.assertEqual(self.ws.statuses["fellowships"].label, "Excluded")
        for key in ("secretary_desk/holy_matrimony", "secretary_desk/obituary"):
            self.rerender(lambda k=key: self.js(f"document.querySelector(\"[data-key='{k}']\").click()"))
        self.assertFalse(self.js("!!document.querySelector('.ed-ph')"))
        self.assertNotIn("provisional", self.ws.notice.text())
        canvas_pages = self.ws.page_count
        result = {}
        self.ws.generate(on_result=lambda r: result.setdefault("r", r))
        self.assertTrue(wait_until(lambda: "r" in result, 240000), self.ws.message.text())
        r = result["r"]
        self.assertTrue(r.checks.ok, r.checks.failed)
        self.assertEqual(r.page_count, canvas_pages, "the canvas shows the same number of pages as the PDF")
        text = "\n".join(p.extract_text() for p in pypdf.PdfReader(str(r.output_path)).pages)
        for leak in ("Leave out", "Replace", "Mark reviewed", "Needs information", "Drop the picture",
                     "This issue", "Parish profile", "Browse", "ChatGPT", "Create your cover artwork",
                     "Prompt copied", "Upload artwork", "Readability overlay", "Drag to position",
                     "theme of the quarter"):
            self.assertNotIn(leak, text, "editor-only controls must never print")
        self.assertIn("1 Sample Lane", text)
        self.assertIn("Dear friends", text)
        self.assertIn("PAG", text)
        # nothing was requested from the network by the canvas
        self.assertEqual(self.ws.canvas.interceptor.blocked, [])
        # Export PDF… through the dialog's own button (a regression: clicked(bool) arrived as the destination)
        from unittest import mock
        from app.ui import workspace as ws_module
        dialog = ws_module.ExportDialog(self.ws, r)
        target = self.dir / "exported" / "Koinonia.pdf"
        target.parent.mkdir(exist_ok=True)
        with mock.patch.object(ws_module.QFileDialog, "getSaveFileName", return_value=(str(target), "")):
            dialog.export_btn.click()
        self.assertTrue(target.exists(), "Export PDF… wrote the file")
        self.assertEqual(dialog.exported, target)
        dialog.close()

    def test_12_reopen_after_restart_keeps_everything(self):
        studio2 = Studio(self.dir / "data")
        window2 = MainWindow(studio2)
        window2.show()
        window2.open_issue(ISSUE)
        self.assertTrue(wait_until(lambda: window2.workspace.page_count > 0))
        v = studio2.content_state(ISSUE).content["vicar_message"]
        self.assertTrue(v["paragraphs"][0].startswith("<b>Dear friends</b>"))
        self.assertEqual(studio2.content_state(ISSUE).content["new_members"][0]["address"], "1 Sample Lane\nSampletown 000009")
        box = {}
        window2.workspace.canvas.page().runJavaScript(
            "document.querySelector(\"[data-f='vicar_message/paragraphs/0'] b\").textContent", 0,
            lambda x: box.setdefault("r", x))
        self.assertTrue(wait_until(lambda: "r" in box))
        self.assertEqual(box["r"], "Dear friends")
        window2.close()

    def test_13_remote_urls_in_the_canvas_are_blocked(self):
        hits = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                hits.append(self.path)
                self.send_response(200)
                self.end_headers()

            def log_message(self, *args):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_address[1]}/probe.png"
        self.js(f"var i=document.createElement('img'); i.src='{url}'; document.body.appendChild(i); 1")
        self.js(f"var a=document.createElement('a'); a.href='{url}'; document.body.appendChild(a); a.click(); 1")
        wait_until(lambda: False, 1500)
        server.shutdown()
        server.server_close()
        self.assertEqual(hits, [])
        self.assertTrue(any("probe.png" in u for u in self.ws.canvas.interceptor.blocked))
        self.assertTrue(self.js("!!document.querySelector('#pages .cover-sheet')"), "the canvas did not navigate away")


class SourcesAndReviewTest(unittest.TestCase):
    """Attach a document from a section, resolve the resulting conflict on the page, remove a source."""

    def test_attach_conflict_resolve_and_remove(self):
        from tests.fixtures import write_docx
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            studio = Studio(folder / "data")
            studio.finish_onboarding(synthetic_profile(studio.store, folder))
            studio.create_issue(2027, 1, 64)
            studio.add_workbook(ISSUE, SAMPLE)
            window = MainWindow(studio)
            window.show()
            window.open_issue(ISSUE)
            ws = window.workspace
            self.assertTrue(wait_until(lambda: ws.page_count > 0))

            def js(code):
                box = {}
                ws.canvas.page().runJavaScript(code, 0, lambda r: box.setdefault("r", r))
                self.assertTrue(wait_until(lambda: "r" in box, 10000))
                return box["r"]

            def rerender(action):
                ws.page_count = 0
                action()
                self.assertTrue(wait_until(lambda: ws.page_count > 0))

            doc = write_docx(folder / "members.docx", ["New members"], [[
                ["Prayer Group", "HOF", "ER", "Home Address", "Mobile", "Family Members"],
                ["Riverside", "Another Head", "950", "5 Road", "", ""]]])
            rerender(lambda: ws.tray.attach_document("new_members", str(doc)))
            self.assertEqual(ws.statuses["new_members"].label, "Needs review")
            buttons = js("Array.prototype.map.call(document.querySelectorAll(\".ed-ph[data-section='new_members'] "
                         "[data-act='resolve']\"), function(b){return b.textContent;}).join('|')")
            self.assertEqual(buttons, "Use Sample_Quarterly_Workbook.xlsx|Use members.docx|Combine both")
            cards = [w for w in ws.tray.findChildren(type(ws.tray).__mro__[1]) if w.objectName() == "source"]
            self.assertEqual(len(cards), 2)
            rerender(lambda: js("document.querySelector(\"[data-act='resolve'][data-choice='combine']\").click()"))
            self.assertEqual(ws.statuses["new_members"].label, "Ready")
            self.assertEqual(js("document.querySelectorAll(\"[data-rec^='new_members/']\").length"), 2)
            source = studio.issue(ISSUE)["sources"][1]
            from PySide6.QtWidgets import QMessageBox
            original = QMessageBox.question
            QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)
            try:
                rerender(lambda: ws.tray.remove(source))
            finally:
                QMessageBox.question = original
            self.assertEqual(len(studio.issue(ISSUE)["sources"]), 1)
            self.assertEqual(js("document.querySelectorAll(\"[data-rec^='new_members/']\").length"), 1)
            window.close()


class FirstRunTest(unittest.TestCase):
    def test_setup_refuses_to_finish_without_required_details_and_start_page_lists_issues(self):
        with tempfile.TemporaryDirectory() as folder:
            studio = Studio(Path(folder) / "data")
            window = MainWindow(studio)
            window.show_dashboard()
            dialog = OnboardingDialog(studio, window)
            dialog._finish()
            self.assertIn("Church name", dialog.status.text())
            dialog.close()
            self.assertIn("Parish Setup is not finished", window.start.notice.text())
            rows = window.start.rows
            self.assertIn("2026-Q4", rows)  # the historical issue is listed
            window.close()


class PrintMarkupTest(unittest.TestCase):
    def test_print_markup_has_no_editor_annotations(self):
        from app.core.issue_metadata import IssueMetadata
        from app.core.section_policy import assess_sections, resolve_sections
        from app.ingestion.workbook_parser import parse_workbook
        from app.render.cover import CoverCrop, cover_html
        from app.render.engine import GenerationRequest, body_html
        from app.render.styles import stylesheet
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            studio = Studio(folder / "data")
            profile = synthetic_profile(studio.store, folder)
            content = parse_workbook(SAMPLE, studio.schema).sections
            content["vicar_message"] = dict(content["vicar_message"], rich=True,
                                            paragraphs=["<b>Bold</b> text", "<ul><li>list</li></ul>"], align={"1": "center"})
            sections = resolve_sections(assess_sections(studio.catalog, content, profile, {
                "fellowships": "omit", "secretary_desk/holy_matrimony": "omit", "secretary_desk/obituary": "omit"}))
            tokens = studio.palettes["purple"].tokens
            request = GenerationRequest(IssueMetadata(2027, 1, 64), content, sections, studio.catalog, profile,
                                        studio.store.asset_path, tokens, make_artwork(folder / "a.png"),
                                        folder / "o.pdf", folder / "w")
            markup = body_html(request, stylesheet(tokens, "")) + cover_html(
                request.issue, profile, folder / "a.png", CoverCrop(), studio.store.asset_path, "")
            for marker in ("data-f=", "data-rec=", "data-slot=", "data-anchor=", "ed-only", "ed-tray", "contenteditable"):
                self.assertNotIn(marker, markup)
            self.assertIn("<div class='vlist' style='text-align:center'><ul><li>list</li></ul></div>", markup)


if __name__ == "__main__":
    unittest.main()
