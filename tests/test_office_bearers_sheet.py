"""Office bearers as an Excel sheet: download, upload, checks and the preview (synthetic data only)."""
import datetime as dt
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.ui.main_window import MainWindow  # noqa: E402,F401  (imports QtWebEngine before the application)
import openpyxl  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

from app.ingestion.office_bearers_workbook import OfficeBearerSheetError, read_sheet, write_sheet  # noqa: E402
from app.services.studio import Studio  # noqa: E402
from app.ui.office_bearers_sheet import ImportPreview, changes, current_term  # noqa: E402
from app.ui.settings import SettingsDialog  # noqa: E402
from tests.fixtures import synthetic_profile  # noqa: E402

APP = QApplication.instance() or QApplication([])


class SheetTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_download_then_upload_gives_back_the_same_list(self):
        rows = [{"role": "Vicar & President", "name": "Rev. Sample Vicar", "email": "vicar@example.org",
                 "phones": "00000 00010\n00000 00011 (WhatsApp)", "tenure_start": "2027-04-01", "tenure_end": ""},
                {"role": "Secretary", "name": "Mr. Example Secretary", "email": "", "phones": "00000 00012",
                 "tenure_start": "", "tenure_end": "2028-03-31"}]
        path = write_sheet(self.dir / "ob", rows)
        self.assertEqual(path.suffix, ".xlsx")
        result = read_sheet(path)
        self.assertEqual((result.problems, result.warnings), ([], []))
        self.assertEqual(result.rows, rows)

    def test_a_sheet_typed_by_hand(self):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Sheet1"
        ws.append(["Office bearers 2027–28"])                      # a title row above the header
        ws.append(["Designation", "Name", "Mobile", "From", "Until"])
        ws.append(["Trustee", "Mrs. Sample Trustee", 9876543210, dt.datetime(2027, 4, 1), "31/03/2028"])
        ws.append([None, None, None, None, None])                 # blank rows are skipped
        ws.append(["Treasurer", "Mr. Sample Treasurer", "00000 1, 00000 2", "next year", None])
        wb.save(self.dir / "hand.xlsx")
        result = read_sheet(self.dir / "hand.xlsx")
        self.assertEqual(result.problems, [])
        self.assertEqual([r["role"] for r in result.rows], ["Trustee", "Treasurer"])
        self.assertEqual(result.rows[0]["phones"], "9876543210", "not 9876543210.0")
        self.assertEqual((result.rows[0]["tenure_start"], result.rows[0]["tenure_end"]), ("2027-04-01", "2028-03-31"))
        self.assertEqual(result.rows[1]["phones"], "00000 1\n00000 2")
        self.assertEqual(len(result.warnings), 1)
        self.assertIn("Row 5", result.warnings[0])

    def test_missing_role_or_name_stops_the_upload(self):
        wb = openpyxl.Workbook()
        wb.active.append(["Role", "Name"])
        wb.active.append(["Secretary", ""])
        wb.active.append(["", "Mr. Nobody"])
        wb.save(self.dir / "bad.xlsx")
        result = read_sheet(self.dir / "bad.xlsx")
        self.assertEqual(result.problems, ["Row 2: Name missing.", "Row 3: Role missing."])
        wb = openpyxl.Workbook()
        wb.active.append(["Something", "Else"])
        wb.save(self.dir / "noheader.xlsx")
        with self.assertRaises(OfficeBearerSheetError):
            read_sheet(self.dir / "noheader.xlsx")
        (self.dir / "x.xlsx").write_text("not excel")
        with self.assertRaises(OfficeBearerSheetError):
            read_sheet(self.dir / "x.xlsx")
        empty = write_sheet(self.dir / "empty.xlsx", [])
        self.assertEqual(read_sheet(empty).problems, ["The sheet has no office bearers below the header row."])

    def test_changes_and_term(self):
        old = [{"role": "Secretary", "name": "A"}, {"role": "Trustee", "name": "B"}]
        new = [{"role": "Secretary", "name": "A"}, {"role": "Trustee", "name": "C"}]
        added, removed, same = changes(old, new)
        self.assertEqual(([r["name"] for r in added], [r["name"] for r in removed], same), (["C"], ["B"], 1))
        self.assertEqual(current_term(dt.date(2027, 2, 27)), "2026–27")
        self.assertEqual(current_term(dt.date(2027, 3, 1)), "2027–28", "from 1 March the sheet is for the new year")


class SettingsImportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.studio = Studio(self.dir / "data")
        self.studio.finish_onboarding(synthetic_profile(self.studio.store, self.dir))

    def tearDown(self):
        self.tmp.cleanup()

    def test_import_replaces_after_preview_and_marks_reviewed(self):
        rows = [{"role": "Vicar & President", "name": "Rev. Sample Vicar", "email": "", "phones": "1",
                 "tenure_start": "", "tenure_end": ""},
                {"role": "Secretary", "name": "Ms. New Secretary", "email": "", "phones": "2",
                 "tenure_start": "2027-04-01", "tenure_end": ""}]
        result = read_sheet(write_sheet(self.dir / "new.xlsx", rows))
        dialog = SettingsDialog(self.studio, None, "Parish details:office_bearers")
        editor = dialog.editor
        with mock.patch.object(ImportPreview, "exec", lambda self: 0):
            self.assertFalse(editor.import_office_bearers((self.dir / "new.xlsx", result)))
        self.assertEqual(len(self.studio.profile()["leadership"]["office_bearers"]), 3, "cancel changes nothing")
        preview = editor.last_preview
        self.assertIn("1 unchanged, 1 new, 2 no longer listed", " ".join(w.text() for w in preview.findChildren(QLabel)))
        with mock.patch.object(ImportPreview, "exec", lambda self: 1):
            self.assertTrue(editor.import_office_bearers((self.dir / "new.xlsx", result)))
        saved = self.studio.profile()
        self.assertEqual([r["name"] for r in saved["leadership"]["office_bearers"]],
                         ["Rev. Sample Vicar", "Ms. New Secretary"])
        self.assertEqual(saved["review"]["office_bearers"], dt.date.today().isoformat())
        self.assertFalse(dialog.dirty, "saved with the review")
        dialog.deleteLater()

    def test_buttons_are_on_the_office_bearers_page(self):
        dialog = SettingsDialog(self.studio, None, "Parish details:office_bearers")
        self.assertEqual(dialog.editor.import_sheet_btn.text(), "Import from Excel…")
        target = self.dir / "dl.xlsx"
        with mock.patch("app.ui.office_bearers_sheet.QFileDialog.getSaveFileName", return_value=(str(target), "")):
            dialog.editor.download_sheet_btn.click()
        self.assertEqual([r["role"] for r in read_sheet(target).rows],
                         ["Vicar & President", "Secretary", "Trustee (Finance)"], "filled with the current list")
        dialog.deleteLater()


if __name__ == "__main__":
    unittest.main()
