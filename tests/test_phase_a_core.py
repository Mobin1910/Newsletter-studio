"""Phase A: stabilised core services (sections, themes, profile, storage, backup)."""
import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path

from app.core.issue_metadata import IssueMetadata, suggest_volume
from app.core.parish_profile import (
    ParishProfileStore, complete_onboarding, empty_profile, mark_reviewed, migrate_profile,
    onboarding_missing_fields, review_reminders,
)
from app.core.section_policy import assess_sections, resolve_sections, unresolved_sections
from app.core.theme_rotation import (
    NoUnusedThemeError, ThemeSelectionError, available_theme_ids, record_successful_issue,
    recorded_theme, select_theme,
)
from app.core.themes import approved_ids, load_palettes, palette_problems
from app.paths import config_dir
from app.storage.app_store import AppStore, apply_migrations
from app.storage.backup import BackupError, create_backup, restore_backup

CATALOG = json.loads((config_dir() / "section_catalog.json").read_text())["sections"]
ROTATION = json.loads((config_dir() / "theme_rotation.json").read_text())


def secretary_catalog():
    return [s for s in CATALOG if s["id"] == "secretary_desk"]


class VolumeTests(unittest.TestCase):
    def test_suggests_previous_plus_one_and_keeps_existing(self):
        history = [{"year": 2026, "quarter": 4, "volume": 63}]
        self.assertEqual(suggest_volume(history, 2027, 1), 64)
        self.assertEqual(suggest_volume(history, 2026, 4), 63)  # regeneration keeps volume
        self.assertIsNone(suggest_volume([], 2027, 1))

    def test_file_stem(self):
        self.assertEqual(IssueMetadata(2027, 1, 64).file_stem, "Stephanian_Koinonia_2027_Q1_Vol64")


class SubsectionPolicyTests(unittest.TestCase):
    def test_partial_secretary_desk_requires_omit_of_missing_subsections(self):
        data = {"secretary_desk": {"baptism": [{"name": "A"}], "holy_matrimony": [], "obituary": []}}
        [a] = assess_sections(secretary_catalog(), data, {})
        self.assertEqual(a.status, "partial")
        self.assertEqual(a.missing_subsections, ("Holy Matrimony", "Obituary"))
        with self.assertRaises(ValueError):
            resolve_sections([a])
        [a] = assess_sections(secretary_catalog(), data, {}, {
            "secretary_desk/holy_matrimony": "omit", "secretary_desk/obituary": "omit"})
        self.assertEqual(a.status, "available")
        self.assertEqual(resolve_sections([a])[0].subsections, ("baptism",))

    def test_excluding_every_subsection_excludes_section(self):
        data = {"secretary_desk": {"baptism": [{"name": "A"}]}}
        [a] = assess_sections(secretary_catalog(), data, {}, {
            "secretary_desk/baptism": "exclude", "secretary_desk/holy_matrimony": "omit",
            "secretary_desk/obituary": "omit"})
        self.assertEqual(a.status, "excluded")
        self.assertEqual(resolve_sections([a]), ())

    def test_available_section_can_be_excluded_and_invalid_blocks(self):
        cat = [s for s in CATALOG if s["id"] in ("lectionary", "major_upcoming_events")]
        data = {"lectionary": [{"date": "4th"}], "major_upcoming_events": [{"event": "X"}]}
        result = assess_sections(cat, data, {}, {"major_upcoming_events": "exclude"},
                                 errors={"lectionary": ["Lectionary row 3: invalid date"]})
        self.assertEqual([a.status for a in result], ["excluded", "invalid"])
        self.assertEqual([a.section_id for a in unresolved_sections(result)], ["lectionary"])
        result = assess_sections(cat, data, {}, {"major_upcoming_events": "exclude", "lectionary": "exclude"},
                                 errors={"lectionary": ["bad"]})
        self.assertEqual(resolve_sections(result), ())

    def test_parish_sections_use_content_keys_and_empty_directory_groups_are_missing(self):
        profile = empty_profile()
        profile["contacts"]["church_address"] = "1 Example Road"
        result = {a.section_id: a.status for a in assess_sections(CATALOG, {}, profile)}
        self.assertEqual(result["contact_details"], "available")
        self.assertEqual(result["organisations"], "missing")
        self.assertEqual(result["giving_details"], "missing")  # intro text alone is not giving data

    def test_sources_checked_and_optional_flags_exposed(self):
        a = assess_sections([s for s in CATALOG if s["id"] == "lectionary"], {}, {})[0]
        self.assertIn("Lectionary", a.sources_checked)
        self.assertFalse(a.optional)


