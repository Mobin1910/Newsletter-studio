"""QtWebEngine (Chromium) HTML -> PDF worker, run in its own process.

    python -m app.render.print_worker job.json            (development)
    <installed app> --print-worker job.json               (packaged app)

job.json: {"jobs": [{"html": path, "pdf": path, "page": [w_pt, h_pt],
                     "margins": [left, top, right, bottom]}], "result": path}

Only local content can load: every non-file/data URL is blocked and counted,
so generation works offline and never contacts the network.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ALLOWED_SCHEMES = {"file", "data", "qrc", "blob", "about"}


def run(job_file: str) -> int:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    flags = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (flags + " --disable-gpu --no-sandbox "
                                                "--disable-background-networking --disable-component-update").strip()
    from PySide6.QtCore import QMarginsF, QSizeF, QTimer, QUrl
    from PySide6.QtGui import QPageLayout, QPageSize
    from PySide6.QtWebEngineCore import (QWebEnginePage, QWebEngineProfile, QWebEngineSettings,
                                         QWebEngineUrlRequestInterceptor)
    from PySide6.QtWidgets import QApplication

    spec = json.loads(Path(job_file).read_text(encoding="utf-8"))
    jobs = list(spec["jobs"])
    result = {"ok": False, "blocked_requests": [], "printed": [], "error": ""}

    class OfflineInterceptor(QWebEngineUrlRequestInterceptor):
        def interceptRequest(self, info):  # noqa: N802 (Qt API)
            url = info.requestUrl()
            if url.scheme() not in ALLOWED_SCHEMES:
                result["blocked_requests"].append(url.toString())
                info.block(True)

    app = QApplication.instance() or QApplication(sys.argv[:1])
    profile = QWebEngineProfile()  # off-the-record: no cache or cookies written to disk
    interceptor = OfflineInterceptor()
    profile.setUrlRequestInterceptor(interceptor)
    settings = profile.settings()
    # Remote URLs are allowed to reach the interceptor so that every attempt is blocked
    # *and recorded* there (Chromium's own policy would drop them silently).
    settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True)
    settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True)
    settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, False)
    page = QWebEnginePage(profile)
    state = {"current": None}

    def finish(ok: bool, error: str = "") -> None:
        result["ok"], result["error"] = ok, error
        Path(spec["result"]).write_text(json.dumps(result), encoding="utf-8")
        app.exit(0 if ok else 1)

    def next_job() -> None:
        if not jobs:
            finish(True)
            return
        state["current"] = jobs.pop(0)
        page.load(QUrl.fromLocalFile(str(Path(state["current"]["html"]).resolve())))

    def loaded(ok: bool) -> None:
        job = state["current"]
        if not ok:
            finish(False, f"Could not load {job['html']}")
            return
        w, h = job["page"]
        left, top, right, bottom = job["margins"]
        layout = QPageLayout(QPageSize(QSizeF(w, h), QPageSize.Unit.Point, "", QPageSize.SizeMatchPolicy.ExactMatch),
                             QPageLayout.Orientation.Portrait, QMarginsF(left, top, right, bottom),
                             QPageLayout.Unit.Point)
        # Give web fonts a moment to finish loading before printing.
        QTimer.singleShot(150, lambda: page.printToPdf(str(Path(job["pdf"]).resolve()), layout))

    def printed(path: str, ok: bool) -> None:
        if not ok:
            finish(False, f"Printing failed for {path}")
            return
        result["printed"].append(path)
        next_job()

    page.loadFinished.connect(loaded)
    page.pdfPrintingFinished.connect(printed)
    QTimer.singleShot(0, next_job)
    QTimer.singleShot(int(spec.get("timeout_s", 300)) * 1000, lambda: finish(False, "Timed out while printing."))
    code = app.exec()
    del page
    return code


if __name__ == "__main__":
    sys.exit(run(sys.argv[1]))
