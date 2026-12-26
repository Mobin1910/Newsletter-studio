"""The editing model behind the workspace: validated, audited changes; undo/redo; slots; drafts.

Synthetic data only.
"""
import tempfile
import unittest
from pathlib import Path

from app.core import richtext
from app.editor.model import EditError, EditorSession, image_warnings, SLOTS
from app.paths import resource_root
from app.render.cover import CoverCrop
from app.services.studio import Studio
from tests.fixtures import make_artwork, make_qr_like, synthetic_profile

SAMPLE = resource_root() / "samples" / "Sample_Quarterly_Workbook.xlsx"
ISSUE = "2027-Q1"


class EditorModelTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.studio = Studio(self.dir / "data")
        self.studio.finish_onboarding(synthetic_profile(self.studio.store, self.dir))
        self.studio.create_issue(2027, 1, 64)
        self.studio.add_workbook(ISSUE, SAMPLE)
        self.session = EditorSession(self.studio, ISSUE)

    def tearDown(self):
        self.tmp.cleanup()

    def content(self, section):
        return self.studio.content_state(ISSUE).content[section]

    # ------------------------------------------------------------------ text
    def test_vicar_rich_text_is_sanitised_audited_and_survives_reopening(self):
        before, second = self.content("vicar_message")["paragraphs"][:2]
        change = self.session.commit_field(
            "vicar_message/paragraphs/0",
            "<b>Dear friends</b>, <span style='font-family:Comic Sans;color:red'>welcome</span> "
            "<a href='https://example.org'>here</a><script>x()</script><font size=7>!</font>", "rich")
        self.assertIsNotNone(change)
        saved = self.content("vicar_message")
        self.assertTrue(saved["rich"])
        self.assertEqual(saved["paragraphs"][0],
                         "<b>Dear friends</b>, welcome <a href='https://example.org'>here</a>x()!")
        # other paragraphs were converted to the same (escaped) format without changing their text
        self.assertEqual(richtext.plain_text(saved["paragraphs"][1]), second)
        record = self.studio.issue(ISSUE)
        audit = [c for c in record["corrections"] if c["section"] == "vicar_message"]
        self.assertTrue(any(c["before"] == before for c in audit), audit)
        reopened = Studio(self.dir / "data").content_state(ISSUE).content["vicar_message"]
        self.assertEqual(reopened["paragraphs"][0], saved["paragraphs"][0])

    def test_unchanged_text_is_not_saved_or_audited(self):
        text = self.content("vicar_message")["paragraphs"][0]
        self.assertIsNone(self.session.commit_field("vicar_message/paragraphs/0", text, "rich"))
        self.assertIsNone(self.session.commit_field("new_members/0/er_number",
                                                    self.content("new_members")[0]["er_number"], "text"))
        self.assertEqual(self.studio.issue(ISSUE)["corrections"], [])

    def test_malayalam_is_stored_exactly(self):
        text = "ക്രിസ്തുവിൽ സ്നേഹപൂർവ്വം, ഈ ക്രിസ്മസ് കാലത്ത്"
        self.session.commit_field("vicar_message/paragraphs/1", text, "rich")
        self.assertEqual(richtext.plain_text(self.content("vicar_message")["paragraphs"][1]), text)
        self.session.commit_field("new_members/0/address", f"{text}\nരണ്ടാം വരി", "lines")
        self.assertEqual(self.content("new_members")[0]["address"], f"{text}\nരണ്ടാം വരി")

    def test_split_merge_and_align_paragraphs(self):
        n = len(self.content("vicar_message")["paragraphs"])
        self.session.split_paragraph("vicar_message/paragraphs/0", ["First half", "<i>second</i> half"])
        v = self.content("vicar_message")
        self.assertEqual(len(v["paragraphs"]), n + 1)
        self.assertEqual(v["paragraphs"][:2], ["First half", "<i>second</i> half"])
        self.session.set_alignment("vicar_message/paragraphs/1", "center")
        self.assertEqual(self.content("vicar_message")["align"], {"1": "center"})
        self.session.merge_paragraph("vicar_message/paragraphs/1", "<i>second</i> half, edited")
        v = self.content("vicar_message")
        self.assertEqual(len(v["paragraphs"]), n)
        self.assertEqual(v["paragraphs"][0], "First half <i>second</i> half, edited")
        self.assertEqual(v.get("align"), {})
        with self.assertRaises(EditError):
            self.session.set_alignment("new_members/0/address", "center")

    def test_table_cells_and_validation(self):
        self.session.commit_field("new_members/0/er_number", "77", "text")
        self.assertEqual(self.content("new_members")[0]["er_number"], "077")  # house style applied on read
        with self.assertRaises(EditError):
            self.session.record_action("birthdays/0", "update", {"month": "Smarch"})
        with self.assertRaises(EditError):
            self.session.record_action("birthdays/0", "update", {"date": "45"})

    # ------------------------------------------------------------------ records
    def test_add_remove_reorder_records(self):
        rows = self.content("lectionary")
        n = len(rows)
        self.session.record_action("lectionary/0", "add_after", {"date": "4", "theme": "Added service"})
        rows = self.content("lectionary")
        self.assertEqual(len(rows), n + 1)
        self.assertEqual(rows[1]["theme"], "Added service")
        self.assertEqual(rows[1]["month"], rows[0]["month"])  # a new row starts in the same month
        self.session.record_action("lectionary/1", "move_up")
        self.assertEqual(self.content("lectionary")[0]["theme"], "Added service")
        self.session.record_action("lectionary/0", "delete")
        self.assertEqual(len(self.content("lectionary")), n)
        with self.assertRaises(EditError):
            self.session.record_action("lectionary/0", "move_up")
        # a missing subsection gets its first record
        self.session.record_action("secretary_desk/obituary", "add", {"name": "Sample Person", "details": "Rest in peace"})
        self.assertEqual(self.content("secretary_desk")["obituary"][0]["name"], "Sample Person")
        status = {a.section_id: a for a in self.studio.content_state(ISSUE).assessments}["secretary_desk"]
        self.assertEqual({s.subsection_id: s.status for s in status.subsections}["obituary"], "available")

    def test_profile_records_are_saved_to_the_profile_and_audited(self):
        self.session.record_action("@organisations/0", "update", {"coordinator": "Mrs. New Coordinator"})
        self.assertEqual(self.studio.profile()["organisations"][0]["coordinator"], "Mrs. New Coordinator")
        self.session.record_action("@leadership/office_bearers/0", "add_after", {"role": "Treasurer", "name": "Mr. X"})
        self.assertEqual(self.studio.profile()["leadership"]["office_bearers"][1]["role"], "Treasurer")
        self.session.record_action("@payments", "update", {"upi_id": "new@upi", "intro_text": "Line one\n\nLine two"})
        self.assertEqual(self.studio.profile()["payments"]["upi_id"], "new@upi")
        self.session.commit_field("@contacts/parsonage_address", "New parsonage\nSampletown", "lines")
        self.assertEqual(self.studio.profile()["contacts"]["parsonage_address"], "New parsonage\nSampletown")
        audit = {c["section"] for c in self.studio.issue(ISSUE)["corrections"]}
        self.assertTrue({"parish:organisations", "parish:leadership", "parish:payments", "parish:contacts"} <= audit)

    # ------------------------------------------------------------------ undo / redo
    def test_undo_redo_across_issue_profile_cover_and_decisions(self):
        original = self.content("new_members")[0]["address"]
        self.session.commit_field("new_members/0/address", "Changed address", "lines")
        self.session.record_action("@organisations/0", "delete")
        self.session.decide("fellowships", "omit")
        self.session.set_slot("cover", make_artwork(self.dir / "art.png"))
        self.assertTrue(self.studio.issue(ISSUE)["cover"].get("artwork"))
        for _ in range(4):
            self.session.undo()
        self.assertEqual(self.content("new_members")[0]["address"], original)
        self.assertEqual(len(self.studio.profile()["organisations"]), 2)
        self.assertNotIn("fellowships", self.studio.issue(ISSUE)["decisions"])
        self.assertFalse(self.studio.issue(ISSUE)["cover"].get("artwork"))
        self.assertIsNone(self.studio.issue(ISSUE)["manual_content"].get("new_members"))  # back to the source
        self.assertFalse(self.session.can_undo)
        self.session.redo()
        self.assertEqual(self.content("new_members")[0]["address"], "Changed address")
        notes = [c["note"] for c in self.studio.issue(ISSUE)["corrections"]]
        self.assertTrue(any(n.startswith("Redo") for n in notes))

    # ------------------------------------------------------------------ slots
    def test_upload_slots_store_managed_copies_in_the_right_place(self):
        photo = make_artwork(self.dir / "vicar.png", (400, 450))
        self.session.set_slot("vicar_photo", photo)
        name = self.studio.profile()["publication_assets"]["vicar_photo"]
        self.assertTrue(self.studio.store.asset_path(name).exists())
        self.assertNotEqual(self.studio.store.asset_path(name), photo)
        qr = make_qr_like(self.dir / "pay.png")
        change = self.session.set_slot("payment_qr", qr)
        self.assertTrue(any("Low resolution" in w for w in change.warnings))  # 290 px at 194 pt
        self.session.set_slot("app_qr/new", make_qr_like(self.dir / "play.png", 9), "Google Play")
        labels = [q["label"] for q in self.studio.profile()["directory_app"]["qr_assets"]]
        self.assertEqual(labels, ["App Store", "Google Play"])
        self.session.set_slot("app_qr/0", make_qr_like(self.dir / "ios.png", 4))
        self.assertEqual(len(self.studio.profile()["directory_app"]["qr_assets"]), 2)
        self.session.remove_slot("app_qr/1")
        self.assertEqual([q["label"] for q in self.studio.profile()["directory_app"]["qr_assets"]], ["App Store"])
        self.session.set_slot("cover", make_artwork(self.dir / "c.png", (600, 900)))
        self.assertTrue(self.session.slot_warnings()["cover"])
        self.session.set_crop(CoverCrop(1.5, 0.3, -0.2))
        self.assertEqual(self.studio.issue(ISSUE)["cover"]["crop"]["scale"], 1.5)

    def test_invalid_images_are_refused(self):
        bad = self.dir / "notes.txt"
        bad.write_text("not an image")
        with self.assertRaises(EditError):
            self.session.set_slot("vicar_photo", bad)
        broken = self.dir / "broken.png"
        broken.write_bytes(b"\x89PNG\r\n\x1a\nbroken")
        with self.assertRaises(EditError):
            self.session.set_slot("payment_qr", broken)
        self.assertEqual(image_warnings(make_qr_like(self.dir / "q.png"), SLOTS["app_qr"])[2], [])

    # ------------------------------------------------------------------ drafts
    def test_typing_drafts_are_recovered_and_cleared(self):
        self.session.save_draft("new_members/0/address", "lines", "Typed but not saved")
        again = EditorSession(Studio(self.dir / "data"), ISSUE)
        draft = again.pending_draft()
        self.assertEqual(draft["value"], "Typed but not saved")
        again.commit_field(draft["path"], draft["value"], draft["kind"])
        again.clear_draft()
        self.assertIsNone(again.pending_draft())
        # a draft equal to the saved content is not offered
        self.session.save_draft("new_members/0/address", "lines", "Typed but not saved")
        self.assertIsNone(self.session.pending_draft())


class RichTextTests(unittest.TestCase):
    def test_allowlist(self):
        self.assertEqual(richtext.sanitise("<p>a</p><p>b</p>"), "a<br>b")
        self.assertEqual(richtext.sanitise("<a href='javascript:alert(1)'>x</a>"), "x")
        self.assertEqual(richtext.sanitise("<ul><li>one</li><li>two</li></ul>"), "<ul><li>one</li><li>two</li></ul>")
        self.assertEqual(richtext.sanitise("<strong>b</strong><em>i</em>"), "<b>b</b><i>i</i>")
        self.assertEqual(richtext.sanitise("1 &lt; 2 &amp; <b>x</b>"), "1 &lt; 2 &amp; <b>x</b>")
        self.assertEqual(richtext.render("ഇൗ <b>x</b>", lambda t: t.replace("ഇൗ", "ഈ")), "ഈ <b>x</b>")


if __name__ == "__main__":
    unittest.main()
