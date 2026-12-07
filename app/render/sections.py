"""HTML for each newsletter section, in the Koinonia design.

Every builder receives already-resolved content: it never prints a heading,
table or placeholder for material that is empty or was omitted. Text comes from
the issue content and the parish profile; standing lines (e.g. the New Members
welcome) are the template's own wording with the parish name filled in.
"""
from __future__ import annotations

import calendar
import datetime as dt
import html
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping

from ..core import richtext
from ..core.house_style import malayalam_display
from ..core.issue_metadata import IssueMetadata

e = html.escape
MALAYALAM = re.compile("[ഀ-ൿ]")

STANDING_TEXT = {
    "newborn_babies": "“Congratulations to the joyful occasion of the Newborns”",
    "new_members": "“Warm welcome the New Members to the {parish} family”",
    "baptism": "“We gladly welcome the following Newly Baptized Children into the {parish} Family”",
    "holy_matrimony": "“Warm welcome to the Newly Married Couple”",
    "obituary": "",
}
SUBSECTION_BARS = {"baptism": "BAPTISM", "holy_matrimony": "HOLY MATRIMONY", "obituary": "OBITUARY"}


@dataclass
class RenderContext:
    issue: IssueMetadata
    content: Mapping[str, Any]
    profile: Mapping[str, Any]
    asset_path: Callable[[str], Path | None]
    tokens: Mapping[str, str]
    settings: Mapping[str, Any] = field(default_factory=dict)
    subsections: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    editor: bool = False  # editor mode adds field references; the print markup is unchanged without it

    def fa(self, path: str, kind: str = "text") -> str:
        """Attribute marking an element as one editable field (editor mode only)."""
        return f" data-f='{e(path)}' data-k='{kind}'" if self.editor else ""

    def ra(self, path: str) -> str:
        """Attribute marking an element as one record (row, entry, service) (editor mode only)."""
        return f" data-rec='{e(path)}'" if self.editor else ""

    def sa(self, slot: str) -> str:
        """Attribute marking a printed image as an upload slot (editor mode only)."""
        return f" data-slot='{e(slot)}'" if self.editor else ""

    @property
    def parish_short(self) -> str:
        ident = self.profile.get("identity", {})
        return ident.get("short_name") or ident.get("church_name") or ""

    def asset_uri(self, name: str) -> str | None:
        path = self.asset_path(name) if name else None
        return path.resolve().as_uri() if path else None


# --------------------------------------------------------------------- text helpers
def display(text: str) -> str:
    text = malayalam_display(text or "")
    return re.sub(r"\(ER (\d+)", "(ER \\1", text)  # never wrap inside an ER reference


def multiline(text: str) -> str:
    """Escape and keep the source's own line breaks; Malayalam lines get extra leading."""
    lines = [e(display(line)) for line in (text or "").split("\n")]
    return "<br>".join(f"<span class='ml'>{ln}</span>" if MALAYALAM.search(ln) else ln for ln in lines)


def ordinals(text: str) -> str:
    """14th -> 14<sup>th</sup> in running text, as the template sets dates."""
    return re.sub(r"(\d)(st|nd|rd|th)\b", r"\1<sup>\2</sup>", e(display(text)))


def dots_svg(colour: str = "#000", height_pt: float = 1.104) -> str:
    """Word's dotted underline: 1.44pt dots every 2.88pt (SVG user units are px)."""
    px = 96 / 72
    rects = "".join(f"<rect x='{k * 2.88 * px:.3f}' width='{1.44 * px:.3f}' height='{height_pt * px:.3f}'/>"
                    for k in range(200))
    return f"<svg fill='{colour}'>{rects}</svg>"


def title(text: str, follow: bool = False) -> str:
    cls = "title follow" if follow else "title"
    return f"<div class='{cls}'><span><i>{e(text)}{dots_svg()}</i></span></div>"


def standing(ctx: RenderContext, key: str) -> str:
    custom = ctx.profile.get("standing_text", {}).get(key)
    text = custom if custom is not None else STANDING_TEXT.get(key, "")
    return text.replace("{parish}", ctx.parish_short).strip()


def er_ref(number: str, group: str = "") -> str:
    number, group = (number or "").strip(), (group or "").strip()
    if not number:
        return ""
    return f"(ER {e(number)}{'/' + e(group) if group else ''})"


