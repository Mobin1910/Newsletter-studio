"""Quick structural inspection of a quarterly workbook (no record parsing).

The full reader is ``workbook_parser.parse_workbook``; this inspector is kept for
fast structure checks and accepts both v1 (header strings) and v2 (column
objects; only required columns are enforced) schemas.
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping
import openpyxl

@dataclass(frozen=True)
class SheetInspection:
    name: str
    status: str  # available | empty | missing | invalid
    record_count: int
    missing_columns: tuple[str, ...] = ()
    message: str | None = None

@dataclass(frozen=True)
class WorkbookInspection:
    issue_details: Mapping[str, Any]
    sheets: tuple[SheetInspection, ...]
    errors: tuple[str, ...]
    warnings: tuple[str, ...]

    @property
    def can_continue_to_review(self) -> bool:
        return not self.errors

def _normalise(value: Any) -> str:
    return " ".join(str(value).strip().split()) if value is not None else ""

def _is_empty_row(row: tuple[Any, ...] | list[Any]) -> bool:
    return all(value is None or (isinstance(value, str) and not value.strip()) for value in row)

def _read_issue_details(ws: Any, errors: list[str]) -> dict[str, Any]:
    rows = ws.iter_rows(values_only=True)
    header = next(rows, None)
    if not header or [_normalise(value).casefold() for value in header[:2]] != ["field", "value"]:
        errors.append("Issue Details: expected the first two columns to be 'Field' and 'Value'.")
        return {}
    details: dict[str, Any] = {}
    for row_number, row in enumerate(rows, start=2):
        if _is_empty_row(row):
            continue
        field = _normalise(row[0] if len(row) > 0 else None)
        value = row[1] if len(row) > 1 else None
        if not field:
            errors.append(f"Issue Details row {row_number}: field name is missing.")
            continue
        key = field.casefold()
        if key in details:
            errors.append(f"Issue Details row {row_number}: duplicate field '{field}'.")
            continue
        details[key] = value
    for required in ("year", "quarter"):
        if not _normalise(details.get(required)):
            errors.append(f"Issue Details: required value '{required.title()}' is missing.")
    if _normalise(details.get("year")):
        try:
            year = int(details["year"])
            if year < 1900 or year > 9999:
                raise ValueError
            details["year"] = year
        except (TypeError, ValueError):
            errors.append("Issue Details: Year must be a four-digit year.")
    if _normalise(details.get("quarter")):
        quarter_text = _normalise(details["quarter"]).upper().replace(" ", "")
        if quarter_text.startswith("Q"):
            quarter_text = quarter_text[1:]
        try:
            quarter = int(quarter_text)
            if quarter not in (1, 2, 3, 4):
                raise ValueError
            details["quarter"] = quarter
        except (TypeError, ValueError):
            errors.append("Issue Details: Quarter must be 1, 2, 3 or 4 (Q1–Q4 is also accepted).")
    volume = details.get("volume")
    if _normalise(volume):
        try:
            parsed_volume = int(volume)
            if parsed_volume < 1:
                raise ValueError
            details["volume"] = parsed_volume
        except (TypeError, ValueError):
            errors.append("Issue Details: Volume must be a positive integer when supplied.")
    return details

def inspect_workbook(path: str | Path, schema: Mapping[str, Any]) -> WorkbookInspection:
    """Inspect a local workbook without modifying it or writing data."""
    workbook_path = Path(path)
    if not workbook_path.is_file():
        return WorkbookInspection({}, (), (f"Workbook not found: {workbook_path}",), ())
    try:
        workbook = openpyxl.load_workbook(workbook_path, read_only=False, data_only=True)
    except Exception as exc:
        return WorkbookInspection({}, (), (f"Could not open workbook: {exc}",), ())
    errors: list[str] = []
    warnings: list[str] = []
    sheets_config = schema.get("sheets", {})
    required_sheets = set(schema.get("required_sheets", []))
    absent_required = sorted(required_sheets - set(workbook.sheetnames))
    if absent_required:
        errors.append("Missing required worksheet(s): " + ", ".join(absent_required) + ".")
    issue_details: dict[str, Any] = {}
    sheet_results: list[SheetInspection] = []
    for sheet_name, config in sheets_config.items():
        if sheet_name not in workbook.sheetnames:
            status = "missing" if sheet_name not in required_sheets else "invalid"
            message = ("Worksheet not found; its section will need an administrator decision."
                       if status == "missing" else "Required worksheet is missing.")
            sheet_results.append(SheetInspection(sheet_name, status, 0, message=message))
            if status == "missing":
                warnings.append(f"{sheet_name}: worksheet not found; the section will be flagged as missing.")
            continue
        ws = workbook[sheet_name]
        if sheet_name == "Issue Details":
            issue_details = _read_issue_details(ws, errors)
            sheet_results.append(SheetInspection(sheet_name, "available" if not errors else "invalid", 1))
            continue
        expected = tuple(c["header"] if isinstance(c, dict) else c for c in config.get("columns", [])
                         if not (isinstance(c, dict) and not c.get("required", True)))
        header = next(ws.iter_rows(min_row=1, max_row=1, values_only=True), ())
        actual = tuple(_normalise(value) for value in header)
        missing = tuple(column for column in expected if column not in actual)
        if missing:
            message = "Missing expected columns: " + ", ".join(missing)
            sheet_results.append(SheetInspection(sheet_name, "invalid", 0, missing, message))
            errors.append(f"{sheet_name}: {message}.")
            continue
        records = [row for row in ws.iter_rows(min_row=2, values_only=True) if not _is_empty_row(row)]
        if records:
            sheet_results.append(SheetInspection(sheet_name, "available", len(records)))
        else:
            sheet_results.append(SheetInspection(
                sheet_name, "empty", 0, message="Worksheet exists but contains no records."
            ))
            warnings.append(f"{sheet_name}: worksheet is present but contains no records.")
    workbook.close()
    return WorkbookInspection(issue_details, tuple(sheet_results), tuple(errors), tuple(warnings))
