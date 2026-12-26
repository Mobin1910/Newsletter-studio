"""Phase E: the renderer, on synthetic issues. Each test inspects the real PDF output."""
import copy
import json
import logging
import shutil
import tempfile
import unittest
from pathlib import Path

import pdfplumber

from app.core.issue_metadata import IssueMetadata
from app.core.section_policy import assess_sections, resolve_sections
from app.core.themes import load_palettes
from app.ingestion.workbook_parser import parse_workbook
from app.paths import config_dir, resource_root
from app.render.cover import CoverCrop, artwork_geometry, inspect_artwork
from app.render.engine import GenerationRequest, generate_newsletter
from app.render.printer import PrintJob, print_html
from app.storage.app_store import AppStore
from tests.fixtures import make_artwork, synthetic_profile

logging.getLogger("pdfminer").setLevel(logging.ERROR)
SCHEMA = json.loads((config_dir() / "workbook_schema.json").read_text())
CATALOG = json.loads((config_dir() / "section_catalog.json").read_text())["sections"]
PALETTES = load_palettes(config_dir() / "themes")
BASE_DECISIONS = {"fellowships": "omit", "secretary_desk/holy_matrimony": "omit", "secretary_desk/obituary": "omit"}


def hex_rgb(value):
    return tuple(round(int(value[i:i + 2], 16) / 255, 2) for i in (1, 3, 5))


class RendererTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.store = AppStore(cls.dir / "data")
        cls.profile = synthetic_profile(cls.store, cls.dir)
        cls.artwork = make_artwork(cls.dir / "art.png")
        cls.content = parse_workbook(resource_root() / "samples" / "Sample_Quarterly_Workbook.xlsx", SCHEMA).sections
        cls.issue = IssueMetadata(2027, 1, 64)
        cls.counter = 0

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def generate(self, content=None, profile=None, decisions=None, theme="purple", **kw):
        type(self).counter += 1
        content = self.content if content is None else content
        profile = self.profile if profile is None else profile
        decisions = BASE_DECISIONS if decisions is None else decisions
        resolved = resolve_sections(assess_sections(CATALOG, content, profile, decisions))
        out = self.dir / f"out-{self.counter}.pdf"
        request = GenerationRequest(self.issue, content, resolved, CATALOG, profile, self.store.asset_path,
                                    PALETTES[theme].tokens, self.artwork, out, self.dir / f"work-{self.counter}", **kw)
        result = generate_newsletter(request)
        self.assertEqual(result.checks.failed, [], result.checks.failed)
        return result

    def texts(self, path):
        with pdfplumber.open(path) as pdf:
            return [p.extract_text() or "" for p in pdf.pages]

    # ----------------------------------------------------------------- structure
    def test_all_sections_layout_text_sizes_and_margins(self):
        result = self.generate()
        self.assertEqual(result.blocked_requests, [])
        self.assertFalse(result.uses_template_fonts)
        with pdfplumber.open(result.output_path) as pdf:
            for number, page in enumerate(pdf.pages[1:], start=2):
                self.assertAlmostEqual(float(page.width), 595.32, delta=1)
                body = [c for c in page.chars if c["text"].strip() and c["bottom"] < 780]
                sizes = {round(c["size"], 1) for c in body}
                small = {s for s in sizes if s < 10.95 and abs(s - 8) > 0.2}
                self.assertEqual(small, set(), f"page {number}: text smaller than template sizes")
                self.assertTrue(all(c["x0"] >= 30 and c["x1"] <= 566 for c in body), f"page {number} margins")
                self.assertTrue(all(c["top"] >= 40 for c in body), f"page {number} top margin")
                footer = [c for c in page.chars if c["top"] > 780]
                self.assertIn(f"PAGE{number}", "".join(c["text"] for c in footer).replace("\xa0", "").replace(" ", ""))

    def test_omitted_sections_print_nothing_and_later_sections_move_up(self):
        full = self.generate()
        decisions = dict(BASE_DECISIONS, newborn_babies="exclude", major_upcoming_events="exclude",
                         birthdays="exclude")
        fewer = self.generate(decisions=decisions)
        text = "".join(self.texts(fewer.output_path))
        for gone in ("NEWBORN BABIES", "MAJOR UPCOMING EVENTS", "BIRTHDAYS"):
            self.assertNotIn(gone, text)
        self.assertIn("NEW MEMBERS", text)
        # New Members no longer has Newborn Babies above it, so it starts its own page.
        self.assertLess(fewer.page_count, full.page_count)
        self.assertLess(fewer.section_pages["lectionary"], full.section_pages["lectionary"])
        self.assertEqual(fewer.section_pages["marriage_anniversaries"], fewer.section_pages["area_wise_prayer_meetings"] + 1)

    def test_partial_subsections_print_only_available(self):
        content = copy.deepcopy(self.content)
        content["secretary_desk"]["obituary"] = [{"name": "Late Sample Elder", "details": "Remembered with love."}]
        result = self.generate(content=content, decisions={"fellowships": "omit",
                                                           "secretary_desk/holy_matrimony": "omit"})
        page = self.texts(result.output_path)[result.section_pages["secretary_desk"] - 1]
        self.assertIn("BAPTISM", page)
        self.assertIn("OBITUARY", page)
        self.assertNotIn("HOLY MATRIMONY", page)

    def test_directory_grows_and_empty_groups_are_not_printed(self):
        small = self.generate()
        profile = copy.deepcopy(self.profile)
        profile["organisations"] = [{"name": f"Organisation {i}", "coordinator": f"Coordinator {i}",
                                     "phone": "00000 00000"} for i in range(60)]
        big = self.generate(profile=profile)
        self.assertGreater(big.page_count, small.page_count)
        text = "".join(self.texts(big.output_path))
        self.assertIn("Organisation 59", text)
        self.assertNotIn("FELLOWSHIPS", text)

    def test_long_vicar_message_and_long_addresses_continue_on_new_pages(self):
        content = copy.deepcopy(self.content)
        content["vicar_message"]["paragraphs"] = [f"Paragraph {i}: " + "words of the message " * 30 for i in range(14)]
        content["area_wise_prayer_meetings"] = [
            {"date": f"{d}th January 2027", "prayer_group": "Northside", "time": "06:30 PM",
             "member_name": f"Host {d}", "er_number": "900",
             "address": "\n".join(f"Address line {k} for a very long address" for k in range(6))}
            for d in range(4, 20)]
        result = self.generate(content=content)
        texts = self.texts(result.output_path)
        vicar_pages = [i for i, t in enumerate(texts) if "words of the message" in t]
        self.assertGreaterEqual(len(vicar_pages), 2)
        with pdfplumber.open(result.output_path) as pdf:
            body = [c for c in pdf.pages[vicar_pages[1]].chars if c["text"].strip() and c["top"] < 780]
            sizes = {round(c["size"], 1) for c in body}
        self.assertEqual(sizes, {13.0}, "continued message keeps the 13pt template size")
        pm_pages = [t for t in texts if "Address line 0" in t]
        self.assertGreaterEqual(len(pm_pages), 2)
        self.assertTrue(all("MEMBER DETAILS" in t for t in pm_pages), "table header repeats on continuation pages")
        self.assertIn("Host 19", "".join(texts))

    def test_lectionary_length_drives_page_count(self):
        content = copy.deepcopy(self.content)
        one = dict(content, lectionary=content["lectionary"][:1])
        base = content["lectionary"][0]
        many = dict(content, lectionary=[dict(base, date=f"{d}th" if d not in (21, 22, 23) else
                                              {21: "21st", 22: "22nd", 23: "23rd"}[d],
                                              month="January") for d in range(4, 30)])
        r1, r2 = self.generate(content=one), self.generate(content=many)
        self.assertGreater(r2.page_count, r1.page_count + 3)
        text = "".join(self.texts(r2.output_path))
        self.assertEqual(text.count("JANUARY 2027 AT"), 26)

    def test_malayalam_uses_malayalam_font_without_broken_glyphs(self):
        result = self.generate()
        with pdfplumber.open(result.output_path) as pdf:
            chars = [c for p in pdf.pages for c in p.chars if "ഀ" <= c["text"] <= "ൿ"
                     or "Malayalam" in c["fontname"]]
            all_text = "".join(p.extract_text() or "" for p in pdf.pages)
        self.assertTrue(chars, "Malayalam text is printed")
        self.assertTrue(all("NotoSansMalayalam" in c["fontname"] for c in chars))
        self.assertNotIn("◌", all_text)

    def test_palettes_change_colours_only(self):
        purple, teal = self.generate(theme="purple"), self.generate(theme="teal")
        with pdfplumber.open(purple.output_path) as a, pdfplumber.open(teal.output_path) as b:
            pa, pb = a.pages[purple.section_pages["lectionary"] - 1], b.pages[teal.section_pages["lectionary"] - 1]
            fills_a = {tuple(round(v, 2) for v in r["non_stroking_color"]) for r in pa.rects if r["non_stroking_color"]}
            fills_b = {tuple(round(v, 2) for v in r["non_stroking_color"]) for r in pb.rects if r["non_stroking_color"]}
            self.assertIn(hex_rgb("#7030A0"), fills_a)
            self.assertIn(hex_rgb(PALETTES["teal"].primary), fills_b)
            self.assertNotIn(hex_rgb("#7030A0"), fills_b)
            words_a = [(w["text"], round(w["x0"], 1), round(w["top"], 1)) for w in pa.extract_words()]
            words_b = [(w["text"], round(w["x0"], 1), round(w["top"], 1)) for w in pb.extract_words()]
            self.assertEqual(words_a, words_b, "typography and geometry are identical across palettes")
        self.assertEqual(purple.page_count, teal.page_count)

    def test_existing_file_is_not_overwritten_without_permission(self):
        result = self.generate()
        with self.assertRaises(FileExistsError):
            resolved = resolve_sections(assess_sections(CATALOG, self.content, self.profile, BASE_DECISIONS))
            generate_newsletter(GenerationRequest(self.issue, self.content, resolved, CATALOG, self.profile,
                                                  self.store.asset_path, PALETTES["purple"].tokens, self.artwork,
                                                  result.output_path, self.dir / "w-x"))

    # ----------------------------------------------------------------- cover
    def test_cover_crop_geometry_and_resolution_warning(self):
        left, top, w, h = artwork_geometry(1800, 2550, CoverCrop())
        self.assertLessEqual(left, 0.01)
        self.assertGreaterEqual(w, 595.3)
        moved = artwork_geometry(1800, 2550, CoverCrop(scale=1.5, offset_x=1, offset_y=-1))
        self.assertAlmostEqual(moved[0], 595.32 - moved[2], places=2)  # right edge visible
        self.assertAlmostEqual(moved[1], 0, places=2)                  # top edge visible
        small = make_artwork(self.dir / "small.png", (500, 700))
        self.assertTrue(inspect_artwork(small).warnings)
        self.assertEqual(inspect_artwork(self.artwork).warnings, ())
        original = self.artwork.read_bytes()
        result = self.generate(cover_crop=CoverCrop(scale=1.4, offset_x=0.5))
        self.assertEqual(self.artwork.read_bytes(), original, "uploaded artwork is never modified")
        with pdfplumber.open(result.output_path) as pdf:
            cover = pdf.pages[0]
            text = cover.extract_text()
            self.assertIn("Vol. 64", text)
            self.assertIn("Jan - Mar Quarter, 2027", text)
            self.assertIn("STEPHANIAN KOINONIA", text)
            self.assertIn("PB No. 1, Example Road", text)
            self.assertGreaterEqual(len(cover.images), 2)  # artwork + seal