def compact_time(value: str) -> str:
    """'04:30 PM' -> '4:30PM' as printed in the prayer meeting table."""
    m = re.match(r"^0?(\d{1,2}:\d{2})\s*([AP]M)$", (value or "").strip(), re.I)
    return f"{m.group(1)}{m.group(2).upper()}" if m else (value or "")


# --------------------------------------------------------------------- sections
def vicar_message(ctx: RenderContext, first: bool) -> str:
    v = ctx.content["vicar_message"]
    assets = ctx.profile.get("publication_assets", {})
    photo = ctx.asset_uri(assets.get("vicar_photo", ""))
    rich = bool(v.get("rich"))
    kind = "rich" if ctx.editor else "text"
    align = v.get("align") or {}

    def para(text: str, path: str, index: str) -> str:
        body = richtext.render(text, display) if rich else e(display(text))
        style = f" style='text-align:{align[index]}'" if align.get(index) in richtext.ALIGNMENTS[1:] else ""
        if rich and richtext.is_list(text):
            return f"<div class='vlist'{style}{ctx.fa(path, kind)}>{body}</div>"
        return f"<p{style}{ctx.fa(path, kind)}>{body}</p>"

    parts = [title("VICAR’S MESSAGE"), "<div class='vicar'>"]
    if photo:
        parts.append(f"<img class='photo'{ctx.sa('vicar_photo')} src='{photo}'><div class='lead'></div>")
    parts += [para(p, f"vicar_message/paragraphs/{i}", str(i))
              for i, p in enumerate(v.get("paragraphs", [])) if p.strip()]
    if v.get("closing"):
        parts.append(para(v["closing"], "vicar_message/closing", "closing"))
    parts.append("</div>")
    signature = ctx.asset_uri(assets.get("vicar_signature", ""))
    sign = (f"<img class='signimg'{ctx.sa('vicar_signature')} src='{signature}'>" if signature
            else f"<div class='sign'{ctx.fa('vicar_message/sign_off')}>{e(v.get('sign_off', ''))}</div>"
            if v.get("sign_off") else "")
    if sign or v.get("date"):
        parts.append(f"<div class='signrow'><div{ctx.fa('vicar_message/date')}>{ordinals(v.get('date', ''))}</div>"
                     f"{sign}</div>")
    return "".join(parts)


def _announcement(name: str, rest: str, attrs: str = "") -> str:
    return f"<p class='entry'{attrs}><b>{e(display(name.upper()))}</b>{rest}</p>"


def secretary_desk(ctx: RenderContext, first: bool) -> str:
    data = ctx.content["secretary_desk"]
    subs = ctx.subsections.get("secretary_desk") or tuple(k for k in SUBSECTION_BARS if data.get(k))
    parts = [title("SECRETARY’S DESK")]
    for n, key in enumerate(subs):
        records = [(i, r) for i, r in enumerate(data.get(key, []))
                   if any(str(v).strip() for k, v in r.items() if not k.startswith("_"))]
        if not records:
            continue
        anchor = f" data-anchor='secretary_desk/{key}'" if ctx.editor else ""
        parts.append(f"<div class='bar{' follow' if n else ''}'{anchor}>{SUBSECTION_BARS[key]}</div>")
        line = standing(ctx, key)
        if line:
            parts.append(f"<div class='welcome'>{e(line)}</div>")
        for i, r in records:
            rec = ctx.ra(f"secretary_desk/{key}/{i}")
            if key == "obituary":
                text = r.get("details") or ""
                parts.append(f"<div class='obituary'{rec}>{('<b>' + e(display(r.get('name', ''))) + '</b><br>') if r.get('name') else ''}"
                             f"{ordinals(text)}</div>")
                continue
            rest = ""
            if r.get("details"):
                rest += f": {ordinals(r['details'])}"
            ref = er_ref(r.get("er_number", ""), r.get("prayer_group", ""))
            if ref:
                rest += f" {ref}"
            if r.get("date"):
                rest += f" on {ordinals(r['date'])}"
            parts.append(_announcement(r.get("name", ""), rest + ("." if rest and not rest.endswith(".") else ""), rec))
    return "".join(parts)


