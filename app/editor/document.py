"""The issue rendered for the workspace canvas.

Uses the print renderer's own builders and stylesheet (``render.sections``,
``render.styles``, ``render.cover``) in editor mode. Everything the editor adds
is marked ``ed-only`` and lives only in this document; the print path never
builds it.

* Sections that will print are rendered exactly as they will print.
* Sections that still need information appear as a placeholder at their place
  in the publication, with the actions that resolve them.
* Each printed section carries a zero-height tray (lifecycle, upload slots,
  "Leave out"), so editor chrome never changes the page layout.
"""
from __future__ import annotations

import html
import json
from dataclasses import dataclass
from typing import Any

from ..core.section_policy import SectionAssessment
from ..paths import assets_dir
from ..render import sections as S
from ..render.cover import CoverCrop, cover_parts
from ..render.engine import section_blocks
from ..render.fonts import font_face_css, resolve_font_faces
from ..render.styles import stylesheet
from .model import LIFECYCLE, REVIEW_CATEGORY, SLOTS, APP_QR_LABELS, EditorSession

e = html.escape
WEB = assets_dir() / "editor"

STATUS = {  # assessment status -> (sidebar label, css key)
    "available": ("Ready", "ready"), "partial": ("Partially complete", "partial"),
    "missing": ("Needs information", "missing"), "invalid": ("Needs review", "review"),
    "omitted": ("Excluded", "excluded"), "excluded": ("Excluded", "excluded"),
}
LIFECYCLE_TEXT = {"quarterly": "This issue", "annual": "Parish profile · reviewed yearly",
                  "permanent": "Parish profile"}


@dataclass
class SectionStatus:
    section_id: str
    title: str
    label: str
    key: str
    reason: str
    lifecycle: str
    subsections: list[tuple[str, str, str, str]]  # (id, title, label, key)


def _button(action: str, text: str, **data: str) -> str:
    attrs = "".join(f" data-{k.replace('_', '-')}='{e(v)}'" for k, v in data.items())
    return f"<button type='button' class='ed-btn' data-act='{action}'{attrs}>{e(text)}</button>"


