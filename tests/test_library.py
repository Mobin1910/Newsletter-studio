"""The publication library: issue states, actions and cover thumbnails (synthetic data only)."""
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.ui.main_window import MainWindow  # noqa: E402  (imports QtWebEngine before the application)
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.paths import resource_root  # noqa: E402
from app.services.studio import Studio, WorkflowError  # noqa: E402
from tests.fixtures import make_artwork, synthetic_profile  # noqa: E402

APP = QApplication.instance() or QApplication([])
SAMPLE = resource_root() / "samples" / "Sample_Quarterly_Workbook.xlsx"


def omit_missing(studio, issue):
    for a in studio.content_state(issue).assessments:
        if a.status == "missing":
            studio.set_decision(issue, a.section_id, "omit")
        for sub in a.subsections:
            if sub.status == "missing":
                studio.set_decision(issue, f"{a.section_id}/{sub.subsection_id}", "omit")


class LibraryStateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.studio = Studio(cls.dir / "data")
        cls.studio.finish_onboarding(synthetic_profile(cls.studio.store, cls.dir))
        cls.studio.set_palette_approval("teal", True)
        s = cls.studio
        s.create_issue(2027, 1, 64)
        s.add_workbook("2027-Q1", SAMPLE)
        omit_missing(s, "2027-Q1")
        s.set_decision("2027-Q1", "birthdays", "exclude")  # a deliberate structural choice
        s.save_section_content("2027-Q1", "major_upcoming_events",
                               [{"month": "January", "date": "6", "event": "Sample feast"}])
        s.set_cover("2027-Q1", make_artwork(cls.dir / "art.png"))
        s.choose_theme("2027-Q1")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_1_states_follow_what_happened(self):
        s = self.studio
        self.assertEqual(s.library_state(s.issue("2027-Q1")), "draft")
        result = s.generate_preview("2027-Q1")
        self.assertTrue(result.checks.ok, result.checks.failed)
        self.assertEqual(s.library_state(s.issue("2027-Q1")), "ready")
        s.save_section_content("2027-Q1", "major_upcoming_events",
                               [{"month": "January", "date": "6", "event": "Sample feast, moved"}])
        self.assertEqual(s.library_state(s.issue("2027-Q1")), "draft", "an edit after generating needs a new PDF")
        s.generate_preview("2027-Q1")
        out = self.dir / "Koinonia-Q1.pdf"
        s.export_preview("2027-Q1", out)
        self.assertEqual(s.library_state(s.issue("2027-Q1")), "exported", "exporting never marks an issue shared")
        self.assertEqual(s.final_pdf("2027-Q1"), out)
        s.mark_shared("2027-Q1", "local")
        self.assertEqual(s.library_state(s.issue("2027-Q1")), "shared")
        s.set_archived("2027-Q1", True)
        self.assertEqual(s.library_state(s.issue("2027-Q1")), "archived")
        s.set_archived("2027-Q1", False)
        s.unmark_shared("2027-Q1")
        self.assertEqual(s.library_state(s.issue("2027-Q1")), "exported")
        self.assertEqual(s.library_state(s.issue("2026-Q4")), "exported")  # published before the app

    def test_2_export_copy_and_share_rules(self):
        s = self.studio
        copy = s.export_copy("2027-Q1", self.dir / "copy.pdf")
        self.assertEqual(copy.read_bytes(), s.final_pdf("2027-Q1").read_bytes())
        with self.assertRaises(FileExistsError):
            s.export_copy("2027-Q1", copy)
        s.create_issue(2027, 3, 66)
        with self.assertRaises(WorkflowError):
            s.mark_shared("2027-Q3", "local")  # nothing exported yet
        with self.assertRaises(WorkflowError):
            s.export_copy("2027-Q3", self.dir / "none.pdf")

    def test_3_duplicate_carries_structure_not_quarterly_content(self):
        s = self.studio
        history_before = s.store.load_theme_history()
        new = s.duplicate_issue("2027-Q1", 2027, 2, 65)
        self.assertEqual(new["issue_id"], "2027-Q2")
        self.assertEqual(new["duplicated_from"], "2027-Q1")
        self.assertEqual(new["decisions"].get("birthdays"), "exclude")
        source = s.issue("2027-Q1")["decisions"]
        self.assertEqual(source.get("secretary_desk/holy_matrimony"), "omit")
        self.assertNotIn("secretary_desk/holy_matrimony", new["decisions"], "quarterly omissions are not carried")
        self.assertEqual(new["decisions"].get("fellowships"), "omit", "parish-profile structure is carried")
        for key in ("sources", "manual_content", "corrections", "exports"):
            self.assertFalse(new.get(key), key)
        self.assertFalse(new.get("cover"))
        self.assertIsNone(new.get("theme"))
        state = s.content_state("2027-Q2")
        self.assertNotIn("major_upcoming_events", state.content)  # no old events
        self.assertEqual(s.store.load_theme_history(), history_before)
        with self.assertRaises(WorkflowError):
            s.duplicate_issue("2027-Q1", 2027, 2, 65)  # already exists

    def test_4_delete_keeps_history_and_refuses_the_historical_record(self):
        s = self.studio
        history = s.store.load_theme_history()
        s.delete_issue("2027-Q2")
        self.assertIsNone(s.store.load_issue("2027-Q2"))
        self.assertEqual(s.store.load_theme_history(), history)
        with self.assertRaises(WorkflowError):
            s.delete_issue("2026-Q4")

    def test_5_cover_thumbnails_are_real_and_cached(self):
        from app.ui.covers import _source, cover_pixmap
        s = self.studio
        record = s.issue("2027-Q1")
        self.assertEqual(_source(s, record)[0], "pdf")  # an exported issue shows its real first page
        pix = cover_pixmap(s, record, 120)
        self.assertFalse(pix.isNull())
        thumbs = list((s.store.issue_dir("2027-Q1") / "thumbs").glob("cover-*.png"))
        self.assertEqual(len(thumbs), 1)
        mtime = thumbs[0].stat().st_mtime
        cover_pixmap(s, record, 120)
        self.assertEqual(thumbs[0].stat().st_mtime, mtime, "served from the cache")
        s.create_issue(2027, 4, 67)
        self.assertEqual(_source(s, s.issue("2027-Q4"))[0], "type")  # no artwork yet: typographic cover
        self.assertFalse(cover_pixmap(s, s.issue("2027-Q4"), 120).isNull())
        s.set_cover("2027-Q4", make_artwork(self.dir / "art2.png"))
        self.assertEqual(_source(s, s.issue("2027-Q4"))[0], "artwork")
        self.assertFalse(cover_pixmap(s, s.issue("2027-Q4"), 120).isNull())

    def test_7_open_offers_edit_or_view_and_copies_the_location(self):
        """An issue with a final PDF: Open asks Edit or View; its PDF and folder paths can be copied."""
        s = self.studio
        record = s.issue("2026-Q4")  # the seeded record of the issue published before the app
        self.assertEqual(record["status"], "historical")
        pdf = self.dir / "published" / "Koinonia Oct-Dec 2026.pdf"
        pdf.parent.mkdir(exist_ok=True)
        pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")
        record.setdefault("exports", []).append({"path": str(pdf), "time": "2026-12-06T10:00:00", "pages": 18})
        s.store.save_issue(record)
        window = MainWindow(s)
        lib = window.start
        lib.refresh()
        entry = next(e for e in lib.entries if e.id == "2026-Q4")
        menu = lib.open_menu(entry, lib)
        labels = [a.text() for a in menu.actions() if a.text()]
        self.assertEqual(labels[:2], ["Edit in Newsletter Studio", "View PDF"])
        self.assertIn("Copy PDF file path", labels)
        self.assertIn("Copy folder path", labels)
        lib.copy_location(entry, folder=False)
        self.assertEqual(APP.clipboard().text(), str(pdf))
        lib.copy_location(entry, folder=True)
        self.assertEqual(APP.clipboard().text(), str(pdf.parent))
        self.assertIn("Folder path copied", lib._flash.text())
        # Edit: the published issue opens in the editor, keeping its PDF, status and palette history
        # (the editor itself is exercised in test_ui_smoke; here only where Edit goes)
        opened = []
        window.open_issue = opened.append
        lib.open_entry(entry)
        self.assertEqual(opened, ["2026-Q4"])
        after = s.issue("2026-Q4")
        self.assertEqual(after["status"], "historical")
        self.assertEqual(after["exports"][-1]["path"], str(pdf))
        for key in ("sources", "decisions", "manual_content", "corrections", "cover"):
            self.assertIn(key, after)
        # a draft has no menu: Open goes straight to the editor
        draft = next(e for e in lib.entries if e.id == "2027-Q1")
        if s.final_pdf("2027-Q1") is None:
            from PySide6.QtWidgets import QPushButton
            button = QPushButton()
            lib.wire_open(button, draft, lib)
            button.click()
            self.assertEqual(opened[-1], "2027-Q1")
        window.start._debounce.stop()  # no refresh may fire after this test's data is gone
        window.close()

    def test_6_library_page_filters_and_search(self):
        window = MainWindow(self.studio)
        window.show_dashboard()
        lib = window.start
        self.assertIn("2026-Q4", lib.rows)
        lib.set_filter("draft")
        self.assertEqual(lib.rows, ["2027-Q4", "2027-Q3"])
        lib.set_filter("exported")
        self.assertEqual(set(lib.rows), {"2027-Q1", "2026-Q4"})
        lib.set_filter("all")
        lib.search.setText("vol 64")
        lib.populate()
        self.assertEqual(lib.rows, ["2027-Q1"])
        lib.search.setText("2026")
        lib.populate()
        self.assertEqual(lib.rows, ["2026-Q4"])
        lib.search.setText("")
        self.studio.set_archived("2027-Q3", True)
        lib.refresh()
        self.assertNotIn("2027-Q3", lib.rows, "archived issues leave the main collection")
        lib.set_filter("archived")
        self.assertEqual(lib.rows, ["2027-Q3"])
        lib.set_view("list")
        self.assertEqual(lib.views.currentWidget(), lib.list_host)
        window.start._debounce.stop()  # no refresh may fire after this test's data is gone
        window.close()


if __name__ == "__main__":
    unittest.main()