def newborn_babies(ctx: RenderContext, first: bool) -> str:
    parts = ["<div class='bar'>NEWBORN BABIES</div>"]
    line = standing(ctx, "newborn_babies")
    if line:
        parts.append(f"<div class='welcome'>{e(line)}</div>")
    for i, r in enumerate(ctx.content["newborn_babies"]):
        rec = ctx.ra(f"newborn_babies/{i}")
        if r.get("announcement"):
            parts.append(f"<p class='entry'{rec}>{ordinals(r['announcement'])}</p>")
            continue
        names = f"<b>{e(display(r.get('parent_1', '').upper()))}</b>"
        if r.get("parent_2"):
            names += f" and <b>{e(display(r['parent_2'].upper()))}</b>"
        ref = er_ref(r.get("er_number", ""), r.get("prayer_group", ""))
        text = f" {ref}" if ref else ""
        if r.get("child"):
            text += f" blessed with a baby {e(r['child'])}"
        if r.get("date"):
            text += f" on {ordinals(r['date'])}"
        parts.append(f"<p class='entry'{rec}>{names}{text}.</p>")
    return "".join(parts)


def new_members(ctx: RenderContext, first: bool) -> str:
    mobile = bool(ctx.settings.get("print_new_member_mobile"))
    cols = "<col class='g'><col class='h'><col class='e'><col class='a'>" + ("<col class='m'>" if mobile else "") + "<col>"
    head = "<th>PRAYER GRP</th><th>HOF</th><th>ER</th><th>HOME ADDRESS</th>" + \
           ("<th>MOBILE</th>" if mobile else "") + "<th>FAMILY MEMBERS</th>"
    parts = [f"<div class='bar{'' if first else ' follow'}'>NEW MEMBERS</div>"]
    line = standing(ctx, "new_members")
    if line:
        parts.append(f"<div class='welcome'>{e(line)}</div>")
    parts.append(f"<table class='nm'><colgroup>{cols}</colgroup><thead><tr>{head}</tr></thead><tbody>")
    for i, r in enumerate(ctx.content["new_members"]):
        f = f"new_members/{i}/"
        family = r.get("family_members", "")
        hof = (r.get("head_of_family") or "").strip()
        lines = family.split("\n")
        if lines and hof and re.sub(r"\W", "", lines[0]).lower() == re.sub(r"\W", "", hof).lower():
            family = "\n".join(lines[1:])  # the template lists the head of family only once
        parts.append(f"<tr{ctx.ra(f'new_members/{i}')}><td{ctx.fa(f + 'prayer_group')}>{e(r.get('prayer_group', ''))}</td>"
                     f"<td{ctx.fa(f + 'head_of_family')}>{e(display(hof))}</td>"
                     f"<td{ctx.fa(f + 'er_number')}>{e(r.get('er_number', ''))}</td>"
                     f"<td{ctx.fa(f + 'address', 'lines')}>{multiline(r.get('address', ''))}</td>"
                     + (f"<td{ctx.fa(f + 'mobile', 'lines')}>{multiline(r.get('mobile', ''))}</td>" if mobile else "")
                     + f"<td>{multiline(family)}</td></tr>")
    parts.append("</tbody></table>")
    return "".join(parts)


def major_upcoming_events(ctx: RenderContext, first: bool) -> str:
    months = list(ctx.issue.months)
    heading = f"MAJOR UPCOMING EVENTS OF {months[0].upper()} – {months[-1].upper()} {ctx.issue.year}"
    by_month: dict[str, list] = {}
    for i, r in enumerate(ctx.content["major_upcoming_events"]):
        by_month.setdefault(r.get("month") or "", []).append((i, r))
    order = [m for m in months if m in by_month] + [m for m in by_month if m not in months]
    parts = [f"<div class='events'><div class='bar'>{e(heading)}</div>",
             "<table class='ev'><colgroup><col class='d'><col></colgroup>"]
    for month in order:
        if month:
            parts.append(f"<tr class='m'><td colspan='2'>{e(month.upper())}</td></tr>")
        for i, r in by_month[month]:
            date = r.get("date", "")
            if r.get("time"):
                date += f" @ {r['time']}"
            event = r.get("event", "")
            if r.get("description"):
                event += f" – {r['description']}"
            parts.append(f"<tr{ctx.ra(f'major_upcoming_events/{i}')}><td>{multiline(date)}</td><td>{multiline(event)}</td></tr>")
    parts.append("</table></div>")
    return "".join(parts)


LESSON_RE = re.compile(r"^((?:[1-3])?[A-Z][a-z]+ \d+(?::\d+)?(?:-\d+(?::\d+)?)?)\s+(.+)$", re.S)


def _lesson(text: str) -> str:
    """The template shows the reader first and the reference below."""
    m = LESSON_RE.match(text or "")
    if not m:
        return multiline(text)
    ref, reader = m.groups()
    return f"{multiline(reader)}<br>{e(ref)}"


