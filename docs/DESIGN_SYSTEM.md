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

Park UI is © 2025 Christian Schröter (cschroeter), MIT licence. The colour values above are
Park UI's (from the Radix Colors scales, MIT). Only token values and visual specifications
were taken; no Park UI source code is included in the application.
