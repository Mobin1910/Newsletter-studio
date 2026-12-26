"""Screenshots of the 1 April office-bearer reminders and the parish setup file (fictional parish).

    QT_QPA_PLATFORM=offscreen python tools/handover_screenshots.py OUTPUT_FOLDER SAMPLE_DATA_FOLDER

SAMPLE_DATA_FOLDER is the sample library made by tools/workspace_screenshots.py; it is
copied first, so it is never changed. The date is pinned for each scene.
"""
from __future__ import annotations

import datetime as dt
import os
import shutil
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.ui.main_window import MainWindow  # noqa: E402  (imports QtWebEngine before the application)
from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.services.studio import Studio  # noqa: E402


def pump(ms: int = 400) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def main(out: Path, sample: Path) -> list[Path]:
    app = QApplication.instance() or QApplication([])
    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp())
    data = tmp / "data"
    shutil.copytree(sample, data)
    studio = Studio(data)
    profile = studio.profile()
    profile.setdefault("review", {})["office_bearers"] = "2027-01-05"
    profile["review"]["vicar_assets"] = "2027-01-05"
    studio.save_profile(profile)
    made: list[Path] = []
    window = MainWindow(studio)
    window.resize(1440, 900)
    window.show()

    def shot(name: str, widget=None) -> None:
        pump()
        path = out / f"{name}.png"
        (widget or window).grab().save(str(path))
        made.append(path)

    for name, day in (("01-countdown-30-days", dt.date(2028, 3, 2)), ("02-countdown-5-days", dt.date(2028, 3, 27)),
                      ("03-countdown-tomorrow", dt.date(2028, 3, 31))):
        studio.today_override = day
        profile["review"]["office_bearers"] = profile["review"]["vicar_assets"] = "2027-04-05"
        studio.save_profile(profile)
        window.show_dashboard()
        pump(600)
        shot(name)

    from app.ui.handover import HandoverDialog
    from app.ui.settings import SettingsDialog
    studio.today_override = dt.date(2028, 4, 2)
    dialog = HandoverDialog(studio.handover(), studio.profile(), parent=window)
    dialog.show()
    pump()
    shot("04-on-1-april-is-the-vicar-the-same-and-the-office-bearers", dialog)
    dialog.radios["vicar"][1].setChecked(True)
    dialog.radios["bearers"][0].setChecked(True)
    pump()
    shot("04b-answered-a-new-vicar", dialog)
    dialog.close()

    studio.start_vicar_change()
    studio.confirm_office_bearers()
    settings = SettingsDialog(studio, window, "Parish details:vicar")
    settings.resize(1280, 820)
    settings.show()
    pump(700)
    shot("04c-settings-a-new-vicar-to-enter", settings)
    settings.close()
    p2 = studio.profile()
    p2.pop("vicar_change", None)
    studio.save_profile(p2)
    settings = SettingsDialog(studio, window, "Parish details:office_bearers")
    settings.resize(1280, 820)
    settings.show()
    pump(700)
    shot("05-settings-office-bearers-confirmed-for-the-year", settings)
    from app.ingestion.office_bearers_workbook import read_sheet, write_sheet
    rows = [dict(r) for r in studio.profile()["leadership"]["office_bearers"]]
    rows[1] = {**rows[1], "name": "Ms. New Example Secretary"}
    sheet = write_sheet(tmp / "Office bearers.xlsx", rows + [{"role": "Treasurer", "name": "Mr. Sample Treasurer",
                                                              "phones": "00000 00014"}])
    from app.ui.office_bearers_sheet import ImportPreview
    preview = ImportPreview(sheet, studio.profile()["leadership"]["office_bearers"], read_sheet(sheet).rows, [],
                            "2028–29", settings)
    preview.show()
    pump()
    shot("05b-import-office-bearers-from-excel-preview", preview)
    preview.close()
    settings.close()

    settings = SettingsDialog(studio, window, "backup")
    settings.resize(1280, 820)
    settings.show()
    pump(700)
    shot("06-settings-create-parish-setup-file", settings)
    settings.close()

    from app.ui.parish_setup import WelcomeDialog
    welcome = WelcomeDialog([Path.home() / "Downloads" / "St-Example-parish-setup.kparish"], window)
    welcome.show()
    pump()
    shot("07-new-computer-welcome-setup-file-found", welcome)
    welcome.close()
    window.close()
    app.processEvents()
    shutil.rmtree(tmp, ignore_errors=True)
    return made


if __name__ == "__main__":
    for p in main(Path(sys.argv[1]), Path(sys.argv[2])):
        print(p)