class ThemeTests(unittest.TestCase):
    def setUp(self):
        self.palettes = load_palettes(config_dir() / "themes")
        self.order = ROTATION["palette_order"]

    def test_bundled_palettes_are_print_readable_and_purple_is_exact_baseline(self):
        self.assertEqual(set(self.palettes), {"purple", "teal", "terracotta", "blue", "olive"})
        for palette in self.palettes.values():
            self.assertEqual(palette_problems(palette), [], palette.id)
        self.assertEqual(self.palettes["purple"].primary, "#7030A0")
        self.assertEqual(self.palettes["purple"].light, "#DCBFF9")

    def test_only_purple_approved_by_default_and_disabled_never_selected(self):
        self.assertEqual(approved_ids(self.palettes, self.order), ("purple",))
        approved = approved_ids(self.palettes, self.order, {"approved_palettes": ["purple", "blue"]})
        self.assertEqual(approved, ("purple", "blue"))
        history = {"issues": []}
        for issue in ("2027-Q1", "2027-Q2", "2027-Q3", "2027-Q4"):
            choice = select_theme(approved, history)
            self.assertIn(choice.theme_id, approved)
            history = record_successful_issue(history, approved, issue_id=issue, selection=choice)

    def test_historical_purple_blocks_next_issue_until_another_palette_is_approved(self):
        history = {"issues": [{"issue_id": "2026-Q4", "theme_id": "purple", "cycle": 1}]}
        with self.assertRaises(NoUnusedThemeError):
            select_theme(("purple",), history)
        choice = select_theme(("purple", "teal"), history)
        self.assertEqual(choice.theme_id, "teal")

    def test_new_cycle_never_starts_with_previous_colour_and_manual_cannot_bypass(self):
        ids = ("purple", "teal")
        history = {"issues": [{"issue_id": "a", "theme_id": "purple", "cycle": 1},
                              {"issue_id": "b", "theme_id": "teal", "cycle": 1}]}
        cycle, options = available_theme_ids(ids, history)
        self.assertEqual((cycle, options), (2, ("purple",)))
        with self.assertRaises(ThemeSelectionError):
            select_theme(ids, history, mode="manual", requested_theme_id="teal")

    def test_regeneration_reuses_recorded_palette_and_record_is_idempotent(self):
        ids = ("purple", "teal")
        choice = select_theme(ids, {"issues": []})
        history = record_successful_issue({"issues": []}, ids, issue_id="2027-Q1", selection=choice)
        self.assertEqual(recorded_theme(history, "2027-Q1"), choice)
        again = record_successful_issue(history, ids, issue_id="2027-Q1", selection=choice)
        self.assertEqual(len(again["issues"]), 1)
        self.assertIsNone(recorded_theme(history, "2027-Q2"))