def _ordinal_sup(day: str) -> str:
    m = re.match(r"^(\d+)(\D*)$", day or "")
    return f"{m.group(1)}<sup>{e(m.group(2).upper())}</sup>" if m else e(day)


def weekday(year: int, month: str, day: str) -> str:
    """Printed from the calendar, never from a typed day name (decided for the 2026 issue)."""
    m = re.match(r"^(\d+)", day or "")
    if not m or month not in calendar.month_name:
        return ""
    return dt.date(year, list(calendar.month_name).index(month), int(m.group(1))).strftime("%A").upper()


def lectionary(ctx: RenderContext, first: bool) -> str:
    items = ctx.content["lectionary"]
    parts = [title("LECTIONARY"), "<table class='lect'><colgroup><col class='l'><col></colgroup>"]
    month = None
    for n, it in enumerate(items):
        rec = ctx.ra(f"lectionary/{n}")
        parts.append(f"<tbody class='last'{rec}>" if n == len(items) - 1 else f"<tbody{rec}>")
        if it.get("month") != month:
            month = it.get("month")
            parts.append(f"<tr class='month'><td colspan='2'>{e((month or '').upper())}</td></tr>")
        day = weekday(ctx.issue.year, it.get("month", ""), it.get("date", ""))
        parts.append(f"<tr class='svc'><td colspan='2'>{e(day)} {_ordinal_sup(it.get('date', ''))} "
                     f"{e((it.get('month') or '').upper())} {ctx.issue.year} AT {e(it.get('time', ''))}</td></tr>")
        service = it.get("service") or "Holy Qurbana"
        worship = f"{e(service)} ({e(it['language'])})" if it.get("language") else e(service)
        lf = f"lectionary/{n}/"
        rows = [
            ("WORSHIP", worship),
            ("THEME", "<br>".join(multiline(p.strip()) for p in (it.get("theme") or "").split(";"))),
            ("1<sup>st</sup> LESSON", _lesson(it.get("first_lesson", ""))),
            ("2<sup>nd</sup> LESSON", _lesson(it.get("second_lesson", ""))),
            ("EPISTLE", multiline(it.get("epistle", "")), "epistle"),
            ("WORSHIP ASSISTANCE", multiline(it.get("worship_assistance", "")), "worship_assistance"),
            ("KISS OF PEACE", multiline(it.get("kiss_of_peace", "")), "kiss_of_peace"),
            ("OFFERTORY", multiline(it.get("offertory", "")), "offertory"),
            ("PRAYER", multiline(it.get("prayer", "")), "prayer"),
        ]
        for i, (label, value, *key) in enumerate(rows):
            keep = " class='keep'" if i < 3 or i >= len(rows) - 3 else ""
            cell = ctx.fa(lf + key[0], "lines") if key else ""
            parts.append(f"<tr{keep}><td class='k'>{label}</td><td{cell}>{value}</td></tr>")
        parts.append("</tbody>")
    parts.append("</table>")
    return "".join(parts)


def area_wise_prayer_meetings(ctx: RenderContext, first: bool) -> str:
    items = ctx.content["area_wise_prayer_meetings"]
    parts = [title("AREA WISE PRAYER MEETINGS"),
             "<table class='pm'><colgroup><col class='d'><col class='g'><col></colgroup>"
             "<thead><tr><th>DATE</th><th>PRAYER GROUP &amp; TIME</th><th>MEMBER DETAILS</th></tr></thead><tbody>"]
    i = 0
    while i < len(items):
        span = 1
        while i + span < len(items) and items[i + span].get("date") == items[i].get("date"):
            span += 1
        for k in range(span):
            r = items[i + k]
            parts.append(f"<tr{ctx.ra(f'area_wise_prayer_meetings/{i + k}')}>")
            if k == 0:
                rs = f" rowspan='{span}'" if span > 1 else ""
                parts.append(f"<td{rs}>{e(r.get('date', ''))}</td>")
            group = e(display(r.get("prayer_group", "")))
            if r.get("time"):
                group += f"<br>({e(compact_time(r['time']))})"
            details = r.get("member_details")
            cell = ctx.fa(f"area_wise_prayer_meetings/{i + k}/member_details", "lines") if details else ""
            if not details:
                details = r.get("member_name", "")
                if r.get("er_number"):
                    details += f" (ER {r['er_number']})"
                if r.get("address"):
                    details += f" - {r['address']}" if details else r["address"]
            parts.append(f"<td>{group}</td><td{cell}>{multiline(details)}</td></tr>")
        i += span
    parts.append("</tbody></table>")
    return "".join(parts)


