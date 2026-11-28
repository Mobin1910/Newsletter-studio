"""Phase B: workbook parsing, supporting documents, source merging, house style."""
import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path

import openpyxl

from app.core.house_style import DEFAULT_RULES, apply_section, apply_text, malayalam_display
from app.ingestion.documents import UnsupportedDocument, extract_document, map_document
from app.ingestion.merge import SourceContribution, merge_sources
from app.ingestion.template_workbook import build_template, synthetic_sample_rows
from app.ingestion.workbook_parser import parse_workbook
from app.paths import config_dir, resource_root
from tests.fixtures import (ISSUE, LECT_HEADER, lect_row, write_docx, write_scanned_pdf, write_text_pdf,
                            write_workbook)

SCHEMA = json.loads((config_dir() / "workbook_schema.json").read_text())


class WorkbookTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def parse(self, sheets):
        return parse_workbook(write_workbook(self.dir / "w.xlsx", sheets), SCHEMA)

    def sheet(self, result, name):
        return next(s for s in result.sheets if s.name == name)

    def test_bundled_sample_and_template_parse(self):
        sample = parse_workbook(resource_root() / "samples" / "Sample_Quarterly_Workbook.xlsx", SCHEMA)
        self.assertEqual(sample.errors, [])
        self.assertEqual(sample.issue_details, {"year": 2027, "quarter": 1, "volume": 64})
        self.assertTrue(all(s.status == "available" for s in sample.sheets))
        template = parse_workbook(resource_root() / "samples" / "Koinonia_Quarterly_Template.xlsx", SCHEMA)
        self.assertEqual({m.field for m in template.errors}, {"Year", "Quarter"})

    def test_template_is_regenerated_from_schema(self):
        path = build_template(SCHEMA, self.dir / "t.xlsx", synthetic_sample_rows())
        wb = openpyxl.load_workbook(path)
        self.assertEqual(wb.sheetnames[0], "Instructions")
        self.assertEqual([c.value for c in wb["Birthdays"][1]], ["Month", "Date", "Member Name", "ER Number"])

    def test_missing_optional_sheets_are_not_errors(self):
        r = self.parse({"Issue Details": ISSUE})
        self.assertEqual(r.errors, [])
        self.assertEqual(self.sheet(r, "Lectionary").status, "missing")
        self.assertEqual(r.sections, {})

    def test_missing_issue_details_is_blocking(self):
        r = self.parse({"Lectionary": [LECT_HEADER, lect_row()]})
        self.assertEqual(self.sheet(r, "Issue Details").status, "invalid")
        self.assertTrue(any("Required worksheet" in m.text for m in r.errors))
        self.assertEqual(len(r.sections["lectionary"]), 1)  # other sheets still read

    def test_empty_sheet_is_distinguished_from_missing(self):
        r = self.parse({"Issue Details": ISSUE, "Birthdays": [["Month", "Date", "Member Name", "ER Number"]]})
        self.assertEqual(self.sheet(r, "Birthdays").status, "empty")
        self.assertNotIn("birthdays", r.sections)

    def test_incorrect_column_names(self):
        r = self.parse({"Issue Details": ISSUE, "Birthdays": [["Month", "Day", "Person"], ["January", 1, "X"]]})
        self.assertEqual(self.sheet(r, "Birthdays").status, "invalid")
        self.assertIn("Date", str(r.section_errors()["birthdays"]))

    def test_invalid_dates_times_and_partial_sheet_report_row_and_field(self):
        r = self.parse({"Issue Details": ISSUE, "Lectionary": [
            LECT_HEADER, lect_row(), lect_row(month="February", date=30), lect_row(date="5th", time="25:00")]})
        self.assertEqual(self.sheet(r, "Lectionary").status, "partial")
        texts = [str(m) for m in r.errors]
        self.assertIn("Lectionary row 4, Time: '25:00' is not a valid time.", texts)
        self.assertTrue(any("row 3" in t and "30th February 2027 is not a real date" in t for t in texts))
        self.assertEqual(len(r.sections["lectionary"]), 3)  # rows kept for correction, not dropped

    def test_blank_cells_multiline_and_malayalam_preserved(self):
        r = self.parse({"Issue Details": ISSUE, "Lectionary": [LECT_HEADER, lect_row(
            theme="ക്രിസ്തുമസ്: സർവ്വജനതകൾക്കുമുള്ള പ്രകാശം; Christmas")]})
        row = r.sections["lectionary"][0]
        self.assertEqual(row["theme"], "ക്രിസ്തുമസ്: സർവ്വജനതകൾക്കുമുള്ള പ്രകാശം; Christmas")
        self.assertEqual(row["worship_assistance"], "1. Helper One (ER 7)\n2. Helper Two")
        self.assertEqual((row["kiss_of_peace"], row["second_lesson"], row["service"]), ("", "", ""))
        self.assertEqual((row["date"], row["time"]), ("3rd", "08:30 AM"))

    def test_legacy_lectionary_sheet_name_and_headers(self):
        header = ["DAY", "MONTH", "DATE", "LANGUAGE", "TIME", "THEME/SPECIAL DAY", "1st Lesson", "2nd Lesson",
                  "EPISTLE", "WORSHIP ASSISTANCE", "KISS OF PEACE", "OFFERTORY", "PRAYER"]
        r = self.parse({"Issue Details": ISSUE, "Lectionary JFM": [header, ["Sun", "March", "7th", "English",
                                                                            dt.time(22, 30), "T"] + [""] * 7]})
        self.assertEqual(self.sheet(r, "Lectionary").found_as, "Lectionary JFM")
        self.assertEqual(r.sections["lectionary"][0]["time"], "10:30 PM")

    def test_legacy_merged_date_prayer_meetings(self):
        path = self.dir / "legacy.xlsx"
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Issue Details"
        for row in ISSUE:
            ws.append(row)
        pm = wb.create_sheet("Area Wise Prayer Meeting")
        pm.append(["Date", "Prayer Group and Time", "Member Name and ER Number"])
        pm.append(["7th March 2027", "NORTHSIDE (4:00PM)", "Mr A Host (ER 1) - 1 Road\nCity 000000"])
        pm.append([None, "RIVERSIDE(06:30 PM)", "Mrs B Host (ER 2) - 2 Road"])
        pm.merge_cells("A2:A3")
        wb.save(path)
        r = parse_workbook(path, SCHEMA)
        rows = r.sections["area_wise_prayer_meetings"]
        self.assertEqual(self.sheet(r, "Area Wise Prayer Meeting").layout, "combined-2026")
        self.assertEqual([x["date"] for x in rows], ["7th March 2027", "7th March 2027"])
        self.assertEqual((rows[1]["prayer_group"], rows[1]["time"]), ("RIVERSIDE", "06:30 PM"))
        self.assertEqual(rows[0]["member_details"], "Mr A Host (ER 1) - 1 Road\nCity 000000")

    def test_duplicates_are_warnings(self):
        row = ["January", 1, "Sample Member", "915"]
        r = self.parse({"Issue Details": ISSUE, "Birthdays": [["Month", "Date", "Member Name", "ER Number"], row, row]})
        self.assertEqual(r.errors, [])
        self.assertTrue(any("Duplicates row 2" in m.text for m in r.warnings))

    def test_secretary_desk_groups_and_bad_category(self):
        header = ["Category", "Name", "Details", "ER Number", "Prayer Group", "Date"]
        r = self.parse({"Issue Details": ISSUE, "Secretary's Desk": [
            header, ["Baptism", "Child", "", "1", "", ""], ["Funeral", "X", "", "", "", ""]]})
        self.assertEqual(len(r.sections["secretary_desk"]["baptism"]), 1)
        self.assertEqual(r.sections["secretary_desk"]["obituary"], [])
        self.assertIn("Category must be", str(r.section_errors()["secretary_desk"]))

    def test_issue_details_validation(self):
        r = self.parse({"Issue Details": [["Field", "Value"], ["Year", "20x7"], ["Quarter", "Q5"], ["Year", 2027]]})
        fields = {m.field for m in r.errors}
        self.assertTrue({"Year", "Quarter"} <= fields)

    def test_unreadable_file(self):
        bad = self.dir / "bad.xlsx"
        bad.write_text("not a workbook")
        r = parse_workbook(bad, SCHEMA)
        self.assertTrue(r.errors)


class DocumentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_docx_paragraphs_become_vicar_message(self):
        path = write_docx(self.dir / "v.docx", ["Dear all, first paragraph.", "Second paragraph here.",
                                                 "May God Bless You All.", "Sample Vicar", "5th October 2026"])
        mapped = map_document(extract_document(path), "vicar_message", SCHEMA)
        self.assertEqual(mapped.content, {"paragraphs": ["Dear all, first paragraph.", "Second paragraph here."],
                                          "closing": "May God Bless You All.", "sign_off": "Sample Vicar",
                                          "date": "5th October 2026"})
        self.assertTrue(mapped.ok)

    def test_docx_table_maps_by_headers(self):
        table = [["Prayer Group", "HOF", "ER", "Home Address", "Mobile", "Family Members"],
                 ["Northside", "Example Head", "903", "1 Road\nCity", "000", "Spouse (W)"]]
        path = write_docx(self.dir / "m.docx", ["New members"], [table])
        mapped = map_document(extract_document(path), "new_members", SCHEMA)
        self.assertEqual(mapped.content[0]["head_of_family"], "Example Head")
        self.assertEqual(mapped.content[0]["address"], "1 Road\nCity")

    def test_text_pdf_events(self):
        path = write_text_pdf(self.dir / "e.pdf", ["October", "4th October - Mission Sunday",
                                                    "25th October @ 08:30 am : Family Sunday", "December",
                                                    "31st December @ 09:30 pm - Watch Night Service"])
        doc = extract_document(path)
        self.assertTrue(doc.ok)
        mapped = map_document(doc, "major_upcoming_events", SCHEMA)
        self.assertEqual([(r["month"], r["date"], r["time"], r["event"]) for r in mapped.content], [
            ("October", "4th October", "", "Mission Sunday"),
            ("October", "25th October", "08:30 AM", "Family Sunday"),
            ("December", "31st December", "09:30 PM", "Watch Night Service")])

    def test_scanned_and_empty_pdf_explain_what_to_do(self):
        doc = extract_document(write_scanned_pdf(self.dir / "scan.pdf"))
        self.assertFalse(doc.ok)
        self.assertIn("no selectable text", doc.message)
        mapped = map_document(doc, "major_upcoming_events", SCHEMA)
        self.assertFalse(mapped.ok)
        self.assertIn("Word (.docx)", mapped.messages[0].text)

    def test_unsupported_file(self):
        txt = self.dir / "notes.txt"
        txt.write_text("hello")
        with self.assertRaises(UnsupportedDocument):
            extract_document(txt)

    def test_unmappable_document_is_reported_not_guessed(self):
        path = write_docx(self.dir / "x.docx", ["Some unrelated text."])
        mapped = map_document(extract_document(path), "new_members", SCHEMA)
        self.assertFalse(mapped.ok)
        self.assertIn("section editor", mapped.messages[0].text)

    def test_newborn_paragraphs(self):
        path = write_docx(self.dir / "n.docx", [
            "Sample Parent A and Sample Parent B (ER420/ Northside) blessed with a baby boy on 19th August 2026"])
        rec = map_document(extract_document(path), "newborn_babies", SCHEMA).content[0]
        self.assertEqual((rec["parent_1"], rec["er_number"], rec["prayer_group"], rec["child"], rec["date"]),
                         ("Sample Parent A", "420", "Northside", "boy", "19th August 2026"))


