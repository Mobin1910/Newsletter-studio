"""Parse the quarterly Excel workbook into the structured issue content model.

Deterministic and offline. Values are copied as written: blank cells stay blank,
multi-line cells keep their line breaks and Malayalam is untouched. Only cell
*types* are normalised for display (an Excel time becomes "08:30 AM", a day
number becomes "4th"). Problems are reported with worksheet, row and field;
blocking errors are kept separate from warnings.

Each worksheet ends in one of these states: ``missing``, ``empty``,
``available``, ``partial`` (some rows have errors) or ``invalid`` (the sheet
could not be read, e.g. required columns are absent).
"""
from __future__ import annotations

import calendar
import datetime as dt
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

import openpyxl

MONTHS = {m.lower(): m for m in calendar.month_name if m}
MONTHS.update({m[:3].lower(): m for m in calendar.month_name if m})
MONTHS["sept"] = "September"


@dataclass(frozen=True)
class Message:
    level: str  # "error" (blocks the section) or "warning"
    text: str
    sheet: str = ""
    row: int | None = None
    field: str = ""
    section: str = ""

    def __str__(self) -> str:
        where = self.sheet
        if self.row:
            where += f" row {self.row}"
        if self.field:
            where += f", {self.field}"
        return f"{where}: {self.text}" if where else self.text


@dataclass
class SheetReport:
    name: str
    status: str
    section: str | None
    record_count: int = 0
    found_as: str = ""
    layout: str = "standard"


@dataclass
class ParsedWorkbook:
    path: str
    issue_details: dict[str, Any] = field(default_factory=dict)
    sections: dict[str, Any] = field(default_factory=dict)
    sheets: list[SheetReport] = field(default_factory=list)
    messages: list[Message] = field(default_factory=list)

    @property
    def errors(self) -> list[Message]:
        return [m for m in self.messages if m.level == "error"]

    @property
    def warnings(self) -> list[Message]:
        return [m for m in self.messages if m.level == "warning"]

    def section_errors(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for m in self.errors:
            if m.section:
                out.setdefault(m.section, []).append(str(m))
        return out


class CellError(ValueError):
    pass


# --------------------------------------------------------------------- helpers
def norm_header(value: Any) -> str:
    return re.sub(r"[^0-9a-z]", "", str(value or "").casefold())


def ordinal(n: int) -> str:
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def text_value(value: Any, multiline: bool = False) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, dt.datetime):
        return format_full_date(value.date())
    if isinstance(value, dt.date):
        return format_full_date(value)
    if isinstance(value, dt.time):
        return format_time(value)
    text = str(value).replace("\r\n", "\n").replace("\r", "\n")
    if multiline:
        return "\n".join(line.rstrip() for line in text.split("\n")).strip()
    return " ".join(part for part in text.split("\n")).strip() if "\n" in text else text.strip()


def format_full_date(day: dt.date) -> str:
    return f"{ordinal(day.day)} {calendar.month_name[day.month]} {day.year}"


def format_time(value: dt.time) -> str:
    return value.strftime("%I:%M %p")


TIME_RE = re.compile(r"^(\d{1,2})(?:[:.](\d{2}))?\s*([ap]\.?\s*m\.?)?$", re.I)


