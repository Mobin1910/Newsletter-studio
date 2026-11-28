"""Headless walk through the real desktop UI (offscreen Qt), with synthetic data."""
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QGroupBox  # noqa: E402

from app.paths import resource_root  # noqa: E402
from app.services.studio import Studio  # noqa: E402
from app.ui.main_window import MainWindow  # noqa: E402
from app.ui.settings import OnboardingDialog, SettingsDialog  # noqa: E402
from tests.fixtures import make_artwork, synthetic_profile  # noqa: E402

APP = QApplication.instance() or QApplication([])


def wait_until(condition, timeout_ms=60000):
    waited = 0
    while not condition() and waited < timeout_ms:
        loop = QEventLoop()
        QTimer.singleShot(100, loop.quit)
        loop.exec()
        waited += 100
    return condition()


class UiSmokeTest(unittest.TestCase):
    def test_full_workflow_through_the_window(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            studio = Studio(folder / "data")
            window = MainWindow(studio)
            window.show()
            window.show_dashboard()
            # First run: setup refuses to finish without required details.
            dialog = OnboardingDialog(studio, window)
            dialog._finish()
            self.assertIn("Church name", dialog.status.text())
            dialog.close()
            studio.finish_onboarding(synthetic_profile(studio.store, folder))
            settings = SettingsDialog(studio, window, "Colour palettes")
            teal_box = [b for b in settings.palette_page.findChildren(type(settings.include_exports))
                        if b.isEnabled()]
            self.assertTrue(teal_box)
            studio.set_palette_approval("teal", True)
            settings.close()
            window.new_issue()
            flow = window.flow
            flow.setup.year.setValue(2027)
            flow.setup.quarter.setCurrentIndex(0)
            self.assertEqual(flow.setup.volume.value(), 64)  # suggested from the seeded 2026-Q4 (Vol. 63)
            flow.setup._create()
            self.assertEqual(flow.issue_id, "2027-Q1")
            studio.add_workbook("2027-Q1", resource_root() / "samples" / "Sample_Quarterly_Workbook.xlsx")
            studio.set_cover("2027-Q1", make_artwork(folder / "art.png"))
            for step in range(1, 5):
                flow.go(step)
                APP.processEvents()
            flow.go(3)
            APP.processEvents()
            self.assertGreater(min(g.height() for g in flow.review.findChildren(QGroupBox) if g.isVisible()), 60)
            for key in ("fellowships", "secretary_desk/holy_matrimony", "secretary_desk/obituary"):
                flow.review._decide(key, "omit")
            flow.go(4)
            flow.theme._automatic()
            self.assertEqual(studio.theme_choice("2027-Q1").theme_id, "teal")
            self.assertTrue(wait_until(lambda: flow.theme.preview.pixmap() is not None
                                       and not flow.theme.preview.pixmap().isNull()))
            flow.go(5)
            self.assertTrue(flow.generate.go.isEnabled())
            done = []
            flow.generate.generated.connect(lambda: done.append(True))
            flow.generate._generate()
            self.assertTrue(wait_until(lambda: bool(done), 120000), flow.generate.result.text())
            self.assertIn("All checks passed", flow.generate.result.text())
            self.assertEqual(flow.steps.currentRow(), 6)
            self.assertEqual(flow.preview.thumbs.count(), studio.issue("2027-Q1")["last_preview"]["pages"])
            self.assertTrue(flow.preview.export_btn.isEnabled())
            self.assertEqual(len(studio.store.load_theme_history()["issues"]), 1, "not committed before export")
            studio.export_preview("2027-Q1", folder / "out.pdf")
            window.show_history()
            self.assertEqual(window.history_page.table.item(0, 0).text(), "2027-Q1")
            window.close()


if __name__ == "__main__":
    unittest.main()
