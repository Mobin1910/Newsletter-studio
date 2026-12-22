"""The 1 April office-bearer handover reminders and the parish setup file (synthetic data only)."""
import datetime as dt
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.ui.main_window import MainWindow  # noqa: E402  (imports QtWebEngine before the application)
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.core.handover import MILESTONES, current_handover, review_line  # noqa: E402
from app.core.parish_profile import review_reminders  # noqa: E402
from app.services.studio import Studio  # noqa: E402
from app.storage.backup import BackupError, find_parish_setup_files  # noqa: E402
from app.ui import handover as handover_ui  # noqa: E402
from app.ui.handover import CountdownBanner, HandoverDialog  # noqa: E402
from tests.fixtures import synthetic_profile  # noqa: E402

APP = QApplication.instance() or QApplication([])
D = dt.date


def profile(reviewed: str) -> dict:
    return {"review": {"office_bearers": reviewed}, "leadership": {"office_bearers": []}}


class RuleTests(unittest.TestCase):
    def test_countdown_steps_before_1_april(self):
        p = profile("2026-12-01")
        expected = {D(2027, 2, 28): None, D(2027, 3, 1): None, D(2027, 3, 2): 30, D(2027, 3, 16): 30,
                    D(2027, 3, 17): 15, D(2027, 3, 27): 5, D(2027, 3, 30): 2, D(2027, 3, 31): 1}
        for day, step in expected.items():
            h = current_handover(p, day)
            if step is None:
                self.assertIsNone(h, day)
            else:
                self.assertEqual((h.kind, h.milestone, h.days, h.date), ("countdown", step, (D(2027, 4, 1) - day).days,
                                                                         D(2027, 4, 1)), day)
        self.assertEqual(MILESTONES, (30, 15, 5, 2, 1))
        self.assertEqual(current_handover(p, D(2027, 3, 31)).headline, "Office bearers change tomorrow, 1 April")
        self.assertIn("16 days to go", current_handover(p, D(2027, 3, 16)).headline)

    def test_on_and_after_1_april_until_confirmed(self):
        p = profile("2026-12-01")
        for day in (D(2027, 4, 1), D(2027, 4, 2), D(2027, 9, 30), D(2028, 2, 20)):
            h = current_handover(p, day)
            self.assertEqual((h.kind, h.date), ("due", D(2027, 4, 1)), day)
            self.assertEqual(h.headline, "The office bearers may have changed")
        self.assertIsNone(current_handover(profile("2027-04-03"), D(2027, 4, 10)), "confirmed")
        self.assertIsNone(current_handover(profile("2027-04-03"), D(2028, 2, 20)), "confirmed for the year")
        # the next year's countdown takes over from an old unconfirmed year
        self.assertEqual(current_handover(p, D(2028, 3, 20)).kind, "countdown")

    def test_confirming_from_1_march_counts_for_the_new_year(self):
        early = profile("2027-03-05")  # the new office bearers were entered in March
        self.assertIsNone(current_handover(early, D(2027, 3, 20)), "no countdown once confirmed")
        self.assertIsNone(current_handover(early, D(2027, 4, 1)), "no message on 1 April")
        self.assertEqual(current_handover(profile("2027-02-27"), D(2027, 4, 1)).kind, "due")

    def test_never_reviewed_is_due(self):
        self.assertEqual(current_handover(profile(""), D(2027, 6, 1)).kind, "due")

    def test_yearly_review_follows_1_april_not_a_rolling_year(self):
        p = {"review": {"office_bearers": "2027-03-10", **{k: "2027-03-10" for k in (
            "organisations", "prayer_groups", "fellowships", "payments", "directory_app", "vicar_assets")}},
             "leadership": {"office_bearers": []}}
        self.assertFalse([r for r in review_reminders(p, D(2028, 3, 15)) if r.startswith("Office bearers")],
                         "a rolling 12 months would already nag; the handover rule waits for 1 April")
        self.assertTrue([r for r in review_reminders(p, D(2028, 4, 2)) if r.startswith("Office bearers")])
        self.assertIn("confirmed for 2027–28", review_line(p, D(2027, 6, 1)))
        self.assertIn("please confirm", review_line(profile("2026-05-01"), D(2027, 6, 1)))


class StudioCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.studio = Studio(self.dir / "data")
        self.studio.finish_onboarding(synthetic_profile(self.studio.store, self.dir))  # reviewed 1 Jan 2027

    def tearDown(self):
        self.tmp.cleanup()


