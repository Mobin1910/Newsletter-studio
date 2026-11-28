"""Deterministic, offline extraction of supporting documents.

Supported: DOCX (paragraphs and tables), text-based PDF (selectable text) and
additional Excel workbooks. Nothing is "understood" automatically: the
administrator assigns each document to a section, and a section-specific mapper
reads it using fixed rules (table headers, simple line patterns). Anything the
rules cannot read is reported so the administrator can enter or correct it in
the section editor.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from .workbook_parser import (CellError, Message, map_columns, norm_header, parse_full_date, parse_month,
                              parse_time, read_records, format_full_date)

MIN_PDF_TEXT_CHARS = 20


@dataclass
class DocumentText:
    path: str
    kind: str  # docx | pdf | xlsx
    paragraphs: list[str] = field(default_factory=list)
    styles: list[str] = field(default_factory=list)  # paragraph style names (DOCX)
    tables: list[list[list[str]]] = field(default_factory=list)
    ok: bool = True
    message: str = ""


class UnsupportedDocument(Exception):
    pass


def extract_document(path: str | Path) -> DocumentText:
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return _extract_docx(path)
    if suffix == ".pdf":
        return _extract_pdf(path)
    if suffix in (".xlsx", ".xlsm"):
        return DocumentText(str(path), "xlsx", message="Excel workbook: read with the workbook reader.")
    raise UnsupportedDocument(
        f"{path.name}: unsupported file type. Use a Word document (.docx), a text-based PDF or an Excel workbook.")


def _extract_docx(path: Path) -> DocumentText:
    import docx  # python-docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    document = docx.Document(str(path))
    out = DocumentText(str(path), "docx")
    for child in document.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            para = Paragraph(child, document)
            if para.text.strip():
                out.paragraphs.append(para.text.strip())
                out.styles.append(para.style.name if para.style is not None else "")
        elif tag == "tbl":
            table = Table(child, document)
            rows = []
            for row in table.rows:
                rows.append(["\n".join(p.text for p in cell.paragraphs).strip() for cell in row.cells])
            out.tables.append(rows)
    if not out.paragraphs and not out.tables:
        out.ok, out.message = False, f"{path.name}: the document contains no text."
    return out


def _extract_pdf(path: Path) -> DocumentText:
    from pypdf import PdfReader
    out = DocumentText(str(path), "pdf")
    try:
        reader = PdfReader(str(path))
        text = "\n".join((page.extract_text() or "") for page in reader.pages)
    except Exception as exc:
        out.ok, out.message = False, f"{path.name}: the PDF could not be read ({exc})."
        return out
    if len(re.sub(r"\s", "", text)) < MIN_PDF_TEXT_CHARS:
        out.ok = False
        out.message = (f"{path.name}: no selectable text was found. It may be a scanned image. "
                       "Please supply a Word (.docx) or Excel version, or type the content into the section editor.")
        return out
    # A blank line separates paragraphs; single line breaks inside a paragraph are joined.
    blocks = re.split(r"\n\s*\n", text.replace("\r", ""))
    for block in blocks:
        lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
        if lines:
            out.paragraphs.extend(lines if len(blocks) == 1 else [" ".join(lines)])
    return out


# --------------------------------------------------------------------- section mappers
@dataclass
class MappedContent:
    section: str
    content: Any
    messages: list[Message] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.content not in (None, [], {}) and not any(m.level == "error" for m in self.messages)


DATE_LINE = re.compile(r"^\d{1,2}\s*(st|nd|rd|th)?\s+[A-Za-z]+\.?,?\s+\d{4}\.?$|^\d{1,2}[/.-]\d{1,2}[/.-]\d{4}$")


def map_vicar_message(doc: DocumentText) -> MappedContent:
    """Paragraphs in order; trailing date, sign-off and closing are detected by fixed rules."""
    paras = list(doc.paragraphs)
    content = {"paragraphs": [], "closing": "", "sign_off": "", "date": ""}
    messages = []
    if paras and DATE_LINE.match(paras[-1].strip()):
        content["date"] = paras.pop().strip()
    if paras and len(paras[-1].split()) <= 5 and not paras[-1].rstrip().endswith("."):
        content["sign_off"] = paras.pop().strip()
    if paras and len(paras[-1].split()) <= 8:
        content["closing"] = paras.pop().strip()
    content["paragraphs"] = [p for p in paras if p.strip()]
    if not content["paragraphs"]:
        messages.append(Message("error", "No message paragraphs were found.", Path(doc.path).name))
    messages.append(Message("warning", "Check that the closing line, sign-off and date were detected correctly.",
                            Path(doc.path).name))
    return MappedContent("vicar_message", content, messages)


def map_table_section(doc: DocumentText, sheet_name: str, sheet_config: Mapping[str, Any]) -> MappedContent:
    """Use the first document table whose header matches the section's worksheet columns."""
    section = sheet_config["section"]
    name = Path(doc.path).name
    for t_index, table in enumerate(doc.tables, start=1):
        if not table:
            continue
        mapping, missing = map_columns(table[0], sheet_config["columns"])
        if missing or not mapping:
            continue
        messages: list[Message] = []
        records = read_records(table[1:], sheet_config["columns"], mapping, sheet=f"{name} table {t_index}",
                               section=section, first_row=2, messages=messages)
        if sheet_config["layout"] == "grouped":
            groups = {v: [] for v in dict.fromkeys(sheet_config["groups"].values())}
            for r in records:
                target = sheet_config["groups"].get(" ".join(str(r.get("category", "")).lower().split()))
                if target:
                    groups[target].append(r)
                else:
                    messages.append(Message("error", "Unknown category.", name, r["_row"], "Category", section))
            return MappedContent(section, groups, messages)
        return MappedContent(section, records, messages)
    wanted = ", ".join(c["header"] for c in sheet_config["columns"] if c.get("required"))
    return MappedContent(section, None, [Message(
        "error", f"No table with the expected column headings ({wanted}) was found. "
                 "Enter the content in the section editor instead.", name, None, "", section)])


