"""Parish profile editor (used by first-run Parish Setup and by Settings)."""
from __future__ import annotations

import copy
import datetime as dt
from typing import Any

from PySide6.QtWidgets import (QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QLineEdit, QPlainTextEdit,
                               QScrollArea, QTabWidget, QVBoxLayout, QWidget)

from ..core.parish_profile import LIST_FIELDS, REVIEW_LABELS, empty_profile, mark_reviewed
from .common import AssetField, RecordTable, button, heading, note, show_error


def _text(multiline: bool = False, placeholder: str = ""):
    widget = QPlainTextEdit() if multiline else QLineEdit()
    widget.setPlaceholderText(placeholder)
    if multiline:
        widget.setFixedHeight(80)
    return widget


def _get(widget) -> str:
    return (widget.toPlainText() if isinstance(widget, QPlainTextEdit) else widget.text()).strip()


def _set(widget, value: str) -> None:
    (widget.setPlainText if isinstance(widget, QPlainTextEdit) else widget.setText)(value or "")


def _scroll(inner: QWidget) -> QScrollArea:
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setWidget(inner)
    return area


class ProfileEditor(QTabWidget):
    """Tabs A-I. ``load()`` fills the widgets; ``collect()`` returns an updated profile."""

    TABS = ("Church identity", "Addresses and contacts", "Office bearers", "Organisations", "Prayer groups",
            "Fellowships", "Payment and giving", "Parish Directory App", "Publication assets")

    def __init__(self, studio, parent=None):
        super().__init__(parent)
        self.studio = studio
        self.profile: dict[str, Any] = empty_profile()
        self.fields: dict[str, Any] = {}
        self.tables: dict[str, RecordTable] = {}
        self.assets: dict[str, AssetField] = {}
        self._build()

    # ------------------------------------------------------------------ construction
    def _form_tab(self, title: str, intro: str, rows: list[tuple[str, str, Any]]) -> QFormLayout:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.addWidget(heading(title, 2))
        outer.addWidget(note(intro))
        form = QFormLayout()
        for key, label, widget in rows:
            self.fields[key] = widget
            form.addRow(label, widget)
        outer.addLayout(form)
        outer.addStretch()
        self.addTab(_scroll(page), title)
        return form

    def _list_tab(self, key: str, title: str, intro: str, multiline=("phones", "notes", "meeting")) -> None:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(heading(title, 2))
        layout.addWidget(note(intro))
        table = RecordTable(LIST_FIELDS[key], multiline)
        self.tables[key] = table
        layout.addWidget(table, 1)
        if key in REVIEW_LABELS:
            row = QHBoxLayout()
            self.fields[f"review:{key}"] = note("")
            row.addWidget(self.fields[f"review:{key}"])
            row.addStretch()
            row.addWidget(button("Mark as reviewed today", lambda k=key: self._mark_reviewed(k)))
            layout.addLayout(row)
        self.addTab(page, title)

    def _build(self) -> None:
        s = self.studio
        seal = AssetField(s, "seal", "Church seal shown on the cover (PNG with a transparent background works best).")
        logo = AssetField(s, "logo", "Church logo (optional).")
        self.assets.update(church_seal_asset=seal, logo_asset=logo)
        self._form_tab("Church identity", "Printed on the cover and in standing lines such as the New Members welcome.", [
            ("identity.church_name", "Official church name", _text(placeholder="St. Stephen's Mar Thoma Church")),
            ("identity.short_name", "Short name for welcome lines", _text(placeholder="St. Stephen’s")),
            ("identity.publication_title", "Newsletter title", _text(placeholder="Stephanian Koinonia")),
            ("identity.church_seal_asset", "Church seal", seal),
            ("identity.seal_ring_top", "Lettering around the seal (top)", _text(placeholder="optional")),
            ("identity.seal_ring_bottom", "Lettering around the seal (bottom)", _text(placeholder="e.g. city")),
            ("identity.logo_asset", "Logo", logo),
            ("identity.fixed_details", "Other fixed publication details", _text(True)),
        ])
        self._form_tab("Addresses and contacts", "Printed on the cover and at the top of Contact Details.", [
            ("contacts.church_address", "Church address", _text(True)),
            ("contacts.parsonage_address", "Parsonage address", _text(True)),
            ("contacts.phone_numbers", "Official phone numbers (one per line)", _text(True)),
            ("contacts.official_email", "Official email", _text()),
            ("contacts.website", "Website", _text()),
        ])
        self._list_tab("office_bearers", "Office bearers",
                       "Add a row per role. Roles can change at any time; tenure dates help with annual reviews.")
        self._list_tab("organisations", "Organisations", "Leave empty if there are none; nothing is printed then.")
        self._list_tab("prayer_groups", "Prayer groups", "Prayer-group contacts printed in the directory.")
        self._list_tab("fellowships", "Fellowships", "Leave empty if there are none; nothing is printed then.")
        qr = AssetField(s, "qr", "Payment QR code image (as issued by the bank).", preview_size=110)
        self.assets["payments.qr_asset"] = qr
        form = self._form_tab("Payment and giving", "Printed on the UPI ID and QR Code page. Confirm periodically.", [
            ("payments.intro_text", "Introduction (blank line between paragraphs)", _text(True)),
            ("payments.account_name", "Account name", _text()),
            ("payments.bank_name", "Bank name", _text()),
            ("payments.branch", "Branch", _text()),
            ("payments.account_number", "Account number", _text()),
            ("payments.ifsc", "IFSC", _text()),
            ("payments.upi_id", "UPI ID", _text()),
            ("payments.qr_asset", "Payment QR code", qr),
        ])
        self.fields["review:payments"] = note("")
        form.addRow(self.fields["review:payments"], button("Mark as confirmed today",
                                                           lambda: self._mark_reviewed("payments")))
        panel = AssetField(s, "directory-panel", "Optional: a ready-made panel image used instead of the text below.")
        self.assets["directory_app.panel_asset"] = panel
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(heading("Parish Directory App", 2))
        form = QFormLayout()
        for key, label, widget in [("directory_app.app_name", "App name", _text()),
                                   ("directory_app.member_login_url", "Member login address", _text()),
                                   ("directory_app.instructions", "Member instructions", _text(True)),
                                   ("directory_app.panel_asset", "Panel image", panel)]:
            self.fields[key] = widget
            form.addRow(label, widget)
        layout.addLayout(form)
        layout.addWidget(note("QR codes (e.g. App Store, Google Play) with a short label under each:"))
        self.qr_rows: list[tuple[QLineEdit, AssetField]] = []
        for i in range(3):
            label, field = QLineEdit(), AssetField(s, "qr", f"QR code {i + 1}", preview_size=70)
            label.setPlaceholderText("Label, e.g. App Store")
            row = QHBoxLayout()
            row.addWidget(label)
            row.addWidget(field, 1)
            layout.addLayout(row)
            self.qr_rows.append((label, field))
        layout.addWidget(note("Store links"))
        self.tables["store_links"] = RecordTable((("label", "Store"), ("url", "Link")))
        layout.addWidget(self.tables["store_links"])
        self.addTab(_scroll(page), "Parish Directory App")
        photo = AssetField(s, "vicar-photo", "Vicar's photograph for the Vicar's Message page.", preview_size=110)
        signature = AssetField(s, "signature", "Optional signature image (otherwise the sign-off name is "
                                               "set in the signature typeface).")
        background = AssetField(s, "background", "Faint page-background artwork printed behind every page.",
                                preview_size=110)
        self.assets.update({"publication_assets.vicar_photo": photo, "publication_assets.vicar_signature": signature,
                            "publication_assets.background_artwork": background})
        placement = QComboBox()
        placement.addItem("Fill the page", "cover")
        placement.addItem("Koinonia 2026 template position", "template")
        self.fields["publication_assets.background_placement"] = placement
        self.font_status = note("")
        form = self._form_tab("Publication assets", "Reusable images and the Koinonia typefaces.", [
            ("publication_assets.vicar_photo", "Vicar's photo", photo),
            ("publication_assets.vicar_signature", "Vicar's signature", signature),
            ("publication_assets.background_artwork", "Page background", background),
            ("publication_assets.background_placement", "Background position", placement),
        ])
        form.addRow(heading("Koinonia typefaces", 2))
        form.addRow(note("The newsletter's typefaces (Aptos, Agency FB, Daytona, Candara, Rastanty Cortez) cannot be "
                         "shipped with the application. Import them, and the page background, from a previous "
                         "Koinonia PDF produced by the parish. Until then open-licence look-alikes are used."))
        form.addRow(self.font_status, button("Import design from a previous Koinonia PDF…", self._import_design))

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
        self.profile = copy.deepcopy(profile)
        for key, widget in self.fields.items():
            if key.startswith("review:"):
                continue
            value = self._path_get(self.profile, key)
            if isinstance(widget, AssetField):
                widget.set_value(value or "")
            elif isinstance(widget, QComboBox):
                widget.setCurrentIndex(1 if isinstance(value, dict) or value == "template" else 0)
            else:
                _set(widget, "\n".join(value) if isinstance(value, list) else str(value or ""))
        self.tables["office_bearers"].set_records(self.profile["leadership"].get("office_bearers", []))
        for key in ("organisations", "prayer_groups", "fellowships"):
            self.tables[key].set_records(self.profile.get(key, []))
        self.tables["store_links"].set_records(self.profile["directory_app"].get("store_links", []))
        qrs = self.profile["directory_app"].get("qr_assets", [])
        for i, (label, field) in enumerate(self.qr_rows):
            label.setText(qrs[i].get("label", "") if i < len(qrs) else "")
            field.set_value(qrs[i].get("asset", "") if i < len(qrs) else "")
        self._refresh_status()

    def _refresh_status(self) -> None:
        review = self.profile.get("review", {})
        for key in ("office_bearers", "organisations", "prayer_groups", "fellowships", "payments"):
            label = self.fields.get(f"review:{key}")
            if label:
                label.setText(f"Last reviewed: {review.get(key) or 'not yet'}")
        fonts = self.profile.get("publication_assets", {}).get("template_fonts", {})
        self.font_status.setText(f"{len(fonts)} Koinonia typeface(s) imported." if fonts
                                 else "Using open-licence look-alike typefaces.")

    def collect(self) -> dict[str, Any]:
        profile = copy.deepcopy(self.profile)
        for key, widget in self.fields.items():
            if key.startswith("review:"):
                continue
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
        profile["leadership"]["office_bearers"] = self.tables["office_bearers"].records()
        for key in ("organisations", "prayer_groups", "fellowships"):
            profile[key] = self.tables[key].records()
        profile["directory_app"]["store_links"] = self.tables["store_links"].records()
        profile["directory_app"]["qr_assets"] = [{"label": label.text().strip(), "asset": field.value}
                                                 for label, field in self.qr_rows if field.value]
        return profile

    def _mark_reviewed(self, key: str) -> None:
        self.profile = mark_reviewed(self.collect(), key, dt.date.today())
        self._refresh_status()

    def _import_design(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Previous Koinonia PDF", "", "PDF (*.pdf)")
        if not path:
            return
        try:
            self.studio.save_profile(self.collect())
            messages = self.studio.import_template_design(path)
        except Exception as exc:
            show_error(self, "Could not import the design", exc)
            return
        self.load(self.studio.profile())
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.information(self, "Design imported", "\n".join(messages))
