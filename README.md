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

1. **Parish Setup** (first launch): church identity and seal, addresses and
   contacts, office bearers, organisations, prayer groups, fellowships, payment
   details, Parish Directory App, and publication assets. In *Publication
   assets*, import the design (typefaces and page background) from a previous
   Koinonia PDF.
2. **Create new newsletter**: choose the quarter; the volume is suggested.
3. **Upload** the quarterly workbook (download the template from the
   dashboard), supporting documents assigned to a section, and the cover artwork.
4. **Check content** and **Review sections**: correct or enter content,
   resolve conflicts between files, and omit what is missing.
5. **Palette and cover**: accept the suggested unused palette or choose another
   unused one; adjust the artwork's position on the live cover preview.
6. **Generate**, **preview** every page, then **export** the PDF.

## Documentation

* [Product specification](docs/PRODUCT_SPEC.md)
* [Architecture](docs/ARCHITECTURE.md) and [ADR 0001 — desktop framework](docs/adr/0001-desktop-framework.md)
* [Building and releasing](docs/RELEASE.md)
* [Bundled fonts and licences](assets/fonts/README.md)
* [Legacy Q4 2026 build](legacy_q4/README.md)

## Privacy

Parish member names, ER numbers, addresses, phone numbers, payment details,
source files and generated newsletters are **never** committed. Tests and
samples use fictional data only. Parish data lives in the per-user application
data folder and in password-protected backups the administrator creates.
