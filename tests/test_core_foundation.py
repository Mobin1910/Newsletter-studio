"""Standard-library tests for the reusable Koinonia foundation."""
import tempfile
import unittest
from pathlib import Path

import openpyxl

from app.core.cover_metadata import build_cover_metadata
from app.core.issue_metadata import IssueMetadata
from app.core.parish_profile import ParishProfileStore, empty_profile, onboarding_missing_fields
from app.core.section_policy import assess_sections, included_section_ids
from app.core.theme_rotation import (
    NoUnusedThemeError, ThemeSelectionError, available_theme_ids,
    record_successful_issue, select_theme,
)
from app.ingestion.excel_inspector import inspect_workbook


class IssueMetadataTests(unittest.TestCase):
    def test_quarter_metadata_and_cover_fields(self):
        issue = IssueMetadata(2027, 1, 64)
        self.assertEqual(issue.months, ("January", "February", "March"))
        self.assertEqual(issue.issue_id, "2027-Q1")
        self.assertEqual(issue.cover_period, "Jan - Mar Quarter, 2027")
        self.assertEqual(issue.cover_volume, "Vol. 64")
        self.assertEqual(issue.period_long, "January – March 2027")
        cover = build_cover_metadata(issue, {
            "identity": {"church_name": "Example Church", "church_seal_asset": "seal.png"},
            "contacts": {"church_address": "Church Road", "official_email": "office@example.org"},
        })
        self.assertEqual(cover.church_name, "Example Church")
        self.assertEqual(cover.church_seal_asset, "seal.png")

    def test_invalid_quarter_rejected(self):
        with self.assertRaises(ValueError):
            IssueMetadata(2027, 5, 64)


class SectionPolicyTests(unittest.TestCase):
    def setUp(self):
        self.catalog = [
            {"id": "message", "title": "Vicar's Message", "source": "issue", "data_key": "message", "order": 1},
            {"id": "events", "title": "Events", "source": "issue", "data_key": "events", "order": 2},
            {"id": "contacts", "title": "Contact Details", "source": "parish", "data_key": "contacts", "order": 3},
        ]

    def test_missing_sections_require_explicit_omit(self):
        assessments = assess_sections(
            self.catalog, {"message": "A message", "events": []},
            {"contacts": {"church_address": "Main Road"}},
        )
        self.assertEqual([a.status for a in assessments], ["available", "missing", "available"])
        with self.assertRaises(ValueError):
            included_section_ids(assessments)
        reviewed = assess_sections(
            self.catalog, {"message": "A message", "events": []},
            {"contacts": {"church_address": "Main Road"}}, {"events": "omit"},
        )
        self.assertEqual(included_section_ids(reviewed), ("message", "contacts"))

    def test_nested_records_detect_partial_secretary_content(self):
        catalog = [{"id": "secretary", "title": "Secretary's Desk", "source": "issue",
                    "data_key": "secretary", "order": 1}]
        result = assess_sections(catalog, {
            "secretary": {"baptisms": [], "obituaries": [{"name": "Example"}]}
        }, {})
        self.assertEqual(result[0].status, "available")
        self.assertEqual(result[0].record_count, 1)


class ThemeRotationTests(unittest.TestCase):
    def test_cycle_uses_each_palette_once_and_does_not_repeat_at_boundary(self):
        ids = ("purple", "teal", "terracotta")
        history = {"schema_version": 1, "issues": []}
        selected = []
        for issue_id in ("2026-Q1", "2026-Q2", "2026-Q3"):
            choice = select_theme(ids, history)
            selected.append(choice.theme_id)
            history = record_successful_issue(history, ids, issue_id=issue_id, selection=choice)
        self.assertEqual(selected, ["purple", "teal", "terracotta"])
        cycle, options = available_theme_ids(ids, history)
        self.assertEqual(cycle, 2)
        self.assertNotIn("terracotta", options)

    def test_manual_selection_rejects_used_palette(self):
        ids = ("purple", "teal")
        choice = select_theme(ids, {"issues": []}, mode="manual", requested_theme_id="purple")
        history = record_successful_issue({"issues": []}, ids, issue_id="2026-Q1", selection=choice)
        with self.assertRaises(ThemeSelectionError):
            select_theme(ids, history, mode="manual", requested_theme_id="purple")

    def test_single_palette_cannot_repeat(self):
        ids = ("purple",)
        choice = select_theme(ids, {"issues": []})
        history = record_successful_issue({"issues": []}, ids, issue_id="2026-Q1", selection=choice)
        with self.assertRaises(NoUnusedThemeError):
            select_theme(ids, history)


class WorkbookInspectionTests(unittest.TestCase):
    def test_missing_optional_sheet_is_reported_not_fatal(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "issue.xlsx"
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Issue Details"
            ws.append(["Field", "Value"])
            ws.append(["Year", 2027])
            ws.append(["Quarter", "Q1"])
            wb.save(path)
            schema = {"required_sheets": ["Issue Details"], "sheets": {
                "Issue Details": {"columns": ["Field", "Value"]},
                "Lectionary": {"columns": ["Date", "Theme"]},
            }}
            report = inspect_workbook(path, schema)
            self.assertTrue(report.can_continue_to_review)
            self.assertEqual(report.issue_details["quarter"], 1)
            self.assertEqual(report.sheets[1].status, "missing")

    def test_bad_optional_sheet_headers_are_an_error(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "issue.xlsx"
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Issue Details"
            ws.append(["Field", "Value"])
            ws.append(["Year", 2027])
            ws.append(["Quarter", 1])
            other = wb.create_sheet("Lectionary")
            other.append(["Date", "Wrong"])
            wb.save(path)
            schema = {"required_sheets": ["Issue Details"], "sheets": {
                "Issue Details": {"columns": ["Field", "Value"]},
                "Lectionary": {"columns": ["Date", "Theme"]},
            }}
            report = inspect_workbook(path, schema)
            self.assertFalse(report.can_continue_to_review)
            self.assertIn("Theme", report.sheets[1].missing_columns)


class ParishProfileTests(unittest.TestCase):
    def test_first_run_onboarding_fields(self):
        missing = onboarding_missing_fields(empty_profile())
        self.assertIn("Church name", missing)
        self.assertIn("Church seal", missing)
        self.assertIn("Church address", missing)

    def test_local_profile_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            store = ParishProfileStore(Path(folder) / "parish-profile.json")
            profile = empty_profile()
            profile["identity"]["church_name"] = "Example Parish"
            store.save(profile)
            self.assertEqual(store.load()["identity"]["church_name"], "Example Parish")


if __name__ == "__main__":
    unittest.main()
