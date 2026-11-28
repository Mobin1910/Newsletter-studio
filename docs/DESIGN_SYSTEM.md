# Application design system (Park UI)

Newsletter Studio's interface follows [Park UI](https://github.com/chakra-ui/park-ui) —
its tokens and component recipes, recreated natively. The application's windows are
Qt widgets, so Park UI's React/Vue/Solid components are not used; there is no web
framework, build step or network dependency. The printed newsletter is **not**
affected: its design and colours come from the Koinonia template and the issue palette.

Source of truth in code: [`app/ui/theme.py`](../app/ui/theme.py)

* `qss()` — one Qt stylesheet for every window (start page, workspace, settings, dialogs).
* `css_variables()` — the same tokens as `--ed-*` CSS variables for the canvas's editor
  controls ([`assets/editor/editor.css`](../assets/editor/editor.css)).

## Tokens

| Park UI | Used for | Value |
|---|---|---|
| `purple.9` / `purple.10` | solid buttons (Generate PDF, Save), focus, checked controls | `#8e4ec6` / `#8347b9` |
| `purple.3` / `purple.11` | selection (section list, tabs, rows), accent text | `#f7edfe` / `#8145b5` |
| `mauve.1`, white | canvas, surfaces | `#fdfcfd`, `#ffffff` |
| `mauve.3` | the workspace around the pages | `#f2eff3` |
| `mauve.4` / `mauve.6` / `mauve.7` | dividers / outline borders / hover borders | `#eae7ec` / `#dbd8e0` / `#d0cdd7` |
| `mauve.12` / `.11` / `.10` | text default / muted / subtle | `#211f26` / `#65636d` / `#84828e` |
| `green`, `amber`, `red` (3, 9, 11) | Ready / Needs review, partial / Needs information, errors | Radix scales |
| radii `l1` `l2` `l3` | 2 px / 4 px (controls) / 6 px (cards, menus, dialogs) | |
| shadows `sm` `md` `lg` | toolbars on the page / pages and popovers / dialogs | `0 4px 8px mauve.a4, 0 0 1px mauve.a4` (md) |
| text styles | `sm` 14/20 body, `xs` 12/18 captions, `lg` 18/28 titles, `label` 14 medium | |

## Typography and icons

* **Geist** (Vercel, SIL OFL 1.1) is the interface typeface: Regular, Medium, SemiBold, Bold, plus
  **Geist Mono** for metadata (volume, zoom). Bundled in `assets/fonts/ui/` and used by both the Qt chrome
  and the canvas controls. Never used in the newsletter.
* **Phosphor Icons** (regular weight, MIT) in `assets/ui/icons/`, recoloured per use by
  `app/ui/icons.py` and rendered at 1× and 2×.

## UX patterns

* **Product home, not a table.** The start page leads with the issue in progress: its cover, how many
  parts are ready, what comes next, and one primary action ("Continue editing"). Earlier issues are
  quiet rows with a status chip and palette swatch. First run shows the three setup steps instead.
* **One primary action per screen.** "Continue editing" on the start page, "Generate PDF" in the
  workspace; everything else is outline, plain or icon-only with a tooltip.
* **Always show what is left.** The workspace's progress card counts the sections that are ready,
  says when the page layout is still provisional, and its *Next* link jumps to the first section that
  needs attention.
* **Status by shape and colour.** A check for ready, a dashed circle for missing, a warning for
  partial or due for review, and a minus for left out. The meaning never depends on colour alone.
* **Group by where information lives.** The section list keeps publication order but is headed
  *This issue* and *Parish profile*, matching the information lifecycles.
* **Motion.** Short, eased entrances (ease-out-quint, 200–320 ms) for floating tools and toasts, with
  a press state on buttons. All of it is switched off under `prefers-reduced-motion`.
* **Avoided on purpose.** No coloured side-stripes, gradient text, glassmorphism, eyebrow labels on every
  section, or card grids.

## Components

| Park UI recipe | Where |
|---|---|
| Button `solid` / `outline` / `plain` | primary actions / secondary actions / toolbar |
| Input, Select, Number input (`outline`, accent focus ring) | forms, record editor, zoom |
| Menu (surface, `l3`, items `l2`) | issue menu, palette menu, context menus |
| Tabs (`line`) | settings and parish profile |
| Tree view (muted items, accent when selected) | the section list |
| Table (muted `xs` header, row dividers) | issues, profile lists |
| Card (`outline`) | sources, placeholders for missing sections, group boxes |
| Badge (`subtle` / `outline`) | section statuses and lifecycle labels on the page |
| Dialog content | the record editor next to a record |
| Toggle group | the rich-text format bar |
| Tooltip, Toast, Progress, Slider | as named |

Dark mode is not enabled (Park UI provides dark values; the app uses the light theme).

## Licence

Geist and Geist Mono: © 2023 Vercel, SIL Open Font License 1.1 (`assets/fonts/ui/OFL-Geist.txt`).
Phosphor Icons: © Phosphor Icons, MIT (`assets/ui/icons/LICENSE-Phosphor.txt`).
Park UI is © 2025 Christian Schröter (cschroeter), MIT licence. The colour values above are
Park UI's (from the Radix Colors scales, MIT). Only token values and visual specifications
were taken; no Park UI source code is included in the application.
