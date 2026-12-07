"""Koinonia stylesheet. Geometry and type sizes are fixed; only colour tokens vary.

Measurements are in pt, taken from the Apr-Jun 2026 issue (see docs/DESIGN_MEASUREMENTS.md):
  page A4 595.32 x 841.92; content x 36 -> 559.44; body pages start at y 48.8 and
  end by ~776; footer "PAGE N" baseline at y 793.6.
  Page title: Agency FB 21.96pt, +1.5pt tracking; dotted rule 1.44 x 1.104 every 2.88.
  Lectionary: 13pt / 15.8pt; label column 156.3pt; 0.48pt rules.
  Prayer meetings: header bold 13pt; body 12pt / 14.6pt; columns 112.7 / 120 / 288.8.
  Vicar's message: 13pt / 18.25pt justified; signature 48pt.
  Section bars: bold 14pt on the main colour, 19.7pt high, 526.3pt wide from x 34.6.
  New members: 12pt / 14.7pt; columns 91 / 84.7 / 35 / 177.7 / 135.2; 0.7pt rules.
  Events: 12pt; date column 191.2pt; coloured horizontal rules.
  Directory: 12pt; columns 176.8 / 191.3 / 154.4; header and group bars on the main colour.
Body text never shrinks to fit: long content flows onto additional pages.
"""
from __future__ import annotations

from typing import Mapping

PAGE_W, PAGE_H = 595.32, 841.92
# QPageLayout margins (left, top, right, bottom); QtWebEngine ignores CSS @page margins.
BODY_MARGINS = (36.0, 48.8, 35.88, 64.0)
MIN_BODY_PT = 11.0  # smallest permitted body size (birthday tables); superscripts excepted


