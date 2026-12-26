"""The office bearers as an Excel sheet: download it (filled with the current list) and upload it back.

The yearly change on 1 April is easiest as one sheet the secretary keeps: download
it from Settings › Office bearers, change the rows for the new year, and upload it.
Uploading replaces the whole list, after a preview; nothing else in the profile changes.

Columns (first row): Role, Name, Email, Phone number(s), Tenure start, Tenure end.
Role and Name are required on every row that has anything in it. Headers are matched
loosely ("Designation", "Mobile", "Phone" and so on), so a sheet typed by hand works too.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SHEET = "Office bearers"
COLUMNS = (("role", "Role"), ("name", "Name"), ("email", "Email"), ("phones", "Phone number(s)"),
           ("tenure_start", "Tenure start"), ("tenure_end", "Tenure end"))
HELP = {
    "role": "Required. As printed, e.g. Vicar & President, Secretary, Trustee (Finance).",
    "name": "Required. As printed, e.g. Rev. …, Mr. …, Mrs. ….",
    "email": "Optional.",
    "phones": "Optional. Several numbers on separate lines (Alt+Enter) or separated by commas.",
    "tenure_start": "Optional date, e.g. 01/04/2027.",
    "tenure_end": "Optional date, e.g. 31/03/2028.",
}
ALIASES = {
    "role": ("role", "designation", "position", "post", "office", "title"),
    "name": ("name", "full name", "office bearer", "person"),
    "email": ("email", "e-mail", "email address", "mail"),
    "phones": ("phone", "phones", "phone number", "phone numbers", "phone number(s)", "mobile", "mobile number",
               "contact", "contact number", "telephone", "whatsapp"),
    "tenure_start": ("tenure start", "start", "from", "start date", "term start"),
    "tenure_end": ("tenure end", "end", "to", "until", "end date", "term end"),
}
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class OfficeBearerSheetError(Exception):
    pass


@dataclass
class SheetResult:
    rows: list[dict[str, str]] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)   # stop the upload
    warnings: list[str] = field(default_factory=list)   # shown, the upload can go ahead


def _norm(text: Any) -> str:
    return re.sub(r"[\s_]+", " ", str(text or "")).strip().lower().rstrip(":*")


def _phone_text(value: Any) -> str:
    """Numbers typed into Excel arrive as floats (9876543210.0); keep them as the digits typed."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    parts = re.split(r"[\n,;/]+", str(value)) if value is not None else []
    return "\n".join(p.strip() for p in parts if p.strip())


def _date_text(value: Any, label: str, row: int, warnings: list[str]) -> str:
    if value in (None, ""):
        return ""
    if isinstance(value, dt.datetime):
        return value.date().isoformat()
    if isinstance(value, dt.date):
        return value.isoformat()
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d %B %Y", "%d %b %Y", "%B %Y", "%b %Y"):
        try:
            return dt.datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    warnings.append(f"Row {row}: {label} “{text}” is not a date Newsletter Studio understands; it was left empty.")
    return ""


def write_sheet(path: str | Path, rows: list[dict[str, Any]] | None = None) -> Path:
    """The sheet, filled with ``rows`` (the current office bearers) or empty with an example of the format."""
    import openpyxl
    from openpyxl.comments import Comment
    from openpyxl.styles import Alignment, Font, PatternFill
    path = Path(path)
    if path.suffix.lower() != ".xlsx":
        path = path.with_suffix(".xlsx")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = SHEET
    ws.append([label for _k, label in COLUMNS])
    header_font, header_fill = Font(bold=True, color="7030A0"), PatternFill("solid", fgColor="DCBFF9")
    for i, (key, _label) in enumerate(COLUMNS, start=1):
        cell = ws.cell(1, i)
        cell.font, cell.fill = header_font, header_fill
        cell.comment = Comment(HELP[key], "Newsletter Studio")
        ws.column_dimensions[cell.column_letter].width = {"role": 30, "name": 32, "email": 30, "phones": 26}.get(key, 15)
    for record in rows or []:
        ws.append([str(record.get(k, "") or "") for k, _l in COLUMNS])
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            cell.number_format = "@"  # text: phone numbers keep their leading zeros and spaces
    ws.freeze_panes = "A2"
    info = wb.create_sheet("How to use")
    info.column_dimensions["A"].width = 110
    for line in ("Office bearers for the Stephanian Koinonia directory.",
                 "",
                 "One row per office bearer, in the order they should be printed.",
                 "Role and Name are required. Several phone numbers: one per line (Alt+Enter) or separated by commas.",
                 "To use it: Newsletter Studio › Settings › Office bearers › Import from Excel. The list in the "
                 "application is replaced by this sheet, after a preview.",
                 "Office bearers change every year on 1 April: update this sheet and import it again."):
        info.append([line])
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


def read_sheet(path: str | Path) -> SheetResult:
    """Read and check the sheet. Never changes anything; the caller applies ``rows`` after a preview."""
    import openpyxl
    try:
        wb = openpyxl.load_workbook(Path(path), data_only=True, read_only=True)
    except Exception as exc:  # noqa: BLE001 - any unreadable file is reported the same way
        raise OfficeBearerSheetError(f"The file could not be opened as an Excel workbook ({exc}).") from exc
    try:
        sheets = [wb[name] for name in wb.sheetnames]
        ws = next((s for s in sheets if _norm(s.title) == _norm(SHEET)), None) or sheets[0]
        result = SheetResult()
        lines = list(ws.iter_rows(values_only=True))
    finally:
        wb.close()
    header_at, columns = None, {}
    for index, line in enumerate(lines[:10]):  # the header may sit below a title row
        found = {}
        for col, value in enumerate(line):
            label = _norm(value)
            for key, names in ALIASES.items():
                if key not in found and label in names:
                    found[key] = col
        if "role" in found and "name" in found:
            header_at, columns = index, found
            break
    if header_at is None:
        raise OfficeBearerSheetError(f"No header row with “Role” and “Name” was found on the sheet “{ws.title}”.")
    for offset, line in enumerate(lines[header_at + 1:], start=header_at + 2):
        def cell(key):
            col = columns.get(key)
            return line[col] if col is not None and col < len(line) else None
        values = {key: cell(key) for key in columns}
        if all(v in (None, "") or not str(v).strip() for v in values.values()):
            continue
        record = {
            "role": str(cell("role") or "").strip(),
            "name": str(cell("name") or "").strip(),
            "email": str(cell("email") or "").strip(),
            "phones": _phone_text(cell("phones")),
            "tenure_start": _date_text(cell("tenure_start"), "Tenure start", offset, result.warnings),
            "tenure_end": _date_text(cell("tenure_end"), "Tenure end", offset, result.warnings),
        }
        missing = [label for key, label in (("role", "Role"), ("name", "Name")) if not record[key]]
        if missing:
            result.problems.append(f"Row {offset}: {' and '.join(missing)} missing.")
            continue
        if record["email"] and not EMAIL.match(record["email"]):
            result.warnings.append(f"Row {offset}: the email “{record['email']}” does not look like an email address.")
        result.rows.append(record)
    if not result.rows and not result.problems:
        result.problems.append("The sheet has no office bearers below the header row.")
    return result
