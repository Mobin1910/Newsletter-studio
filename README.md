# Newsletter Studio — Stephanian Koinonia Newsletter Generator

An offline desktop application (Windows and macOS) that produces the quarterly
*Stephanian Koinonia* parish newsletter in its established design. The
administrator supplies one quarterly Excel workbook, any supporting documents,
and the cover artwork; the application does the layout.

* **No AI, no internet, no accounts.** Everything runs on the parish computer.
* **The same publication.** Page geometry, typography, tables and section
  bars follow the Apr–Jun / Oct–Dec 2026 issues. Text is never shrunk to fit:
  long content flows onto more pages.
* **Only what exists is printed.** Missing sections are flagged for review;
  omitted sections leave no headings, empty tables or blank pages.
* **Parish details are saved once** (identity, addresses, office bearers,
  organisations, prayer groups, fellowships, payment and directory-app
  details) and reused every quarter.
* **Colour palettes rotate** without repeats; only accent colours change.

## Quick start (development)

```sh
pip install -r requirements-dev.txt
python -m app                      # start the application
python -m app --self-test out      # generate and check a synthetic newsletter offline
QT_QPA_PLATFORM=offscreen python -m unittest discover -s . -p "test_*.py" -t .
```

Installers are built by CI for Windows (`.exe`) and macOS (`.dmg`); see
[docs/RELEASE.md](docs/RELEASE.md), including the code-signing work still
outstanding.

## Using the application

The newsletter is the interface: you work on the actual pages.

1. **Parish Setup** (first launch): church identity and seal, addresses and contacts, office bearers,
   organisations, prayer groups, fellowships, payment details, Parish Directory App, and publication assets.
   In *Publication assets*, import the design (typefaces and page background) from a previous Koinonia PDF.
2. **New issue…**: choose the quarter; the volume is suggested. The workspace opens on the cover.
3. **Sources**: import the quarterly workbook (save the template from the library’s ⋯ menu) and attach Word, PDF or
   Excel files to the sections they belong to.
4. **Review on the pages**: the list on the left shows every section in publication order with its status.
   Click any text to correct it; use the row tools to add, move or remove entries; drop the cover picture,
   the Vicar's photo or QR codes straight onto the page. Sections that need information appear where they
   belong with *Enter content*, *Attach a document…* and *Leave out of this issue*.
5. **Generate PDF**: inspect every page, then **Export**. Undo/Redo and the correction history cover every change.

![Library](docs/screenshots/workspace/1440x900/01-home-library.png)

![Workspace](docs/screenshots/workspace/1440x900/04-workspace-100.png)

## Documentation

* [Product specification](docs/PRODUCT_SPEC.md)
* [Architecture](docs/ARCHITECTURE.md), [ADR 0001 — desktop framework](docs/adr/0001-desktop-framework.md) and
  [ADR 0002 — document editing canvas](docs/adr/0002-document-editing-canvas.md)
* [Design system](docs/DESIGN_SYSTEM.md): tokens, typography, icons, motion and patterns
* [Screenshots](docs/screenshots/): the current interface at two sizes, motion demos and earlier reference versions (synthetic data)
* [Building and releasing](docs/RELEASE.md)
* [Bundled fonts and licences](assets/fonts/README.md)
* [Legacy Q4 2026 build](legacy_q4/README.md)

## Privacy

Parish member names, ER numbers, addresses, phone numbers, payment details,
source files and generated newsletters are **never** committed. Tests and
samples use fictional data only. Parish data lives in the per-user application
data folder and in password-protected backups the administrator creates.
