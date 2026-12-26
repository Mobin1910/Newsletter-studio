# Architecture — Stephanian Koinonia Newsletter Generator

Offline desktop application (Windows, macOS) built with **PySide6**; see
[ADR 0001](adr/0001-desktop-framework.md) for the framework decision.

```
app/
  main.py            entry point (also --print-worker, --self-test, --data-dir)
  paths.py           bundled resources vs per-user data directory
  core/              domain rules, no UI or file formats
    issue_metadata   quarter, months, cover wording, volume suggestion
    section_policy   available/partial/missing/invalid/omitted/excluded, subsections
    themes           palette registry + print-contrast checks
    theme_rotation   no-repeat cycle, recorded palette reuse
    parish_profile   profile schema v2, migration, onboarding, review reminders
    house_style      approved formatting rules (switchable, logged)
    cover_metadata   cover text from issue + profile
  ingestion/
    workbook_parser  quarterly workbook -> content model, messages with sheet/row/field
    template_workbook standard template and synthetic sample from the schema
    documents        DOCX / text-PDF extraction and fixed-rule section mappers
    merge            multi-source merge; conflicts are never resolved silently
  render/
    styles           the Koinonia stylesheet (fixed geometry, colour tokens only)
    sections         HTML builder per section (empty content prints nothing)
    cover            generated cover from artwork + metadata + seal
    fonts            template font import from a previous issue; OFL fallbacks
    engine           generate_newsletter(): compose, print, backgrounds, numbering, checks
    printer / print_worker  QtWebEngine printing in a separate, network-blocked process
    checks           built-in PDF checks (numbering, glyphs, sections, sizes)
  core/richtext      allowlisted rich text for the Vicar's Message (no fonts/colours/styles)
  editor/
    model            EditorSession: validated intents -> audited saves; undo/redo; upload slots; drafts
    document         the issue rendered in editor mode: placeholders, slot trays, statuses
  services/studio.py the administrator workflow (used by the UI and the self-test)
  storage/           app_store (local data, managed assets, history), backup (AES-GCM)
  ui/
    main_window      start page (issues) and the workspace
    workspace        toolbar, section list, source tray, generate/export
    canvas           QWebEngineView + WebChannel bridge; offline interceptor; no navigation
assets/editor/       canvas page script (editor.js), pagination (paginate.js), editor-only styles
config/              section catalogue, workbook schema, palettes, rotation
assets/fonts/        open-licence fonts (OFL)
samples/             standard workbook template + synthetic sample
legacy_q4/           the one-off Oct-Dec 2026 scripts (historical baseline)
tools/q4_regression.py  renders the private Q4 sources with the app for comparison
packaging/           PyInstaller spec, Windows installer, macOS DMG script
```

## Flow of one issue

1. `Studio.create_issue` — quarter, year, suggested volume.
2. `add_workbook` / `add_document` — sources are parsed immediately; the
   extracted content and messages are saved with the issue (originals are not
   kept unless the administrator opts in).
3. `content_state` — merge sources (conflicts listed), apply manual content,
   apply house-style rules (logged), assess every section and subsection.
4. Review — decisions (`omit`, `exclude`), conflict resolutions and audited
   manual corrections are stored in the issue record.
5. `choose_theme` — automatic or manual within the no-repeat rule.
6. `generate_preview` — `render.engine.generate_newsletter` prints only the
   resolved sections in catalogue order; page breaks follow `continues_after`;
   footers are numbered after final assembly; checks run on the result.
7. `export_preview` — copies the checked preview to the chosen file (never
   overwriting without confirmation) and **only then** records the palette in
   history. Regeneration reuses the issue's palette and volume.

## The workspace canvas

The canvas shows the issue rendered by the same section builders and stylesheet as the PDF, in *editor
mode* (`RenderContext.editor=True`), which only adds `data-*` field references and editor-only elements.
`paginate.js` flows the sections into A4 sheets using the stylesheet's own break rules, after fonts and
images have loaded and always at 100% (zoom scales the finished sheets), so the canvas pages match the PDF.
The page sends intents over Qt WebChannel; `EditorSession` validates them and saves through `Studio`
(`save_section_content`, `save_profile_part`, `set_cover`), and the canvas is re-rendered. See
[ADR 0002](adr/0002-document-editing-canvas.md).

## Local data

Per-user folder (`%APPDATA%\StephanianKoinonia`, `~/Library/Application Support/
StephanianKoinonia`, `~/.local/share/StephanianKoinonia`): `settings.json`,
`parish-profile.json`, `theme-history.json`, `assets/` (managed copies named by
content hash), `issues/<id>/issue.json` (+ drafts, optional source copies),
`work/` (temporary; cleared after each generation). Backups are AES-256-GCM
encrypted ZIPs of this folder (password via scrypt).

## Offline guarantees

* No remote URLs in generated HTML; fonts and images are local files.
* The print worker blocks every non-`file:`/`data:` request and reports it;
  any blocked request fails the built-in checks.
* Tested: a local HTTP server receives zero requests during printing; the
  frozen build passes `--self-test` inside a Linux network namespace with no
  network interface.
