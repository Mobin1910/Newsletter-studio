# Application design system

Newsletter Studio is meant to feel like an **editorial publishing studio**. The newsletter is the
subject, and the interface is the quiet room it is made in. That means:
- warm paper-toned neutrals, deep ink text and one restrained purple;
- an editorial serif for titles over a neutral interface sans;
- hairlines instead of boxes;
- depth only where one thing really sits on another: pages on the desk, covers on the shelf, menus
  over content.

The **printed newsletter is never styled from here**. Its design and colours come from the Koinonia
template and the issue's palette. Every change to the interface is checked against a hash of the
print markup (see *Verification* below).

The component vocabulary (button variants, inputs, menus, focus) started from Park UI in an earlier
iteration. The values below are now the product's own.

**Source of truth in code**

| File | Role |
|---|---|
| [`app/ui/theme.py`](../app/ui/theme.py) | tokens; `qss()` (one Qt stylesheet for every window); `css_variables()` (the same tokens as `--ed-*` CSS variables for the canvas) |
| [`app/ui/icons.py`](../app/ui/icons.py) | font registration, Phosphor icons recoloured per use |
| [`app/ui/motion.py`](../app/ui/motion.py) | the motion primitives and the reduced-motion preference |
| [`assets/editor/editor.css`](../assets/editor/editor.css) | the canvas's editing controls (format bar, image tools, placeholders), using the `--ed-*` tokens |

## Tokens

### Colour

| Token | Value | Used for |
|---|---|---|
| `paper` | `#f6f4ef` | application background (library, settings content) |
| `paper.deep` | `#efebe4` | navigation panels (contents, settings navigation) |
| `desk` | `#e8e4dc` | the desk the A4 pages lie on (canvas, PDF preview) |
| `sheet` | `#fffefb` | raised surfaces: inputs, menus, record panels |
| `hairline` / `.strong` / `.hover` | `#e3ded4` / `#d3cdc1` / `#bfb8aa` | dividers / control outlines / hovered outlines |
| `ink` / `ink.2` / `ink.3` / `ink.4` | `#1d1a23` / `#57525d` / `#8a8590` / `#b3aeb6` | text: default / muted / subtle / faint |
| `accent` / `accent.hover` | `#6b3fa0` / `#5b3489` | the one primary action per screen, focus, the active item |
| `accent.tint` / `.tint.2` / `.line` | `#f1ebf7` / `#e8dff2` / `#c9b4e2` | selection backgrounds and accent hairlines |
| `success`, `warning`, `error` | `#2f7a52`, `#94570a`, `#b23a33` | text of status messages; each has a softer `.dot` for glyphs |
| text selection | `rgba(107,63,160,0.16)` | selected text, in Qt and on the canvas |

The purple is related to the Koinonia template's `#7030A0` but is darker and greyer, so the interface
never competes with the issue's own palette.

### Shape, type and depth

| Token | Value |
|---|---|
| radii `l1` / `l2` / `l3` | 3 px (chips) / 6 px (controls) / 10 px (panels, menus, popovers) |
| type scale (px) | `xs` 12 · `sm` 14 · `md` 15 · `lg` 18 · `xl` 22 · `2xl` 26 · `display` 32 |
| page shadow (canvas) | `0 1px 1px` 6 %, `0 3px 8px` 7 %, `0 14px 32px` 7 % of a warm brown (`41,33,20`), so a sheet reads as paper rather than a floating card |
| cover shadow (library) | 16 faint layered rounded rectangles under the cover; the layers spread and deepen as the cover lifts on hover |

## Typography

| Face | Where | Why |
|---|---|---|
| **Newsreader** (Production Type, OFL): Regular, Italic, Medium, SemiBold | Titles: the issue name in the library and toolbar, page titles in Settings, group headings (*This issue*, *Parish profile*, *Annual review*) in italic | It gives the editorial voice. It is used for headings only, never for controls or body text. |
| **Inter** (Rasmus Andersson, OFL): Regular, Italic, Medium, SemiBold, Bold | All interface text: controls, labels, body copy, counts, dates, file paths, the canvas's editing tools | Designed for screens; its figures are plain and even, so volume numbers, counts, times and dates read clearly. Page numbers in the contents use its tabular figures so they line up |

The faces are bundled in `assets/fonts/ui/` and registered at start-up.

