"""The quarterly issue workflow: setup, upload, validation, review, theme and cover,
generation, preview and export."""
from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

from PySide6.QtCore import QPointF, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QImage, QPixmap
from PySide6.QtPdf import QPdfDocument
from PySide6.QtPdfWidgets import QPdfView
from PySide6.QtWidgets import (QLayout, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QGroupBox,
                               QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSlider,
                               QSpinBox, QStackedWidget, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout,
                               QWidget, QHeaderView)

from ..core.issue_metadata import QUARTER_MONTHS
from ..render.cover import CoverCrop
from ..services.studio import WorkflowError
from .common import RecordTable, button, clear_layout, confirm, heading, note, run_in_background, show_error

STATUS_TEXT = {"available": "Ready", "partial": "Partly available", "missing": "Missing", "invalid": "Needs correction",
               "omitted": "Omitted", "excluded": "Left out"}
STATUS_COLOUR = {"available": "#1d6b38", "partial": "#8a5300", "missing": "#b00020", "invalid": "#b00020",
                 "omitted": "#6b6473", "excluded": "#6b6473"}
STEPS = ("1. Issue details", "2. Upload files", "3. Check content", "4. Review sections", "5. Palette and cover",
         "6. Generate", "7. Preview and export")


def scroll(widget: QWidget) -> QScrollArea:
    """Scrollable page; content keeps its natural height instead of being squeezed."""
    if widget.layout() is not None:
        widget.layout().setSizeConstraint(QLayout.SizeConstraint.SetMinAndMaxSize)
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setWidget(widget)
    return area


