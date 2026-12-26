"""The administrator workflow through the application services (no UI)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app.paths import resource_root
from app.render.cover import CoverCrop
from app.services.studio import Studio, WorkflowError
from tests.fixtures import make_artwork, synthetic_profile, write_docx, write_workbook, ISSUE

SAMPLE = resource_root() / "samples" / "Sample_Quarterly_Workbook.xlsx"


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.studio = Studio(self.dir / "data")

    def tearDown(self):
        self.tmp.cleanup()

    def onboard(self):
        self.studio.finish_onboarding(synthetic_profile(self.studio.store, self.dir))

    def ready_issue(self):
        self.onboard()
        self.studio.create_issue(2027, 1, 64)
        self.studio.add_workbook("2027-Q1", SAMPLE)
        for key in ("fellowships", "secretary_desk/holy_matrimony", "secretary_desk/obituary"):
            self.studio.set_decision("2027-Q1", key, "omit")
        self.studio.set_cover("2027-Q1", make_artwork(self.dir / "art.png"))
        return "2027-Q1"

    def test_first_run_seeds_history_and_requires_onboarding(self):
        self.assertTrue(self.studio.needs_onboarding())
        self.assertEqual([i["issue_id"] for i in self.studio.history()], ["2026-Q4"])
        self.assertEqual(self.studio.suggest_volume(2027, 1), 64)
        with self.assertRaises(WorkflowError):
            self.studio.finish_onboarding(self.studio.profile())
        self.onboard()
        self.assertFalse(Studio(self.dir / "data").needs_onboarding())  # persists across restarts

    def test_only_purple_approved_blocks_until_another_palette_is_approved(self):
        self.onboard()
        self.studio.create_issue(2027, 1, 64)
        with self.assertRaises(WorkflowError) as ctx:
            self.studio.choose_theme("2027-Q1")
        self.assertIn("Approve another palette", str(ctx.exception))
        self.studio.set_palette_approval("teal", True)
        self.assertEqual(self.studio.choose_theme("2027-Q1").theme_id, "teal")
        with self.assertRaises(WorkflowError):
            self.studio.choose_theme("2027-Q1", "manual", "purple")  # used in this cycle by 2026-Q4
        cycle, rows, upcoming = self.studio.palette_overview()
        self.assertEqual(upcoming, "teal")
        self.assertEqual({r.palette.id: r.approved for r in rows}["teal"], True)
        self.assertIn("2026-Q4 (cycle 1)", {r.palette.id: r.used_by for r in rows}["purple"])

    def test_generation_commits_palette_only_on_success_and_regeneration_reuses_it(self):
        issue = self.ready_issue()
        self.studio.set_palette_approval("blue", True)
        self.assertEqual(self.studio.choose_theme(issue).theme_id, "blue")
        with mock.patch("app.services.studio.generate_newsletter", side_effect=RuntimeError("printer crashed")):
            with self.assertRaises(RuntimeError):
                self.studio.generate(issue, self.dir / "fail.pdf")
        self.assertEqual(len(self.studio.store.load_theme_history()["issues"]), 1, "failed run consumed nothing")
        result = self.studio.generate(issue, self.dir / "out" / "issue.pdf")
        self.assertTrue(result.checks.ok)
        history = self.studio.store.load_theme_history()["issues"]
        self.assertEqual(history[-1], {"issue_id": issue, "theme_id": "blue", "cycle": 1})
        record = self.studio.issue(issue)
        self.assertEqual((record["status"], record["volume"], len(record["exports"])), ("exported", 64, 1))
        # Regenerate: same palette, same volume, no new history row, never overwrites silently.
        with self.assertRaises(FileExistsError):
            self.studio.generate(issue, self.dir / "out" / "issue.pdf")
        second = self.studio.default_export_path(issue, self.dir / "out")
        self.assertEqual(second.name, "Stephanian_Koinonia_2027_Q1_Vol64.pdf")
        (self.dir / "out" / second.name).write_text("x")
        self.assertEqual(self.studio.default_export_path(issue, self.dir / "out").name,
                         "Stephanian_Koinonia_2027_Q1_Vol64_v2.pdf")
        self.studio.generate(issue, self.dir / "out" / "again.pdf")
        self.assertEqual(len(self.studio.store.load_theme_history()["issues"]), 2)
        with self.assertRaises(WorkflowError):
            self.studio.choose_theme(issue, "manual", "teal")
        self.assertEqual(self.studio.suggest_volume(2027, 2), 65)

    def test_preview_commits_nothing_and_stale_preview_cannot_be_exported(self):
        issue = self.ready_issue()
        self.studio.set_palette_approval("olive", True)
        self.studio.choose_theme(issue)
        result = self.studio.generate_preview(issue)
        self.assertTrue(result.checks.ok)
        self.assertEqual(len(self.studio.store.load_theme_history()["issues"]), 1, "preview consumes no palette")
        self.studio.set_decision(issue, "birthdays", "exclude")
        with self.assertRaises(WorkflowError) as ctx:
            self.studio.export_preview(issue, self.dir / "x.pdf")
        self.assertIn("Generate it again", str(ctx.exception))
        self.studio.generate_preview(issue)
        path = self.studio.export_preview(issue, self.dir / "x.pdf")
        self.assertTrue(path.exists())
        self.assertEqual(self.studio.store.load_theme_history()["issues"][-1]["theme_id"], "olive")

    def test_missing_sections_conflicts_and_corrections(self):
        self.onboard()
        self.studio.create_issue(2027, 1, 64)
        self.studio.add_workbook("2027-Q1", SAMPLE)
        doc = write_docx(self.dir / "members.docx", ["New members"], [[
            ["Prayer Group", "HOF", "ER", "Home Address", "Mobile", "Family Members"],
            ["Riverside", "Another Head", "950", "5 Road", "", ""]]])
        self.studio.add_document("2027-Q1", doc, "new_members")
        state = self.studio.content_state("2027-Q1")
        self.assertEqual(len(state.conflicts), 1)
        statuses = {a.section_id: a.status for a in state.assessments}
        self.assertEqual(statuses["new_members"], "invalid")
        self.assertEqual(statuses["secretary_desk"], "partial")
        self.assertEqual(statuses["fellowships"], "missing")
        blockers = self.studio.generation_blockers("2027-Q1")
        self.assertTrue(any("New Members" in b for b in blockers))
        self.studio.resolve_conflict("2027-Q1", "new_members", "combine")
        state = self.studio.content_state("2027-Q1")
        self.assertEqual(len(state.content["new_members"]), 2)
        self.assertEqual({a.section_id: a.status for a in state.assessments}["new_members"], "available")
        # Manual correction is audited and wins over the sources.
        corrected = [dict(r) for r in state.content["new_members"]]
        corrected[1]["head_of_family"] = "Another Head Corrected"
        self.assertEqual(self.studio.save_section_content("2027-Q1", "new_members", corrected, "typo"), 1)
        record = self.studio.issue("2027-Q1")
        self.assertEqual(record["corrections"][-1]["after"], "Another Head Corrected")
        self.assertEqual(self.studio.content_state("2027-Q1").content["new_members"][1]["head_of_family"],
                         "Another Head Corrected")
        self.studio.clear_section_content("2027-Q1", "new_members")
        self.assertNotIn("new_members", self.studio.issue("2027-Q1")["manual_content"])
        # Source data is preserved untouched for audit.
        sources = self.studio.issue("2027-Q1")["sources"]
        self.assertEqual(sources[1]["sections"]["new_members"][0]["head_of_family"], "Another Head")

    def test_invalid_workbook_rows_block_until_corrected_in_editor(self):
        self.onboard()
        self.studio.create_issue(2027, 1, 64)
        path = write_workbook(self.dir / "bad.xlsx", {"Issue Details": ISSUE, "Birthdays": [
            ["Month", "Date", "Member Name", "ER Number"], ["January", 41, "Sample Member", "1"]]})
        self.studio.add_workbook("2027-Q1", path)
        state = self.studio.content_state("2027-Q1")
        birthdays = next(a for a in state.assessments if a.section_id == "birthdays")
        self.assertEqual(birthdays.status, "invalid")
        self.assertIn("row 2", birthdays.errors[0])
        fixed = [dict(state.content["birthdays"][0], date="14th")]
        self.studio.save_section_content("2027-Q1", "birthdays", fixed)
        birthdays = next(a for a in self.studio.content_state("2027-Q1").assessments if a.section_id == "birthdays")
        self.assertEqual(birthdays.status, "available")

    def test_historical_issue_can_be_reopened_with_its_volume_and_palette(self):
        self.onboard()
        record = self.studio.create_issue(2026, 4, 63)
        self.assertEqual(record["sources"], [])
        self.studio.add_workbook("2026-Q4", SAMPLE)
        self.assertEqual(self.studio.choose_theme("2026-Q4").theme_id, "purple")  # recorded palette is reused
        with self.assertRaises(WorkflowError):
            self.studio.create_issue(2026, 4, 70)  # a published volume cannot be renumbered

    def test_workbook_for_another_quarter_is_flagged(self):
        self.onboard()
        self.studio.create_issue(2027, 2, 65)
        source = self.studio.add_workbook("2027-Q2", SAMPLE)
        self.assertTrue(any("2027 Q1" in m["text"] for m in source["messages"]))

    def test_cover_crop_and_warnings(self):
        self.onboard()
        self.studio.create_issue(2027, 1, 64)
        warnings = self.studio.set_cover("2027-Q1", make_artwork(self.dir / "small.png", (400, 560)))
        self.assertTrue(warnings)
        self.studio.set_cover_crop("2027-Q1", CoverCrop(scale=9, offset_x=3))
        self.assertEqual(self.studio.issue("2027-Q1")["cover"]["crop"], {"scale": 4.0, "offset_x": 1.0, "offset_y": 0.0})

    def test_backup_restore_through_studio(self):
        self.onboard()
        backup = self.studio.backup(self.dir / "parish", "a long password")
        other = Studio(self.dir / "other")
        other.restore(backup, "a long password")
        self.assertFalse(other.needs_onboarding())
        self.assertEqual(other.profile()["identity"]["church_name"], "St. Example Parish Church")
        self.assertTrue(other.store.asset_path(other.profile()["identity"]["church_seal_asset"]))

    def test_template_download(self):
        path = self.studio.save_workbook_template(self.dir / "template.xlsx")
        self.assertTrue(path.exists())


if __name__ == "__main__":
    unittest.main()
