# Architecture — Stephanian Koinonia Desktop Application

## Existing baseline
The Q4 generator is a Python pipeline. It extracts source data to JSON, extracts/patches fonts from the original newsletter PDF, generates section HTML, prints with Playwright Chromium, merges the original backgrounds and carries forward directory pages. It includes Q4-specific validation. Preserve this as the visual regression baseline while refactoring.

## Target layers
1. **Desktop shell** — onboarding, file selection, validation review, issue setup, preview, export and settings.
2. **Application services** — orchestrate parsing, section assessment, theme suggestion, generation and history persistence.
3. **Domain core** — issue metadata, section policy, parish profile, theme-cycle rules and issue history. Must not depend on the desktop framework.
4. **Ingestion adapters** — versioned Excel workbook parser and deterministic DOCX/PDF extraction.
5. **Rendering engine** — reusable Koinonia components, cover composition, dynamic section assembly, pagination, fonts, PDF merge and footer logic.
6. **Local storage** — per-user settings, assets, issue manifests, palette history, backups and temporary workspaces.
7. **Packaging** — platform-specific Windows installer and macOS app/DMG with runtime dependencies bundled.

## Initial technology strategy
Retain Python for the domain and document-generation engine because the current pipeline and validators are Python-based. The existing Playwright/Chromium renderer is a known-good part of the output pipeline. Do not select a desktop shell until a small packaging spike compares PySide6, Tauri and Electron on Python bridge, bundled Chromium, PDF fidelity, offline behaviour, platform packaging, signing/notarisation and maintenance cost.

The first prototype may use a thin Python desktop shell if it reuses the existing engine and keeps all rendering local. The selected shell must not introduce an online runtime dependency.

## Contracts introduced in the foundation
- `issue_metadata.py`: quarter/month/issue identity.
- `section_policy.py`: available/missing/omitted states and admin decision enforcement.
- `theme_rotation.py`: deterministic no-repeat palette selection and post-success history commit.
- `parish_profile.py`: versioned local profile model and atomic JSON persistence.
- `cover_metadata.py`: dynamic cover text derived from issue and parish profile.
- `excel_inspector.py`: initial versioned workbook structure inspection.
- `config/section_catalog.json`: canonical section inventory and render order.
- `config/workbook_schema.json`: versioned input workbook contract.

## Storage boundaries
Public repository: application code, synthetic tests, generic schemas and configuration. Private local application data: church/member details, office bearers, payment information and QR assets, uploaded files, generated PDFs, history and temporary workspaces. Never commit sensitive parish content or source files.