# ===================================================================== section editor
class SectionEditor(QDialog):
    """Enter or correct a section's content by hand (changes are audited)."""

    def __init__(self, studio, issue_id: str, section: str, title: str, content: Any, parent=None):
        super().__init__(parent)
        self.studio, self.issue_id, self.section = studio, issue_id, section
        self.setWindowTitle(f"Edit {title}")
        self.resize(1100, 650)
        layout = QVBoxLayout(self)
        layout.addWidget(heading(title, 2))
        layout.addWidget(note("Type the content exactly as it should be printed. Your changes are recorded, and the "
                              "uploaded files are not altered. Use 'Return to uploaded content' to undo."))
        sheet = next((c for c in studio.schema["sheets"].values() if c.get("section") == section), None)
        self.widgets: dict[str, Any] = {}
        if section == "vicar_message":
            content = content or {}
            self.paragraphs = QPlainTextEdit("\n\n".join(content.get("paragraphs", [])))
            layout.addWidget(note("Message (leave a blank line between paragraphs):"))
            layout.addWidget(self.paragraphs, 1)
            form = QFormLayout()
            for key, label in (("closing", "Closing line"), ("sign_off", "Sign-off name"), ("date", "Date")):
                self.widgets[key] = QLineEdit(content.get(key, ""))
                form.addRow(label, self.widgets[key])
            layout.addLayout(form)
        elif sheet and sheet["layout"] == "grouped":
            tabs = QTabWidget()
            columns = [(c["key"], c["header"]) for c in sheet["columns"] if c["key"] != "category"]
            for key, label in (("baptism", "Baptism"), ("holy_matrimony", "Holy Matrimony"), ("obituary", "Obituary")):
                table = RecordTable(columns, ("details", "name"))
                table.set_records((content or {}).get(key, []))
                self.widgets[key] = table
                tabs.addTab(table, label)
            layout.addWidget(tabs, 1)
        else:
            columns = [(c["key"], c["header"]) for c in sheet["columns"]]
            if section == "area_wise_prayer_meetings" and any("member_details" in r for r in content or []):
                columns = [("date", "Date"), ("prayer_group", "Prayer Group"), ("time", "Time"),
                           ("member_details", "Member details")]
            multiline = [c["key"] for c in sheet["columns"] if c.get("type") == "multiline"] + ["member_details"]
            table = RecordTable(columns, multiline)
            table.set_records(content or [])
            self.widgets["records"] = table
            layout.addWidget(table, 1)
        self.note = QLineEdit()
        self.note.setPlaceholderText("Reason for the change (optional, kept in the audit record)")
        layout.addWidget(self.note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        revert = buttons.addButton("Return to uploaded content", QDialogButtonBox.ButtonRole.ResetRole)
        revert.clicked.connect(self._revert)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _value(self) -> Any:
        if self.section == "vicar_message":
            paragraphs = [p.strip() for p in self.paragraphs.toPlainText().split("\n\n") if p.strip()]
            return {"paragraphs": paragraphs, **{k: w.text().strip() for k, w in self.widgets.items()}}
        if "records" in self.widgets:
            return self.widgets["records"].records()
        return {k: w.records() for k, w in self.widgets.items()}

    def _save(self) -> None:
        self.studio.save_section_content(self.issue_id, self.section, self._value(), self.note.text().strip())
        self.accept()

    def _revert(self) -> None:
        if confirm(self, "Return to uploaded content", "Discard your manual entries for this section?"):
            self.studio.clear_section_content(self.issue_id, self.section)
            self.accept()


# ===================================================================== pages
class SetupPage(QWidget):
    created = Signal(str)

    def __init__(self, studio):
        super().__init__()
        self.studio = studio
        layout = QVBoxLayout(self)
        layout.addWidget(heading("Issue details"))
        form = QFormLayout()
        self.quarter = QComboBox()
        for q, months in QUARTER_MONTHS.items():
            self.quarter.addItem(f"Q{q}  ({months[0]} – {months[-1]})", q)
        self.year = QSpinBox()
        self.year.setRange(2000, 2100)
        today = dt.date.today()
        self.year.setValue(today.year)
        self.quarter.setCurrentIndex((today.month - 1) // 3)
        self.volume = QSpinBox()
        self.volume.setRange(1, 9999)
        self.suggestion = note("")
        self.months = note("")
        self.issue_id = note("")
        self.title = QLineEdit()
        self.title.setPlaceholderText(studio.profile()["identity"].get("publication_title") or "Stephanian Koinonia")
        form.addRow("Quarter", self.quarter)
        form.addRow("Year", self.year)
        form.addRow("Months", self.months)
        form.addRow("Volume", self.volume)
        form.addRow("", self.suggestion)
        form.addRow("Issue title (optional)", self.title)
        form.addRow("Issue ID", self.issue_id)
        layout.addLayout(form)
        layout.addWidget(button("Create issue and continue", self._create, primary=True), 0, Qt.AlignmentFlag.AlignLeft)
        layout.addStretch()
        self.quarter.currentIndexChanged.connect(self._refresh)
        self.year.valueChanged.connect(self._refresh)
        self._refresh()

    def _refresh(self) -> None:
        q, y = self.quarter.currentData(), self.year.value()
        months = QUARTER_MONTHS[q]
        self.months.setText(f"{months[0]}, {months[1]}, {months[2]} {y}")
        self.issue_id.setText(f"{y}-Q{q}")
        suggested = self.studio.suggest_volume(y, q)
        existing = self.studio.store.load_issue(f"{y}-Q{q}")
        if existing:
            self.volume.setValue(int(existing["volume"]))
            self.suggestion.setText(f"This issue already exists ({existing.get('status')}); it will be reopened.")
        elif suggested:
            self.volume.setValue(suggested)
            self.suggestion.setText(f"Suggested from issue history: Vol. {suggested}. You can change it.")
        else:
            self.suggestion.setText("No earlier issue recorded; enter the volume number.")

    def _create(self) -> None:
        try:
            record = self.studio.create_issue(self.year.value(), self.quarter.currentData(), self.volume.value(),
                                              self.title.text().strip())
        except (WorkflowError, ValueError) as exc:
            show_error(self, "Issue", exc)
            return
        self.created.emit(record["issue_id"])


class UploadPage(QWidget):
    changed = Signal()

    def __init__(self, studio):
        super().__init__()
        self.studio = studio
        self.issue_id = ""
        inner = QWidget()
        self.box = QVBoxLayout(inner)
        layout = QVBoxLayout(self)
        layout.addWidget(scroll(inner))  # constraint applied by scroll()

    def load(self, issue_id: str) -> None:
        self.issue_id = issue_id
        record = self.studio.issue(issue_id)
        clear_layout(self.box)
        self.box.addWidget(heading("Upload files"))
        wb = next((s for s in record["sources"] if s["kind"] == "workbook"), None)
        group = QGroupBox("Quarterly Excel workbook")
        g = QVBoxLayout(group)
        if wb:
            errors = sum(1 for m in wb["messages"] if m["level"] == "error")
            g.addWidget(note(f"{wb['label']} — {len([s for s in wb['sheets'] if s['status'] == 'available'])} sheet(s) "
                             f"with content, {errors} error(s).", "error" if errors else "ok"))
        else:
            g.addWidget(note("Use the standard workbook template (download it from the dashboard)."))
        g.addWidget(button("Replace workbook…" if wb else "Choose workbook…", self._workbook, primary=not wb))
        self.box.addWidget(group)
        group = QGroupBox("Supporting documents (optional)")
        g = QVBoxLayout(group)
        g.addWidget(note("Word (.docx), text-based PDF or Excel files for a single section, e.g. the Vicar's Message. "
                         "Choose which section each document is for."))
        for s in record["sources"]:
            if s["kind"] == "workbook":
                continue
            row = QHBoxLayout()
            title = next(c["title"] for c in self.studio.catalog if c["id"] == s["section"])
            errors = [m for m in s["messages"] if m["level"] == "error"]
            row.addWidget(note(f"{s['label']} → {title}" + (f" — {errors[0]['text']}" if errors else " — read"),
                               "error" if errors else "ok"), 1)
            row.addWidget(button("Remove", lambda sid=s["source_id"]: self._remove(sid)))
            g.addLayout(row)
        g.addWidget(button("Add document…", self._document))
        self.box.addWidget(group)
        group = QGroupBox("Cover artwork")
        g = QHBoxLayout(group)
        cover = record.get("cover", {})
        preview = QLabel()
        preview.setFixedSize(120, 170)
        preview.setStyleSheet("background:#222;")
        if cover.get("artwork"):
            path = self.studio.store.asset_path(cover["artwork"])
            pix = QPixmap(str(path)) if path else QPixmap()
            preview.setPixmap(pix.scaled(preview.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                         Qt.TransformationMode.SmoothTransformation))
        g.addWidget(preview)
        right = QVBoxLayout()
        right.addWidget(note("Upload only the picture. The title, volume, quarter, seal and contact details are "
                             "added automatically. The original image is not changed."))
        if cover.get("artwork"):
            right.addWidget(note(f"{cover['label']} — {cover['width_px']}×{cover['height_px']} pixels", "ok"))
        right.addWidget(button("Choose artwork…", self._cover, primary=not cover.get("artwork")))
        right.addStretch()
        g.addLayout(right, 1)
        self.box.addWidget(group)
        self.box.addStretch()

    def _workbook(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Quarterly workbook", "", "Excel (*.xlsx *.xlsm)")
        if path:
            self.studio.add_workbook(self.issue_id, path)
            self.load(self.issue_id)
            self.changed.emit()

    def _document(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Supporting document", "",
                                              "Documents (*.docx *.pdf *.xlsx *.xlsm)")
        if not path:
            return
        sections = [c for c in self.studio.catalog if c["source"] == "issue"]
        title, ok = QInputDialog.getItem(self, "Which section is this for?", "Section:",
                                         [c["title"] for c in sections], 0, False)
        if not ok:
            return
        section = next(c["id"] for c in sections if c["title"] == title)
        try:
            entry = self.studio.add_document(self.issue_id, path, section)
        except Exception as exc:
            show_error(self, "Document", exc)
            return
        problems = [m["text"] for m in entry["messages"] if m["level"] == "error"]
        if problems:
            QMessageBox.warning(self, "Document", "\n".join(problems))
        self.load(self.issue_id)
        self.changed.emit()

    def _remove(self, source_id: str) -> None:
        self.studio.remove_source(self.issue_id, source_id)
        self.load(self.issue_id)
        self.changed.emit()

    def _cover(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Cover artwork", "", "Images (*.png *.jpg *.jpeg *.webp *.tif *.tiff)")
        if not path:
            return
        try:
            warnings = self.studio.set_cover(self.issue_id, path)
        except ValueError as exc:
            show_error(self, "Cover artwork", exc)
            return
        if warnings:
            QMessageBox.warning(self, "Cover artwork", "\n".join(warnings))
        self.load(self.issue_id)
        self.changed.emit()


class ValidationPage(QWidget):
    def __init__(self, studio):
        super().__init__()
        self.studio = studio
        inner = QWidget()
        self.box = QVBoxLayout(inner)
        layout = QVBoxLayout(self)
        layout.addWidget(scroll(inner))  # constraint applied by scroll()

    def load(self, issue_id: str) -> None:
        record = self.studio.issue(issue_id)
        state = self.studio.content_state(issue_id, record)
        clear_layout(self.box)
        self.box.addWidget(heading("Check content"))
        wb = next((s for s in record["sources"] if s["kind"] == "workbook"), None)
        details = wb["issue_details"] if wb else {}
        self.box.addWidget(note(f"Issue: {record['year']} Q{record['quarter']}, Vol. {record['volume']}"
                                + (f"  •  Workbook says: {details.get('year', '?')} Q{details.get('quarter', '?')}"
                                   f"{', Vol. ' + str(details['volume']) if details.get('volume') else ''}" if wb else "")))
        if wb:
            table = QTableWidget(len(wb["sheets"]), 3)
            table.setHorizontalHeaderLabels(["Worksheet", "Status", "Records"])
            for r, sheet in enumerate(wb["sheets"]):
                status = {"missing": "Not in workbook", "empty": "Empty", "available": "Read",
                          "partial": "Read with errors", "invalid": "Could not be read"}[sheet["status"]]
                for c, value in enumerate((sheet["name"] + (f" (found as '{sheet['found_as']}')"
                                                            if sheet.get("found_as") and sheet["found_as"] != sheet["name"]
                                                            else ""), status, str(sheet["record_count"]))):
                    table.setItem(r, c, QTableWidgetItem(value))
            table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
            table.setMinimumHeight(30 * (len(wb["sheets"]) + 1))
            self.box.addWidget(table)
        counts: dict[str, int] = {}
        for a in state.assessments:
            counts[a.status] = counts.get(a.status, 0) + 1
        self.box.addWidget(heading("Sections", 2))
        self.box.addWidget(note("  •  ".join(f"{STATUS_TEXT[k]}: {v}" for k, v in counts.items())))
        if state.conflicts:
            self.box.addWidget(note(f"{len(state.conflicts)} section(s) have different content in different files "
                                    "— resolve them on the next screen.", "warn"))
        errors = [m for m in state.messages if m["level"] == "error"]
        warnings = [m for m in state.messages if m["level"] == "warning"]
        self.box.addWidget(heading(f"Errors ({len(errors)})", 2))
        for m in errors[:200]:
            self.box.addWidget(note(f"{m['source']} — {self.studio._message_text(m)}", "error"))
        if not errors:
            self.box.addWidget(note("No blocking errors.", "ok"))
        self.box.addWidget(heading(f"Warnings ({len(warnings)})", 2))
        for m in warnings[:200]:
            self.box.addWidget(note(f"{m['source']} — {self.studio._message_text(m)}", "warn"))
        if state.style_changes:
            self.box.addWidget(heading(f"House-style formatting ({len(state.style_changes)} change(s))", 2))
            for c in state.style_changes[:200]:
                self.box.addWidget(note(f"{c.section} #{c.record} {c.field}: “{c.before}” → “{c.after}”"))
        self.box.addStretch()


class ReviewPage(QWidget):
    changed = Signal()

    def __init__(self, studio, open_settings):
        super().__init__()
        self.studio, self.open_settings = studio, open_settings
        self.issue_id = ""
        inner = QWidget()
        self.box = QVBoxLayout(inner)
        layout = QVBoxLayout(self)
        layout.addWidget(scroll(inner))  # constraint applied by scroll()

    def load(self, issue_id: str) -> None:
        self.issue_id = issue_id
        state = self.studio.content_state(issue_id)
        record = self.studio.issue(issue_id)
        clear_layout(self.box)
        self.box.addWidget(heading("Review sections"))
        self.box.addWidget(note("Every missing section must be supplied or omitted before generating. Omitted and "
                                "left-out sections leave no empty pages."))
        conflicts = {c.section: c for c in state.conflicts}
        for a in state.assessments:
            group = QGroupBox(a.title)
            g = QVBoxLayout(group)
            colour = STATUS_COLOUR[a.status]
            g.addWidget(QLabel(f"<b style='color:{colour}'>{STATUS_TEXT[a.status]}</b> — {a.record_count} item(s)"
                               f"  <span style='color:#6b6473'>({'optional' if a.optional else 'normally included'})</span>"))
            if a.reason:
                g.addWidget(note(a.reason))
            for err in a.errors[:12]:
                g.addWidget(note(err, "error"))
            if a.sources_checked:
                g.addWidget(note("Checked: " + a.sources_checked))
            row = QHBoxLayout()
            if a.source == "issue":
                row.addWidget(button("Enter or correct content…", lambda sid=a.section_id, t=a.title: self._edit(sid, t)))
            else:
                row.addWidget(button("Edit in Parish Settings…", self.open_settings))
            decision = record["decisions"].get(a.section_id)
            if a.status in ("missing", "partial", "invalid") or (a.status == "omitted"):
                if a.status == "omitted":
                    row.addWidget(button("Undo omission", lambda sid=a.section_id: self._decide(sid, None)))
                elif a.status == "missing":
                    row.addWidget(button("Omit this section", lambda sid=a.section_id: self._decide(sid, "omit")))
                elif a.status == "invalid":
                    row.addWidget(button("Leave this section out", lambda sid=a.section_id: self._decide(sid, "exclude")))
            if a.status == "available":
                row.addWidget(button("Leave out of this issue", lambda sid=a.section_id: self._decide(sid, "exclude")))
            if a.status == "excluded" and decision:
                row.addWidget(button("Include again", lambda sid=a.section_id: self._decide(sid, None)))
            row.addStretch()
            g.addLayout(row)
            for sub in a.subsections:
                key = f"{a.section_id}/{sub.subsection_id}"
                srow = QHBoxLayout()
                srow.addWidget(QLabel(f"   • {sub.title}: <span style='color:{STATUS_COLOUR[sub.status]}'>"
                                      f"{STATUS_TEXT[sub.status]}</span> ({sub.record_count})"))
                if sub.status == "missing":
                    srow.addWidget(button("Omit", lambda k=key: self._decide(k, "omit")))
                elif sub.status == "available":
                    srow.addWidget(button("Leave out", lambda k=key: self._decide(k, "exclude")))
                elif key in record["decisions"]:
                    srow.addWidget(button("Undo", lambda k=key: self._decide(k, None)))
                srow.addStretch()
                g.addLayout(srow)
            if a.section_id in conflicts:
                c = conflicts[a.section_id]
                g.addWidget(note("These files contain different content. Choose which to use:", "warn"))
                crow = QHBoxLayout()
                for cand in c.candidates:
                    crow.addWidget(button(f"Use {cand.label} ({cand.summary})",
                                          lambda src=cand.source_id: self._resolve(a.section_id, src)))
                if c.can_combine:
                    crow.addWidget(button("Combine both lists", lambda: self._resolve(a.section_id, "combine")))
                crow.addStretch()
                g.addLayout(crow)
            self.box.addWidget(group)
        self.box.addStretch()

    def _decide(self, key: str, decision: str | None) -> None:
        self.studio.set_decision(self.issue_id, key, decision)
        self.load(self.issue_id)
        self.changed.emit()

    def _resolve(self, section: str, choice: str) -> None:
        self.studio.resolve_conflict(self.issue_id, section, choice)
        self.load(self.issue_id)
        self.changed.emit()

    def _edit(self, section: str, title: str) -> None:
        content = self.studio.content_state(self.issue_id).content.get(section)
        if SectionEditor(self.studio, self.issue_id, section, title, content, self).exec():
            self.load(self.issue_id)
            self.changed.emit()


def pdf_page_pixmap(path: Path, page: int, width: int) -> QPixmap:
    doc = QPdfDocument()
    doc.load(str(path))
    size = doc.pagePointSize(page)
    height = int(width * size.height() / size.width()) if size.width() else int(width * 1.414)
    image: QImage = doc.render(page, size.toSize().scaled(width, height, Qt.AspectRatioMode.KeepAspectRatio))
    doc.close()
    return QPixmap.fromImage(image)


class ThemeCoverPage(QWidget):
    changed = Signal()

    def __init__(self, studio):
        super().__init__()
        self.studio = studio
        self.issue_id = ""
        layout = QHBoxLayout(self)
        left = QVBoxLayout()
        left.addWidget(heading("Palette and cover"))
        self.palette_info = note("")
        self.palette_box = QComboBox()
        left.addWidget(self.palette_info)
        prow = QHBoxLayout()
        prow.addWidget(self.palette_box, 1)
        prow.addWidget(button("Use this palette", self._manual))
        prow.addWidget(button("Use automatic choice", self._automatic))
        left.addLayout(prow)
        self.swatches = QHBoxLayout()
        left.addLayout(self.swatches)
        left.addWidget(heading("Cover position", 2))
        self.sliders = {}
        for key, label, lo, hi in (("scale", "Zoom", 100, 300), ("offset_x", "Left ↔ right", -100, 100),
                                   ("offset_y", "Top ↕ bottom", -100, 100)):
            s = QSlider(Qt.Orientation.Horizontal)
            s.setRange(lo, hi)
            self.sliders[key] = s
            row = QHBoxLayout()
            row.addWidget(QLabel(label))
            row.addWidget(s, 1)
            left.addLayout(row)
        left.addWidget(button("Update cover preview", self._apply_crop, primary=True))
        self.cover_warnings = note("", "warn")
        left.addWidget(self.cover_warnings)
        left.addWidget(heading("Printed on the cover", 2))
        self.cover_facts = note("")
        left.addWidget(self.cover_facts)
        left.addStretch()
        self.preview = QLabel("Cover preview")
        self.preview.setFixedSize(380, 538)
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setStyleSheet("background:#eee;border:1px solid #ccc;")
        layout.addLayout(left, 1)
        layout.addWidget(self.preview)

    def load(self, issue_id: str) -> None:
        self.issue_id = issue_id
        record = self.studio.issue(issue_id)
        choice = self.studio.theme_choice(issue_id)
        self.palette_box.clear()
        cycle, rows, upcoming = self.studio.palette_overview()
        for row in rows:
            if row.available_now or (choice and row.palette.id == choice.theme_id):
                self.palette_box.addItem(row.palette.name, row.palette.id)
        if choice:
            self.palette_info.setText(f"Chosen palette: {self.studio.palettes[choice.theme_id].name} "
                                      f"(cycle {choice.cycle}).")
            self.palette_box.setCurrentIndex(max(0, self.palette_box.findData(choice.theme_id)))
        elif upcoming:
            self.palette_info.setText(f"Suggested unused palette: {self.studio.palettes[upcoming].name}.")
        else:
            self.palette_info.setText("No approved palette is unused in this cycle. Approve another palette in "
                                      "Parish Settings > Colour palettes.")
        clear_layout(self.swatches)
        pid = choice.theme_id if choice else upcoming
        if pid:
            from .settings import palette_preview
            self.swatches.addWidget(palette_preview(self.studio.palettes[pid].tokens))
            self.swatches.addStretch()
        crop = CoverCrop.from_dict(record.get("cover", {}).get("crop"))
        self.sliders["scale"].setValue(int(crop.scale * 100))
        self.sliders["offset_x"].setValue(int(crop.offset_x * 100))
        self.sliders["offset_y"].setValue(int(crop.offset_y * 100))
        ident, contacts = self.studio.profile()["identity"], self.studio.profile()["contacts"]
        meta = self.studio.meta(record)
        self.cover_facts.setText(
            f"{meta.cover_volume} • {(ident.get('publication_title') or 'Stephanian Koinonia').upper()} • "
            f"{meta.cover_period}\nSeal: {'saved' if ident.get('church_seal_asset') else 'missing — add it in Parish Settings'}"
            f"\nChurch: {contacts.get('church_address') or '—'}\nParsonage: {contacts.get('parsonage_address') or '—'}"
            f"\n{contacts.get('website', '')}  {contacts.get('official_email', '')}  "
            f"{', '.join(contacts.get('phone_numbers', []))}")
        self._render_preview()

    def _render_preview(self) -> None:
        if not self.studio.issue(self.issue_id).get("cover", {}).get("artwork"):
            self.preview.setText("Upload the cover artwork first.")
            return
        self.preview.setText("Rendering…")

        def done(path):
            self.preview.setPixmap(pdf_page_pixmap(path, 0, 380))

        run_in_background(self, lambda: self.studio.cover_preview(self.issue_id), done,
                          lambda msg, _tb: self.preview.setText("Preview failed: " + msg))

    def _apply_crop(self) -> None:
        crop = CoverCrop(self.sliders["scale"].value() / 100, self.sliders["offset_x"].value() / 100,
                         self.sliders["offset_y"].value() / 100)
        try:
            warnings = self.studio.set_cover_crop(self.issue_id, crop)
        except WorkflowError as exc:
            show_error(self, "Cover", exc)
            return
        self.cover_warnings.setText("\n".join(warnings))
        self._render_preview()
        self.changed.emit()

    def _manual(self) -> None:
        if self.palette_box.currentData():
            self._choose("manual", self.palette_box.currentData())

    def _automatic(self) -> None:
        self._choose("automatic", None)

    def _choose(self, mode: str, theme_id: str | None) -> None:
        try:
            self.studio.choose_theme(self.issue_id, mode, theme_id)
        except WorkflowError as exc:
            show_error(self, "Palette", exc)
        self.load(self.issue_id)
        self.changed.emit()


class GeneratePage(QWidget):
    generated = Signal()

    def __init__(self, studio):
        super().__init__()
        self.studio = studio
        self.issue_id = ""
        layout = QVBoxLayout(self)
        layout.addWidget(heading("Generate the newsletter"))
        self.blockers = note("")
        layout.addWidget(self.blockers)
        self.go = button("Generate newsletter", self._generate, primary=True)
        layout.addWidget(self.go, 0, Qt.AlignmentFlag.AlignLeft)
        self.bar = QProgressBar()
        self.bar.setVisible(False)
        self.stage = note("")
        layout.addWidget(self.bar)
        layout.addWidget(self.stage)
        self.result = note("")
        layout.addWidget(self.result)
        layout.addStretch()

    def load(self, issue_id: str) -> None:
        self.issue_id = issue_id
        blockers = self.studio.generation_blockers(issue_id)
        if blockers:
            self.blockers.setText("Before generating:\n• " + "\n• ".join(blockers))
            self.blockers.setStyleSheet("color:#b00020")
        else:
            self.blockers.setText("Everything is ready. Generation runs entirely on this computer.")
            self.blockers.setStyleSheet("color:#1d6b38")
        self.go.setEnabled(not blockers)

    def _generate(self) -> None:
        self.go.setEnabled(False)
        self.bar.setVisible(True)
        self.result.setText("")

        def progress(i, n, stage):
            self.bar.setRange(0, n)
            self.bar.setValue(i)
            self.bar.setFormat(f"Step {i + 1} of {n}")
            self.stage.setText(stage + "…")

        def done(result):
            self.bar.setValue(self.bar.maximum())
            self.stage.setText("")
            status = "All checks passed." if result.checks.ok else "Some checks failed:\n• " + "\n• ".join(result.checks.failed)
            fonts = "" if result.uses_template_fonts else ("\nNote: the Koinonia typefaces have not been imported; "
                                                          "look-alike fonts were used (Parish Settings > Publication assets).")
            self.result.setText(f"Generated {result.page_count} pages. {status}{fonts}")
            self.go.setEnabled(True)
            self.generated.emit()

        def failed(message, _tb):
            self.stage.setText("")
            self.bar.setVisible(False)
            self.result.setText("Generation failed: " + message + "\nNothing was saved and no palette was used.")
            self.result.setStyleSheet("color:#b00020")
            self.go.setEnabled(True)

        run_in_background(self, lambda cb: self.studio.generate_preview(self.issue_id, cb), done, failed, progress)


class PreviewPage(QWidget):
    exported = Signal()

    def __init__(self, studio):
        super().__init__()
        self.studio = studio
        self.issue_id = ""
        self.exported_path: Path | None = None
        self.doc = QPdfDocument(self)
        self.view = QPdfView()
        self.view.setDocument(self.doc)
        self.view.setPageMode(QPdfView.PageMode.SinglePage)
        self.view.setZoomMode(QPdfView.ZoomMode.FitInView)
        self.thumbs = QListWidget()
        self.thumbs.setFixedWidth(190)
        self.thumbs.setViewMode(QListWidget.ViewMode.IconMode)
        self.thumbs.setFlow(QListWidget.Flow.TopToBottom)
        self.thumbs.setWrapping(False)
        self.thumbs.setMovement(QListWidget.Movement.Static)
        self.thumbs.setSpacing(6)
        self.thumbs.currentRowChanged.connect(lambda row: row >= 0 and self.view.pageNavigator().jump(row, QPointF()))
        self.info = note("")
        prev_btn, next_btn = button("◀ Previous", lambda: self._step(-1)), button("Next ▶", lambda: self._step(1))
        self.export_btn = button("Export PDF…", self._export, primary=True)
        self.open_btn = button("Open exported PDF", self._open)
        self.open_btn.setEnabled(False)
        top = QHBoxLayout()
        top.addWidget(heading("Preview and export"))
        top.addStretch()
        for b in (prev_btn, next_btn, self.export_btn, self.open_btn):
            top.addWidget(b)
        body = QHBoxLayout()
        body.addWidget(self.thumbs)
        body.addWidget(self.view, 1)
        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.info)
        layout.addLayout(body, 1)

    def load(self, issue_id: str) -> None:
        self.issue_id = issue_id
        preview = self.studio.issue(issue_id).get("last_preview")
        self.thumbs.clear()
        self.doc.close()
        if not preview or not Path(preview["path"]).exists():
            self.info.setText("Generate the newsletter first.")
            self.export_btn.setEnabled(False)
            return
        self.doc.load(preview["path"])
        failed = preview.get("checks_failed")
        self.info.setText(f"{preview['pages']} pages • palette {self.studio.palettes[preview['theme']].name} • "
                          + ("checks passed" if not failed else "checks failed: " + "; ".join(failed)))
        self.export_btn.setEnabled(not failed)
        for page in range(self.doc.pageCount()):
            item = QListWidgetItem(f"Page {page + 1}")
            item.setIcon(pdf_page_pixmap(Path(preview["path"]), page, 120))
            self.thumbs.addItem(item)
        from PySide6.QtCore import QSize
        self.thumbs.setIconSize(QSize(120, 170))
        self.thumbs.setCurrentRow(0)

    def _step(self, step: int) -> None:
        row = self.thumbs.currentRow() + step
        if 0 <= row < self.thumbs.count():
            self.thumbs.setCurrentRow(row)

    def _export(self) -> None:
        folder = Path.home() / "Documents"
        default = self.studio.default_export_path(self.issue_id, folder if folder.exists() else Path.home())
        path, _ = QFileDialog.getSaveFileName(self, "Export newsletter", str(default), "PDF (*.pdf)")
        if not path:
            return
        overwrite = False
        if Path(path).exists():
            if not confirm(self, "Replace file?", f"{Path(path).name} already exists. Replace it?"):
                return
            overwrite = True
        try:
            self.exported_path = self.studio.export_preview(self.issue_id, path, overwrite=overwrite)
        except (WorkflowError, OSError) as exc:
            show_error(self, "Export", exc)
            return
        self.open_btn.setEnabled(True)
        QMessageBox.information(self, "Exported", f"Saved to {self.exported_path}")
        self.exported.emit()

    def _open(self) -> None:
        if self.exported_path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.exported_path)))


