# The cover: artwork plus a composition in code

The administrator supplies one picture. Newsletter Studio composes everything else on top of it. The two
stay separate in the editor and in the issue's data, and are combined only when the PDF is printed.

| Layer | What it is | Where it comes from |
|---|---|---|
| 1. Artwork | One full-page image, edge to edge on the A4 page. Zoom and position are stored as a crop; the file itself is never modified. | Uploaded per issue: the cover slot in the editor |
| 2. Composition | Church seal, volume, publication title, quarter and year, church and parsonage addresses, website, e-mail and telephone numbers, and their icons | Seal, title and addresses: the parish profile (Settings). Volume, quarter and year: the issue. |

The artwork must not contain any of the layer 2 information. If it is drawn into the picture, it will appear
twice.

## One layout, everywhere

[`app/render/cover.py`](../app/render/cover.py) holds the only cover implementation.

**Inputs:**
- `LAYOUT` is the single specification of every position, size, colour, margin, gap and icon size. It is
  written in PDF points on the A4 page (595.32 × 841.92, origin at top left).
- The initial values were measured from page 1 of the Oct–Dec 2026 issue: baselines 546 / 586 / 623 / 680
  / 710 / 791 pt, left margin 20 pt, parsonage column at 297.5 pt.
- Text is measured with the bundled cover fonts' own metrics (Cinzel for the title, Poppins for the rest),
  so the layout does not depend on a browser.

**`compose()`** turns the layout and the data into absolute positions:
- **Title:** shrinks from 32 pt to fit the width. Only if it would fall below 22 pt does it wrap, onto at
  most two lines.
- **Addresses:** wrap within their two columns.
- **Contacts:** move onto another row rather than shrinking. A long list of phone numbers is split at its
  commas.
- **Anchoring:** the stack is anchored at the bottom, so longer content grows upwards and never overlaps.
  The cover warns if it would reach the seal.

**`cover_parts()`** writes that geometry as HTML:
- The same markup is shown in the editor canvas, scaled to fit the screen, and printed into the PDF by
  QtWebEngine. Screen zoom only scales the finished page.
- The editor adds annotations that are never printed: slots, the missing seal or title, and the crop
  tools.
- The library's draft-cover thumbnails draw from the same `compose()` result.

## Elements

**Seal**
- Uses the parish's own image (Settings › Publication identity).
- Contained in proportion inside the white disc: never stretched, cropped or redrawn, and embedded at its
  original resolution.
- The ring lettering comes from Settings and shrinks to fit its arc.
- With no seal, the editor shows a dashed placeholder with *Open settings*. The printed cover shows
  nothing in its place.

**Icons**
- The cover's own icon set: `assets/cover/icons/` holds church, parsonage, website, email and phone. They
  were supplied with the cover design, and each SVG includes its translucent rounded badge.
- Drawn inline at the badge sizes in `LAYOUT` (23 pt beside the labels, 15.5 pt in the contact strip), so
  they print as vectors.
- No emoji, Unicode symbols or pictures. To restyle them, replace the files and keep their names.

**Vector seals**
- The seal may be an SVG (Settings › Publication identity) as well as PNG, JPEG, WebP or BMP. An SVG prints
  as vectors, sharp at any size.
- An SVG with scripts, event handlers, embedded HTML or references to other files or sites is refused when
  it is chosen.

**Readability**
- The artwork is expected to darken towards the bottom on its own; the brief for generating artwork asks
  for that.
- The application adds nothing by default. An optional **subtle readability overlay** can be turned on per
  issue: tick *Readability overlay* in the cover tools. It eases in below the picture, never as a band, and
  is undoable.
- When the part of the artwork behind the text is too bright or too busy, the editor warns. The image is
  never altered.

## Creating the artwork with ChatGPT

When an issue has no artwork, the cover offers two equal ways to supply it: *Create your cover artwork*
with ChatGPT, or *Upload artwork*.

**How it works:**
- Newsletter Studio generates no images and makes no network requests.
- It hands over a prepared prompt: [`assets/prompts/church-newsletter-cover-artwork.md`](../assets/prompts/church-newsletter-cover-artwork.md),
  bundled with the application.
- *Copy ChatGPT prompt* puts the whole file on the clipboard. It reports success only after reading the
  clipboard back.
- *Preview prompt* shows the same file, rendered: headings, lists and the gradient table.

**The administrator's steps:**
1. Paste the prompt into a new ChatGPT conversation.
2. Answer its two questions: the quarterly theme, and the Bible passage.
3. Save the one image it makes.
4. Upload the image through the ordinary cover slot, where it can be cropped, zoomed and repositioned as
   usual.

**If the clipboard refuses:** the preview opens with the raw Markdown selected-ready, to copy by hand.

**Once artwork exists:** the prompt stays one click away under *ChatGPT prompt* in the cover tools.

**Why the prompt fits the cover:** it asks ChatGPT for artwork only, with no titles, seal, text or icons,
and with the layout's zones and the bottom gradient composed in. The application then places everything
else, as described above.

The Markdown file is the only copy of the prompt: the interface reads it and never duplicates it. The
self-test confirms it is present in the built Windows installer and macOS app.

## Verification

- `tests/test_cover.py` checks the following:

  | Area | Checks |
  |---|---|
  | Artwork | fills the page |
  | Seal | comes from the asset at full resolution, in proportion |
  | Data sources | the title, issue data, addresses and contacts come from the stored data, with no parish data in the code |
  | Icons | are the bundled vectors; the PDF contains only two pictures (the artwork and a raster seal) |
| Vector seals | an SVG seal is drawn as vectors, in proportion; an unsafe SVG is refused |
  | Longer content | long titles, addresses and contact lists never overlap or leave the page |
  | Missing states | a missing seal or title is handled |
  | Editor and PDF | the browser layout and the printed PDF match `compose()` within 1 pt |
  | Reference | the reference positions hold |
  | Legibility | the warning and the optional overlay work |
  | Interior pages | unchanged; their markup is hashed |
- `tests/test_ui_smoke.py` (`test_03b`) checks that the cover's geometry is identical at 50 %, 100 %,
  150 % and *Fit page*, and that the overlay toggle saves and undoes.
- Screenshots: [`docs/screenshots/cover/`](screenshots/cover/), made by `tools/cover_screenshots.py` with
  synthetic data.
