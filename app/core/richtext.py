"""Restricted rich text for in-place editing (Vicar's Message).

Only an allowlist survives: bold, italic, underline, line breaks, links
(http, https, mailto) and simple lists. Fonts, colours, sizes, classes and
styles are never accepted, so the publication's typography cannot be changed
from the editor. Text (including Malayalam) is kept exactly as typed.
"""
from __future__ import annotations

import html
import re
from html.parser import HTMLParser
from typing import Callable

INLINE = {"b": "b", "strong": "b", "i": "i", "em": "i", "u": "u", "a": "a"}
BLOCK_LIST = {"ul", "ol"}
ALIGNMENTS = ("justify", "left", "center", "right")
LINK_RE = re.compile(r"^(https?://|mailto:)[^\s'\"<>]+$", re.I)


class _Sanitiser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.stack: list[str] = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag == "br":
            self.out.append("<br>")
            return
        if tag in ("div", "p") and self.out and not self.out[-1].endswith("<br>"):
            self.out.append("<br>")  # a pasted/typed block becomes a line break inside the paragraph
            return
        if tag in BLOCK_LIST or tag == "li":
            self.out.append(f"<{tag}>")
            self.stack.append(tag)
            return
        mapped = INLINE.get(tag)
        if not mapped:
            return
        if mapped == "a":
            href = dict(attrs).get("href") or ""
            if not LINK_RE.match(href.strip()):
                return
            self.out.append(f"<a href='{html.escape(href.strip(), quote=True)}'>")
        else:
            self.out.append(f"<{mapped}>")
        self.stack.append(mapped)

    def handle_endtag(self, tag):
        tag = tag.lower()
        mapped = INLINE.get(tag, tag)
        if mapped in self.stack:
            while self.stack:
                top = self.stack.pop()
                self.out.append(f"</{top}>")
                if top == mapped:
                    break

    def handle_data(self, data):
        self.out.append(html.escape(data.replace(" ", " "), quote=False))

    def result(self) -> str:
        while self.stack:
            self.out.append(f"</{self.stack.pop()}>")
        text = "".join(self.out)
        text = re.sub(r"(<br>)+$", "", text)
        text = re.sub(r"<(b|i|u)></\1>", "", text)
        return text.strip()


def sanitise(fragment: str) -> str:
    parser = _Sanitiser()
    parser.feed(fragment or "")
    parser.close()
    return parser.result()


def is_list(fragment: str) -> bool:
    return bool(re.match(r"^\s*<(ul|ol)>", fragment or ""))


def plain_text(fragment: str) -> str:
    """The text of a fragment, for comparisons, checks and search."""
    text = re.sub(r"<br\s*/?>|</li>", "\n", fragment or "")
    return html.unescape(re.sub(r"<[^>]+>", "", text)).strip()


def to_fragment(text: str) -> str:
    """Plain text (from a workbook or document) as a rich-text fragment."""
    return "<br>".join(html.escape(line, quote=False) for line in (text or "").split("\n"))


def render(fragment: str, text_filter: Callable[[str], str]) -> str:
    """Sanitised fragment with ``text_filter`` (display mapping) applied to text only."""
    clean = sanitise(fragment)
    parts = re.split(r"(<[^>]+>)", clean)
    return "".join(p if p.startswith("<") else html.escape(text_filter(html.unescape(p)), quote=False)
                   for p in parts)