class IssueFlow(QWidget):
    """Steps 1-7 for one issue."""
    back_to_dashboard = Signal()

    def __init__(self, studio, open_settings):
        super().__init__()
        self.studio = studio
        self.issue_id = ""
        self.steps = QListWidget()
        self.steps.setObjectName("steps")
        self.steps.setFixedWidth(220)
        for name in STEPS:
            self.steps.addItem(name)
        self.stack = QStackedWidget()
        self.setup = SetupPage(studio)
        self.upload = UploadPage(studio)
        self.validation = ValidationPage(studio)
        self.review = ReviewPage(studio, open_settings)
        self.theme = ThemeCoverPage(studio)
        self.generate = GeneratePage(studio)
        self.preview = PreviewPage(studio)
        self.pages = [self.setup, self.upload, self.validation, self.review, self.theme, self.generate, self.preview]
        for page in self.pages:
            self.stack.addWidget(page)
        self.setup.created.connect(self.open_issue)
        self.generate.generated.connect(lambda: self.go(6))
        self.steps.currentRowChanged.connect(self._show)
        nav = QHBoxLayout()
        nav.addWidget(button("◀ Dashboard", self.back_to_dashboard.emit))
        self.title = note("")
        nav.addWidget(self.title, 1)
        nav.addWidget(button("Back", lambda: self.go(self.steps.currentRow() - 1)))
        nav.addWidget(button("Next", lambda: self.go(self.steps.currentRow() + 1), primary=True))
        right = QVBoxLayout()
        right.addWidget(self.stack, 1)
        right.addLayout(nav)
        layout = QHBoxLayout(self)
        layout.addWidget(self.steps)
        layout.addLayout(right, 1)

    def new_issue(self) -> None:
        self.issue_id = ""
        self.setup._refresh()
        self.title.setText("New issue")
        self.steps.setCurrentRow(0)

    def open_issue(self, issue_id: str, step: int = 1) -> None:
        self.issue_id = issue_id
        record = self.studio.issue(issue_id)
        self.title.setText(f"{issue_id} • Vol. {record['volume']} • {record.get('status', 'draft')}")
        self.go(step)

    def go(self, row: int) -> None:
        row = max(0, min(len(self.pages) - 1, row))
        if row > 0 and not self.issue_id:
            show_error(self, "Issue", "Create the issue first.")
            row = 0
        self.steps.setCurrentRow(row)
        self._show(row)

    def _show(self, row: int) -> None:
        if row < 0:
            return
        page = self.pages[row]
        if row > 0 and self.issue_id:
            try:
                page.load(self.issue_id)
            except WorkflowError as exc:
                show_error(self, "Issue", exc)
        self.stack.setCurrentWidget(page)
