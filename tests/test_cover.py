"""The cover composition: artwork as one layer, everything else composed in code (synthetic data only).

Positions are checked three ways: the layout result (compose), the browser's own layout of the
same markup (what the editor shows), and the text positions in the printed PDF.
"""
import copy
import hashlib
import os
import re
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.ui.main_window import MainWindow  # noqa: E402,F401  (QtWebEngine before the application exists)
from PySide6.QtCore import QEventLoop, QTimer, QUrl  # noqa: E402
from PySide6.QtWebEngineCore import QWebEnginePage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import pypdf  # noqa: E402

from app.core.issue_metadata import IssueMetadata  # noqa: E402
from app.render import cover as cover_mod  # noqa: E402
from app.render.cover import (LAYOUT, PAGE_H, PAGE_W, CoverCrop, artwork_geometry, compose, cover_parts,  # noqa: E402
                              inspect_artwork)
from app.render.engine import render_cover_preview  # noqa: E402
from app.render.fonts import font_face_css, resolve_font_faces  # noqa: E402
from app.storage.app_store import AppStore  # noqa: E402
from tests.fixtures import make_artwork, synthetic_profile  # noqa: E402

APP = QApplication.instance() or QApplication([])
ISSUE = IssueMetadata(2027, 1, 64)
ICONS = Path(cover_mod.ICON_DIR)
# sha256 of the interior pages' markup for the synthetic fixture, recorded before the cover work
BODY_HASH = "69d2b63633558f5e6c45f52359a21bd5c4505a877b84fff36096bd9c20f3b98f"


def wait(condition, ms=30000):
    waited = 0
    while not condition() and waited < ms:
        loop = QEventLoop()
        QTimer.singleShot(50, loop.quit)
        loop.exec()
        waited += 50
    return condition()


def overlaps(a, b, pad=0.5):
    return not (a[2] <= b[0] + pad or b[2] <= a[0] + pad or a[3] <= b[1] + pad or b[3] <= a[1] + pad)


def pdf_text_positions(path):
    """[(text, x, top-down baseline)] for the text runs on page 1."""
    page = pypdf.PdfReader(str(path)).pages[0]
    height = float(page.mediabox.height)
    out = []

    def visit(text, cm, tm, _fd, _fs):
        t = text.strip()
        if t:
            out.append((t, round(tm[4] * cm[0] + tm[5] * cm[2] + cm[4], 1),
                        round(height - (tm[4] * cm[1] + tm[5] * cm[3] + cm[5]), 1)))
    page.extract_text(visitor_text=visit)
    return out


class CoverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.store = AppStore(cls.dir / "data")
        cls.profile = synthetic_profile(cls.store, cls.dir)
        # three-line addresses, as on the reference issue, so the reference positions apply
        cls.profile["contacts"]["church_address"] = ("1 Sample Lane, Example Road, Off Sample Main Road, "
                                                     "Exampleton, Sampletown 000001")
        cls.profile["contacts"]["parsonage_address"] = ("C-1, Example Residency, Sample Main Road, Sampleton, "
                                                        "Exampleton, Sampletown 000001")
        cls.art = make_artwork(cls.dir / "art.png")
        cls.art_hash = hashlib.sha256(cls.art.read_bytes()).hexdigest()
        faces, _ = resolve_font_faces({}, cls.store.asset_path)
        cls.font_css = font_face_css(faces)
        cls.pdf = render_cover_preview(ISSUE, cls.profile, cls.art, CoverCrop(), cls.store.asset_path,
                                       cls.dir / "cover.pdf", cls.dir / "work")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def profile_with(self, **changes):
        p = copy.deepcopy(self.profile)
        for path, value in changes.items():
            section, key = path.split("__")
            p[section][key] = value
        return p

    # 1. artwork fills the whole A4 page, whatever its shape and crop
    def test_01_artwork_fills_the_page(self):
        for size in ((1800, 2550), (3000, 2000), (1200, 3600), (800, 800)):
            for crop in (CoverCrop(), CoverCrop(2.5, -1, 1), CoverCrop(1.3, 0.7, -0.4)):
                left, top, w, h = artwork_geometry(*size, crop)
                self.assertLessEqual(left, 0.01)
                self.assertLessEqual(top, 0.01)
                self.assertGreaterEqual(left + w, PAGE_W - 0.01)
                self.assertGreaterEqual(top + h, PAGE_H - 0.01)
        page = pypdf.PdfReader(str(self.pdf)).pages[0]
        self.assertAlmostEqual(float(page.mediabox.width), PAGE_W, delta=1)
        self.assertAlmostEqual(float(page.mediabox.height), PAGE_H, delta=1)

    # 2. the seal is the parish's own image, at full quality, in proportion and never cropped
    def test_02_seal_comes_from_the_supplied_asset(self):
        seal_path = self.store.asset_path(self.profile["identity"]["church_seal_asset"])
        _css, body = cover_parts(ISSUE, self.profile, self.art, CoverCrop(), self.store.asset_path, "")
        self.assertIn(seal_path.resolve().as_uri(), body)
        style = re.search(r"<div class='seal'>.*?<img[^>]*style='width:([\d.]+)pt;height:([\d.]+)pt", body).groups()
        from PIL import Image
        with Image.open(seal_path) as im:
            ratio = im.width / im.height
        self.assertAlmostEqual(float(style[0]) / float(style[1]), ratio, places=2, msg="never stretched")
        self.assertNotIn("border-radius", re.search(r"\.seal img \{[^}]*\}", _css).group(0), "never clipped")
        sizes = sorted((int(x.get_object()["/Width"]), int(x.get_object()["/Height"]))
                       for x in self._images(pypdf.PdfReader(str(self.pdf)).pages[0]))
        with Image.open(seal_path) as im:
            self.assertIn(im.size, sizes, "the seal is embedded at its original resolution")

    def _images(self, page):
        found = []

        def walk(res):
            for obj in (res.get("/XObject") or {}).values():
                obj = obj.get_object()
                if obj.get("/Subtype") == "/Image":
                    found.append(obj)
                elif obj.get("/Subtype") == "/Form":
                    walk(obj.get("/Resources") or {})
        walk(page["/Resources"])
        return found

    # 3–6. every piece of text comes from the stored data
    def test_03_title_comes_from_the_publication_profile(self):
        p = self.profile_with(identity__publication_title="The Parish Messenger")
        titles = [ln.text for ln in compose(ISSUE, p).lines if ln.role == "title"]
        self.assertEqual(titles, ["THE PARISH MESSENGER"])
        source = Path(cover_mod.__file__).read_text(encoding="utf-8")
        for literal in ("Stephanian", "Koinonia\"", "marthoma", "Bengaluru"):
            self.assertNotIn(literal, source, "no parish-specific data in the layout code")

    def test_04_volume_quarter_and_year_come_from_the_issue(self):
        lines = {ln.role: ln.text for ln in compose(IssueMetadata(2031, 3, 101), self.profile).lines}
        self.assertEqual(lines["vol"], "Vol. 101")
        self.assertIn("2031", lines["period"])
        self.assertIn("Jul", lines["period"])

    def test_05_addresses_come_from_the_profile(self):
        lines = compose(ISSUE, self.profile).lines
        church = " ".join(ln.text for ln in lines if ln.role == "address" and ln.x == LAYOUT["margin"])
        parsonage = " ".join(ln.text for ln in lines if ln.role == "address" and ln.x > LAYOUT["margin"])
        self.assertEqual(church, self.profile["contacts"]["church_address"])
        self.assertEqual(parsonage, self.profile["contacts"]["parsonage_address"])
        self.assertEqual([ln.text for ln in lines if ln.role == "label"], ["Church:", "Parsonage:"])

    def test_06_contacts_come_from_stored_data(self):
        c = self.profile["contacts"]
        texts = [ln.text for ln in compose(ISSUE, self.profile).lines if ln.role == "contact"]
        self.assertEqual(texts, [c["website"], c["official_email"], ", ".join(c["phone_numbers"])])
        p = self.profile_with(contacts__website="")
        self.assertNotIn("", [ln.text for ln in compose(ISSUE, p).lines if ln.role == "contact"])
        self.assertEqual(len([ln for ln in compose(ISSUE, p).lines if ln.role == "contact"]), 2)

    # 7. icons are the bundled Phosphor vectors, inline, one style
    def test_07_icons_are_drawn_by_code(self):
        _css, body = cover_parts(ISSUE, self.profile, self.art, CoverCrop(), self.store.asset_path, "")
        for name in ("church", "parsonage", "website", "email", "phone"):
            path_data = re.search(r" d=\"([^\"]+)\"", (ICONS / f"{name}.svg").read_text()).group(1)
            self.assertIn(path_data, body, f"{name} drawn from the bundled cover icon")
        self.assertEqual(body.count("<svg class='ic'"), 5)
        for glyph in ("☎", "✉", "🌐", "⌂", "📞", "&#"):
            self.assertNotIn(glyph, body)
        # in the PDF only the artwork and the seal are pictures; icons and text are vectors
        self.assertEqual(len(self._images(pypdf.PdfReader(str(self.pdf)).pages[0])), 2)

    # 8. nothing is baked into the artwork: it is used unchanged and the text is real text
    def test_08_artwork_is_used_unchanged_and_text_is_live(self):
        self.assertEqual(hashlib.sha256(self.art.read_bytes()).hexdigest(), self.art_hash)
        text = pypdf.PdfReader(str(self.pdf)).pages[0].extract_text()
        for expected in (self.profile["identity"]["publication_title"].upper(), ISSUE.cover_volume,
                         ISSUE.cover_period, self.profile["contacts"]["official_email"]):
            self.assertIn(expected.split()[0], text)

    # 9–11. longer content never overlaps, never leaves the page
    def _assert_clean(self, comp, label):
        boxes = [(ln, ln.box) for ln in comp.lines]
        for i, (a, ba) in enumerate(boxes):
            self.assertGreaterEqual(ba[0], LAYOUT["margin"] - 0.01, f"{label}: {a.text!r} left of the margin")
            self.assertLessEqual(ba[2], PAGE_W - LAYOUT["margin"] + 0.01, f"{label}: {a.text!r} past the margin")
            self.assertLessEqual(ba[3], PAGE_H, f"{label}: {a.text!r} below the page")
            for b, bb in boxes[i + 1:]:
                self.assertFalse(overlaps(ba, bb), f"{label}: {a.text!r} overlaps {b.text!r}")
        seal = LAYOUT["seal"]
        self.assertGreater(comp.top, seal["top"] + seal["disc"], f"{label}: reaches the seal")

    def test_09_long_titles_fit(self):
        for title in ("St. Example Koinonia Quarterly", "The Newsletter of the Parish of Saint Example and All Saints",
                      "Koinonia"):
            comp = compose(ISSUE, self.profile_with(identity__publication_title=title))
            self._assert_clean(comp, title)
            self.assertLessEqual(comp.title_lines, 2)
            self.assertGreaterEqual(comp.title_size, LAYOUT["title"]["wrap_min"])
        short = compose(ISSUE, self.profile_with(identity__publication_title="Koinonia"))
        self.assertEqual(short.title_size, LAYOUT["title"]["size"], "short titles keep the full size")

    def test_10_long_addresses_wrap_within_their_columns(self):
        long = ("Flat 1204, Tower B, Example Gardens Residential Complex, Sample Outer Ring Road, Behind the "
                "Sample Metro Station, Exampleton East, Sampletown 000001")
        comp = compose(ISSUE, self.profile_with(contacts__church_address=long, contacts__parsonage_address=long))
        self._assert_clean(comp, "long addresses")
        left = [ln for ln in comp.lines if ln.role == "address" and ln.x == LAYOUT["margin"]]
        self.assertGreater(len(left), 3)
        self.assertEqual(" ".join(ln.text for ln in left), long)
        limit = LAYOUT["columns"]["right_x"] - LAYOUT["margin"] - LAYOUT["columns"]["gutter"]
        self.assertTrue(all(ln.width <= limit for ln in left))

    def test_11_contacts_never_clip(self):
        phones = [f"+91 00000 {n:05d}" for n in range(9)]
        comp = compose(ISSUE, self.profile_with(contacts__phone_numbers=phones,
                                                contacts__website="www.example-parish-church-of-sampletown.org",
                                                contacts__official_email="office.secretary@example-parish.org"))
        self._assert_clean(comp, "many contacts")
        self.assertGreater(comp.contact_rows, 1, "moves onto another row instead of shrinking")
        self.assertTrue(all(ln.size == LAYOUT["contact"]["size"] for ln in comp.lines if ln.role == "contact"))
        shown = " ".join(ln.text for ln in comp.lines if ln.role == "contact")
        for n in phones:
            self.assertIn(n, shown)

    # 12. missing seal and missing artwork
    def test_12_missing_seal_and_artwork(self):
        p = self.profile_with(identity__church_seal_asset="")
        _css, printed = cover_parts(ISSUE, p, self.art, CoverCrop(), self.store.asset_path, "")
        self.assertNotIn("class='seal", printed, "nothing is invented in its place")
        _css, editor = cover_parts(ISSUE, p, None, CoverCrop(), self.store.asset_path, "", editor=True)
        self.assertIn("ed-missing", editor)
        self.assertIn("Church seal missing", editor)
        self.assertNotIn("<img class='art'", editor)
        _css, untitled = cover_parts(ISSUE, self.profile_with(identity__publication_title=""), None, CoverCrop(),
                                     self.store.asset_path, "", editor=True)
        self.assertIn("Add the newsletter title", untitled)

    # 13. what the browser lays out (the editor's view) is where the PDF prints, and where compose() says
    def test_13_editor_layout_matches_the_pdf(self):
        css, body = cover_parts(ISSUE, self.profile, self.art, CoverCrop(), self.store.asset_path, self.font_css,
                                editor=True)
        page = QWebEnginePage()
        html_path = self.dir / "editor-cover.html"
        html_path.write_text(f"<!doctype html><html><head><meta charset='utf-8'><style>{css}</style></head>"
                             f"<body>{body}</body></html>", encoding="utf-8")
        done = {}
        page.loadFinished.connect(lambda ok: done.setdefault("ok", ok))
        page.load(QUrl.fromLocalFile(str(html_path)))
        self.assertTrue(wait(lambda: "ok" in done))
        box = {}
        page.runJavaScript("document.fonts.ready.then(()=>1)", 0, lambda _r: None)
        wait(lambda: False, 800)
        page.runJavaScript(
            "JSON.stringify(Array.from(document.querySelectorAll('.cl')).map(n => [n.textContent,"
            " n.getBoundingClientRect().left * 0.75, n.getBoundingClientRect().top * 0.75]))",
            0, lambda r: box.setdefault("r", r))
        self.assertTrue(wait(lambda: "r" in box, 10000))
        import json
        browser = json.loads(box["r"])  # same order as compose(): the markup is written from it
        printed = pdf_text_positions(self.pdf)
        lines = compose(ISSUE, self.profile).lines
        checked = 0
        self.assertEqual([t for t, _x, _y in browser], [ln.text for ln in lines])
        for ln, (_t, bx, by) in zip(lines, browser):
            self.assertAlmostEqual(bx, ln.x, delta=0.6, msg=ln.text)
            self.assertAlmostEqual(by, ln.top, delta=0.6, msg=ln.text)
            first = ln.text.split()[0]
            runs = [r for r in printed if r[0] == ln.text or r[0].startswith(first)]
            self.assertTrue(runs, f"{ln.text!r} is real text in the PDF")
            placed = [r for r in runs if (r[1], r[2]) != (0.0, 0.0)]  # pypdf cannot place some runs; never guess
            if not placed:
                continue
            hit = min(placed, key=lambda r: abs(r[1] - ln.x) + abs(r[2] - ln.baseline))
            printed.remove(hit)
            self.assertAlmostEqual(hit[1], ln.x, delta=1.0, msg=f"PDF x of {ln.text!r}")
            self.assertAlmostEqual(hit[2], ln.baseline, delta=1.0, msg=f"PDF baseline of {ln.text!r}")
            checked += 1
        self.assertGreaterEqual(checked, len(lines) - 3, "almost every line's printed position is verified")
        # the editor markup is the print markup plus editor-only annotations
        _css, printed_markup = cover_parts(ISSUE, self.profile, self.art, CoverCrop(), self.store.asset_path,
                                           self.font_css)
        stripped = re.sub(r" data-(slot|cover)='[^']*'", "", body)
        self.assertEqual(stripped, printed_markup)

    # reference: page 1 of the Oct–Dec 2026 issue (baselines measured from that PDF, in points)
    def test_reference_positions(self):
        lines = compose(IssueMetadata(2026, 4, 63), self.profile).lines
        first = {}
        for ln in lines:
            first.setdefault(ln.role, ln)
        expected = {"vol": 546.0, "title": 586.0, "period": 623.0, "label": 680.0, "address": 710.0, "contact": 791.0}
        for role, baseline in expected.items():
            self.assertAlmostEqual(first[role].baseline, baseline, delta=1.0, msg=role)
            self.assertAlmostEqual(first[role].icon_x if first[role].icon else first[role].x, 20.0, delta=0.6)
        self.assertEqual(sum(1 for ln in lines if ln.role == "address" and ln.x == 20.0), 3)

    # the legibility check never alters the artwork, and the overlay is optional and gentle
    def test_legibility_warning_and_optional_overlay(self):
        from PIL import Image
        bright = self.dir / "bright.png"
        Image.new("RGB", (1300, 1840), (235, 232, 220)).save(bright)
        before = hashlib.sha256(bright.read_bytes()).hexdigest()
        check = inspect_artwork(bright)
        self.assertTrue(any("hard to read" in w for w in check.warnings))
        self.assertEqual(hashlib.sha256(bright.read_bytes()).hexdigest(), before)
        dark = inspect_artwork(self.art)
        self.assertFalse(any("hard to read" in w for w in dark.warnings))
        _css, plain = cover_parts(ISSUE, self.profile, self.art, CoverCrop(), self.store.asset_path, "")
        self.assertNotIn("class='shade'", plain, "no overlay unless asked for")
        css, shaded = cover_parts(ISSUE, self.profile, self.art, CoverCrop(), self.store.asset_path, "",
                                  overlay="subtle")
        self.assertIn("class='shade'", shaded)
        alphas = [float(a) for a in re.findall(r"rgba\(11,10,26,([\d.]+)\)", re.search(r"\.shade \{[^}]*\}", css,
                                                                                         re.S).group(0))]
        self.assertEqual(alphas[0], 0.0, "eases in, no visible band")
        self.assertLessEqual(max(alphas), 0.5, "gentle: the artwork stays visible")

    # 15. the newsletter's own pages are unaffected by the cover
    def test_15_interior_pages_unchanged(self):
        import json
        from app.core.section_policy import assess_sections, resolve_sections
        from app.core.themes import load_palettes
        from app.ingestion.workbook_parser import parse_workbook
        from app.paths import config_dir, resource_root
        from app.render.engine import GenerationRequest, body_html
        from app.render.styles import stylesheet
        d = Path(tempfile.mkdtemp())
        store = AppStore(d / "data")
        prof = synthetic_profile(store, d)
        prof["fellowships"] = [{"name": "Youth", "contact": "A", "phone": "1"}]
        schema = json.loads((config_dir() / "workbook_schema.json").read_text())
        catalog = json.loads((config_dir() / "section_catalog.json").read_text())["sections"]
        content = parse_workbook(resource_root() / "samples" / "Sample_Quarterly_Workbook.xlsx", schema).sections
        res = resolve_sections(assess_sections(catalog, content, prof, {"secretary_desk/holy_matrimony": "omit",
                                                                        "secretary_desk/obituary": "omit"}))
        pal = load_palettes(config_dir() / "themes")
        req = GenerationRequest(IssueMetadata(2027, 1, 64), content, res, catalog, prof, store.asset_path,
                                pal["purple"].tokens, make_artwork(d / "art.png"), d / "o.pdf", d / "w")
        h = body_html(req, stylesheet(pal["purple"].tokens, "")).split("</style>")[1]
        h = h.replace(d.resolve().as_uri(), "file:///WORK").replace(str(d.resolve()), "/WORK")  # where it runs
        self.assertEqual(hashlib.sha256(h.encode()).hexdigest(), BODY_HASH,
                         "the interior pages' markup changed; if that was intended, update BODY_HASH")