class ReminderUiTests(StudioCase):
    def test_countdown_banner_on_the_home_page_and_dismissal_per_step(self):
        self.studio.today_override = D(2027, 3, 17)
        window = MainWindow(self.studio)
        lib = window.start
        lib.refresh()
        self.assertIsInstance(lib.countdown, CountdownBanner)
        self.assertEqual(lib.countdown.number.text(), "15")
        self.assertIn("15 days to go", lib.countdown.title.text())
        lib.countdown.close_btn.click()
        self.assertIsNone(lib.countdown, "hidden after dismissal")
        lib.refresh()
        self.assertIsNone(lib.countdown, "stays hidden for this step")
        self.studio.today_override = D(2027, 3, 27)
        lib.refresh()
        self.assertEqual(lib.countdown.number.text(), "5", "the next step shows again")
        opened = []
        window.settings = lambda tab="": opened.append(tab)
        lib.countdown.review_btn.click()
        self.assertEqual(opened, ["Parish details:office_bearers"])
        self.studio.today_override = D(2027, 3, 31)
        lib.refresh()
        self.assertEqual(lib.countdown.property("tone"), "urgent")
        self.assertEqual(lib.countdown.number.text(), "1")
        window.close()

    def _run_dialog(self, choice):
        def fake_exec(dialog):
            {HandoverDialog.SAME: dialog.same_btn, HandoverDialog.UPDATE: dialog.update_btn,
             HandoverDialog.LATER: dialog.later_btn}[choice].click()
            return 0
        return mock.patch.object(HandoverDialog, "exec", fake_exec)

    def test_message_on_opening_after_1_april(self):
        self.studio.today_override = D(2027, 4, 3)
        window = MainWindow(self.studio)
        opened = []
        window.settings = lambda tab="": opened.append(tab)
        with self._run_dialog(HandoverDialog.LATER):
            self.assertEqual(window.check_handover(), HandoverDialog.LATER)
        with self._run_dialog(HandoverDialog.UPDATE):
            self.assertEqual(window.check_handover(), HandoverDialog.UPDATE)
        self.assertEqual(opened, ["Parish details:office_bearers"])
        self.assertEqual(self.studio.handover().kind, "due", "updating alone does not confirm; the review does")
        with self._run_dialog(HandoverDialog.SAME):
            self.assertEqual(window.check_handover(), HandoverDialog.SAME)
        self.assertIsNone(self.studio.handover())
        self.assertEqual(self.studio.profile()["review"]["office_bearers"], "2027-04-03")
        self.assertIsNone(window.check_handover(), "not shown again this year")
        window.close()

    def test_dialog_lists_who_is_printed_now(self):
        handover = current_handover(profile(""), D(2027, 4, 2))
        dialog = HandoverDialog(handover, self.studio.profile()["leadership"]["office_bearers"])
        texts = [w.text() for w in dialog.findChildren(type(dialog.later_btn).__mro__[0])]  # buttons
        self.assertIn("They are still the same", texts)
        labels = " ".join(lbl.text() for lbl in dialog.findChildren(handover_ui.QLabel))
        self.assertIn("Secretary  ·  Mr. Example Secretary", labels)
        dialog.deleteLater()

    def test_nothing_before_setup(self):
        fresh = Studio(self.dir / "fresh")
        fresh.today_override = D(2027, 4, 2)
        self.assertIsNone(fresh.handover())


class SetupFileTests(StudioCase):
    def test_round_trip_preloads_the_parish_and_the_last_issue(self):
        s = self.studio
        latest = s.latest_published_issue()  # the seeded record of the last printed issue
        self.assertTrue(latest)
        volume = int(s.store.load_issue(latest)["volume"])
        s.create_issue(2027, 1, volume + 1)  # a draft: not carried
        path = s.create_parish_setup(self.dir / "out" / "parish", "correct horse")
        self.assertEqual(path.suffix, ".kparish")
        blob = path.read_bytes()
        self.assertNotIn(b"Mr. Example Secretary", blob, "encrypted")
        new = Studio(self.dir / "secretary")
        self.assertTrue(new.needs_onboarding())
        with self.assertRaises(BackupError):
            new.install_parish_setup(path, "wrong password!")
        manifest, _prev = new.install_parish_setup(path, "correct horse")
        self.assertEqual(manifest["latest_issue"], latest)
        self.assertEqual(manifest["office_bearers"], 3)
        self.assertFalse(new.needs_onboarding())
        self.assertEqual(new.profile()["leadership"]["office_bearers"], s.profile()["leadership"]["office_bearers"])
        self.assertTrue(new.store.asset_path(new.profile()["identity"]["church_seal_asset"]).exists())
        self.assertEqual([r["issue_id"] for r in new.history()], [latest])
        self.assertEqual(new.suggest_volume(2027, 1), volume + 1, "the volume number continues")

    def test_found_in_downloads_desktop_or_documents(self):
        home = self.dir / "home"
        for folder, name in (("Downloads", "a.kparish"), ("Desktop", "b.kparish"), ("Documents", "c.txt")):
            (home / folder).mkdir(parents=True)
            (home / folder / name).write_bytes(b"x")
        os.utime(home / "Downloads" / "a.kparish", (2_000_000_000, 2_000_000_000))
        found = find_parish_setup_files(home)
        self.assertEqual([p.name for p in found], ["a.kparish", "b.kparish"])
        self.assertEqual(find_parish_setup_files(self.dir / "nobody"), [])

    def test_not_a_setup_file(self):
        bogus = self.dir / "x.kparish"
        bogus.write_text(json.dumps({}))
        with self.assertRaises(BackupError):
            Studio(self.dir / "s2").install_parish_setup(bogus, "whatever123")


if __name__ == "__main__":
    unittest.main()