class ProfileTests(unittest.TestCase):
    def test_v1_profile_migrates(self):
        v1 = {"schema_version": 1, "identity": {"church_name": "Example"},
              "contacts": {"church_address": "Road"}, "directory_app": {"qr_asset": "qr.png"}}
        migrated = migrate_profile(v1)
        self.assertEqual(migrated["schema_version"], 2)
        self.assertEqual(migrated["identity"]["church_name"], "Example")
        self.assertEqual(migrated["directory_app"]["qr_assets"], [{"label": "", "asset": "qr.png"}])
        self.assertIn("branch", migrated["payments"])

    def test_onboarding_completion_and_review_reminders_never_expire_data(self):
        profile = empty_profile()
        with self.assertRaises(ValueError):
            complete_onboarding(profile)
        profile["identity"].update(church_name="Example Church", church_seal_asset="seal-1.png")
        profile["contacts"].update(church_address="1 Road", official_email="office@example.org")
        profile["leadership"]["office_bearers"] = [{"role": "Secretary", "name": "A. Person",
                                                    "tenure_end": "2027-03-31"}]
        done = complete_onboarding(profile, dt.date(2027, 1, 1))
        self.assertTrue(done["setup_complete"])
        self.assertEqual(review_reminders(done, dt.date(2027, 2, 1)), [])
        later = review_reminders(done, dt.date(2028, 2, 1))
        self.assertTrue(any("Office bearers" in r for r in later))
        self.assertTrue(any("tenure ended" in r for r in later))
        self.assertEqual(done["leadership"]["office_bearers"][0]["name"], "A. Person")
        refreshed = mark_reviewed(done, "office_bearers", dt.date(2028, 2, 1))
        self.assertFalse(any(r.startswith("Office bearers:") for r in review_reminders(refreshed, dt.date(2028, 2, 2))))

    def test_profile_persists_across_store_instances(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "p.json"
            profile = empty_profile()
            profile["organisations"] = [{"name": "Choir", "coordinator": "B"}]
            ParishProfileStore(path).save(profile)
            self.assertEqual(ParishProfileStore(path).load()["organisations"][0]["name"], "Choir")
            self.assertTrue(onboarding_missing_fields(ParishProfileStore(path).load()))


class StorageTests(unittest.TestCase):
    def test_assets_are_managed_copies_and_paths_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            store = AppStore(Path(folder) / "data")
            src = Path(folder) / "My Seal.PNG"
            src.write_bytes(b"png-bytes")
            name = store.import_asset(src, "seal")
            self.assertTrue(name.startswith("seal-") and name.endswith(".png"))
            self.assertEqual(store.import_asset(src, "seal"), name)
            self.assertEqual(src.read_bytes(), b"png-bytes")
            self.assertEqual(store.asset_path(name).read_bytes(), b"png-bytes")
            with self.assertRaises(ValueError):
                store.asset_path("../escape.png")

    def test_historical_issue_seeded_once(self):
        with tempfile.TemporaryDirectory() as folder:
            store = AppStore(folder)
            self.assertEqual(apply_migrations(store, ROTATION), ["seed-historical-issues-v1"])
            self.assertEqual(apply_migrations(store, ROTATION), [])
            history = store.load_theme_history()["issues"]
            self.assertEqual(history, [{"issue_id": "2026-Q4", "theme_id": "purple", "cycle": 1}])
            issue = store.load_issue("2026-Q4")
            self.assertEqual((issue["volume"], issue["status"]), (63, "historical"))
            # Even if the settings file is lost, the seed must not duplicate history.
            store.settings_path.unlink()
            apply_migrations(store, ROTATION)
            self.assertEqual(len(store.load_theme_history()["issues"]), 1)

    def test_clear_work_only_touches_temporary_files(self):
        with tempfile.TemporaryDirectory() as folder:
            store = AppStore(folder)
            store.new_work_dir("gen")
            store.save_profile(empty_profile())
            self.assertEqual(store.clear_work(), 1)
            self.assertTrue((Path(folder) / "parish-profile.json").exists())


class BackupTests(unittest.TestCase):
    def test_round_trip_restore_and_wrong_password(self):
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder) / "data"
            store = AppStore(data)
            profile = empty_profile()
            profile["identity"]["church_name"] = "Example Church"
            store.save_profile(profile)
            asset = store.store_asset_bytes(b"seal", ".png", "seal")
            (store.work_dir / "temp.txt").write_text("scratch")
            backup = create_backup(data, Path(folder) / "out" / "parish", "correct horse")
            self.assertEqual(backup.suffix, ".kbackup")
            self.assertNotIn(b"Example Church", backup.read_bytes())
            with self.assertRaises(BackupError):
                restore_backup(backup, "wrong password", data)
            with self.assertRaises(BackupError):
                create_backup(data, Path(folder) / "x", "short")
            other = Path(folder) / "other-computer" / "data"
            restore_backup(backup, "correct horse", other)
            restored = AppStore(other)
            self.assertEqual(restored.load_profile()["identity"]["church_name"], "Example Church")
            self.assertEqual(restored.asset_path(asset).read_bytes(), b"seal")
            self.assertFalse((other / "work" / "temp.txt").exists())
            previous = restore_backup(backup, "correct horse", other)
            self.assertTrue(previous.exists())


if __name__ == "__main__":
    unittest.main()