class VectorSealTests(unittest.TestCase):
    """A seal supplied as SVG prints as vectors, in proportion; unsafe SVGs are refused."""

    SHIELD = ("<svg width='164' height='200' viewBox='0 0 164 200' xmlns='http://www.w3.org/2000/svg'>"
              "<path d='M82 0 L164 30 L150 140 Q82 200 82 200 Q14 170 0 140 L0 30 Z' fill='#c62828'/>"
              "<path d='M72 40h20v40h30v20h-30v60h-20v-60h-30v-20h30z' fill='#fff'/></svg>")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.store = AppStore(self.dir / "data")
        self.profile = synthetic_profile(self.store, self.dir)
        seal = self.dir / "seal.svg"
        seal.write_text(self.SHIELD, encoding="utf-8")
        self.profile["identity"]["church_seal_asset"] = self.store.import_asset(seal, "seal")
        self.art = make_artwork(self.dir / "art.png")

    def tearDown(self):
        self.tmp.cleanup()

    def test_svg_seal_is_contained_in_proportion_and_printed_as_vectors(self):
        _css, body = cover_parts(ISSUE, self.profile, self.art, CoverCrop(), self.store.asset_path, "")
        w, h = (float(x) for x in re.search(r"<div class='seal'>.*?<img[^>]*style='width:([\d.]+)pt;height:([\d.]+)pt",
                                            body).groups())
        self.assertAlmostEqual(w / h, 164 / 200, places=2)
        self.assertLessEqual(h, LAYOUT["seal"]["inner"] * LAYOUT["seal"]["fit"] + 0.01)
        pdf = render_cover_preview(ISSUE, self.profile, self.art, CoverCrop(), self.store.asset_path,
                                   self.dir / "cover.pdf", self.dir / "work")
        page = pypdf.PdfReader(str(pdf)).pages[0]
        images = CoverTests._images(None, page)
        self.assertEqual(len(images), 1, "only the artwork is a picture: the SVG seal is drawn as vectors")

    def test_unsafe_svgs_are_refused(self):
        from app.core.vector_image import svg_problems
        from app.editor.model import SLOTS, EditError, image_warnings
        cases = {"script": "<svg viewBox='0 0 10 10'><script>alert(1)</script></svg>",
                 "handler": "<svg viewBox='0 0 10 10' onload='x()'><rect width='10' height='10'/></svg>",
                 "external": "<svg viewBox='0 0 10 10'><image href='https://example.org/x.png'/></svg>",
                 "html": "<svg viewBox='0 0 10 10'><foreignObject><div/></foreignObject></svg>"}
        for name, text in cases.items():
            path = self.dir / f"{name}.svg"
            path.write_text(text, encoding="utf-8")
            self.assertTrue(svg_problems(path), name)
            with self.assertRaises(EditError, msg=name):
                image_warnings(path, SLOTS["seal"])
        ok = self.dir / "ok.svg"
        ok.write_text(self.SHIELD, encoding="utf-8")
        self.assertEqual(image_warnings(ok, SLOTS["seal"]), (164, 200, []), "a vector needs no resolution warning")
        bundled = sorted(ICONS.glob("*.svg"))
        self.assertEqual(len(bundled), 5)
        for icon in bundled:
            self.assertEqual(svg_problems(icon), [], icon.name)


if __name__ == "__main__":
    unittest.main()