class OfflineTests(unittest.TestCase):
    def test_remote_resources_are_blocked_and_never_reach_the_network(self):
        import http.server
        import threading
        hits = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                hits.append(self.path)
                self.send_response(200)
                self.end_headers()

            def log_message(self, *args):
                pass
        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}"
        try:
            with tempfile.TemporaryDirectory() as folder:
                folder = Path(folder)
                page = folder / "remote.html"
                page.write_text(f"<html><head><link rel='stylesheet' href='{url}/a.css'></head><body>"
                                f"<p>Local text</p><img src='{url}/x.png'><img src='https://example.com/y.png'></body></html>")
                result = print_html([PrintJob(page, folder / "o.pdf", (595.32, 841.92), (36, 36, 36, 36))], folder)
                self.assertTrue((folder / "o.pdf").exists())
                self.assertEqual(hits, [], "no request reached the server")
                blocked = " ".join(result["blocked_requests"])
                self.assertIn("127.0.0.1", blocked)
                self.assertIn("example.com", blocked)
        finally:
            server.shutdown()

    def test_generated_html_has_no_remote_references(self):
        from app.render import engine, sections, styles, cover
        for module in (engine, sections, styles, cover):
            source = Path(module.__file__).read_text()
            self.assertNotRegex(source, r"https?://(?!claude)", module.__name__)


if __name__ == "__main__":
    unittest.main()