def parse_time(value: Any) -> str:
    if isinstance(value, dt.datetime):
        return format_time(value.time())
    if isinstance(value, dt.time):
        return format_time(value)
    if isinstance(value, (int, float)) and 0 <= float(value) < 1:  # Excel fraction of a day
        minutes = round(float(value) * 24 * 60)
        return format_time(dt.time(minutes // 60 % 24, minutes % 60))
    m = TIME_RE.match(str(value).strip())
    if not m:
        raise CellError(f"'{value}' is not a time (use e.g. 08:30 AM).")
    hour, minute = int(m.group(1)), int(m.group(2) or 0)
    meridiem = (m.group(3) or "").replace(".", "").replace(" ", "").lower()
    if meridiem:
        if not 1 <= hour <= 12:
            raise CellError(f"'{value}' is not a valid time.")
        hour = hour % 12 + (12 if meridiem == "pm" else 0)
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise CellError(f"'{value}' is not a valid time.")
    return format_time(dt.time(hour, minute))


def parse_month(value: Any) -> str:
    if isinstance(value, (dt.date, dt.datetime)):
        return calendar.month_name[value.month]
    if isinstance(value, (int, float)) and 1 <= int(value) <= 12:
        return calendar.month_name[int(value)]
    key = str(value).strip().lower().rstrip(".")
    if key in MONTHS:
        return MONTHS[key]
    raise CellError(f"'{value}' is not a month name.")


DAY_RE = re.compile(r"^(\d{1,2})\s*(st|nd|rd|th)?\.?$", re.I)


def parse_day(value: Any) -> int:
    if isinstance(value, (dt.date, dt.datetime)):
        return value.day
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    m = DAY_RE.match(str(value).strip())
    if not m or not 1 <= int(m.group(1)) <= 31:
        raise CellError(f"'{value}' is not a day of the month (use e.g. 4 or 4th).")
    return int(m.group(1))


FULL_DATE_RE = re.compile(r"^(\d{1,2})\s*(?:st|nd|rd|th)?\s+([A-Za-z]+)\.?,?\s+(\d{4})$")
NUMERIC_DATE_RE = re.compile(r"^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$")


def parse_full_date(value: Any) -> dt.date:
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    text = " ".join(str(value).split())
    m = FULL_DATE_RE.match(text)
    try:
        if m:
            return dt.date(int(m.group(3)), list(calendar.month_name).index(parse_month(m.group(2))), int(m.group(1)))
        m = NUMERIC_DATE_RE.match(text)
        if m:  # day/month/year, as used in India
            return dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except (ValueError, CellError):
        pass
    raise CellError(f"'{value}' is not a valid date (use e.g. 4th October 2026).")


def convert(value: Any, ctype: str) -> Any:
    """Convert a non-blank cell according to its schema type. Raises CellError."""
    if ctype == "multiline":
        return text_value(value, multiline=True)
    if ctype == "time":
        return parse_time(value)
    if ctype == "month":
        return parse_month(value)
    if ctype == "day_of_month":
        return ordinal(parse_day(value))
    if ctype == "full_date":
        parsed = parse_full_date(value)
        return format_full_date(parsed)
    if ctype == "date_text":
        return format_full_date(value.date() if isinstance(value, dt.datetime) else value) \
            if isinstance(value, (dt.date, dt.datetime)) else text_value(value, multiline=True)
    if ctype == "int":
        try:
            number = int(str(value).strip())
        except ValueError as exc:
            raise CellError(f"'{value}' is not a whole number.") from exc
        if number < 1:
            raise CellError("Must be a positive number.")
        return number
    if ctype == "er":
        return text_value(value)
    return text_value(value)


# --------------------------------------------------------------------- sheet reading
def _cell_rows(ws: Any) -> list[list[Any]]:
    """All rows as lists, with merged ranges filled from their top-left cell."""
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    for rng in ws.merged_cells.ranges:
        top_left = ws.cell(rng.min_row, rng.min_col).value
        for r in range(rng.min_row, rng.max_row + 1):
            for c in range(rng.min_col, rng.max_col + 1):
                if r - 1 < len(rows):
                    row = rows[r - 1]
                    while len(row) < c:
                        row.append(None)
                    if row[c - 1] is None:
                        row[c - 1] = top_left
    return rows


def find_sheet(sheetnames: Sequence[str], name: str, config: Mapping[str, Any]) -> str | None:
    wanted = norm_header(name)
    for candidate in sheetnames:
        if norm_header(candidate) == wanted:
            return candidate
    for prefix in config.get("sheet_aliases_prefix", []):
        for candidate in sheetnames:
            if norm_header(candidate).startswith(norm_header(prefix)):
                return candidate
    return None


def map_columns(header: Sequence[Any], columns: Sequence[Mapping[str, Any]]) -> tuple[dict[str, int], list[str]]:
    """Map schema column keys to header indexes. Returns (mapping, missing required headers)."""
    index = {}
    for i, cell in enumerate(header):
        key = norm_header(cell)
        if key and key not in index:
            index[key] = i
    mapping: dict[str, int] = {}
    missing = []
    for col in columns:
        names = [col["header"], *col.get("aliases", [])]
        found = next((index[norm_header(n)] for n in names if norm_header(n) in index), None)
        if found is None:
            if col.get("required"):
                missing.append(col["header"])
        else:
            mapping[col["key"]] = found
    return mapping, missing


def read_records(rows: Sequence[Sequence[Any]], columns: Sequence[Mapping[str, Any]], mapping: Mapping[str, int],
                 *, sheet: str, section: str, first_row: int, messages: list[Message]) -> list[dict[str, Any]]:
    records = []
    seen: dict[tuple, int] = {}
    for offset, row in enumerate(rows):
        row_no = first_row + offset
        if all(_blank(v) for v in row):
            continue
        record: dict[str, Any] = {"_row": row_no}
        for col in columns:
            key = col["key"]
            raw = row[mapping[key]] if key in mapping and mapping[key] < len(row) else None
            if _blank(raw):
                record[key] = ""
                if col.get("required"):
                    messages.append(Message("error", "Required value is blank.", sheet, row_no, col["header"], section))
                continue
            try:
                record[key] = convert(raw, col.get("type", "text"))
            except CellError as exc:
                record[key] = text_value(raw, multiline=True)
                messages.append(Message("error", str(exc), sheet, row_no, col["header"], section))
        signature = tuple(str(record.get(c["key"], "")).casefold() for c in columns)
        if signature in seen:
            messages.append(Message("warning", f"Duplicates row {seen[signature]}.", sheet, row_no, "", section))
        else:
            seen[signature] = row_no
        records.append(record)
    return records


# --------------------------------------------------------------------- layouts
def _parse_fields(rows, config, sheet, messages) -> dict[str, Any]:
    details: dict[str, Any] = {}
    header = rows[0] if rows else []
    if [norm_header(v) for v in list(header)[:2]] != ["field", "value"]:
        messages.append(Message("error", "Expected the first two columns to be 'Field' and 'Value'.", sheet, 1))
        return details
    fields = {norm_header(f["label"]): f for f in config["fields"]}
    for offset, row in enumerate(rows[1:], start=2):
        if all(_blank(v) for v in row):
            continue
        label = row[0] if row else None
        value = row[1] if len(row) > 1 else None
        spec = fields.get(norm_header(label))
        if spec is None:
            messages.append(Message("warning", f"Unknown field '{text_value(label)}' ignored.", sheet, offset))
            continue
        if spec["key"] in details:
            messages.append(Message("error", f"Duplicate field '{spec['label']}'.", sheet, offset, spec["label"]))
            continue
        if _blank(value):
            continue
        try:
            if spec["type"] == "year":
                year = int(str(value).strip())
                if not 1900 <= year <= 9999:
                    raise CellError("Year must be a four-digit year.")
                details["year"] = year
            elif spec["type"] == "quarter":
                text = str(value).strip().upper().replace(" ", "").removeprefix("Q")
                if text not in {"1", "2", "3", "4"}:
                    raise CellError("Quarter must be 1, 2, 3 or 4 (Q1-Q4 is also accepted).")
                details["quarter"] = int(text)
            else:
                details[spec["key"]] = convert(value, spec["type"])
        except (CellError, ValueError) as exc:
            text = str(exc) if isinstance(exc, CellError) else f"'{value}' is not valid."
            messages.append(Message("error", text, sheet, offset, spec["label"]))
    for spec in config["fields"]:
        if spec.get("required") and spec["key"] not in details and not any(
                m.field == spec["label"] for m in messages):
            messages.append(Message("error", f"Required value '{spec['label']}' is missing.", sheet, None, spec["label"]))
    return details


def _parse_parts(rows, config, sheet, section, messages) -> tuple[dict[str, Any], str]:
    header = rows[0]
    content = {"paragraphs": [], "closing": "", "sign_off": "", "date": ""}
    mapping, missing = map_columns(header, config["columns"])
    if not missing:
        for offset, row in enumerate(rows[1:], start=2):
            if all(_blank(v) for v in row):
                continue
            part = norm_header(row[mapping["part"]] if mapping["part"] < len(row) else "")
            text = text_value(row[mapping["text"]] if mapping["text"] < len(row) else None, multiline=True)
            target = next((v for k, v in config["parts"].items() if norm_header(k) == part), None)
            if target is None:
                messages.append(Message("error", "Part must be Paragraph, Closing, Sign-off or Date.",
                                        sheet, offset, "Part", section))
            elif target == "paragraphs":
                if text:
                    content["paragraphs"].append(text)
            elif content[target]:
                messages.append(Message("error", f"More than one '{target.replace('_', '-')}' row.",
                                        sheet, offset, "Part", section))
            else:
                content[target] = text
        return content, "standard"
    legacy = [{"key": norm_header(h), "header": h} for h in config.get("legacy_columns", [])]
    lmap, lmissing = map_columns(header, [dict(c, required=True) for c in legacy])
    if lmissing:
        messages.append(Message("error", "Missing expected columns: " + ", ".join(missing), sheet, 1, "", section))
        return content, "invalid"
    for row in rows[1:]:
        values = {k: text_value(row[i] if i < len(row) else None, multiline=True) for k, i in lmap.items()}
        if values.get("paragraph"):
            content["paragraphs"].append(values["paragraph"])
        for key, target in (("closing", "closing"), ("signoff", "sign_off"), ("date", "date")):
            if values.get(key) and not content[target]:
                content[target] = values[key]
    return content, "legacy-columns"


def _split_group_time(text: str) -> tuple[str, str]:
    m = re.match(r"^(.*?)\s*\((.*)\)\s*$", text)
    if not m:
        return text, ""
    try:
        return m.group(1), parse_time(m.group(2))
    except CellError:
        return m.group(1), m.group(2)


def parse_workbook(path: str | Path, schema: Mapping[str, Any], year: int | None = None) -> ParsedWorkbook:
    """Read every worksheet described by the schema. Never modifies the file."""
    result = ParsedWorkbook(str(path))
    msgs = result.messages
    try:
        wb = openpyxl.load_workbook(Path(path), data_only=True)
    except Exception as exc:  # corrupt / not a workbook
        msgs.append(Message("error", f"Could not open the workbook: {exc}"))
        return result
    known_sheets = set()
    for name, config in schema["sheets"].items():
        section = config.get("section")
        actual = find_sheet(wb.sheetnames, name, config)
        if actual is None:
            required = name in schema.get("required_sheets", [])
            result.sheets.append(SheetReport(name, "invalid" if required else "missing", section))
            if required:
                msgs.append(Message("error", "Required worksheet is missing.", name))
            continue
        known_sheets.add(actual)
        rows = _cell_rows(wb[actual])
        while rows and all(_blank(v) for v in rows[-1]):
            rows.pop()
        report = SheetReport(name, "empty", section, found_as=actual)
        result.sheets.append(report)
        if config["layout"] == "fields":
            result.issue_details = _parse_fields(rows, config, actual, msgs)
            report.status = "invalid" if any(m.sheet == actual and m.level == "error" for m in msgs) else "available"
            report.record_count = len(result.issue_details)
            continue
        if len(rows) <= 1:
            msgs.append(Message("warning", "Worksheet is present but contains no records.", actual, None, "", section))
            continue
        errors_before = len([m for m in msgs if m.level == "error"])
        if config["layout"] == "parts":
            content, layout = _parse_parts(rows, config, actual, section, msgs)
            report.layout = layout
            if layout == "invalid":
                report.status = "invalid"
                continue
            result.sections[section] = content
            report.record_count = len(content["paragraphs"])
        else:
            columns = config["columns"]
            mapping, missing = map_columns(rows[0], columns)
            layout = "standard"
            if missing:
                for legacy in config.get("legacy_layouts", []):
                    lmap, lmissing = map_columns(rows[0], legacy["columns"])
                    if not lmissing:
                        columns, mapping, missing, layout = legacy["columns"], lmap, [], legacy["name"]
                        break
            if missing:
                report.status = "invalid"
                msgs.append(Message("error", "Missing expected columns: " + ", ".join(missing), actual, 1, "", section))
                continue
            known = {norm_header(h) for c in columns for h in [c["header"], *c.get("aliases", [])]}
            for cell in rows[0]:
                if not _blank(cell) and norm_header(cell) not in known:
                    msgs.append(Message("warning", f"Column '{text_value(cell)}' is not used.", actual, 1, "", section))
            report.layout = layout
            records = read_records(rows[1:], columns, mapping, sheet=actual, section=section,
                                   first_row=2, messages=msgs)
            if layout == "combined-2026":
                for r in records:
                    r["prayer_group"], r["time"] = _split_group_time(r.pop("group_and_time", ""))
            if config["layout"] == "grouped":
                groups = {v: [] for v in dict.fromkeys(config["groups"].values())}
                for r in records:
                    target = config["groups"].get(" ".join(str(r.get("category", "")).lower().split()))
                    if target is None:
                        msgs.append(Message("error", "Category must be Baptism, Holy Matrimony or Obituary.",
                                            actual, r["_row"], "Category", section))
                        continue
                    groups[target].append(r)
                result.sections[section] = groups
            else:
                result.sections[section] = records
            report.record_count = len(records)
        errors_now = len([m for m in msgs if m.level == "error"])
        report.status = "available" if errors_now == errors_before else (
            "partial" if report.record_count else "invalid")
    for extra in wb.sheetnames:
        if extra not in known_sheets and not norm_header(extra).startswith("instructions"):
            msgs.append(Message("warning", "Worksheet is not part of the template and was ignored.", extra))
    wb.close()
    year = year or result.issue_details.get("year")
    if year:
        _cross_validate(result, int(year))
    return result


def _cross_validate(result: ParsedWorkbook, year: int) -> None:
    quarter = result.issue_details.get("quarter")
    months = None
    if quarter:
        months = [calendar.month_name[m] for m in range(3 * quarter - 2, 3 * quarter + 1)]
    for key, sheet in (("lectionary", "Lectionary"), ("birthdays", "Birthdays"),
                       ("marriage_anniversaries", "Marriage Anniversaries")):
        for r in result.sections.get(key, []):
            if not r.get("month") or not r.get("date"):
                continue
            try:
                month_no = list(calendar.month_name).index(r["month"])
                day = parse_day(r["date"])
                # Birthdays/anniversaries recur yearly: validate against a leap year.
                dt.date(year if key == "lectionary" else 2000, month_no, day)
            except (ValueError, CellError):
                result.messages.append(Message("error", f"{r['date']} {r['month']} {year} is not a real date.",
                                               sheet, r["_row"], "Date", key))
                continue
            if key == "lectionary" and months and r["month"] not in months:
                result.messages.append(Message("warning", f"{r['month']} is outside the issue's quarter.",
                                               sheet, r["_row"], "Month", key))
