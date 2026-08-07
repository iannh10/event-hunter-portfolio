import json
import re
import tempfile
import unittest
from pathlib import Path

import db
import generate_dashboard


class DashboardGenerationTests(unittest.TestCase):
    def test_dashboard_is_self_contained_and_read_only(self):
        original_db_path = db.DB_PATH
        original_generator_db_path = generate_dashboard.DB_PATH
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            database_path = temp_path / "conferences.db"
            database_path.touch()
            db.DB_PATH = database_path
            db.init_db()
            conn = db.get_conn()
            try:
                db.upsert_event(conn, {
                    "event_id": "dashboard_event",
                    "name": "Future Retail Expo",
                    "dates": "September 15-17, 2099",
                    "location": "Chicago, IL",
                    "focus_area": "Retail",
                    "est_attendees": "1000+",
                    "lineup_status": "Confirmed lineup",
                    "speaker_source_url": "https://example.com/speakers",
                    "event_url": "https://example.com/event",
                })
                db.upsert_speakers(conn, "dashboard_event", [{"name": "Jane Doe"}], "https://example.com/speakers")
                db.upsert_exhibitors(conn, "dashboard_event", [{"name": "Example Co"}], "https://example.com/exhibitors")
                conn.commit()
            finally:
                conn.close()

            generate_dashboard.DB_PATH = database_path
            output_path = generate_dashboard.generate_dashboard(temp_path / "dashboard.html")
            html = output_path.read_text(encoding="utf-8")

            self.assertTrue(output_path.is_absolute())
            self.assertIn("Future Retail Expo", html)
            self.assertIn("Chicago, IL", html)
            self.assertIn("Open event", html)
            summary_match = re.search(r"__EVENT_HUNTER_SUMMARY__ = (\{.*?\});", html)
            self.assertIsNotNone(summary_match)
            summary = json.loads(summary_match.group(1))
            self.assertEqual(summary["events_calendar_rows"], 1)
            self.assertEqual(summary["active_speakers"], 1)
            self.assertEqual(summary["active_exhibitors"], 1)
            self.assertIn("Events Calendar rows logged", html)
            self.assertNotIn("fetch(", html)
            self.assertNotIn("localhost", html)
            self.assertNotIn("fit_score", html)
            self.assertNotIn("score-bar", html)
            self.assertNotIn("fonts.googleapis.com", html)

        db.DB_PATH = original_db_path
        generate_dashboard.DB_PATH = original_generator_db_path


if __name__ == "__main__":
    unittest.main()
