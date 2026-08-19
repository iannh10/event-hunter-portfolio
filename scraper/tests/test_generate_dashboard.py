import json
import re
import tempfile
import unittest
from pathlib import Path

import db
import generate_dashboard


class DashboardGenerationTests(unittest.TestCase):
    def test_empty_database_uses_scan_message(self):
        original_db_path = db.DB_PATH
        original_generator_db_path = generate_dashboard.DB_PATH
        with tempfile.TemporaryDirectory() as temp_dir:
            database_path = Path(temp_dir) / "conferences.db"
            database_path.touch()
            db.DB_PATH = database_path
            db.init_db()
            generate_dashboard.DB_PATH = database_path

            html = generate_dashboard.generate_dashboard(Path(temp_dir) / "dashboard.html").read_text(
                encoding="utf-8"
            )

            self.assertIn('"total_event_rows": 0', html)
            self.assertIn("No events yet", html)
            self.assertIn("No events yet — run a scan to populate the index.", html)

        db.DB_PATH = original_db_path
        generate_dashboard.DB_PATH = original_generator_db_path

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
                conn.execute(
                    "INSERT INTO jobs (job_id, status, started_at, finished_at, events_found) VALUES (?, ?, ?, ?, ?)",
                    ("dashboard-scan", "complete", "2099-01-01T00:00:00+00:00", "2099-01-01T00:01:00+00:00", 7),
                )
                conn.commit()
            finally:
                conn.close()

            generate_dashboard.DB_PATH = database_path
            output_path = generate_dashboard.generate_dashboard(temp_path / "dashboard.html")
            html = output_path.read_text(encoding="utf-8")

            self.assertTrue(output_path.is_absolute())
            self.assertIn("Future Retail Expo", html)
            self.assertIn("Chicago, IL", html)
            self.assertIn("Event page", html)
            summary_match = re.search(r"__EVENT_HUNTER_SUMMARY__ = (\{.*?\});", html)
            self.assertIsNotNone(summary_match)
            summary = json.loads(summary_match.group(1))
            self.assertEqual(summary["events_calendar_rows"], 1)
            self.assertEqual(summary["last_scan_event_count"], 7)
            self.assertEqual(summary["active_speakers"], 1)
            self.assertEqual(summary["active_exhibitors"], 1)
            self.assertEqual(summary["automatic_scan_schedule"], "Weekly on Mondays at 08:00 UTC")
            self.assertEqual(summary["total_event_rows"], 1)
            self.assertEqual(summary["manual_scan_url"], "https://github.com/iannh10/event-hunter/actions/workflows/scan.yml")
            self.assertIn('"city": "Chicago"', html)
            self.assertIn("Last scan:", html)
            self.assertNotIn("generated_at_display", html)
            self.assertNotIn("Updated ", html)
            self.assertNotIn("range-filter", html)
            self.assertNotIn("Data quality", html)
            self.assertNotIn("export_xlsx.py", html)
            self.assertIn("/download/workbook", html)
            self.assertNotIn("localhost", html)
            self.assertNotIn("fit_score", html)
            self.assertNotIn("score-bar", html)
            self.assertNotIn("fonts.googleapis.com", html)

        db.DB_PATH = original_db_path
        generate_dashboard.DB_PATH = original_generator_db_path

    def test_dashboard_uses_human_verification_and_honest_speaker_states(self):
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
                    "event_id": "unpublished_event",
                    "name": "Future Retail Expo",
                    "dates": "September 15-17, 2099",
                    "location": "Chicago, IL",
                    "focus_area": "Retail",
                    "lineup_status": "Unconfirmed",
                    "speaker_source_url": "",
                    "event_url": "https://example.com/event",
                })
                db.upsert_event(conn, {
                    "event_id": "parsed_empty_event",
                    "name": "Future Marketing Forum",
                    "dates": "October 10, 2099",
                    "location": "New York, NY",
                    "focus_area": "Marketing",
                    "lineup_status": "Confirmed lineup",
                    "speaker_source_url": "https://example.com/speakers",
                    "event_url": "https://example.com/forum",
                })
                conn.commit()
            finally:
                conn.close()

            generate_dashboard.DB_PATH = database_path
            output_path = generate_dashboard.generate_dashboard(temp_path / "dashboard.html")
            html = output_path.read_text(encoding="utf-8")
            events_match = re.search(r"__EVENT_HUNTER_EVENTS__ = (\[.*?\]);", html)
            self.assertIsNotNone(events_match)
            events = json.loads(events_match.group(1))
            by_name = {event["name"]: event for event in events}
            self.assertEqual(by_name["Future Retail Expo"]["speakerSummary"], "Speaker list not yet published")
            self.assertEqual(by_name["Future Marketing Forum"]["speakerSummary"], "0 speakers")
            self.assertEqual(by_name["Future Retail Expo"]["city"], "Chicago")
            self.assertRegex(by_name["Future Retail Expo"]["verified"], r"[A-Z][a-z]{2} \d{1,2}")
            self.assertNotIn("Latest snapshot", html)

        db.DB_PATH = original_db_path
        generate_dashboard.DB_PATH = original_generator_db_path


if __name__ == "__main__":
    unittest.main()
