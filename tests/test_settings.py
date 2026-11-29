"""Settings and the parish-profile record editor (synthetic data only)."""
import datetime as dt
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.ui.main_window import MainWindow  # noqa: E402  (imports QtWebEngine before the application)
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.services.studio import Studio  # noqa: E402
from app.ui.settings import OnboardingDialog, SettingsDialog  # noqa: E402
from tests.fixtures import make_qr_like, synthetic_profile  # noqa: E402

APP = QApplication.instance() or QApplication([])


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.studio = Studio(self.dir / "data")
        profile = synthetic_profile(self.studio.store, self.dir)
        profile["leadership"]["office_bearers"][0]["custom_note"] = "kept"  # a field no page shows
        profile["directory_app"]["qr_assets"] = [
            {"label": f"QR {i}", "asset": self.studio.import_asset(make_qr_like(self.dir / f"q{i}.png", i), "qr")}
            for i in range(5)]
        self.studio.finish_onboarding(profile)
        self.window = MainWindow(self.studio)

    def tearDown(self):
        self.window.close()
        self.tmp.cleanup()

    def dialog(self, tab=""):
        d = SettingsDialog(self.studio, self.window, tab)
        d.show()
        return d

    def test_navigation_is_grouped_by_lifecycle_and_old_tab_names_still_work(self):
        d = self.dialog()
        self.assertEqual(d.current_page(), "church")
        self.assertEqual(self.dialog("Colour palettes").current_page(), "palettes")
        self.assertEqual(self.dialog("Parish details:office_bearers").current_page(), "office_bearers")
        self.assertEqual(self.dialog("Parish details:giving_details").current_page(), "payments")
        self.assertEqual(self.dialog("Backup and restore").current_page(), "backup")
        keys = [k for k in d.nav.keys if k]
        self.assertEqual(keys[:3], ["church", "publication", "contacts"])
        self.assertLess(keys.index("office_bearers"), keys.index("template"))
        self.assertLess(keys.index("palettes"), keys.index("backup"))
        d.nav.select("formatting")
        self.assertIs(d.stack.currentWidget(), d.other["formatting"])
        self.assertTrue(d.savebar.isHidden())  # formatting applies at once

    def test_records_edit_add_reorder_remove_and_save(self):
        d = self.dialog("Parish details:office_bearers")
        people = d.editor.tables["office_bearers"]
        self.assertEqual(people.list.count(), 3)
        people.list.setCurrentRow(1)
        people.inputs["phones"].input.setPlainText("00000 00099")
        self.assertTrue(d.dirty)
        people.add()
        people.inputs["role"].input.setText("Lay Leader")
        people.inputs["name"].input.setText("Ms. New Leader")
        people.inputs["tenure_end"].input.setText("2028-03-31")
        people.move(-1)  # Vicar, Secretary, new person, Trustee
        self.assertEqual(people.list.currentRow(), 2)
        people.list.setCurrentRow(1)
        people.delete(confirm=False)  # remove the Secretary
        d._save_profile()
        self.assertFalse(d.dirty)
        saved = Studio(self.dir / "data").profile()["leadership"]["office_bearers"]
        self.assertEqual([r["role"] for r in saved], ["Vicar & President", "Lay Leader", "Trustee (Finance)"])
        self.assertEqual(saved[1]["tenure_end"], "2028-03-31")
        self.assertEqual(saved[0]["custom_note"], "kept", "fields the editor does not show are preserved")
        self.assertNotIn("00000 00099", str(saved))  # that record was removed

    def test_more_than_three_directory_qr_codes_are_kept(self):
        d = self.dialog("Parish details:parish_directory_app")
        self.assertEqual(d.editor.tables["qr_assets"].list.count(), 5)
        d._save_profile()
        self.assertEqual(len(self.studio.profile()["directory_app"]["qr_assets"]), 5)

    def test_marking_reviewed_saves_and_never_removes_information(self):
        before = self.studio.profile()
        d = self.dialog("Parish details:fellowships")
        d.editor._mark_reviewed("payments")
        after = self.studio.profile()
        self.assertEqual(after["review"]["payments"], dt.date.today().isoformat())
        self.assertEqual(after["payments"], before["payments"])
        self.assertEqual(after["leadership"], before["leadership"])

    def test_discard_and_reduce_motion_preference(self):
        d = self.dialog("Parish details:contacts")
        d.editor.fields["contacts.website"].setText("changed.example")
        self.assertTrue(d.dirty)
        d._discard()
        self.assertFalse(d.dirty)
        self.assertEqual(d.editor.fields["contacts.website"].text(), "example.org")
        d.nav.select("storage")
        d.motion_choice.setCurrentIndex(1)
        self.assertIs(self.studio.settings()["reduce_motion"], True)
        from app.ui import motion
        self.assertTrue(motion.reduced())
        d.motion_choice.setCurrentIndex(0)
        self.assertIsNone(self.studio.settings()["reduce_motion"])

    def test_onboarding_steps_use_the_profile_pages(self):
        fresh = Studio(self.dir / "fresh")
        o = OnboardingDialog(fresh, self.window)
        self.assertEqual(o.step_keys[0], "church")
        o._go(1)
        self.assertEqual(o.editor.current_key(), "publication")
        o._finish()
        self.assertIn("Church name", o.status.text())


class RemoveRecordButtonTests(unittest.TestCase):
    """Remove person asks first (a regression: clicked(bool) arrived as confirm=False and skipped the question)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.studio = Studio(self.dir / "data")
        self.studio.finish_onboarding(synthetic_profile(self.studio.store, self.dir))
        self.window = MainWindow(self.studio)

    def tearDown(self):
        self.window.close()
        self.tmp.cleanup()

    def test_remove_person_button_asks_and_respects_the_answer(self):
        from unittest import mock
        from PySide6.QtWidgets import QMessageBox
        from app.ui import records
        d = SettingsDialog(self.studio, self.window, "office_bearers")
        d.show()
        people = d.editor.tables["office_bearers"]
        people.list.setCurrentRow(0)
        before = len(people.records())
        with mock.patch.object(records.QMessageBox, "question", return_value=QMessageBox.StandardButton.No) as ask:
            people.delete_btn.click()
        ask.assert_called_once()
        self.assertEqual(len(people.records()), before, "answering No keeps the person")
        with mock.patch.object(records.QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            people.delete_btn.click()
        self.assertEqual(len(people.records()), before - 1)
        d.dirty = False
        d.close()


if __name__ == "__main__":
    unittest.main()
