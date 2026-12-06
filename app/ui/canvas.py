"""The document canvas: the issue rendered on pages, edited in place.

A ``QWebEngineView`` shows the page built by ``editor.document``; the page
talks to ``CanvasBridge`` over Qt WebChannel. The bridge turns intents into
``EditorSession`` calls and returns plain-language errors. The canvas uses an
off-the-record profile whose request interceptor blocks every non-local URL,
and links on the page never navigate, so the workspace stays offline.
"""
from __future__ import annotations

import base64
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Callable

if sys.platform.startswith("linux") and hasattr(os, "geteuid") and os.geteuid() == 0:
    # Chromium refuses to start its sandbox as root (containers, CI); harmless elsewhere.
    flags = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
    if "--no-sandbox" not in flags:
        os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (flags + " --no-sandbox").strip()

from PySide6.QtCore import QObject, QTimer, QUrl, Signal, Slot  # noqa: E402
from PySide6.QtWebChannel import QWebChannel  # noqa: E402
from PySide6.QtWebEngineCore import (QWebEnginePage, QWebEngineProfile, QWebEngineSettings,  # noqa: E402
                                     QWebEngineUrlRequestInterceptor)
from PySide6.QtWebEngineWidgets import QWebEngineView  # noqa: E402

from ..editor.document import EditorDocument, payload_json  # noqa: E402
from ..editor.model import EditError  # noqa: E402
from ..render.cover import CoverCrop  # noqa: E402
from ..services.studio import WorkflowError  # noqa: E402

LOCAL_SCHEMES = {"file", "data", "qrc", "blob", "about"}


class OfflineInterceptor(QWebEngineUrlRequestInterceptor):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.blocked: list[str] = []

    def interceptRequest(self, info):  # noqa: N802 (Qt API)
        url = info.requestUrl()
        if url.scheme() not in LOCAL_SCHEMES:
            self.blocked.append(url.toString())
            info.block(True)


class CanvasPage(QWebEnginePage):
    """Keeps the canvas on its own page: links and dropped files never navigate away."""

    def __init__(self, profile, parent=None):
        super().__init__(profile, parent)
        self.console: list[str] = []
        self.navigations = 0
        self.refused: list[str] = []

    def acceptNavigationRequest(self, url, nav_type, is_main_frame):  # noqa: N802 (Qt API)
        if not is_main_frame:
            return False
        self.navigations += 1
        if self.navigations == 1:  # the canvas page itself (setHtml)
            return True
        self.refused.append(url.toString())
        return False

    def javaScriptConsoleMessage(self, level, message, line, source):  # noqa: N802 (Qt API)
        self.console.append(f"{source}:{line}: {message}")


