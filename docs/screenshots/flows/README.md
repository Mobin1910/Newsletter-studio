# User flows, step by step

Every journey through Newsletter Studio, captured step by step at 1440 × 900 from the running application.
The data is synthetic: a fresh install for flows 1–2, and the sample library (`tools/sample_library.py`)
for flows 3–6. Dialogs and menus are shown over the window as they appear on screen.

To regenerate (about ten minutes; `FLOWS=36` limits the run to some flows):

```
QT_QPA_PLATFORM=offscreen python tools/flow_screenshots.py docs/screenshots/flows
```

## 1. First run: Parish Setup ([`01-first-run/`](01-first-run/))

| Step | |
|---|---|
| 01 | The library before setup: one historical issue, and *Start parish setup* |
| 02–03 | Church identity, empty and then filled in |
| 04–09 | Publication identity, addresses, office bearers (adding a person), giving, the Vicar's photo, the template |
| 10 | Setup finished: *Begin this quarter's issue* |

## 2. A new issue ([`02-new-issue/`](02-new-issue/))

| Step | |
|---|---|
| 01 | The New issue dialog: quarter, year and a suggested volume |
| 02 | The empty issue on its pages, with the progress header and contents |
| 03–04 | The Sources tray, then the quarterly workbook imported (sections fill in) |
| 05–06 | The cover waiting for artwork, then the artwork placed, with position and zoom |
| 07 | What is left, expanded in the progress header |
| 08–09 | A fresh install approves only Purple, which the last issue used, so Generate asks for a second approved palette; approving one in Settings |
| 10 | Generate lists the sections that still block it |

## 3. Editing on the page ([`03-editing-on-the-page/`](03-editing-on-the-page/))

| Step | |
|---|---|
| 01–03 | The Vicar's Message; text selected with the format bar; bold applied |
| 04 | A photo selected: *Replace…* / *Remove* |
| 05 | A table cell being edited, with the row tools |
| 06 | The record editor for a lectionary service |
| 07–08 | The contents' right-click menu: *Leave out of this issue*; the subsection is gone |
| 09–11 | The issue menu, palette choices and the volume number |
| 12 | Undo brings the subsection back |

## 4. Generate and export ([`04-generate-and-export/`](04-generate-and-export/))

| Step | |
|---|---|
| 01 | Every section complete or left out: *Ready to generate* |
| 02 | Generating (progress in the status bar) |
| 03–04 | The generated PDF checked page by page, including the cover |
| 05 | Exported |
| 06 | Back in the library, the issue is now *Exported* |

## 5. The library ([`05-library/`](05-library/))

| Step | |
|---|---|
| 01–02 | The cover gallery and the list view |
| 03–04 | The *Shared* filter and a search |
| 05 | An issue's actions |
| 06 | Share: copy the PDF, show it in its folder or save a copy; marking it shared is a separate choice |
| 07 | Duplicate as a new draft (quarterly content is not copied) |
| 08 | Archived issues |
| 09 | Delete asks first |

## 6. Settings ([`06-settings/`](06-settings/))

Every page, in order:
- 01–10: the parish profile and its annual review (church identity, publication identity, contacts, office bearers, organisations, prayer groups, fellowships, giving, the Parish Directory App, the Vicar's photo and signature).
- 11–15: the template, colour palettes, formatting conventions, backup and restore, and storage with the motion setting.
- 16: adding a record shows the save bar.
