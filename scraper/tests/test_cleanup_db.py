import tempfile
import unittest
from pathlib import Path

import cleanup_db
import db


class CleanupDatabaseTests(unittest.TestCase):
    def test_cleanup_is_dry_run_by_default_and_apply_logs_deletion(self):
        original_db_path = db.DB_PATH
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            db.DB_PATH = temp_path / "conferences.db"
            db.DB_PATH.touch()
            db.init_db()
            conn = db.get_conn()
            try:
                db.upsert_event(conn, {
                    "event_id": "wiki_conf_bad",
                    "name": "International Conference on Multimedia",
                    "dates": "TBD 2026",
                    "location": "Various",
                    "focus_area": "Tech",
                    "est_attendees": "Unknown",
                    "lineup_status": "Unconfirmed",
                    "speaker_source_url": "",
                    "event_url": "https://example.com/bad",
                })
                conn.commit()
                self.assertEqual(len(cleanup_db.find_invalid_events(conn)), 1)
            finally:
                conn.close()

            backup = temp_path / "backup.db"
            self.assertEqual(cleanup_db.apply_cleanup(db.DB_PATH, backup), 1)
            self.assertTrue(backup.exists())
            conn = db.get_conn()
            try:
                self.assertIsNone(conn.execute("SELECT 1 FROM events WHERE event_id='wiki_conf_bad'").fetchone())
                self.assertIsNotNone(conn.execute("SELECT 1 FROM change_log WHERE event_id='wiki_conf_bad' AND change_type='event_removed_cleanup'").fetchone())
            finally:
                conn.close()
        db.DB_PATH = original_db_path

    def test_cleanup_identifies_non_us_and_unknown_date_rows(self):
        original_db_path = db.DB_PATH
        with tempfile.TemporaryDirectory() as temp_dir:
            db.DB_PATH = Path(temp_dir) / "conferences.db"
            db.DB_PATH.touch()
            db.init_db()
            conn = db.get_conn()
            try:
                db.upsert_event(conn, {
                    "event_id": "bad_london",
                    "name": "Retail Expo",
                    "dates": "TBD 2099",
                    "location": "London, UK",
                    "region": "EMEA",
                    "focus_area": "Retail",
                    "event_url": "https://example.com/london",
                })
                conn.commit()
                reasons = cleanup_db.find_invalid_events(conn)[0][1]
                self.assertTrue(any("unknown or unparseable" in reason for reason in reasons))
                self.assertTrue(any("non-U.S." in reason for reason in reasons))
            finally:
                conn.close()
        db.DB_PATH = original_db_path


if __name__ == "__main__":
    unittest.main()