class MergeTests(unittest.TestCase):
    def test_single_source_agreement_and_conflict(self):
        a = SourceContribution("workbook", "q.xlsx", "workbook", {"birthdays": [{"name": "A"}], "events": [{"e": 1}]})
        b = SourceContribution("doc-1", "e.docx", "docx", {"events": [{"e": 2}], "birthdays": [{"name": " a "}]})
        result = merge_sources([a, b])
        self.assertEqual(result.sections["birthdays"], [{"name": "A"}])  # whitespace/case-equal: agreement
        self.assertEqual(result.provenance["birthdays"], ["workbook", "doc-1"])
        self.assertNotIn("events", result.sections)
        [conflict] = result.conflicts
        self.assertEqual([c.label for c in conflict.candidates], ["q.xlsx", "e.docx"])
        chosen = merge_sources([a, b], {"events": "doc-1"})
        self.assertEqual(chosen.sections["events"], [{"e": 2}])
        combined = merge_sources([a, b], {"events": "combine"})
        self.assertEqual(combined.sections["events"], [{"e": 1}, {"e": 2}])

    def test_vicar_message_cannot_be_combined(self):
        a = SourceContribution("workbook", "q.xlsx", "workbook", {"vicar_message": {"paragraphs": ["One"]}})
        b = SourceContribution("doc-1", "v.docx", "docx", {"vicar_message": {"paragraphs": ["Two"]}})
        conflict = merge_sources([a, b], {"vicar_message": "combine"}).conflicts[0]
        self.assertFalse(conflict.can_combine)


class HouseStyleTests(unittest.TestCase):
    def test_rules_reproduce_approved_q4_conventions(self):
        rules = DEFAULT_RULES
        self.assertEqual(apply_text("Darshana John (ER 66)", "people", rules), "Darshana John (ER 066)")
        self.assertEqual(apply_text("Emil Jacob(Er No.369)", "people", rules), "Emil Jacob (ER 369)")
        self.assertEqual(apply_text("Mr Paul and Mrs Merin (ER 021)  - 1 Road", "people", rules),
                         "Mr. Paul and Mrs. Merin (ER 021) - 1 Road")
        self.assertEqual(apply_text("Binu Idicula & family( ER 199)", "people", rules),
                         "Binu Idicula & Family (ER 199)")
        self.assertEqual(apply_text("CARMELARAM(06:30 PM)", "group", rules), "CARMELARAM (6:30PM)")
        self.assertEqual(apply_text("NAVYA ELIAS (ER 487)", "people", rules), "Navya Elias (ER 487)")
        self.assertEqual(apply_text("66", "er", rules), "066")
        self.assertEqual(apply_text("(ER 333/ ECITY)", "people", rules), "(ER 333/ECITY)")

    def test_rules_can_be_disabled_and_changes_are_logged(self):
        self.assertEqual(apply_text("Mr Paul (ER 66)", "people", []), "Mr Paul (ER 66)")
        content, changes = apply_section("birthdays", [{"name": "SAMPLE NAME", "er_number": "7"}], DEFAULT_RULES)
        self.assertEqual(content, [{"name": "Sample Name", "er_number": "007"}])
        self.assertEqual({c.field for c in changes}, {"name", "er_number"})

    def test_malayalam_never_changed_by_rules_but_legacy_sequences_display_correctly(self):
        text = "കൂദോശ് ഇൗത്തോ; എെക്യ"
        self.assertEqual(apply_text(text, "text", DEFAULT_RULES), text)
        self.assertEqual(malayalam_display(text), "കൂദോശ് ഈത്തോ; ഐക്യ")


if __name__ == "__main__":
    unittest.main()
