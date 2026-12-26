"""Parish profile editor: one focused page per category (used by Settings and first-run Parish Setup).

``load()`` fills every page from a profile; ``collect()`` returns the updated
profile. Fields the pages do not show are carried through untouched, and the
yearly review stamps are only ever added to, never cleared.
"""
from __future__ import annotations

import copy
import datetime as dt
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit,
                               QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget)

from ..core.parish_profile import LIST_FIELDS, REVIEW_LABELS, REVIEW_POLICY_MONTHS, _add_months, empty_profile, mark_reviewed
from .common import AssetField, show_error
from .icons import icon
from .records import COMMON_ROLES, RecordList
from .theme import T

PROFILE_GROUPS = (
    ("Parish profile", (("church", "Church identity", "identification-card"),
                        ("publication", "Publication identity", "seal-check"),
                        ("contacts", "Addresses and contacts", "map-pin"))),
    ("Annual review", (("office_bearers", "Office bearers", "users-three"),
                       ("organisations", "Organisations", "buildings"),
                       ("prayer_groups", "Prayer groups", "hands-praying"),
                       ("fellowships", "Fellowships", "address-book"),
                       ("payments", "Payment and giving", "bank"),
                       ("directory_app", "Parish Directory App", "device-mobile"),
                       ("vicar", "Vicar's photo and signature", "user-circle"))),
    ("Publication design", (("template", "Template and typography", "text-aa"),)),
)
REVIEW_FOR_PAGE = {"office_bearers": "office_bearers", "organisations": "organisations",
                   "prayer_groups": "prayer_groups", "fellowships": "fellowships", "payments": "payments",
                   "directory_app": "directory_app", "vicar": "vicar_assets"}
LIST_PAGES = {"office_bearers": ("person", "office bearers", "name", ("role",),
                                 "No office bearers yet. Add the Vicar and each office bearer printed in the directory."),
              "organisations": ("organisation", "organisations", "name", ("coordinator",),
                                "No organisations yet. Nothing is printed for this section until one is added."),
              "prayer_groups": ("prayer group", "prayer groups", "name", ("contact",),
                                "No prayer groups yet."),
              "fellowships": ("fellowship", "fellowships", "name", ("coordinator",),
                              "No fellowships yet. Nothing is printed for this section until one is added.")}
MULTILINE = ("phones", "notes", "meeting")
DATES = ("tenure_start", "tenure_end", "last_reviewed")


def _text(multiline: bool = False, placeholder: str = ""):
    widget = QPlainTextEdit() if multiline else QLineEdit()
    widget.setPlaceholderText(placeholder)
    if multiline:
        widget.setFixedHeight(84)
        widget.setTabChangesFocus(True)
    return widget


def _get(widget) -> str:
    return (widget.toPlainText() if isinstance(widget, QPlainTextEdit) else widget.text()).strip()


def _set(widget, value: str) -> None:
    (widget.setPlainText if isinstance(widget, QPlainTextEdit) else widget.setText)(value or "")


