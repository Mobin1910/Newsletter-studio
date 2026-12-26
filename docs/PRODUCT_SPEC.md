# Stephanian Koinonia Newsletter Generator — Product Specification

## Product outcome
A locally installed Windows/macOS application that lets an authorised parish administrator create a quarterly newsletter by supplying one quarterly Excel workbook, supporting documents where needed, and one cover artwork image. The application generates the publication offline using the established Koinonia design.

## Non-negotiable principles
- No AI, API keys, cloud services, online accounts or internet dependency at runtime.
- No remote fonts, CDNs, analytics or telemetry.
- Preserve the existing publication's page geometry, typography, tables, margins, footer treatment, spacing and information hierarchy.
- Change only approved accent-colour tokens between issues.
- Never reduce body text to force content onto a page. Add pages instead.
- Never invent missing church information.
- Keep parish data, settings and generated issues on the local computer.

## Administrator workflow (document-first workspace)
The newsletter itself is the interface. After creating or opening an issue the administrator works in one
workspace (see [ADR 0002](adr/0002-document-editing-canvas.md)):

* **Toolbar** (compact): parish identity; issue quarter, year and volume; save status; undo/redo; Sources;
  colour palette; zoom; **Generate PDF** (primary); Parish profile; Settings.
* **Section list** (left): every catalogue section in publication order with its subsections, a status
  (Ready, Needs information, Partially complete, Needs review, Excluded), click to go there, and it follows
  the page while scrolling. Right-click: leave out / include, attach a document, mark reviewed, show sources.
* **Canvas** (centre): the actual A4 pages — cover first — rendered with the print renderer's own markup,
  stylesheet, fonts, page background and page numbers, paginated with the print break rules. Text is edited by
  clicking it; table rows have row tools (edit, add below, move, remove); composite records open a small record
  editor next to the record; images are upload slots (drop a file or browse; replace/remove; resolution warnings).
* **Sources** (right, optional): the workbook and supporting documents, each with its mapping, extraction status,
  problems and the sections it fed; import, attach, replace, remove.

Flow: first run → Parish Setup → create/open issue → import sources in the tray → review on the pages →
add images in place → edit in place → resolve what the section list flags (complete, combine/choose sources,
or leave out) → Generate PDF → inspect every page → Export. History, settings, backup/restore and palette
management remain available as secondary windows.

Editing rules: the Vicar's Message allows bold, italic, underline, alignment, bulleted lists, links, line
breaks and paragraphs; no fonts, colours or sizes can be chosen anywhere. Malayalam is stored exactly as
typed. Every change is saved immediately into the structured content (issue sections) or the parish profile,
recorded in the issue's correction history, and can be undone/redone. Text being typed is kept as a
recoverable draft until it is saved. Editor controls never appear in the PDF; a section that still needs
information is shown as a placeholder on the page and never prints.

## Information lifecycles
* **Quarterly (this issue):** the issue sections from the workbook/documents and the cover artwork.
* **Annual review (parish profile):** office bearers, organisations, prayer groups, fellowships, UPI/bank
  details and payment QR, the Vicar's photo and signature, Parish Directory App. Carried forward every issue;
  the section list marks them "Needs review" when their review date passes. Never deleted or expired
  automatically.
* **Permanent (parish profile):** church names and title, addresses, contacts, seal, logo, typefaces, page
  background.

## Dynamic sections
Maintain a canonical section catalogue and render order. Sections with content are included by default. Sections without content are flagged before generation and require an explicit administrator decision to omit. The renderer receives only approved included sections, so omitted sections leave no empty headings, tables, placeholder pages or blank gaps. Available sections can also be deliberately excluded.

Initial sections: Vicar's Message; Secretary's Desk (Baptism, Holy Matrimony, Obituary); Newborn Babies; New Members; Major Upcoming Events; Lectionary; Area Wise Prayer Meetings; Birthdays; Marriage Anniversaries; Contact Details; Office Bearers; Organisations; Prayer Groups; Fellowships; UPI / Bank Details; Parish Directory App.

## Cover generation
The administrator supplies only artwork. The application adds the newsletter title, volume, quarter/month range, year, church seal and other fixed cover elements using the existing cover composition. The artwork is not expected to contain any text or seal elements. Provide local positioning/cropping preview. Never modify the uploaded source image.

## Colour themes
- Palettes are centrally configured and approved before use.
- Admin can choose manually or use automatic selection.
- No palette repeats within a cycle.
- On cycle rollover, the first palette must differ from the immediately preceding issue.
- Manual choice is restricted to unused palettes in the active cycle.
- Theme history is local and committed only after successful issue generation.
- If too few approved palettes exist, block selection rather than silently repeat.
- Palette history and theme selection must be deterministic.

## Persistent Parish Profile
Collect during first-run onboarding and retain locally until updated in Settings:
- Church identity, newsletter title, seal and logo.
- Church and parsonage addresses.
- Official phone numbers, email and website.
- Vicar and office bearers, roles, contacts and tenure/review dates.
- Organisations and coordinators.
- Prayer groups and contacts.
- Fellowships and contacts.
- UPI ID, bank name, account name, IFSC and payment QR artwork.
- Parish Directory App login URL, instructions, QR artwork and store links.
- Reusable publication assets such as vicar photograph/signature and background artwork.

Stable details such as church identity/address persist until edited. Roles and contacts likely to change are carried forward but flagged for periodic review. Office bearer details support tenure dates. Payment details require periodic confirmation. A quarterly workbook must not silently overwrite persistent information.

## Issue and volume management
- Quarter determines the three display months.
- Volume is suggested by local issue history and can be edited by the administrator.
- Regenerating the same issue must not increment the volume or consume another palette.
- Each issue records an ID, source manifest, approved omissions/corrections, theme, generation timestamp and output path.

## Inputs
One standard quarterly Excel workbook; supporting DOCX or text-based PDF documents explicitly assigned to a section; cover artwork (PNG/JPEG, with optional approved single-page PDF support). Unstructured documents must use deterministic extraction plus administrator review/mapping. Do not assume arbitrary documents can be understood automatically.

## Output
Print-ready A4 PDF. The original template and source files are never overwritten. Editable DOCX can be evaluated after the first release.

## Privacy and portability
Use per-user application-data directories for settings, assets, issue history, theme history and temporary files. Provide a protected backup/export for moving the parish profile between computers. Never commit real member information, source files, private settings or generated newsletters to the public repository.
