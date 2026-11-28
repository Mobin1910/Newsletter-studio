# Stephanian Koinonia Newsletter Generator

A local-first desktop application is being developed around the existing Koinonia PDF generation engine.

## Product requirements

- Installable Windows and macOS application.
- Fully offline at runtime; no AI, API keys, cloud rendering, CDN fonts or remote services.
- Administrator supplies one quarterly Excel workbook, supporting section documents where needed, and cover artwork.
- The application generates the title, volume, quarter/month text and church seal around the uploaded artwork.
- Missing sections are identified before generation. The administrator can provide the missing content or explicitly omit the section; omitted sections leave no empty pages or blank gaps.
- Parish identity, addresses, contacts, leadership, organisations, prayer groups, fellowships, payment information and directory-app details are stored locally and reused until updated.
- The existing Koinonia layout, typography, tables, margins, backgrounds and footer treatment remain the visual source of truth.
- Approved accent palettes rotate without repeating within a cycle.

## Existing Q4 regression generator

The existing Q4 generator remains the visual regression baseline. Its sources and generated files are private and must not be committed.

Place the local source files under `sources/` only when rebuilding the historical Q4 issue. Refer to the private handoff provided separately for the exact source list and corrections.

The legacy build commands are:

```sh
python3 extract_content.py
python3 make_fonts.py
python3 build.py
python3 validate.py
```

This historical pipeline is still Q4-specific and requires its existing local sources and rendering dependencies. It is not yet the finished desktop application.

## New reusable foundation

The new `app/`, `config/`, `tests/` and `docs/` directories contain the first UI-independent building blocks:

- Quarter and volume metadata.
- Dynamic section presence assessment and administrator omission decisions.
- No-repeat theme selection with history committed only after successful generation.
- Versioned local parish profile storage and onboarding checks.
- Cover metadata assembled from the issue and saved parish profile.
- Initial Excel workbook structure inspection.
- Section catalogue and versioned workbook schema.

Run the standard-library test suite (openpyxl is required for the workbook inspector tests):

```sh
python3 -m unittest discover -s tests -v
```

## Development status

The domain foundation has started. The desktop shell, full workbook-to-content extraction, cover compositor, dynamic page assembly, local history integration, packaging and clean-machine offline verification remain to be implemented.

See `docs/PRODUCT_SPEC.md` and `docs/ARCHITECTURE.md` before extending the application.
