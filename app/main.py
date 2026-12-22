"""Application entry point.

    python -m app                 start the desktop application
    <app> --print-worker job.json run the PDF print worker (used internally)
    <app> --data-dir PATH         use another data folder (portable use, testing)
    <app> --self-test [FOLDER]    generate a synthetic newsletter offline and check it (CI / support)
"""
from __future__ import annotations

import os
import sys


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    if "--print-worker" in argv:
        from .render.print_worker import run
        return run(argv[argv.index("--print-worker") + 1])
    if "--self-test" in argv:
        from .selftest import run as self_test
        index = argv.index("--self-test")
        return self_test(argv[index + 1] if len(argv) > index + 1 else None)
    if "--data-dir" in argv:
        os.environ["KOINONIA_DATA_DIR"] = argv[argv.index("--data-dir") + 1]
    os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-background-networking")
    from PySide6.QtWidgets import QApplication
    from .services.studio import Studio
    from .ui.icons import install_design_system
    from .ui.main_window import MainWindow
    from .version import APP_NAME

    app = QApplication(argv[:1])
    app.setApplicationName(APP_NAME)
    install_design_system(app)
    studio = Studio()
    window = MainWindow(studio)
    window.show()
    window.show_dashboard()
    if studio.needs_onboarding():
        window.first_run()
    else:
        window.check_handover()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