def _calendar_tables(ctx: RenderContext, key: str, heading: str, name_field: str, name_header: str,
                     first: bool) -> str:
    rows = ctx.content[key]
    by_month: dict[str, list] = {}
    for i, r in enumerate(rows):
        by_month.setdefault(r.get("month", ""), []).append((i, r))
    order = [m for m in calendar.month_name if m in by_month] + [m for m in by_month if m not in calendar.month_name]
    parts = [title(heading, follow=not first)]
    for month in order:
        records = sorted(by_month[month], key=lambda ir: int(re.match(r"\d+", ir[1].get("date", "0") or "0").group(0)
                                                             if re.match(r"\d+", ir[1].get("date", "") or "") else 0))
        parts.append("<table class='cal'><colgroup><col class='n'><col><col class='e'></colgroup><thead>"
                     f"<tr class='mb'><td colspan='3'>{e(month.upper())}</td></tr>"
                     f"<tr><th class='num'>DATE</th><th>{e(name_header)}</th><th class='num'>ER NUMBER</th></tr>"
                     "</thead><tbody>")
        for i, r in records:
            day = re.match(r"\d+", r.get("date", "") or "")
            parts.append(f"<tr{ctx.ra(f'{key}/{i}')}><td class='num'>{e(day.group(0) if day else r.get('date', ''))}</td>"
                         f"<td{ctx.fa(f'{key}/{i}/{name_field}')}>{e(display(r.get(name_field, '')))}</td>"
                         f"<td class='num'{ctx.fa(f'{key}/{i}/er_number')}>{e(r.get('er_number', ''))}</td></tr>")
        parts.append("</tbody></table>")
    return "".join(parts)


def birthdays(ctx: RenderContext, first: bool) -> str:
    return _calendar_tables(ctx, "birthdays", "BIRTHDAYS", "name", "NAME", first)


def marriage_anniversaries(ctx: RenderContext, first: bool) -> str:
    return _calendar_tables(ctx, "marriage_anniversaries", "MARRIAGE ANNIVERSARIES", "names", "COUPLE NAME", first)


# --------------------------------------------------------------------- directory
DIRECTORY_GROUPS = {"organisations": "ORGANISATIONS", "prayer_groups_directory": "PRAYER GROUPS",
                    "fellowships": "FELLOWSHIPS"}


def _dir_row(label: str, name: str, phone: str, attrs: tuple[str, str, str, str] = ("", "", "", "")) -> str:
    row, a1, a2, a3 = attrs
    return f"<tr{row}><td{a1}>{multiline(label)}</td><td{a2}>{multiline(name)}</td><td{a3}>{multiline(phone)}</td></tr>"


def directory(ctx: RenderContext, section_ids: list[str]) -> str:
    """CONTACT DETAILS title and one continuous table for every included directory section."""
    p = ctx.profile
    parts = [title("CONTACT DETAILS"),
             "<table class='dir'><colgroup><col class='r'><col class='n'><col></colgroup>"
             "<thead><tr><th></th><th>NAME &amp; EMAIL</th><th>MOBILE NUMBER</th></tr></thead><tbody>"]
    for sid in section_ids:
        if sid == "contact_details":
            c = p.get("contacts", {})
            details = "\n".join(x for x in [c.get("church_address", ""),
                                            f"Email: {c['official_email']}" if c.get("official_email") else "",
                                            c.get("website", "")] if x)
            parts.append(_dir_row(p.get("identity", {}).get("church_name") or "Church", details,
                                  "\n".join(n for n in c.get("phone_numbers", []) if n), (ctx.ra("@contacts"), "", "", "")))
            if c.get("parsonage_address"):
                parts.append(_dir_row("Parsonage", c["parsonage_address"], "",
                                      (ctx.ra("@contacts"), "", ctx.fa("@contacts/parsonage_address", "lines"), "")))
        elif sid == "office_bearers":
            for i, r in enumerate(p.get("leadership", {}).get("office_bearers", [])):
                name = r.get("name", "") + (f"\nEmail: {r['email']}" if r.get("email") else "")
                f = f"@leadership/office_bearers/{i}"
                row_attrs = ctx.ra(f) + (" data-anchor='office_bearers'" if ctx.editor and i == 0 else "")
                parts.append(_dir_row(r.get("role", ""), name, r.get("phones", ""),
                                      (row_attrs, ctx.fa(f + "/role", "lines"), "", ctx.fa(f + "/phones", "lines"))))
        elif sid in DIRECTORY_GROUPS:
            key = {"prayer_groups_directory": "prayer_groups"}.get(sid, sid)
            rows = [(i, r) for i, r in enumerate(p.get(key, []))
                    if r.get("name") or r.get("coordinator") or r.get("contact")]
            if not rows:
                continue
            anchor = f" data-anchor='{sid}'" if ctx.editor else ""
            parts.append(f"<tr class='grp'{anchor}><td colspan='3'>{DIRECTORY_GROUPS[sid]}</td></tr>")
            for i, r in rows:
                person = r.get("coordinator") or r.get("contact") or ""
                f = f"@{key}/{i}"
                parts.append(_dir_row(r.get("name", ""), person, r.get("phone", ""),
                                      (ctx.ra(f), ctx.fa(f + "/name", "lines"), "", ctx.fa(f + "/phone", "lines"))))
    parts.append("</tbody></table>")
    return "".join(parts)