class ProfileEditor(QStackedWidget):
    """Every parish-profile page. Emits ``changed`` on any edit and ``reviewed(category)``."""
    changed = Signal()
    reviewed = Signal(str)

    def __init__(self, studio, parent=None):
        super().__init__(parent)
        self.studio = studio
        self.profile: dict[str, Any] = empty_profile()
        self.fields: dict[str, Any] = {}
        self.tables: dict[str, RecordList] = {}
        self.assets: dict[str, AssetField] = {}
        self.pages: dict[str, QWidget] = {}
        self.titles: dict[str, str] = {}
        self.review_lines: dict[str, tuple[QFrame, QLabel, QPushButton]] = {}
        self._loading = False
        self._build()

    # ------------------------------------------------------------------ page scaffolding
    def _page(self, key: str, title: str, intro: str, wide: bool = False, scroll: bool | None = None) -> QVBoxLayout:
        inner = QWidget()
        inner.setObjectName("settingspage")
        outer = QHBoxLayout(inner)
        outer.setContentsMargins(44, 34, 44, 30)
        column = QWidget()
        column.setMaximumWidth(980 if wide else 680)
        lay = QVBoxLayout(column)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        heading = QLabel(title)
        heading.setObjectName("pagetitle")
        lead = QLabel(intro)
        lead.setObjectName("pageintro")
        lead.setWordWrap(True)
        lay.addWidget(heading)
        lay.addSpacing(4)
        lay.addWidget(lead)
        lay.addSpacing(20)
        if key in REVIEW_FOR_PAGE:
            lay.addWidget(self._review_line(REVIEW_FOR_PAGE[key]))
            lay.addSpacing(22)
        body = QVBoxLayout()
        body.setSpacing(18)
        scroll = (not wide) if scroll is None else scroll
        lay.addLayout(body, 0 if scroll else 1)
        outer.addWidget(column, 1)
        outer.addStretch(0 if wide else 1)
        if not scroll:
            page = inner
        else:
            lay.addStretch(1)
            page = QScrollArea()
            page.setWidgetResizable(True)
            page.setFrameShape(QFrame.Shape.NoFrame)
            page.setWidget(inner)
        self.pages[key] = page
        self.titles[key] = title
        self.addWidget(page)
        return body

    def _field(self, body: QVBoxLayout, key: str, label: str, widget, help_text: str = "") -> None:
        box = QVBoxLayout()
        box.setSpacing(6)
        title = QLabel(label)
        title.setObjectName("fieldlabel")
        box.addWidget(title)
        box.addWidget(widget)
        if help_text:
            hint = QLabel(help_text)
            hint.setObjectName("faint")
            hint.setWordWrap(True)
            box.addWidget(hint)
        body.addLayout(box)
        self.fields[key] = widget
        self._watch(widget)

    def _watch(self, widget) -> None:
        if isinstance(widget, QLineEdit):
            widget.textChanged.connect(self._dirty)
        elif isinstance(widget, QPlainTextEdit):
            widget.textChanged.connect(self._dirty)
        elif isinstance(widget, QComboBox):
            widget.currentIndexChanged.connect(self._dirty)
        elif isinstance(widget, AssetField):
            widget.changed.connect(self._dirty)
        elif isinstance(widget, RecordList):
            widget.changed.connect(self._dirty)

    def _dirty(self, *_) -> None:
        if not self._loading:
            self.changed.emit()

    def _review_line(self, category: str) -> QFrame:
        frame = QFrame()
        frame.setObjectName("reviewline")
        lay = QHBoxLayout(frame)
        lay.setContentsMargins(14, 10, 10, 10)
        glyph = QLabel()
        glyph.setPixmap(icon("clock", T["fg.muted"], 16).pixmap(16, 16))
        lay.addWidget(glyph)
        text = QLabel("")
        text.setWordWrap(True)
        lay.addWidget(text, 1)
        button = QPushButton("Mark as reviewed")
        button.setIcon(icon("check", T["fg.default"], 15))
        button.clicked.connect(lambda: self._mark_reviewed(category))
        lay.addWidget(button)
        self.review_lines[category] = (frame, text, button)
        return frame

    # ------------------------------------------------------------------ pages
    def _build(self) -> None:
        s = self.studio
        body = self._page("church", "Church identity",
                          "The church's names, as printed on the cover and in standing lines such as the "
                          "New Members welcome. These rarely change.")
        self._field(body, "identity.church_name", "Official church name", _text(placeholder="St. Stephen's Mar Thoma Church"))
        self._field(body, "identity.short_name", "Short name for welcome lines", _text(placeholder="St. Stephen’s"),
                    "Used in sentences such as “Warm welcome to the … family”.")
        self._field(body, "identity.fixed_details", "Other fixed publication details", _text(True))

        body = self._page("publication", "Publication identity",
                          "The newsletter's name and the church's marks on the cover.")
        self._field(body, "identity.publication_title", "Newsletter title", _text(placeholder="Stephanian Koinonia"))
        seal = AssetField(s, "seal", "Shown on the cover. A PNG with a transparent background works best.",
                          preview_size=88)
        logo = AssetField(s, "logo", "Optional.", preview_size=64)
        self.assets.update(church_seal_asset=seal, logo_asset=logo)
        self._field(body, "identity.church_seal_asset", "Church seal", seal)
        row = QHBoxLayout()
        row.setSpacing(16)
        top, bottom = _text(placeholder="optional"), _text(placeholder="e.g. city")
        for key, label, w in (("identity.seal_ring_top", "Lettering around the seal (top)", top),
                              ("identity.seal_ring_bottom", "Lettering around the seal (bottom)", bottom)):
            col = QVBoxLayout()
            self._field(col, key, label, w)
            row.addLayout(col)
        body.addLayout(row)
        self._field(body, "identity.logo_asset", "Logo", logo)

        body = self._page("contacts", "Addresses and contacts",
                          "Printed on the cover and at the top of the Contact Details page.")
        self._field(body, "contacts.church_address", "Church address", _text(True))
        self._field(body, "contacts.parsonage_address", "Parsonage address", _text(True))
        self._field(body, "contacts.phone_numbers", "Official phone numbers", _text(True), "One number per line.")
        self._field(body, "contacts.official_email", "Official email", _text())
        self._field(body, "contacts.website", "Website", _text())

        intros = {"office_bearers": "The Vicar and office bearers printed in the directory. Roles are free text — add "
                                    "as many as the parish has. Tenure dates help the yearly review.",
                  "organisations": "Organisations and their coordinators, printed in the directory.",
                  "prayer_groups": "Prayer groups and their contact people, printed in the directory.",
                  "fellowships": "Fellowships and their coordinators, printed in the directory."}
        titles = {"office_bearers": "Office bearers", "organisations": "Organisations",
                  "prayer_groups": "Prayer groups", "fellowships": "Fellowships"}
        for key, (noun, plural, title_key, subtitle, empty) in LIST_PAGES.items():
            body = self._page(key, titles[key], intros[key], wide=True)
            fields = [(k, label, "multiline" if k in MULTILINE else "date" if k in DATES else "text")
                      for k, label in LIST_FIELDS[key]]
            records = RecordList(fields, noun, title_key, subtitle, plural, empty, studio=s,
                                 completions={"role": COMMON_ROLES})
            self.tables[key] = records
            self._watch(records)
            if key == "office_bearers":
                body.addLayout(self._sheet_buttons())
            body.addWidget(records, 1)

        body = self._page("payments", "Payment and giving",
                          "Printed on the UPI ID and QR Code page. Confirm these whenever the bank details change, "
                          "and at least twice a year.")
        self._field(body, "payments.intro_text", "Introduction", _text(True), "Leave a blank line between paragraphs.")
        for key, label in (("payments.account_name", "Account name"), ("payments.bank_name", "Bank"),
                           ("payments.branch", "Branch"), ("payments.account_number", "Account number"),
                           ("payments.ifsc", "IFSC"), ("payments.upi_id", "UPI ID")):
            self._field(body, key, label, _text())
        qr = AssetField(s, "qr", "The QR code image as issued by the bank.", preview_size=110)
        self.assets["payments.qr_asset"] = qr
        self._field(body, "payments.qr_asset", "Payment QR code", qr)

        body = self._page("directory_app", "Parish Directory App",
                          "How members sign in to the parish directory app, printed on the last page.",
                          wide=True, scroll=True)
        cols = QHBoxLayout()
        cols.setSpacing(36)
        left = QVBoxLayout()
        left.setSpacing(18)
        self._field(left, "directory_app.app_name", "App name", _text())
        self._field(left, "directory_app.member_login_url", "Member login address", _text())
        self._field(left, "directory_app.instructions", "Member instructions", _text(True))
        panel = AssetField(s, "directory-panel", "Optional: a ready-made panel printed instead of the text.",
                           preview_size=80)
        self.assets["directory_app.panel_asset"] = panel
        right = QVBoxLayout()
        self._field(right, "directory_app.panel_asset", "Panel image", panel)
        right.addStretch()
        cols.addLayout(left, 3)
        cols.addLayout(right, 2)
        body.addLayout(cols)
        for key, heading, fields, noun, title_key, subtitle, plural, empty, completions in (
                ("qr_assets", "QR codes", (("label", "Label under the code", "text"), ("asset", "QR code image", "asset")),
                 "QR code", "label", (), "QR codes", "No QR codes yet. Add the App Store and Google Play codes.",
                 {"label": ("App Store", "Google Play")}),
                ("store_links", "Store links", (("label", "Store", "text"), ("url", "Link", "text")), "link", "label",
                 ("url",), "links", "No store links.", {})):
            label = QLabel(heading)
            label.setObjectName("sectiontitle")
            body.addSpacing(8)
            body.addWidget(label)
            records = RecordList(fields, noun, title_key, subtitle, plural, empty, studio=s, completions=completions)
            records.setMinimumHeight(300 if key == "qr_assets" else 230)
            self.tables[key] = records
            self._watch(records)
            body.addWidget(records)

        body = self._page("vicar", "The Vicar's photo and signature",
                          "Printed on the Vicar's Message page. Confirmed every year on 1 April, and replaced when a new "
                          "Vicar comes.")
        photo = AssetField(s, "vicar-photo", "A portrait photograph; it is printed about 3.5 × 3.9 cm.", preview_size=120)
        signature = AssetField(s, "signature", "Optional. Otherwise the sign-off name is set in the signature typeface.")
        self.assets.update({"publication_assets.vicar_photo": photo, "publication_assets.vicar_signature": signature})
        self._field(body, "publication_assets.vicar_name", "The Vicar's name", _text(placeholder="Rev. …"),
                    "As the Vicar signs the message. Used for the yearly check on 1 April.")
        self._field(body, "publication_assets.vicar_photo", "Photograph", photo)
        self._field(body, "publication_assets.vicar_signature", "Signature", signature)

        body = self._page("template", "Template and typography",
                          "The Koinonia template's typefaces and page background. These shape every issue; only the "
                          "accent colours change between issues.")
        background = AssetField(s, "background", "Faint artwork printed behind every page.", preview_size=110)
        self.assets["publication_assets.background_artwork"] = background
        self._field(body, "publication_assets.background_artwork", "Page background", background)
        placement = QComboBox()
        placement.addItem("Fill the page", "cover")
        placement.addItem("Koinonia 2026 template position", "template")
        self._field(body, "publication_assets.background_placement", "Background position", placement)
        heading = QLabel("Typefaces")
        heading.setObjectName("sectiontitle")
        body.addSpacing(6)
        body.addWidget(heading)
        explain = QLabel("The newsletter's typefaces (Aptos, Agency FB, Daytona, Candara, Rastanty Cortez) cannot be "
                         "shipped with the application. Import them, and the page background, from a previous "
                         "Koinonia PDF produced by the parish. Until then open-licence look-alikes are used.")
        explain.setObjectName("muted")
        explain.setWordWrap(True)
        body.addWidget(explain)
        self.font_status = QLabel("")
        self.font_status.setObjectName("muted")
        body.addWidget(self.font_status)
        importer = QPushButton("Import the design from a previous Koinonia PDF…")
        importer.setIcon(icon("upload-simple", T["fg.default"], 16))
        importer.clicked.connect(self._import_design)
        body.addWidget(importer, 0, Qt.AlignmentFlag.AlignLeft)

    # ------------------------------------------------------------------ navigation
    def show_page(self, key: str) -> None:
        if key in self.pages:
            self.setCurrentWidget(self.pages[key])

    def current_key(self) -> str:
        current = self.currentWidget()
        return next((k for k, w in self.pages.items() if w is current), "")

    # ------------------------------------------------------------------ data binding
    @staticmethod
    def _path_get(data: dict, dotted: str) -> Any:
        for part in dotted.split("."):
            data = data.get(part, {}) if isinstance(data, dict) else {}
        return data

    @staticmethod
    def _path_set(data: dict, dotted: str, value: Any) -> None:
        parts = dotted.split(".")
        for part in parts[:-1]:
            data = data.setdefault(part, {})
        data[parts[-1]] = value

    def load(self, profile: dict[str, Any]) -> None:
        self._loading = True
        try:
            self.profile = copy.deepcopy(profile)
            for key, widget in self.fields.items():
                value = self._path_get(self.profile, key)
                if isinstance(widget, AssetField):
                    widget.set_value(value or "")
                elif isinstance(widget, QComboBox):
                    widget.setCurrentIndex(1 if isinstance(value, dict) or value == "template" else 0)
                else:
                    _set(widget, "\n".join(value) if isinstance(value, list) else str(value or ""))
            self.tables["office_bearers"].set_records(self.profile.get("leadership", {}).get("office_bearers", []))
            for key in ("organisations", "prayer_groups", "fellowships"):
                self.tables[key].set_records(self.profile.get(key, []))
            app = self.profile.get("directory_app", {})
            self.tables["store_links"].set_records(app.get("store_links", []))
            self.tables["qr_assets"].set_records(app.get("qr_assets", []))
            self._refresh_status()
        finally:
            self._loading = False

    def _refresh_status(self) -> None:
        review = self.profile.get("review", {})
        today = dt.date.today()
        for category, (frame, text, _button) in self.review_lines.items():
            stamp = review.get(category, "")
            months = REVIEW_POLICY_MONTHS.get(category) or 12
            try:
                reviewed = dt.date.fromisoformat(stamp)
            except (TypeError, ValueError):
                reviewed = None
            if category in ("office_bearers", "vicar_assets"):  # confirmed each 1 April, not a rolling year
                from ..core.handover import confirmed_for, handover_date, review_line
                term = today.year if today >= handover_date(today.year) else today.year - 1
                text.setText(review_line(self.profile, today, category))
                tone = "" if (confirmed_for(self.profile, term, category)
                              or confirmed_for(self.profile, term + 1, category)) else "due"
            elif reviewed is None:
                text.setText(f"{REVIEW_LABELS.get(category, 'These details')} have not been reviewed yet. They stay in use "
                             "until you change them.")
                tone = "due"
            else:
                due = _add_months(reviewed, months)
                if due <= today:
                    text.setText(f"Reviewed {reviewed:%d %b %Y}. Due for review since {due:%b %Y} — still in use; "
                                 "confirm they are current.")
                    tone = "due"
                else:
                    text.setText(f"Reviewed {reviewed:%d %b %Y}  ·  next review {due:%b %Y}")
                    tone = ""
            frame.setProperty("tone", tone)
            frame.style().unpolish(frame)
            frame.style().polish(frame)
        fonts = self.profile.get("publication_assets", {}).get("template_fonts", {})
        self.font_status.setText(f"{len(fonts)} Koinonia typeface(s) imported." if fonts
                                 else "Using open-licence look-alike typefaces.")

    def collect(self) -> dict[str, Any]:
        profile = copy.deepcopy(self.profile)
        for key, widget in self.fields.items():
            if isinstance(widget, AssetField):
                value: Any = widget.value
            elif isinstance(widget, QComboBox):
                current = self._path_get(profile, key)
                value = (current if isinstance(current, dict) else "template") if widget.currentData() == "template" \
                    else "cover"
                if value == "template":
                    from ..render.fonts import TEMPLATE_BACKGROUND_PLACEMENT
                    value = dict(TEMPLATE_BACKGROUND_PLACEMENT)
            else:
                value = _get(widget)
                if key == "contacts.phone_numbers":
                    value = [line.strip() for line in value.split("\n") if line.strip()]
            self._path_set(profile, key, value)
        profile.setdefault("leadership", {})["office_bearers"] = self.tables["office_bearers"].records()
        for key in ("organisations", "prayer_groups", "fellowships"):
            profile[key] = self.tables[key].records()
        app = profile.setdefault("directory_app", {})
        app["store_links"] = self.tables["store_links"].records()
        app["qr_assets"] = [{"label": r.get("label", "").strip(), "asset": r.get("asset", "")}
                            for r in self.tables["qr_assets"].records() if r.get("asset")]
        return profile

    def _sheet_buttons(self) -> QHBoxLayout:
        """Office bearers as an Excel sheet: download (filled with the current list) and import it back."""
        row = QHBoxLayout()
        row.setSpacing(8)
        hint = QLabel("Every April: download the sheet, change it for the new year, and import it.")
        hint.setObjectName("faint")
        hint.setWordWrap(True)
        row.addWidget(hint, 1)
        self.import_sheet_btn = QPushButton("Import from Excel…")
        self.import_sheet_btn.setIcon(icon("upload-simple", T["fg.default"], 15))
        self.import_sheet_btn.clicked.connect(lambda *_: self.import_office_bearers())
        self.download_sheet_btn = QPushButton("Download Excel sheet")
        self.download_sheet_btn.setIcon(icon("download-simple", T["fg.default"], 15))
        self.download_sheet_btn.clicked.connect(lambda *_: self.download_office_bearers())
        row.addWidget(self.download_sheet_btn)
        row.addWidget(self.import_sheet_btn)
        return row

    def download_office_bearers(self):
        from .office_bearers_sheet import download
        return download(self, self.tables["office_bearers"].records())

    def import_office_bearers(self, chosen=None) -> bool:
        """Replace the office bearers with an Excel sheet, after a preview. ``chosen``: (path, result) for tests."""
        from .office_bearers_sheet import ImportPreview, choose_and_read, current_term
        chosen = chosen or choose_and_read(self)
        if not chosen:
            return False
        path, result = chosen
        preview = ImportPreview(path, self.tables["office_bearers"].records(), result.rows, result.warnings,
                                current_term(self.studio.today()), self)
        self.last_preview = preview
        if not preview.exec():
            return False
        self.tables["office_bearers"].set_records(result.rows)
        if preview.mark.isChecked():
            self._mark_reviewed("office_bearers")  # saves, in Settings
        else:
            self._dirty()
        return True

    def _mark_reviewed(self, category: str) -> None:
        profile = self.collect()
        if category == "vicar_assets":
            from ..core.handover import finish_vicar_change, vicar_change, vicar_change_problems
            if vicar_change(profile):
                missing = vicar_change_problems(profile)
                if missing:
                    show_error(self, "The new Vicar", "Still the previous Vicar's: " + ", ".join(missing)
                               + ". Replace them, then mark as reviewed.")
                    return
                profile = finish_vicar_change(profile)
        self.profile = mark_reviewed(profile, category, self.studio.today())
        self._refresh_status()
        self.reviewed.emit(category)

    def _import_design(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Previous Koinonia PDF", "", "PDF (*.pdf)")
        if not path:
            return
        try:
            self.studio.save_profile(self.collect())
            messages = self.studio.import_template_design(path)
        except Exception as exc:  # noqa: BLE001 - reported to the administrator
            show_error(self, "Could not import the design", exc)
            return
        self.load(self.studio.profile())
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.information(self, "Design imported", "\n".join(messages))
