# ADR 0001 — Desktop framework: PySide6 with QtWebEngine

**Status:** Accepted (2026-11-28)

## Context

The Oct–Dec 2026 newsletter was produced by a Python pipeline: Python extracted
the content, generated HTML/CSS, printed it with Playwright's Chromium (driven
from Node) and merged pages with pypdf. That output is the visual reference. The
product must be an installable, fully offline Windows/macOS application that
needs no Python, Node, Playwright or separately installed Chromium.

## Options compared

| | PySide6 (Qt) | Tauri | Electron |
|---|---|---|---|
| Reuses the Python domain, ingestion and validation code | Directly, in the same process | Only through a separately bundled Python sidecar | Only through a separately bundled Python sidecar |
| HTML/CSS → PDF engine | **QtWebEngine is Chromium**, included in PySide6 (`QWebEnginePage.printToPdf`) | Uses the system web view (WebView2 / WKWebView); no consistent PDF printing → would still need a bundled Chromium | Chromium `printToPDF`, but driven from JavaScript |
| Runtimes to bundle | One (Python + Qt, including Chromium) | Rust shell + Python sidecar + Chromium | Node/Electron + Python sidecar |
| PDF preview | QtPdf (built in) | Extra library | pdf.js |
| Packaging | PyInstaller (Windows .exe via Inno Setup, macOS .app/.dmg) | Tauri bundler + sidecar packaging | electron-builder + sidecar packaging |
| Offline | Yes; network requests blocked by an interceptor in the print worker | Yes, but the web view varies by OS version | Yes |
| Approximate size | ~540 MB unpacked (Chromium is ~200 MB of it) | Smallest shell, but the Python + Chromium sidecar removes the advantage | Largest (two runtimes + Chromium) |
| Maintenance | One language, one toolchain | Rust + Python + JS | JS + Python |

## Evidence gathered before deciding

A spike printed the template's HTML/CSS with QtWebEngine in this environment:
* Page size and margins are exact when passed through `QPageLayout`
  (text at x = 36.0 pt, top = 48.75 pt). QtWebEngine ignores CSS `@page`
  margins, so the renderer passes them explicitly.
* Pages are transparent, so the existing technique of merging the page
  background underneath with pypdf still works.
* Fonts embed; Malayalam shapes correctly with Noto Sans Malayalam.
* The page height is rounded to 840.96 pt, which the footer layout accounts for.

## Decision

Use **PySide6** for the user interface **and** as the PDF engine
(QtWebEngine = Chromium). Keep the existing Python domain, ingestion,
rendering techniques and validation. Printing runs in a separate worker process
(the packaged app re-invokes itself with `--print-worker`) so a renderer
problem can never freeze or crash the window. Every non-local URL is blocked
and recorded by the worker.

## Consequences

* End users install one application; no Python, Node or Chromium setup.
* Installer size is dominated by Chromium; unused Qt modules are excluded.
* The renderer no longer depends on Node/Playwright (the legacy Q4 scripts in
  `legacy_q4/` still do, as the historical baseline).
* Rendering differences between Playwright's Chromium and QtWebEngine's
  Chromium should be verified with `tools/q4_regression.py` once the private
  Q4 sources are available.
