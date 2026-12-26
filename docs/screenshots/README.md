# Screenshots

All screenshots and motion demos use a fictional parish: the fixtures in `tests/fixtures.py` and the
synthetic library built by `tools/sample_library.py`. The library holds four exported issues with real
generated PDFs (one shared, one archived), a draft with artwork, and the historical record. No real
parish data appears.

| Folder | What it is |
|---|---|
| [`workspace/1440x900/`](workspace/1440x900/) and [`workspace/1280x800/`](workspace/1280x800/) | **Current** interface: the editorial publishing studio (design iteration 2). |
| [`motion/`](motion/) | Animated GIFs of real interactions, recorded from the running application. |
| [`reference/1-document-workspace/`](reference/1-document-workspace/) | First document-first workspace (commit `e46b31a`). |
| [`reference/2-park-ui/`](reference/2-park-ui/) | After adopting Park UI tokens and components (commit `fad7ded`). |
| [`reference/3-modern-product/`](reference/3-modern-product/) | Geist, Phosphor, start page and progress card (commit `afbe906`): the state before iteration 2. |

The `reference/` folders are frozen snapshots for before-and-after comparison. They are never
regenerated.

To regenerate the current screenshots, then the motion demos (the first command builds the sample
library into `SAMPLE_FOLDER` if it is empty):

```
QT_QPA_PLATFORM=offscreen python tools/workspace_screenshots.py docs/screenshots/workspace SAMPLE_FOLDER
QT_QPA_PLATFORM=offscreen python tools/motion_demos.py SAMPLE_FOLDER docs/screenshots/motion
```

## Scenes (both sizes)

| File | Scene |
|---|---|
| `01-home-library` | Library: the issue in progress with its real cover, progress, next step and *Continue editing*; the collection below |
| `02-cover-gallery` | The cover gallery, one cover lifted on hover with *Open* and its menu |
| `03-library-filters` | *Exported* filter with a search ("2027") |
| `04-workspace-100` | Workspace at 100 %: compact toolbar, progress header, contents with page numbers |
| `05-workspace-fit-page` | *Fit page* zoom |
| `06a-navigation-expanded` | Progress detail expanded, a section's subsections collapsed |
| `06b-navigation-collapsed` | Contents hidden: the page alone on the desk |
| `07-rich-text-toolbar` | Text selected in the Vicar's Message, format bar at the selection |
| `08-inline-cover-upload` | Cover without artwork: drop or browse in place |
| `09-image-replace-and-crop` | A selected image (church seal) with *Replace…* / *Remove*; cover position, zoom and reset tools |
| `10-missing-content` | Subsections that still need information, shown where they belong |
| `11-settings-office-bearers` | Settings › Office bearers: records with a detail editor and the annual review line |
| `12-settings-parish-identity` | Settings › Church identity |
| `13-settings-publication-design` | Settings › Template and typography |
| `13b-settings-colour-palettes` | Settings › Colour palettes and the rotation |
| `14-onboarding` | First-run parish setup (the same pages, as steps) |
| `15-generated-pdf` | The generated PDF, checked before export |

## Cover composition ([`cover/`](cover/))

Made by `QT_QPA_PLATFORM=offscreen python tools/cover_screenshots.py docs/screenshots/cover` (see [docs/COVER.md](../COVER.md)).

| File | Scene |
|---|---|
| `01-cover-in-the-editor` | The complete cover in the editor: artwork plus the composed seal, title, issue, addresses and contacts |
| `02-cover-editing-tools` | Cover tools: drag to position, zoom, readability overlay, reset, replace, remove |
| `03-artwork-replaced` | Another picture placed; the composition is unchanged |
| `04-artwork-zoomed-and-repositioned` | The picture zoomed and moved; the composition stays put (and a resolution warning) |
| `05-exported-pdf-cover` | Page 1 of the exported PDF |
| `06-longer-information-in-the-editor` / `07-longer-information-pdf` | A long title (wraps to two lines), long addresses and six phone numbers |
| `08-missing-seal-in-the-editor` | No seal in Settings: a placeholder in the editor, nothing invented |
| `09-legibility-warning-for-bright-artwork` | Bright artwork behind the text: the editor warns |
| `10-subtle-readability-overlay` | The optional subtle overlay turned on |
| `11-no-artwork-two-ways-to-supply-it` | No artwork yet: *Create your cover artwork* (copy or preview the ChatGPT prompt) beside *Upload artwork* |
| `12-prompt-preview` | The prompt preview: the exact bundled Markdown file, rendered, with *Copy prompt* |
| `13-prompt-copied-next-steps` | After copying: the five steps (the image is made in ChatGPT, not in Newsletter Studio) |
| `14-artwork-uploaded-and-composed` | The saved image uploaded through the ordinary cover slot, composed under the seal and text |

## Office-bearer handover and the parish setup file ([`handover/`](handover/))

Made by `QT_QPA_PLATFORM=offscreen python tools/handover_screenshots.py docs/screenshots/handover SAMPLE_FOLDER/data`
(see [docs/HANDOVER.md](../HANDOVER.md)). The date is pinned for each scene.

| File | Scene |
|---|---|
| `01-countdown-30-days` / `02-countdown-5-days` / `03-countdown-tomorrow` | The countdown on the home page before 1 April |
| `04-on-1-april-is-the-vicar-the-same-and-the-office-bearers` | The message on opening, on or after 1 April: the Vicar and the office bearers |
| `04b-answered-a-new-vicar` | Answered: a new Vicar, the same office bearers |
| `04c-settings-a-new-vicar-to-enter` | Settings › Vicar's photo and signature, waiting for the new Vicar's name, photo and signature |
| `05-settings-office-bearers-confirmed-for-the-year` | Settings › Office bearers after confirming, with *Download Excel sheet* and *Import from Excel…* |
| `05b-import-office-bearers-from-excel-preview` | The preview before an Excel sheet replaces the office bearers |
| `06-settings-create-parish-setup-file` | Settings › Backup and restore: *Create parish setup file* |
| `07-new-computer-welcome-setup-file-found` | First start on a new computer: the setup file found in Downloads |

## Motion demos

| File | Interaction |
|---|---|
| `hover-cover.gif` | A cover lifts, its shadow spreads and its actions appear; then it settles back |
| `open-publication.gif` | *Continue editing*: the library crossfades into the workspace |
| `change-section.gif` | Choosing a section: the contents highlight glides and the page scrolls to it |
| `replace-image.gif` | Replacing the Vicar's photo: the new image settles into the page without the canvas flashing |
| `settings-category.gif` | Opening another Settings category |

The GIFs are captured with the offscreen renderer, which grabs only a few frames per second, so they
show the start and end states and a frame or two between. On screen the animations run at the
display's frame rate.