def giving_details(ctx: RenderContext, first: bool) -> str:
    pay = ctx.profile.get("payments", {})
    intro = "".join(f"<p>{multiline(block)}</p>" for block in re.split(r"\n\s*\n", pay.get("intro_text", "")) if block.strip())
    bank = ", ".join(x for x in (pay.get("bank_name", ""), pay.get("branch", "")) if x)
    rows = [("Account Name", pay.get("account_name", "")), ("Bank and Branch", bank),
            ("A/c. No.", pay.get("account_number", "")), ("IFSC", pay.get("ifsc", "")), ("UPI ID", pay.get("upi_id", ""))]
    grid = "".join(f"<tr><td>{e(k)}</td><td>: {e(v)}</td></tr>" for k, v in rows if v)
    qr = ctx.asset_uri(pay.get("qr_asset", ""))
    return (title("UPI ID AND QR CODE") + f"<div class='give'{ctx.ra('@payments')}><div class='text'>" + intro +
            (f"<table class='bank'><colgroup><col class='k'><col></colgroup>{grid}</table>" if grid else "") +
            "</div>" + (f"<div class='qr'><img{ctx.sa('payment_qr')} src='{qr}'></div>" if qr else "") + "</div>")


def parish_directory_app(ctx: RenderContext, first: bool) -> str:
    app = ctx.profile.get("directory_app", {})
    parts = [title("PARISH DIRECTORY APP", follow=not first), f"<div class='app'{ctx.ra('@directory_app')}>"]
    panel = ctx.asset_uri(app.get("panel_asset", ""))
    if panel:
        parts.append(f"<img class='panel'{ctx.sa('app_panel')} src='{panel}'>")
    else:
        text = "".join(f"<p>{multiline(b)}</p>" for b in re.split(r"\n\s*\n", app.get("instructions", "")) if b.strip())
        qrs = "".join(f"<div><img{ctx.sa(f'app_qr/{i}')} src='{uri}'>{e(q.get('label', ''))}</div>"
                      for i, q in enumerate(app.get("qr_assets", [])) if (uri := ctx.asset_uri(q.get("asset", ""))))
        links = "".join(f"<p>{e(l.get('label', ''))}: {e(l.get('url', ''))}</p>" for l in app.get("store_links", []) if l.get("url"))
        parts.append(f"<div class='cols'><div class='txt'>{text}{links}</div>"
                     + (f"<div class='qrs'>{qrs}</div>" if qrs else "") + "</div>")
    if app.get("member_login_url"):
        parts.append(f"<div class='login'>Member Login: <u>{e(app['member_login_url'])}</u></div>")
    parts.append(f"<div class='dotrule'>{dots_svg(ctx.tokens['primary'], 1.2)}</div></div>")
    return "".join(parts)


BUILDERS: dict[str, Callable[[RenderContext, bool], str]] = {
    "vicar_message": vicar_message, "secretary_desk": secretary_desk, "newborn_babies": newborn_babies,
    "new_members": new_members, "major_upcoming_events": major_upcoming_events, "lectionary": lectionary,
    "area_wise_prayer_meetings": area_wise_prayer_meetings, "birthdays": birthdays,
    "marriage_anniversaries": marriage_anniversaries, "giving_details": giving_details,
    "parish_directory_app": parish_directory_app,
}
DIRECTORY_SECTIONS = ("contact_details", "office_bearers", "organisations", "prayer_groups_directory", "fellowships")
