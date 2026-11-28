"""Generate the standard quarterly workbook template (and a synthetic sample).

The template is produced from ``config/workbook_schema.json`` so the template,
the parser and the error messages always agree.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping, Sequence

import openpyxl
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

HEADER_FILL = PatternFill("solid", fgColor="DCBFF9")
HEADER_FONT = Font(bold=True, color="7030A0")
DROPDOWNS = {
    "month": '"January,February,March,April,May,June,July,August,September,October,November,December"',
    "category": '"Baptism,Holy Matrimony,Obituary"',
    "part": '"Paragraph,Closing,Sign-off,Date"',
}
WIDE = {"multiline": 42, "date_text": 22, "full_date": 22}


def build_template(schema: Mapping[str, Any], path: str | Path,
                   rows: Mapping[str, Sequence[Sequence[Any]]] | None = None) -> Path:
    """Write the template; ``rows`` optionally pre-fills sheets (used for the sample)."""
    rows = rows or {}
    wb = openpyxl.Workbook()
    info = wb.active
    info.title = "Instructions"
    info.column_dimensions["A"].width = 28
    info.column_dimensions["B"].width = 100
    info.append([schema.get("workbook_name", "Quarterly workbook"), f"Schema version {schema['schema_version']}"])
    info["A1"].font = Font(bold=True, size=13)
    info.append(["", schema.get("description", "")])
    info.append([])
    info.append(["Worksheet", "What to enter"])
    for cell in info[4]:
        cell.font, cell.fill = HEADER_FONT, HEADER_FILL
    for name, config in schema["sheets"].items():
        if config["layout"] == "fields":
            lines = [f"{f['label']}: {f.get('help', '')}" for f in config["fields"]]
        else:
            lines = [f"{c['header']}{' (required)' if c.get('required') else ''}"
                     f"{': ' + c['help'] if c.get('help') else ''}" for c in config["columns"]]
        info.append([name, "\n".join(lines)])
        info.cell(info.max_row, 2).alignment = Alignment(wrap_text=True, vertical="top")
        info.cell(info.max_row, 1).alignment = Alignment(vertical="top")
    for name, config in schema["sheets"].items():
        ws = wb.create_sheet(name)
        headers = [c["header"] for c in config["columns"]]
        ws.append(headers)
        for i, col in enumerate(config["columns"], start=1):
            cell = ws.cell(1, i)
            cell.font, cell.fill = HEADER_FONT, HEADER_FILL
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            if col.get("help"):
                cell.comment = Comment(col["help"], "Koinonia")
            letter = cell.column_letter
            ws.column_dimensions[letter].width = WIDE.get(col.get("type", ""), 18)
            kind = col.get("type") if col.get("type") == "month" else col["key"]
            if kind in DROPDOWNS:
                dv = DataValidation(type="list", formula1=DROPDOWNS[kind], allow_blank=True)
                ws.add_data_validation(dv)
                dv.add(f"{letter}2:{letter}500")
        ws.freeze_panes = "A2"
        if config["layout"] == "fields":
            for f in config["fields"]:
                ws.append([f["label"], None])
            for i, f in enumerate(config["fields"], start=2):
                ws.cell(i, 1).comment = Comment(f.get("help", ""), "Koinonia") if f.get("help") else None
                for r in rows.get(name, []):
                    if r and r[0] == f["label"]:
                        ws.cell(i, 2).value = r[1]
            continue
        for r in rows.get(name, []):
            ws.append(list(r))
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


def synthetic_sample_rows() -> dict[str, list[list[Any]]]:
    """Fictional content only. Never put real parish members in public samples."""
    import datetime as dt
    return {
        "Issue Details": [["Year", 2027], ["Quarter", "Q1"], ["Volume", 64]],
        "Vicar's Message": [
            ["Paragraph", "Dear friends, this is a sample message used to test the newsletter generator. "
                          "It is long enough to wrap over several lines so that justified text can be checked."],
            ["Paragraph", "A second paragraph shows paragraph spacing. ക്രിസ്തുവിൽ സ്നേഹപൂർവ്വം."],
            ["Closing", "With prayers,"], ["Sign-off", "Sample Vicar"], ["Date", "1st January 2027"],
        ],
        "Secretary's Desk": [
            ["Baptism", "Example Child One", "Son of Sample Parent and Example Parent", "901", "Northside",
             dt.datetime(2027, 1, 10)],
        ],
        "Newborn Babies": [
            ["Sample Parent A", "Sample Parent B", "902", "Riverside", "boy", "5th December 2026", ""],
        ],
        "New Members": [
            ["Northside", "Example Head", "903", "12 Example Street\nSample Layout\nSample City 000000",
             "0000000000", "Example Spouse (W)\nExample Child (S)"],
        ],
        "Major Upcoming Events": [
            ["January", "6th January", dt.time(8, 30), "Sample Feast Service", ""],
            ["February", "14th February", "", "Sample Family Day", "Fellowship lunch after the service"],
            ["March", "21st, 22nd March", dt.time(18, 0), "Sample Retreat", ""],
        ],
        "Lectionary": [
            ["Sun", "January", 3, "Malayalam", dt.time(8, 30), "", "ദനഹാ പെരുന്നാൾ; Sample Epiphany Sunday",
             "Isa 60:1-6 Sample Reader One (ER 904)", "Eph 3:1-12 Sample Reader Two (ER 905)", "Matt 2:1-12",
             "1. Sample Helper One (ER 906)\n2. Sample Helper Two (ER 907)", "Sample Person (ER 908)",
             "Sample Family (ER 909)", ""],
            ["Sun", "January", 10, "English", dt.time(8, 30), "", "Sample Sunday",
             "Gen 1:1-5 Sample Reader Three (ER 910)", "", "Acts 19:1-7", "1. Sample Helper Three (ER 911)",
             "", "", "Sample Prayer Leader (ER 912)"],
        ],
        "Area Wise Prayer Meeting": [
            ["10th January 2027", "Northside", dt.time(18, 30), "Mr. Sample Host", "913",
             "1 Example Road\nSample City 000000"],
            ["10th January 2027", "Riverside", dt.time(16, 30), "Mrs. Example Host", "914",
             "2 Example Road\nSample City 000000"],
        ],
        "Birthdays": [["January", 1, "Sample Member One", "915"], ["February", 29, "Sample Member Two", "916"]],
        "Marriage Anniversaries": [["March", 3, "Sample Couple One & Sample Couple Two", "917"]],
    }