def stylesheet(tokens: Mapping[str, str], font_css: str) -> str:
    P = tokens["primary"]
    L = tokens["light"]
    A = tokens.get("accent", P)
    T = tokens.get("text", "#000000")
    return font_css + f"""
html, body {{ margin: 0; padding: 0; background: transparent; }}
body {{ font-family: 'KBody', 'Mal', 'KFallback'; color: {T}; font-size: 13pt;
        -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
.newpage {{ break-before: page; }}
.sec {{ }}

.title {{ height: 42.5pt; position: relative; text-align: center; break-after: avoid; }}
.title span {{ position: absolute; left: 0; right: 0; top: 1.84pt; font-family: 'KTitle', 'KFallback';
               font-size: 21.96pt; line-height: 21.96pt; letter-spacing: 1.5pt; color: {T}; }}
.title i {{ display: inline-block; font-style: normal; position: relative; padding-left: 1.5pt; }}
.title i svg {{ position: absolute; left: 0; bottom: -1.7pt; width: calc(100% - 1.5pt); height: 1.104pt; }}
.title.follow {{ margin-top: 24pt; }}

sup {{ font-size: 8pt; line-height: 0; vertical-align: 4.2pt; }}
table {{ width: 523.44pt; border-collapse: collapse; table-layout: fixed; }}
td, th {{ border: 0.48pt solid #000; padding: 2pt 5.1pt 2.5pt; vertical-align: top;
          line-height: 15.8pt; text-align: left; overflow-wrap: anywhere; }}
.ml {{ line-height: 17pt; }}

/* Lectionary */
table.lect col.l {{ width: 156.3pt; }}
table.lect tr {{ break-inside: avoid; }}
tr.month, tr.svc {{ break-after: avoid; }}
table.lect tr.keep {{ break-before: avoid; }}
table.lect tbody.last {{ break-inside: avoid; }}
table.lect td.k {{ font-weight: 700; }}
tr.month td {{ background: {P}; color: #fff; font-weight: 700; text-align: center; border-color: {P}; }}
tr.svc td {{ background: {L}; color: {A}; font-weight: 700; border-top-color: {P}; }}

/* Area wise prayer meetings */
table.pm {{ font-size: 12pt; }}
table.pm col.d {{ width: 113.2pt; }}
table.pm col.g {{ width: 120.5pt; }}
table.pm th {{ background: {L}; color: {A}; font-size: 13pt; font-weight: 700; vertical-align: top; }}
table.pm td {{ line-height: 14.6pt; vertical-align: middle; padding: 1pt 5.1pt 1.5pt; }}
table.pm tr {{ break-inside: avoid; }}
table.pm tr.newpage {{ break-before: page; }}

/* Section bars and standing lines */
.bar {{ margin-left: -1.4pt; width: 526.3pt; height: 19.7pt; line-height: 19.7pt; background: {P};
        color: #fff; font-weight: 700; font-size: 14pt; text-align: center; break-after: avoid; }}
.bar.follow {{ margin-top: 30pt; }}
.welcome {{ font-family: 'KQuote', 'KFallback'; font-weight: 700; font-style: italic; font-size: 12pt;
            text-align: center; margin: 19pt 0 14pt; line-height: 14pt; break-after: avoid; }}

/* Announcements (Newborn Babies, Secretary's Desk): 13pt, names bold, indented to x 57.4 */
.entry {{ font-size: 13pt; line-height: 15.8pt; margin: 0 0 8pt 21.4pt; break-inside: avoid; }}
.obituary {{ font-family: 'KQuote', 'KFallback'; font-weight: 700; font-style: italic; font-size: 12pt;
             line-height: 15pt; text-align: center; margin: 12pt 40pt 8pt; break-inside: avoid; }}
.obituary img {{ display: block; margin: 0 auto 10pt; max-width: 130pt; max-height: 150pt; }}

/* New members */
table.nm {{ font-size: 12pt; }}
table.nm col.g {{ width: 91pt; }}
table.nm col.h {{ width: 84.7pt; }}
table.nm col.e {{ width: 35pt; }}
table.nm col.a {{ width: 177.7pt; }}
table.nm col.m {{ width: 80pt; }}
table.nm th, table.nm td {{ border: 0.7pt solid #000; padding: 1pt 1.9pt 1.5pt; line-height: 14.7pt; }}
table.nm th {{ background: {L}; color: {A}; font-weight: 700; vertical-align: top; }}
table.nm td {{ vertical-align: middle; }}
table.nm tr {{ break-inside: avoid; }}

/* Major upcoming events */
.events {{ padding-top: 24.2pt; }}
table.ev {{ font-size: 12pt; }}
table.ev col.d {{ width: 191.2pt; }}
table.ev td {{ border: 0.5pt solid #000; border-top-color: {P}; border-bottom-color: {P};
               padding: 4.2pt 5.1pt 4.3pt; line-height: 14.7pt; vertical-align: top; }}
table.ev tr.m td {{ background: {L}; color: {A}; font-weight: 700; font-size: 13pt; text-align: center;
                    padding: 0; line-height: 15.8pt; border-color: {P}; }}
table.ev tr {{ break-inside: avoid; }}
table.ev tr.m {{ break-after: avoid; }}

/* Birthdays and anniversaries (monthly tables) */
table.cal {{ font-size: 11pt; margin-bottom: 14pt; }}
table.cal col.n {{ width: 42pt; }}
table.cal col.e {{ width: 96pt; }}
table.cal td, table.cal th {{ line-height: 13.8pt; padding: 0 5.1pt; border: 0.48pt solid #000; }}
table.cal td.num, table.cal th.num {{ text-align: right; }}
table.cal tr.mb td {{ background: {P}; color: #fff; font-weight: 700; text-align: center; font-size: 12pt;
                      line-height: 16pt; border-color: {P}; }}
table.cal th {{ background: {L}; color: {A}; font-weight: 700; }}
table.cal tr {{ break-inside: avoid; }}
table.cal thead {{ break-after: avoid; }}

/* Directory (contact details, office bearers, organisations, prayer groups, fellowships) */
table.dir {{ font-size: 12pt; }}
table.dir col.r {{ width: 176.8pt; }}
table.dir col.n {{ width: 191.3pt; }}
table.dir td, table.dir th {{ line-height: 14.6pt; padding: 1.4pt 5.1pt 1.4pt; vertical-align: middle; }}
table.dir th {{ background: {P}; color: #fff; font-weight: 700; border-color: {P}; }}
table.dir tr.grp td {{ background: {P}; color: #fff; font-weight: 700; text-align: center; border-color: {P}; }}
table.dir tr {{ break-inside: avoid; }}
table.dir tr.grp {{ break-after: avoid; }}

/* UPI / bank details and Parish Directory App */
.give {{ display: flex; gap: 12pt; font-size: 12pt; line-height: 14.6pt; }}
.give .text {{ width: 300pt; padding-left: 5.4pt; }}
.give .text p {{ margin: 0 0 14.6pt; }}
.give .qr {{ width: 194pt; margin-left: auto; text-align: center; }}
.give .qr img {{ width: 194pt; }}
table.bank {{ width: 300pt; border: none; }}
table.bank td {{ border: none; padding: 0; font-weight: 700; line-height: 14.6pt; }}
table.bank col.k {{ width: 108pt; }}
.app {{ font-size: 12pt; line-height: 14.6pt; }}
.app .panel {{ display: block; margin: 0 auto; width: 397pt; }}
.app .cols {{ display: flex; gap: 16pt; align-items: flex-start; padding: 0 54pt; }}
.app .cols .txt {{ flex: 1; }}
.app .cols .txt p {{ margin: 0 0 12pt; }}
.app .qrs {{ width: 110pt; text-align: center; font-size: 11pt; line-height: 13.8pt; }}
.app .qrs img {{ width: 92pt; display: block; margin: 0 auto 4pt; }}
.login {{ text-align: center; color: {P}; margin-top: 14pt; }}
.login u {{ text-decoration: underline; }}
.dotrule {{ margin-top: 22pt; height: 1.2pt; }}
.dotrule svg {{ display: block; width: 100%; height: 1.2pt; }}

/* Vicar's message */
.vicar {{ font-size: 13pt; line-height: 18.25pt; text-align: justify; }}
.vicar .photo {{ float: left; width: 99.85pt; height: 111.5pt; margin: 14.8pt 25pt 14pt 4.5pt;
                 box-shadow: 3pt 3pt 6pt rgba(0,0,0,0.45); object-fit: cover; }}
.vicar .lead {{ height: 18.25pt; }}
.vicar p {{ margin: 0 0 18.25pt; }}
.vicar .vlist {{ margin: 0 0 18.25pt; }}
.vicar .vlist ul, .vicar .vlist ol {{ margin: 0; padding-left: 24pt; }}
.vicar a {{ color: inherit; }}
.signrow {{ display: flex; justify-content: space-between; align-items: baseline; margin-top: 4pt; }}
.sign {{ font-family: 'KSign', 'KFallback'; font-size: 48pt; line-height: 56pt; color: {P}; }}
.signimg {{ height: 56pt; }}
"""
