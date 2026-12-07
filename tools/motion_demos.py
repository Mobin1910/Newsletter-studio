"""Record short animated demonstrations of real interactions (synthetic data).

    QT_QPA_PLATFORM=offscreen python tools/motion_demos.py SAMPLE_DATA_FOLDER OUTPUT_FOLDER

Each GIF is captured from the running application: the interaction is performed
through the same code paths a click takes, and frames are grabbed from the
window while Qt's animations run. Nothing is mocked or tweened afterwards.
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.ui.main_window import MainWindow  # noqa: E402  (imports QtWebEngine before the application)
from PIL import Image  # noqa: E402
from PySide6.QtCore import QBuffer, QEventLoop, QRect, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.services.studio import Studio  # noqa: E402


def pump(ms: int) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def to_pil(pixmap) -> Image.Image:
    buf = QBuffer()
    buf.open(QBuffer.OpenModeFlag.ReadWrite)
    pixmap.save(buf, "PNG")
    from io import BytesIO
    return Image.open(BytesIO(bytes(buf.data()))).convert("RGB")


def record(widget, action, seconds: float, out: Path, crop: QRect | None = None, width: int = 760,
           settle: float = 0.25) -> Path:
    """Run ``action`` and grab ``widget`` every ~33 ms for ``seconds``."""
    frames, stamps = [], []
    pump(int(settle * 1000))
    start = time.monotonic()
    frames.append(to_pil(widget.grab(crop) if crop else widget.grab()))
    stamps.append(0.0)
    action()
    while time.monotonic() - start < seconds:
        pump(33)
        frames.append(to_pil(widget.grab(crop) if crop else widget.grab()))
        stamps.append(time.monotonic() - start)
    for _ in range(12):  # hold the end state
        frames.append(frames[-1])
        stamps.append(stamps[-1] + 0.05)
    scale = width / frames[0].width
    size = (width, round(frames[0].height * scale))
    small = [f.resize(size, Image.LANCZOS).quantize(colors=128, method=Image.Quantize.MEDIANCUT) for f in frames]
    durations = [max(20, round((stamps[i + 1] - stamps[i]) * 1000)) for i in range(len(stamps) - 1)] + [800]
    small[0].save(out, save_all=True, append_images=small[1:], duration=durations, loop=0, optimize=True)
    return out


def main(data: Path, out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    studio = Studio(data / "data")
    window = MainWindow(studio)
    window.resize(1280, 800)
    window.show()
    window.show_dashboard()
    pump(900)
    made = []
    lib = window.start

    # 1. hovering a cover in the collection
    lib.scroll.verticalScrollBar().setValue(470)
    pump(300)
    card = lib.grid.cards[1]
    area = QRect(card.mapTo(window, card.rect().topLeft()), card.size()).adjusted(-40, -20, 40, 10)

    def hover_in_out():
        card.enterEvent(None)
        QTimer.singleShot(900, lambda: card.leaveEvent(None))

    made.append(record(window, hover_in_out, 1.6, out / "hover-cover.gif", area, width=360))

    # 2. opening a publication from the library
    lib.scroll.verticalScrollBar().setValue(0)
    pump(300)
    made.append(record(window, lambda: lib.continue_btn.click(), 1.4, out / "open-publication.gif", width=760))
    ws = window.workspace
    waited = 0
    while ws.page_count == 0 and waited < 30000:
        pump(100)
        waited += 100
    pump(800)

    # 3. changing section from the contents
    def go_lectionary():
        item = ws._find_item("lectionary")
        ws.sidebar.setCurrentItem(item)
        ws._section_clicked(item)

    made.append(record(window, go_lectionary, 1.3, out / "change-section.gif", width=760))

    # 4. replacing the Vicar's photo in place
    ws.canvas.scroll_to("vicar_message")
    ws.sidebar_follow("vicar_message")
    pump(900)
    from tools.sample_art import portrait
    new_photo = portrait(data / "vicar-replacement.png", (600, 680))
    canvas_rect = QRect(ws.canvas.mapTo(window, ws.canvas.rect().topLeft()), ws.canvas.size())
    made.append(record(window, lambda: ws.browse_slot("vicar_photo", path=str(new_photo)), 1.8,
                       out / "replace-image.gif", canvas_rect, width=640))

    # 5. opening a settings category
    from app.ui.settings import SettingsDialog
    dialog = SettingsDialog(studio, window, "church")
    dialog.resize(1280, 800)
    dialog.show()
    pump(600)
    made.append(record(dialog, lambda: dialog.nav.select("office_bearers"), 0.9, out / "settings-category.gif",
                       width=760))
    dialog.dirty = False
    dialog.close()
    window.close()
    return made


if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    for path in main(Path(sys.argv[1]), Path(sys.argv[2])):
        print(path, f"{path.stat().st_size // 1024} KB")
