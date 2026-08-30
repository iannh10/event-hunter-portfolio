import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import db
import run
from adapters.base import EventMeta
from event_validation import matches_target_states


class TargetingProfileTests(unittest.TestCase):
    def setUp(self):
        self.original_db_path = db.DB_PATH
        self.temp_dir = tempfile.TemporaryDirectory()
        db.DB_PATH = Path(self.temp_dir.name) / "conferences.db"
        db.DB_PATH.touch()
        db.init_db()

    def tearDown(self):
        db.DB_PATH = self.original_db_path
        self.temp_dir.cleanup()

    def _add_event(self, event_id, name, location, focus_area, dates="October 10, 2026"):
        with db.get_conn() as conn:
            db.upsert_event(conn, {
                "event_id": event_id,
                "name": name,
                "dates": dates,
                "location": location,
                "focus_area": focus_area,
                "notes": "Brand owners and procurement leaders",
                "event_url": "https://example.test/" + event_id,
            })
            conn.commit()

    def test_schema_and_matching_persist_all_profile_criteria(self):
        self._add_event(
            "beauty_ny",
            "Beauty Packaging Summit",
            "New York, NY",
            "Beauty and CPG packaging conference",
        )
        self._add_event(
            "tech_ca",
            "Software Expo",
            "Los Angeles, CA",
            "Enterprise software and technology expo",
        )

        profile = db.save_targeting_profile({
            "profile_id": "beauty-buyers",
            "name": "Beauty buyers",
            "industries": ["beauty", "CPG"],
            "target_states": ["New York"],
            "event_types": ["summit"],
            "target_audiences": ["procurement"],
            "date_range": {"start": "2026-01-01", "end": "2026-12-31"},
            "exclusions": ["academic"],
        })

        self.assertEqual(profile["industries"], ["beauty", "CPG"])
        self.assertEqual([row["event_id"] for row in db.list_profile_events("beauty-buyers")], ["beauty_ny"])
        with db.get_conn() as conn:
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            self.assertIn("targeting_profiles", tables)
            self.assertIn("event_profile_matches", tables)

    def test_profile_update_recomputes_matches_and_delete_removes_matches(self):
        self._add_event("beauty_ny", "Beauty Summit", "New York, NY", "Beauty conference")
        self._add_event("beauty_ca", "Beauty Expo", "Los Angeles, CA", "Beauty expo")
        db.save_targeting_profile({
            "profile_id": "p",
            "name": "Profile",
            "industries": ["beauty"],
            "target_states": ["NY"],
        })
        self.assertEqual(len(db.list_profile_events("p")), 1)

        db.save_targeting_profile({
            "profile_id": "p",
            "name": "Profile",
            "industries": ["beauty"],
            "target_states": ["California"],
        })
        self.assertEqual([row["event_id"] for row in db.list_profile_events("p")], ["beauty_ca"])
        self.assertTrue(db.delete_targeting_profile("p"))
        with db.get_conn() as conn:
            self.assertIsNone(conn.execute(
                "SELECT 1 FROM event_profile_matches WHERE profile_id='p'"
            ).fetchone())

    def test_matches_target_states_accepts_names_abbreviations_and_national(self):
        self.assertTrue(matches_target_states("New York, NY", ["NY"]))
        self.assertTrue(matches_target_states("New York, NY", ["New York"]))
        self.assertFalse(matches_target_states("Los Angeles, CA", ["NY"]))
        self.assertTrue(matches_target_states("Los Angeles, CA", None))
        self.assertTrue(matches_target_states("Los Angeles, CA", []))

    def test_scoped_run_filters_registry_by_industry_and_state(self):
        db.save_targeting_profile({
            "profile_id": "healthcare-ny",
            "name": "Healthcare New York",
            "industries": ["healthcare"],
            "target_states": ["NY"],
        })
        matching = EventMeta(
            "health_ny", "Healthcare Summit", "October 10, 2099", "New York, NY",
            "Hospital executives", "500", "Confirmed lineup", "", "https://example.test/health",
            industry="healthcare",
        )
        wrong_industry = EventMeta(
            "tech_ny", "Technology Summit", "October 11, 2099", "New York, NY",
            "Technology buyers", "500", "Confirmed lineup", "", "https://example.test/tech",
            industry="technology",
        )
        wrong_state = EventMeta(
            "health_ca", "Healthcare Summit West", "October 12, 2099", "Los Angeles, CA",
            "Hospital executives", "500", "Confirmed lineup", "", "https://example.test/health-west",
            industry="healthcare",
        )
        with patch.object(run, "REGISTRY", [(matching, lambda html: []) , (wrong_industry, lambda html: []), (wrong_state, lambda html: [])]), \
             patch.object(run, "EXHIBITOR_REGISTRY", []):
            summary = run.run_once("healthcare-ny")

        self.assertEqual(summary["checked"], 3)
        self.assertEqual(summary["skipped_profile"], 2)
        with db.get_conn() as conn:
            event_ids = [row[0] for row in conn.execute("SELECT event_id FROM events")]
        self.assertEqual(event_ids, ["health_ny"])


if __name__ == "__main__":
    unittest.main()