**Font clarity pass (replacing Geist).** Geist's figures read as quirky at interface sizes. Worse, on
macOS its static weights are grouped under one typographic family "Geist", so the names the interface asked
for ("Geist Medium") did not exist there, and macOS silently substituted a system font: headings, labels
and numbers ended up in a mixture of typefaces. Now:
- every weight has its own family name on every platform (`Inter Medium`, `Inter SemiBold`,
  `Newsreader Medium`; Inter's typographic family names were removed from the bundled copies for this);
- the self-test checks that each interface family resolves to the bundled font, so a fallback fails CI on
  the built Windows and macOS apps.

None of these faces is ever used in the newsletter.

There are no uppercase eyebrow labels. Group headings are sentence-case serif italics.

## Icons

[Phosphor](https://phosphoricons.com) at regular weight (MIT), about 80 SVGs in
`assets/ui/icons/`:
- **In Qt:** `icon(name, colour, size)` recolours an icon and renders it at 1× and 2×.
  `icon_path(name, colour)` writes a recoloured copy for stylesheet `url(...)` rules (carets).
- **On the canvas:** the editing tools receive the same SVGs through `window.ED_ICONS`, so the format
  bar, image tools and crop tools use the same set.

No emoji or text glyphs (▾, ⚠) are used as icons.

## Motion

Motion is fast, decelerating and never bounces. Nothing moves on its own, and every animation
answers something the person did.

| Token | Value | Used for |
|---|---|---|
| `fast` | 120 ms | hover, press, small state changes |
| `base` | 180 ms | revealing contextual controls, the contents highlight gliding to a new section |
| `slow` | 260 ms | panels (contents, source tray, progress detail), page changes in Settings, the library's view switch |
| `emphasis` | 320 ms | opening a publication (crossfade from the library to the workspace) |
| `stagger` | 24 ms | between covers revealed together (at most six are staggered) |
| easing | `OutCubic` entering, `InCubic` leaving; CSS `cubic-bezier(0.2,0.8,0.2,1)` / `(0.4,0,1,1)` | |
| `lift` / `press` | 6 px / 1 px | a cover rising on hover / a button sinking when pressed |

**Primitives** (`motion.py`):

| Primitive | Behaviour |
|---|---|
| `animate` | a property animation |
| `Driver` | a 0→1 eased value for hover and selection; a half-finished change takes proportionally less time |
| `fade_in` | an optional rise; safe if the widget is replaced first |
| `stagger` | reveals several widgets in turn |
| `crossfade` | a snapshot of the old page fades out above the new one |

**Canvas:**
- New pages are laid out off-screen and swapped in whole, so an edit never flashes an empty desk.
- A placed or replaced image settles in (`ed-arrived`).
- The format bar and image tools fade in, and buttons press.

**Reduced motion:** every primitive jumps straight to its end state when reduced motion is on.

| Source | Detail |
|---|---|
| Settings › Storage and this computer › Motion | *Follow this computer's setting* / *Reduce motion* / *Full motion* |
| the operating system | Windows client-area animation setting; macOS *Reduce motion* |
| `KOINONIA_REDUCE_MOTION=1` | environment variable |

The canvas receives the same flag (`body.ed-reduce`) and also honours `prefers-reduced-motion`.

The motion is demonstrated in [`docs/screenshots/motion/`](screenshots/motion/).

## The cover

The printed cover is composed in code over the administrator's artwork, from one layout specification shared by the editor and the PDF. See [COVER.md](COVER.md).

## Components and patterns

### Library (home)
- **A publication library, not a dashboard.** A compact masthead, then the issue in progress with its
  real cover. Next to the cover:
  - title, volume, status, last edited and palette;
  - how many sections are ready, and the next one;
  - one *Continue editing* action;
  - a short *Still to do* list.
- **Covers are never invented when a real one exists** (`app/ui/covers.py`). In order:
  1. page 1 of the exported PDF;
  2. page 1 of the latest preview;
  3. the issue's artwork composed with the masthead, volume and quarter;
  4. only then, a typographic placeholder in the palette's ink.

  Thumbnails are cached in the issue's folder.
- **The collection**:
  - a gallery of three or four covers per row, or a list view;
  - filters with counts: All, Drafts, Ready to export, Exported, Shared, Archived;
  - search.
- **Each issue**:
  - hovering lifts the cover and reveals *Open* and a menu: Continue / Open, View final PDF, Export
    another copy, Share, Duplicate as new draft, Archive, Delete;
  - *Delete* asks first and refuses historical records;
  - exporting never marks an issue as shared: sharing is a separate, explicit act in the Share
    dialog.

### Workspace
- **Toolbar**, in one quiet row:
  - brand mark, contents toggle, the *Library / issue* breadcrumb and volume;
  - the issue menu: palette, volume, Parish profile, Settings, Back to library;
  - save state, undo and redo, Sources, zoom (*Fit page*, *Fit width*, 50–150 %);
  - one solid *Generate PDF*.
- **Progress header**:
  - "*N* of *M* sections ready · *K* to do" over a 3 px bar;
  - *Next* never points at the section being viewed;
  - a note for the current section;
  - an expandable list of what is left.
- **Contents**:
  - a table of contents grouped *This issue* / *Parish profile*;
  - subsections are indented on a guide line;
  - a status glyph by shape (check, dashed circle, warning, minus), page numbers on the right;
  - a highlight that glides to the active section;
  - collapsible.
- **Canvas**: A4 sheets on the desk with paper-like depth and 36 px between pages.
  - **Editing text:** a subtle outline marks the field. The format bar appears at the selection and
    uses Phosphor icons with tooltips.
  - **Images:** a clicked image gets a clear selection ring and a small bar with *Replace…*, *Remove*
    and any warning. The cover has its own position, zoom and reset tools, with resolution warnings
    placed directly above them.
- **Missing content** is shown where it belongs, in a dashed placeholder. Status is quiet text after a
  coloured dot, never a filled pill. The placeholder offers *Add*, *Attach a document…* or *Leave out*.

### Settings
- **Navigation:** a left navigation in four groups (*Parish profile*, *Annual review*, *Publication
  design*, *Local data*) and one focused page at a time.
- **Pages:** each page has a serif title, a one-line explanation and a review line ("Reviewed …
  · next review …" with *Mark as reviewed*).
- **People and records** (office bearers, organisations, prayer groups, fellowships, QR codes, store
  links):
  - readable rows with a monogram, name, role and contact;
  - a detail editor beside them;
  - roles are free text with suggestions;
  - there is no limit on the number of records.
- **Saving:** a save bar shows unsaved changes and asks before closing. Review reminders never expire
  and never delete anything.
- **Onboarding** uses the same pages as steps, with *Save and finish later*.

### Rules we hold to
- One primary (solid purple) action per screen; everything else is outline, quiet or icon-only with a
  tooltip.
- Status is never colour alone: shape and words carry it too.
- Avoided on purpose:
  - gradients as decoration, glassmorphism, coloured side-stripes;
  - badge confetti, uppercase eyebrows, card grids and dashboard tiles;
  - decorative or idle animation.

## Architecture decision: Qt widgets + canvas CSS, no React

The windows are Qt widgets styled by one stylesheet. The document canvas is a QtWebEngine page that
renders the real print markup with editor-only controls on top.

React (or another web framework) was considered for the chrome and rejected, for four reasons:
- It would add a build step and a second UI runtime.
- It would duplicate the token system.
- It would make reduced-motion and focus handling diverge between the two halves.
- It would buy nothing the canvas needs.

Everything runs offline:
- no CDN, no remote fonts;
- the canvas loads its fonts, icons and scripts from the application's own files.

## Verification

* `tests/test_ui_smoke.py`, `tests/test_library.py` and `tests/test_settings.py` drive the real
  widgets offscreen. The cases include filters, actions, record editing, progress and *Next*, page
  numbers, fit page and collapsing the contents.
* The print markup is checked against a hash of the body HTML generated for the synthetic fixture.
  Editor-only attributes are added only when `RenderContext.editor` is true.
* Screenshots of every scene at 1440 × 900 and 1280 × 800 are produced from the running application by
  `tools/workspace_screenshots.py`. The motion GIFs are produced by `tools/motion_demos.py`. Both use
  the synthetic library from `tools/sample_library.py`.

## Licences

* Inter: © 2016 The Inter Project Authors, SIL Open Font License 1.1 (`assets/fonts/ui/OFL-Inter.txt`).
  The bundled copies differ from the release only in their name tables (one family name per weight).
* Newsreader: © 2020 The Newsreader Project Authors (Production Type), SIL Open Font License 1.1
  (`assets/fonts/ui/OFL-Newsreader.txt`).
* Phosphor Icons: © Phosphor Icons, MIT (`assets/ui/icons/LICENSE-Phosphor.txt`).
* Park UI (© Christian Schröter, MIT) informed the component vocabulary of an earlier iteration. No
  Park UI source code is included.