class EditorDocument:
    """Builds the canvas page for one issue and the state shown around it."""

    def __init__(self, session: EditorSession):
        self.session = session
        self.studio = session.studio

    # ------------------------------------------------------------------ shared inputs
    def tokens(self) -> tuple[dict[str, str], str]:
        """Palette tokens and a short description (chosen palette, the suggested one, or the baseline)."""
        choice = self.studio.theme_choice(self.session.issue_id)
        if choice and choice.theme_id in self.studio.palettes:
            p = self.studio.palettes[choice.theme_id]
            return dict(p.tokens), p.name
        try:
            _cycle, _rows, suggested = self.studio.palette_overview()
        except Exception:  # noqa: BLE001 - fall back to the baseline palette
            suggested = None
        pid = suggested if suggested in self.studio.palettes else "purple"
        return dict(self.studio.palettes[pid].tokens), f"{self.studio.palettes[pid].name} (suggested)"

    def font_css(self, profile: dict[str, Any]) -> str:
        faces, _ = resolve_font_faces(profile.get("publication_assets", {}).get("template_fonts", {}),
                                      self.studio.store.asset_path)
        return font_face_css(faces)

    # ------------------------------------------------------------------ statuses (sidebar)
    def statuses(self, state=None) -> list[SectionStatus]:
        state = state or self.session.state()
        profile = self.studio.profile()
        reminders = self.studio.review_reminders()
        out = []
        record = self.studio.issue(self.session.issue_id)
        has_cover = bool((record.get("cover") or {}).get("artwork"))
        out.append(SectionStatus("cover", "Cover", "Ready" if has_cover else "Needs information",
                                 "ready" if has_cover else "missing",
                                 "" if has_cover else "Upload the cover artwork.", "quarterly", []))
        for a in state.assessments:
            label, key = STATUS[a.status]
            lifecycle = LIFECYCLE.get(a.section_id, "quarterly")
            reason = a.reason or ""
            category = REVIEW_CATEGORY.get(a.section_id)
            if a.status == "available" and category and profile.get("setup_complete") and any(
                    r.startswith(self._review_label(category)) for r in reminders):
                label, key, reason = "Needs review", "review", "Due for its yearly review: confirm it is current."
            if a.section_id == "vicar_message" and a.status == "available":
                assets = profile.get("publication_assets", {})
                if not assets.get("vicar_photo"):
                    label, key, reason = "Partially complete", "partial", "The Vicar's photo has not been added."
            subs = [(s.subsection_id, s.title, *STATUS[s.status]) for s in a.subsections]
            out.append(SectionStatus(a.section_id, a.title, label, key, reason, lifecycle, subs))
        return out

    @staticmethod
    def _review_label(category: str) -> str:
        from ..core.parish_profile import REVIEW_LABELS
        return REVIEW_LABELS.get(category, category)

    # ------------------------------------------------------------------ cover
    def cover_markup(self, font_css: str) -> tuple[str, str, dict[str, Any]]:
        record = self.studio.issue(self.session.issue_id)
        profile = self.studio.profile()
        cover = record.get("cover") or {}
        artwork = self.studio.store.asset_path(cover["artwork"]) if cover.get("artwork") else None
        if artwork is not None and not artwork.exists():
            artwork = None
        crop = CoverCrop.from_dict(cover.get("crop"))
        overlay = cover.get("overlay", "none")
        css, body = cover_parts(self.studio.meta(record), profile, artwork, crop, self.studio.store.asset_path,
                                font_css, editor=True, overlay=overlay)
        info = {"has_art": artwork is not None, "width_px": cover.get("width_px"), "height_px": cover.get("height_px"),
                "crop": crop.clamped().to_dict(), "label": cover.get("label", ""), "overlay": overlay}
        if artwork is None:
            body = body.replace("<div class='page'>", "<div class='page ed-empty-cover'>", 1)
        return css, body, info

    # ------------------------------------------------------------------ flow
    def _tray(self, sid: str, a: SectionAssessment | None, profile: dict[str, Any]) -> str:
        """Zero-height, editor-only controls at the top of a section."""
        lifecycle = LIFECYCLE.get(sid, "quarterly")
        chips = [f"<span class='ed-life ed-life-{lifecycle}'>{e(LIFECYCLE_TEXT[lifecycle])}</span>"]
        category = REVIEW_CATEGORY.get(sid)
        if category:
            stamp = profile.get("review", {}).get(category, "")
            chips.append(_button("reviewed", f"Mark reviewed{' (last ' + stamp + ')' if stamp else ''}",
                                 category=category))
        assets = profile.get("publication_assets", {})
        if sid == "vicar_message":
            if not assets.get("vicar_photo"):
                chips.append(_button("slot-add", "+ Vicar's photo", slot="vicar_photo"))
            if not assets.get("vicar_signature"):
                chips.append(_button("slot-add", "+ Signature (optional)", slot="vicar_signature"))
        if sid == "giving_details" and not profile.get("payments", {}).get("qr_asset"):
            chips.append(_button("slot-add", "+ Payment QR code", slot="payment_qr"))
        if sid == "parish_directory_app":
            app = profile.get("directory_app", {})
            if not app.get("panel_asset"):
                chips.append(_button("slot-add", "+ App panel image", slot="app_panel"))
            labels = {q.get("label") for q in app.get("qr_assets", [])}
            for label in APP_QR_LABELS:
                if label not in labels:
                    chips.append(_button("slot-add", f"+ {label} QR", slot="app_qr/new", label=label))
            chips.append(_button("slot-add", "+ Other QR", slot="app_qr/new", label="QR code"))
        if a is not None and sid != "contact_details":
            chips.append(_button("decide", "Leave out", key=sid, decision="exclude"))
        return f"<div class='ed-only ed-tray' data-for='{e(sid)}'>{''.join(chips)}</div>"

    def _placeholder(self, a: SectionAssessment, errors: list[str], conflicts) -> str:
        """A section that needs information or review, shown where it belongs in the publication."""
        sid = a.section_id
        source = next(c for c in self.studio.catalog if c["id"] == sid)["source"]
        lines = [f"<div class='ed-ph-title'>{e(a.title)}</div>",
                 f"<div class='ed-ph-status ed-st-{STATUS[a.status][1]}'>{e(STATUS[a.status][0])}</div>"]
        if a.reason:
            lines.append(f"<p>{e(a.reason)}</p>")
        for err in errors:
            lines.append(f"<p class='ed-err'>{e(err)}</p>")
        if a.sources_checked:
            lines.append(f"<p class='ed-muted'>Looked in: {e(a.sources_checked)}</p>")
        actions = []
        for c in conflicts:
            for cand in c.candidates:
                actions.append(_button("resolve", f"Use {cand.label}", section=sid, choice=cand.source_id))
            if c.can_combine:
                actions.append(_button("resolve", "Combine both", section=sid, choice="combine"))
        if source == "issue":
            list_path = sid if sid != "vicar_message" else "vicar_message"
            if a.status == "missing":
                actions.append(_button("record-new", "Enter content", path=list_path))
                actions.append(_button("attach", "Attach a document…", section=sid))
        else:
            actions.append(_button("profile", "Add in Parish profile", section=sid))
        if a.status in ("missing", "invalid", "partial"):
            actions.append(_button("decide", "Leave out of this issue", key=sid,
                                   decision="omit" if a.status == "missing" else "exclude"))
        lines.append(f"<div class='ed-actions'>{''.join(actions)}</div>")
        return (f"<div class='ed-only ed-ph' data-section='{e(sid)}'>{''.join(lines)}</div>")

    def _sub_placeholder(self, sid: str, sub) -> str:
        return (f"<div class='ed-only ed-ph ed-ph-sub' data-anchor='{e(sid)}/{e(sub.subsection_id)}'>"
                f"<div class='ed-ph-title'>{e(sub.title)}</div>"
                f"<div class='ed-ph-status ed-st-missing'>Needs information</div>"
                f"<p>No {e(sub.title.lower())} records were found for this issue.</p><div class='ed-actions'>"
                + _button("record-new", f"Add {sub.title.lower()}", path=f"{sid}/{sub.subsection_id}")
                + _button("attach", "Attach a document…", section=sid)
                + _button("decide", "Leave out", key=f"{sid}/{sub.subsection_id}", decision="omit")
                + "</div></div>")

    def flow_markup(self, state, profile: dict[str, Any], tokens: dict[str, str]) -> str:
        record = self.studio.issue(self.session.issue_id)
        assessments = {a.section_id: a for a in state.assessments}
        catalog = {c["id"]: c for c in self.studio.catalog}
        errors: dict[str, list[str]] = {}
        for c in state.conflicts:
            errors.setdefault(c.section, [])
        for source in record.get("sources", []):
            for m in source.get("messages", []):
                if m.get("level") == "error" and m.get("section"):
                    errors.setdefault(m["section"], []).append(self.studio._message_text(m))
        conflicts = {c.section: c for c in state.conflicts}
        printable, subsections = [], {}
        for a in state.assessments:
            if a.status == "available":
                printable.append(a.section_id)
                subsections[a.section_id] = tuple(s.subsection_id for s in a.subsections if s.status == "available")
            elif a.status == "partial":
                printable.append(a.section_id)
                subsections[a.section_id] = tuple(s.subsection_id for s in a.subsections if s.status == "available")
        ctx = S.RenderContext(self.studio.meta(record), state.content, profile, self.studio.store.asset_path, tokens,
                              self.studio.settings(), subsections, editor=True)
        blocks = section_blocks(ctx, printable, catalog)
        out: list[str] = []
        placed = set()
        pending = [a for a in state.assessments if a.status in ("missing", "invalid")]

        def flush(before_order: float) -> None:
            for a in list(pending):
                if int(catalog[a.section_id].get("order", 0)) < before_order:
                    out.append(self._placeholder(a, errors.get(a.section_id, []),
                                                 [conflicts[a.section_id]] if a.section_id in conflicts else []))
                    pending.remove(a)

        for n, (sid, starts_page, markup) in enumerate(blocks):
            flush(int(catalog[sid].get("order", 0)))
            a = assessments[sid]
            extra = ""
            if a.status == "partial":
                extra = "".join(self._sub_placeholder(sid, s) for s in a.subsections if s.status == "missing")
            group = [sid]
            if catalog[sid].get("render_group") == "directory":
                group = [g for g in printable if catalog[g].get("render_group") == "directory"]
            trays = "".join(self._tray(g, assessments.get(g), profile) for g in group[:1])
            cls = "sec newpage" if starts_page and n else "sec"
            out.append(f"<div class='{cls}' data-section='{e(sid)}'>{trays}{markup}{extra}</div>")
            placed.update(group)
        flush(10 ** 9)
        return "".join(out)

    # ------------------------------------------------------------------ whole page and updates
    def update_payload(self) -> dict[str, Any]:
        """Everything the canvas needs to (re)draw the issue."""
        state = self.session.state()
        profile = self.studio.profile()
        tokens, palette = self.tokens()
        font_css = self.font_css(profile)
        cover_css, cover_body, cover_info = self.cover_markup(font_css)
        assets = profile.get("publication_assets", {})
        bg = self.studio.store.asset_path(assets.get("background_artwork", "")) if assets.get("background_artwork") else None
        unresolved = [a.title for a in state.unresolved]
        return {
            "css": stylesheet(tokens, font_css) + cover_css,
            "cover": cover_body, "cover_info": cover_info,
            "flow": self.flow_markup(state, profile, tokens),
            "background": {"uri": bg.resolve().as_uri(), "placement": assets.get("background_placement", "cover")}
            if bg and bg.exists() else None,
            "tokens": tokens, "palette": palette,
            "provisional": unresolved,
            "just_placed": self.__dict__.pop("just_placed", ""),
            "reduce_motion": _reduce_motion(),
            "warnings": self.session.slot_warnings(),
            "slots": {k: {"label": v.label, "lifecycle": v.lifecycle} for k, v in SLOTS.items()},
        }

    @staticmethod
    def page_html() -> str:
        """The static canvas page; content arrives through the bridge."""
        css = (WEB / "editor.css").resolve().as_uri()
        scripts = "".join(f"<script src='{(WEB / name).resolve().as_uri()}'></script>"
                          for name in ("paginate.js", "editor.js"))
        from ..ui.theme import css_variables  # design tokens only (no Qt import)
        icon_dir = WEB.parent / "ui" / "icons"
        names = ("text-b", "text-italic", "text-underline", "text-align-left", "text-align-center", "text-align-right",
                 "text-align-justify", "list-bullets", "link-simple", "paragraph", "pencil-simple", "plus", "arrow-up",
                 "arrow-down", "trash", "upload-simple", "warning-circle", "crop", "x", "frame-corners", "copy",
                 "check-circle", "chat-text")
        icons = {n: (icon_dir / f"{n}.svg").read_text(encoding="utf-8") for n in names if (icon_dir / f"{n}.svg").exists()}
        return ("<!doctype html><html><head><meta charset='utf-8'>"
                f"<style id='ed-tokens'>{css_variables()}</style>"
                f"<script>window.ED_ICONS = {json.dumps(icons)};</script>"
                "<style id='doc-css'></style>"
                f"<link rel='stylesheet' href='{css}'>"
                "<script src='qrc:///qtwebchannel/qwebchannel.js'></script>"
                f"{scripts}</head><body class='ed-canvas'>"
                "<div id='zoomwrap'><div id='pages'></div></div><div id='flow' aria-hidden='true'></div>"
                "</body></html>")

    @staticmethod
    def base_url() -> str:
        return WEB.resolve().as_uri() + "/"


def _reduce_motion() -> bool:
    try:
        from ..ui import motion
        return motion.reduced()
    except Exception:  # noqa: BLE001 - outside the application there is no motion preference
        return False


def payload_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False)
