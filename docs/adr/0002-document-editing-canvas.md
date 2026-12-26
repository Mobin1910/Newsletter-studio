# ADR 0002 — Document-first workspace and editing canvas

**Status:** Accepted (2026-11-28)

## Context

The first release guided the administrator through a seven-step wizard
(issue details → upload → check → review → palette and cover → generate →
preview). Content could only be corrected in spreadsheet-like dialogs and the
newsletter itself was seen only as a finished PDF. The redesign makes the
newsletter the interface: the administrator reviews, corrects and completes the
issue on the pages themselves.

Constraints:

* The Koinonia output is the design source of truth. The generation engine
  (`app/render`) must not be rewritten for the editor's convenience.
* Edits must go into the existing structured content model
  (`issue.manual_content`, the parish profile) with the audit trail kept
  (`issue.corrections`).
* Fully offline: no CDN, remote font, analytics or online API.
* Editor-only controls must never print.

## Options considered

| | Native Qt widgets imitating pages | PDF preview with overlays | **HTML renderer in QtWebEngine + Python bridge** |
|---|---|---|---|
| Fidelity to the printed issue | A re-implementation of the layout; drifts from the template | Exact | Same HTML/CSS, fonts and colours as the print path |
| Editing in place | Possible but every section re-built | Overlays must be mapped to PDF coordinates after every print (slow, brittle) | Natural: the markup carries field references |
| Live reflow | Manual | A full print per edit (seconds) | Immediate (layout in the same Chromium) |
| New dependencies | None | None | None (QtWebEngine and QtWebChannel ship with PySide6) |

## Decision

The canvas is a `QWebEngineView` showing the issue rendered by the **same
section builders and stylesheet** used for printing (`render.sections`,
`render.styles`, `render.cover`), in an *editor mode*:

1. **One renderer, two modes.** `RenderContext.editor` (default `False`) adds
   `data-*` field references and editor-only elements (class `ed-only`). With
   `editor=False` the builders produce exactly the markup they produced before;
   a test compares the print markup against the previous output, and another
   asserts the print HTML contains no editor attributes or classes.
2. **Pagination in the canvas.** A local script (`app/editor/web/paginate.js`)
   flows the rendered sections into A4 sheets (595.32 × 841.92 pt, body box
   36 / 48.8 / 35.88 / 64 pt, i.e. the print margins and Qt's 840.96 pt page),
   honouring the stylesheet's own `break-before/after/inside` rules (read from
   the computed style), repeating table headers, splitting row-spanned date
   groups and long paragraphs, drawing the page background and the "PAGE N"
   footer. The generated PDF remains authoritative; the canvas is a faithful
   preview that may differ by a line where Chromium's print fragmentation
   differs (documented limitation, checked in tests against the real PDF).
3. **Bridge.** `QWebChannel` (its script is loaded from Qt's built-in resource
   `qrc:///qtwebchannel/qwebchannel.js`) exposes a `CanvasBridge` object. The
   page never writes files; it sends *intents*: `commit(section, path, value)`,
   `recordAction(section, list, index, action)`, `uploadSlot(slot, name, data)`,
   `browseSlot(slot)`, `decide(key, decision)`, `resolveConflict(...)`,
   `attachDocument(section)`, `cropCover(...)`, `visibleSection(id)`.
4. **Validated, audited writes.** Python (`app/editor/model.py`) validates each
   intent against the catalogue and workbook schema, applies it to a copy of the
   current section content and saves through `Studio.save_section_content`
   (audited diff) or the profile store. Rich text is sanitised to an allowlist
   (`b, i, u, a[href http/https/mailto], br, ul/ol/li`, paragraph alignment)
   — no fonts, colours or styles are accepted. Malayalam text is stored
   unchanged; the legacy-sequence display mapping is still applied only when
   rendering.
5. **No lost edits on re-render.** Every commit is persisted before the canvas
   re-renders. The field being typed in is also sent as a draft every 1.5 s
   (`issues/<id>/drafts/editing.json`) and offered for recovery on reopen.
   Re-rendering restores the scroll position and active section.
6. **Undo/redo** is a Python-side stack of whole-value snapshots per target
   (issue section, profile field, cover). Undo and redo are themselves saved
   through the audited path, so the correction history records them.
7. **Uploads.** Drag-and-drop is read in the page (FileReader) and sent to
   Python as bytes; *Browse* opens a native dialog. Python checks the image,
   copies it into the managed asset store (content-hashed) and stores the
   reference in the issue (cover) or the parish profile (Vicar's photo and
   signature, payment QR, directory-app panel and QR codes, seal). Resolution
   warnings are computed from the printed size of the slot.
8. **Editor-only chrome never prints** because the print path never runs in
   editor mode; editor styles are in a separate stylesheet that is not part of
   `render.styles`. Tests print the issue and check the PDF for slot text,
   outlines and toolbar labels.

Complex, composite records (a lectionary service, an event with a time, a
Secretary's Desk announcement, a prayer meeting) are edited in a contextual
record editor that opens on the page next to the record, listing the record's
schema fields. One-to-one table cells and paragraphs are edited directly on the
page.

## Consequences

* The wizard is retired; the workspace (toolbar, catalogue-driven section list,
  canvas, source tray) is the primary flow. History, settings, backup/restore
  and palette management remain secondary windows.
* The same Chromium lays out the canvas and the PDF, so fonts, Malayalam
  shaping and colours match.
* The JavaScript is small, local and has no third-party libraries.
* Pagination in the canvas approximates print fragmentation; page counts are
  compared with the generated PDF in tests.

## Verification

* Canvas pages compared with the generated PDF section by section and page by page (start and end text of
  every page) for the sample issue and for a long issue (9-paragraph Vicar's Message with a Malayalam paragraph
  split across pages, 30 services, 45 prayer meetings with spanned dates): identical, including at 50% zoom.
  `tests/test_ui_smoke.py` asserts equal page counts; the self-test repeats the check in installed builds.
* The PDF of an edited issue contains no editor text (slot labels, buttons, statuses).
* The canvas makes no network requests: remote URLs injected into the page are blocked and never reach a
  local test server, and links do not navigate.

## Known limitations

* Canvas pagination emulates Chromium's print fragmentation. It matched in every case tested, but content
  without a natural break (for example one table row taller than a page) may break differently by a line;
  the generated PDF is authoritative and its page count is shown after generation.
* Rich formatting is limited to the Vicar's Message. Other free text keeps line breaks only.
* The cover crop is pan and zoom; there is no rotation.
* Edits to parish-profile information made in the workspace are recorded in the open issue's correction
  history (as `parish:<part>`); the profile itself keeps only the current values, as before.
* While a section still needs information, its placeholder takes space on the page, so the page layout is
  marked provisional until it is completed or left out.