class CanvasBridge(QObject):
    """Object published to the page as ``bridge``. Every slot returns '' or a plain-language error."""
    updated = Signal(str)

    def __init__(self, workspace):
        super().__init__()
        self.ws = workspace
        self.page_count = 0
        self.ready_flag = False

    # -- helpers
    def _do(self, fn: Callable[[], object], refresh: bool = True) -> str:
        try:
            change = fn()
        except (EditError, WorkflowError, ValueError) as exc:
            return str(exc)
        except OSError as exc:
            return f"The file could not be read or saved: {exc}"
        if refresh:
            self.ws.after_change(change)
        return ""

    @property
    def session(self):
        return self.ws.session

    # -- lifecycle
    @Slot()
    def ready(self) -> None:
        self.ready_flag = True
        self.ws.refresh_canvas()

    @Slot()
    def refresh(self) -> None:
        self.ws.refresh_canvas()

    @Slot(str)
    def rendered(self, pages: str) -> None:
        self.page_count = int(pages or 0)
        self.ws.canvas_rendered(self.page_count)

    @Slot(str)
    def pageMap(self, pages: str) -> None:  # noqa: N802
        self.ws.set_page_map(json.loads(pages or "{}"))

    @Slot(str)
    def activeSection(self, section_id: str) -> None:  # noqa: N802
        self.ws.sidebar_follow(section_id)

    @Slot(str)
    def editing(self, flag: str) -> None:
        self.ws.set_editing(flag == "1")

    # -- text
    @Slot(str, str, str, result=str)
    def commit(self, path: str, kind: str, value: str) -> str:
        self.session.clear_draft()
        return self._do(lambda: self.session.commit_field(path, value, kind))

    @Slot(str, str, str, result=str)
    def draft(self, path: str, kind: str, value: str) -> str:
        if value:
            self.session.save_draft(path, kind, value)
        else:
            self.session.clear_draft()
        return ""

    @Slot(str, str, result=str)
    def splitParagraph(self, path: str, fragments: str) -> str:  # noqa: N802
        self.session.clear_draft()
        return self._do(lambda: self.session.split_paragraph(path, json.loads(fragments)))

    @Slot(str, str, result=str)
    def mergeParagraph(self, path: str, current: str) -> str:  # noqa: N802
        self.session.clear_draft()
        return self._do(lambda: self.session.merge_paragraph(path, current))

    @Slot(str, str, result=str)
    def align(self, path: str, alignment: str) -> str:
        return self._do(lambda: self.session.set_alignment(path, alignment))

    # -- records
    @Slot(str, result=str)
    def recordForm(self, path: str) -> str:  # noqa: N802
        try:
            list_path = path
            fields = self.session.record_fields(list_path)
            is_record = path.rstrip("/").split("/")[-1].isdigit() or path.startswith("@") and \
                path.lstrip("@") in ("contacts", "payments", "directory_app") or path == "vicar_message"
            values = self.session.record_values(path) if is_record else {}
        except (EditError, KeyError, IndexError, ValueError) as exc:
            return json.dumps({"error": str(exc)})
        title, note = self.ws.record_title(path)
        return json.dumps({"fields": fields, "values": values, "title": title, "note": note}, ensure_ascii=False)

    @Slot(str, str, str, result=str)
    def recordAction(self, path: str, action: str, values: str) -> str:  # noqa: N802
        data = json.loads(values or "{}")
        return self._do(lambda: self.session.record_action(path, action, data if data else None))

    # -- review
    @Slot(str, str, result=str)
    def decide(self, key: str, decision: str) -> str:
        return self._do(lambda: self.session.decide(key, decision or None))

    @Slot(str, str, result=str)
    def resolveConflict(self, section: str, choice: str) -> str:  # noqa: N802
        return self._do(lambda: self.ws.studio.resolve_conflict(self.ws.issue_id, section, choice))

    @Slot(str, result=str)
    def attachDocument(self, section: str) -> str:  # noqa: N802
        QTimer.singleShot(0, lambda: self.ws.tray.attach_document(section))
        return ""

    @Slot(str, result=str)
    def openProfile(self, section: str) -> str:  # noqa: N802
        QTimer.singleShot(0, lambda: self.ws.open_profile(section))
        return ""

    @Slot(str, result=str)
    def markReviewed(self, category: str) -> str:  # noqa: N802
        return self._do(lambda: self.ws.studio.mark_profile_reviewed(category))

    # -- slots
    @Slot(str, str, result=str)
    def browseSlot(self, slot: str, label: str) -> str:  # noqa: N802
        QTimer.singleShot(0, lambda: self.ws.browse_slot(slot, label))
        return ""

    @Slot(str, str, str, str, result=str)
    def uploadSlot(self, slot: str, label: str, filename: str, data: str) -> str:  # noqa: N802
        try:
            raw = base64.b64decode(data, validate=True)
        except ValueError:
            return "The dropped file could not be read."
        folder = Path(tempfile.mkdtemp(prefix="koinonia-drop-", dir=str(self.ws.studio.store.new_work_dir("drop"))))
        target = folder / Path(filename).name
        target.write_bytes(raw)
        self.ws.document.just_placed = slot
        return self._do(lambda: self.session.set_slot(slot, target, label))

    @Slot(str, result=str)
    def removeSlot(self, slot: str) -> str:  # noqa: N802
        return self._do(lambda: self.session.remove_slot(slot))

    @Slot(str, result=str)
    def cropCover(self, crop: str) -> str:  # noqa: N802
        return self._do(lambda: self.session.set_crop(CoverCrop.from_dict(json.loads(crop))))

    @Slot(str, result=str)
    def setCoverOverlay(self, overlay: str) -> str:  # noqa: N802
        return self._do(lambda: self.session.set_cover_overlay(overlay))

    @Slot(result=str)
    def copyArtworkPrompt(self) -> str:  # noqa: N802
        """Copy the bundled ChatGPT prompt; on failure, show it for copying by hand. Never touches the network."""
        return json.dumps({"ok": self.ws.copy_artwork_prompt()})

    @Slot()
    def previewArtworkPrompt(self) -> None:  # noqa: N802
        QTimer.singleShot(0, lambda: self.ws.show_artwork_prompt())


class DocumentCanvas(QWebEngineView):
    def __init__(self, workspace, parent=None):
        super().__init__(parent)
        self.profile_ = QWebEngineProfile(self)  # off the record: nothing is cached on disk
        self.interceptor = OfflineInterceptor(self)
        self.profile_.setUrlRequestInterceptor(self.interceptor)
        self.page_ = CanvasPage(self.profile_, self)
        self.profile_.setParent(self.page_)  # released after the page, as QtWebEngine requires
        settings = self.page_.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True)  # so they are seen and blocked
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows, False)
        settings.setAttribute(QWebEngineSettings.WebAttribute.PluginsEnabled, False)
        self.setPage(self.page_)
        self.bridge = CanvasBridge(workspace)
        self.channel = QWebChannel(self)
        self.channel.registerObject("bridge", self.bridge)
        self.page_.setWebChannel(self.channel)
        self.setAcceptDrops(True)
        self.page_.setHtml(EditorDocument.page_html(), QUrl(EditorDocument.base_url()))

    def push(self, payload: dict) -> None:
        if self.bridge.ready_flag:
            self.bridge.updated.emit(payload_json(payload))

    def scroll_to(self, section_id: str) -> None:
        self.page_.runJavaScript(f"window.ED && ED.scrollTo({json.dumps(section_id)})")

    def finish_editing(self) -> None:
        self.page_.runJavaScript("window.ED && ED.finishEditing()")