EVENT_LINE = re.compile(r"^(?P<date>.+?)\s*(?:–|—|-|:)\s+(?P<event>.+)$")
EVENT_TIME = re.compile(r"\s*@\s*(\d{1,2}[:.]\d{2})\s*([ap]\.?m\.?)?", re.I)


def map_events_paragraphs(doc: DocumentText) -> MappedContent:
    """Month headings followed by "date – event" lines (times written as "@ 08:30 am")."""
    records, messages, month = [], [], ""
    name = Path(doc.path).name
    for i, text in enumerate(doc.paragraphs, start=1):
        clean = text.strip()
        try:
            month = parse_month(clean)
            continue
        except CellError:
            pass
        m = EVENT_LINE.match(clean)
        if not m or not month:
            if records or month:
                messages.append(Message("warning", f"Line not recognised as an event: '{clean[:60]}'", name, i))
            continue
        date, event = m.group("date").strip(), m.group("event").strip()
        time = ""
        found = EVENT_TIME.search(date) or EVENT_TIME.search(event)
        if found:
            try:
                time = parse_time(found.group(1).replace(".", ":") + (" " + found.group(2) if found.group(2) else ""))
            except CellError:
                time = found.group(0).strip(" @")
            date, event = EVENT_TIME.sub("", date).strip(), EVENT_TIME.sub("", event).strip(" .")
        records.append({"_row": i, "month": month, "date": date, "time": time, "event": event.rstrip("."),
                        "description": ""})
    if not records:
        messages.append(Message("error", "No events found. Expected month headings followed by "
                                         "'date – event' lines.", name, None, "", "major_upcoming_events"))
    return MappedContent("major_upcoming_events", records, messages)


NEWBORN_LINE = re.compile(
    r"^(?P<p1>.+?) and (?P<p2>.+?) \(\s*ER\s*(?:No\.?)?\s*(?P<er>\d+)\s*(?:/\s*(?P<grp>[^)]+?))?\s*\)\s*"
    r"blessed with (?:a )?baby (?P<child>[a-z ]+?) on (?P<date>.+?)\.?$", re.I)


def map_newborn_paragraphs(doc: DocumentText) -> MappedContent:
    records, messages = [], []
    name = Path(doc.path).name
    for i, text in enumerate(doc.paragraphs, start=1):
        m = NEWBORN_LINE.match(text.strip())
        if not m:
            continue
        date = m.group("date").strip()
        try:
            date = format_full_date(parse_full_date(date))
        except CellError:
            messages.append(Message("warning", f"Date '{date}' kept as written.", name, i))
        records.append({"_row": i, "parent_1": m.group("p1").strip(), "parent_2": m.group("p2").strip(),
                        "er_number": m.group("er"), "prayer_group": (m.group("grp") or "").strip(),
                        "child": m.group("child").strip(), "date": date, "announcement": ""})
    if not records:
        messages.append(Message("error", "No announcements in the form 'Parent and Parent (ER 000/Group) "
                                         "blessed with a baby boy on 1st January 2027' were found.",
                                name, None, "", "newborn_babies"))
    return MappedContent("newborn_babies", records, messages)


def map_document(doc: DocumentText, section: str, schema: Mapping[str, Any]) -> MappedContent:
    """Read an assigned document for one section using that section's fixed rules."""
    if not doc.ok:
        return MappedContent(section, None, [Message("error", doc.message, Path(doc.path).name, None, "", section)])
    if section == "vicar_message":
        return map_vicar_message(doc)
    sheet_name, config = next(((n, c) for n, c in schema["sheets"].items() if c.get("section") == section),
                              (None, None))
    if config is None:
        return MappedContent(section, None, [Message("error", "This section is maintained in Parish Settings.",
                                                     Path(doc.path).name)])
    if doc.tables:
        mapped = map_table_section(doc, sheet_name, config)
        if mapped.content:
            return mapped
    if section == "major_upcoming_events":
        return map_events_paragraphs(doc)
    if section == "newborn_babies":
        return map_newborn_paragraphs(doc)
    return map_table_section(doc, sheet_name, config)
