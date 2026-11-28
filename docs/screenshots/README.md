# Screenshots

All screenshots use the fictional parish in `tests/fixtures.py`. No real parish data appears in them.

| Folder | What it is |
|---|---|
| [`workspace/`](workspace/) | **Current** interface. Regenerated with `QT_QPA_PLATFORM=offscreen python tools/workspace_screenshots.py docs/screenshots/workspace` |
| [`reference/1-document-workspace/`](reference/1-document-workspace/) | First document-first workspace (commit `e46b31a`), before the design system |
| [`reference/2-park-ui/`](reference/2-park-ui/) | After adopting Park UI tokens and components (commit `fad7ded`) |

The folders in `reference/` are frozen snapshots for before/after comparison; they are never regenerated.

## What each shot shows

| File | Scene |
|---|---|
| `00a-start-page` | Start page: continue an issue, start a new one, issue history |
| `00b-settings` | Parish profile and settings (secondary window) |
| `01-workspace` | Full workspace: toolbar, section list, A4 canvas |
| `02a-cover-empty-slot` | Cover with no artwork yet: drop or browse |
| `02b-cover-artwork-position-zoom` | Cover artwork with drag-to-position and zoom tools |
| `03-vicar-rich-text-editing` | Vicar's Message being edited in place, format bar |
| `04a-table-cell-editing` | A table cell edited in place, row tools |
| `04b-table-record-editor` | Record editor for a composite entry (a lectionary service) |
| `05a-upload-slot-empty` | Empty upload slots in a section's tray (Vicar's photo, signature) |
| `05b-upload-slot-filled-with-warning` | Filled slot with a low-resolution warning |
| `05c-upload-slot-filled-qr` | Payment QR slot with Replace / Remove |
| `06-missing-content` | Sections that still need information, shown where they belong |
| `07-long-newsletter` | A long issue at 50% zoom (paginated like the PDF) |
| `08-generated-pdf` | The generated PDF, inspected before export |
