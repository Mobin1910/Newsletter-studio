# PyInstaller build definition for Stephanian Koinonia Newsletter Generator.
#   pyinstaller packaging/koinonia.spec --noconfirm
# Produces dist/StephanianKoinonia/ (Windows/Linux) or dist/Stephanian Koinonia.app (macOS).
import sys
from pathlib import Path

ROOT = Path(SPECPATH).parent
NAME = "StephanianKoinonia"

datas = [(str(ROOT / "config"), "config"), (str(ROOT / "assets"), "assets"), (str(ROOT / "samples"), "samples")]
hidden = ["PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebChannel", "PySide6.QtSvg", "PySide6.QtPdf", "PySide6.QtPdfWidgets",
          "openpyxl.cell._writer", "docx", "pypdf", "fontTools.ttLib", "cryptography.hazmat.primitives.kdf.scrypt"]
# Qt modules the application never uses (keeps the installer smaller).
excludes = ["PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.Qt3DExtras", "PySide6.Qt3DInput", "PySide6.Qt3DLogic",
            "PySide6.Qt3DAnimation", "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtGraphs",
            "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets", "PySide6.QtQuick3D", "PySide6.QtBluetooth",
            "PySide6.QtNfc", "PySide6.QtSensors", "PySide6.QtSerialPort", "PySide6.QtLocation",
            "PySide6.QtPositioning", "PySide6.QtRemoteObjects", "PySide6.QtScxml", "PySide6.QtSql",
            "PySide6.QtTest", "PySide6.QtTextToSpeech", "PySide6.QtSpatialAudio", "PySide6.QtHttpServer",
            "PySide6.QtDesigner", "PySide6.QtUiTools", "tkinter", "pdfplumber", "pdfminer", "PyInstaller",
            "numpy"]

a = Analysis([str(ROOT / "packaging" / "launch.py")], pathex=[str(ROOT)], datas=datas, hiddenimports=hidden,
             excludes=excludes, noarchive=False)


def _unused(dest: str) -> bool:
    """Qt files the app never loads. Chromium itself needs Qml/Quick/WebChannel/Positioning, so those stay."""
    d = dest.replace("\\", "/")
    if "/Qt/qml/" in d or d.endswith("/Qt/qml"):
        return True
    for lib in ("Quick3D", "QuickControls2", "QuickDialogs2", "QuickTimeline", "QuickParticles", "ShaderTools",
                "QuickVectorImage", "QuickEffects", "QuickLayouts"):
        if f"Qt6{lib}" in d or f"Qt{lib}" in d:
            return True
    if "/Qt/translations/" in d and "qtwebengine_locales" not in d:
        name = d.rsplit("/", 1)[-1]
        return not name.endswith("_en.qm")
    if "qtwebengine_locales/" in d:
        return not d.endswith(("en-US.pak", "en-GB.pak"))
    return False


a.binaries = [b for b in a.binaries if not _unused(b[0])]
a.datas = [d for d in a.datas if not _unused(d[0])]
pyz = PYZ(a.pure)
icon = None
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=NAME, console=False, icon=icon,
          # A console is useful for --self-test output in CI; the window app ignores it.
          disable_windowed_traceback=False, argv_emulation=False)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name=NAME)
if sys.platform == "darwin":
    app = BUNDLE(coll, name="Stephanian Koinonia.app", icon=icon,
                 bundle_identifier="org.stephanian.koinonia.newsletter",
                 info_plist={"NSHighResolutionCapable": True, "CFBundleShortVersionString": "0.1.0",
                             "LSMinimumSystemVersion": "11.0"})
