import tempfile
import unittest
from pathlib import Path

from openpyxl import load_workbook

import db
import export_xlsx


class ExportDateTests(unittest.TestCase):
    def test_parse_date_returns_none_for_unparseable_input(self):
        self.assertIsNone(export_xlsx.parse_date("TBD 2026"))
        self.assertIsNone(export_xlsx.parse_date("not a date"))

    def test_export_excludes_rows_with_unparseable_dates(self):
        original_db_path = db.DB_PATH
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            db.DB_PATH = temp_path / "conferences.db"
            db.DB_PATH.touch()
            db.init_db()
            conn = db.get_conn()
            try:
                db.upsert_event(conn, {
                    "event_id": "valid_future",
                    "name": "Future Retail Expo",
                    "dates": "September 15-17, 2099",
                    "location": "Chicago, IL",
                    "focus_area": "Retail",
                    "est_attendees": "1000+",
                    "lineup_status": "Unconfirmed",
                    "speaker_source_url": "",
                    "event_url": "https://example.com/future",
                })
                db.upsert_event(conn, {
                    "event_id": "invalid_tbd",
                    "name": "Unknown Conference",
                    "dates": "TBD 2099",
                    "location": "Various",
                    "focus_area": "Unknown",
                    "est_attendees": "Unknown",
                    "lineup_status": "Unconfirmed",
                    "speaker_source_url": "",
                    "event_url": "https://example.com/unknown",
                })
                db.upsert_event(conn, {
                    "event_id": "invalid_none",
                    "name": "No Date Conference",
                    "dates": None,
                    "location": "Chicago, IL",
                    "focus_area": "Retail",
                    "est_attendees": "Unknown",
                    "lineup_status": "Unconfirmed",
                    "speaker_source_url": "",
                    "event_url": "https://example.com/no-date",
                })
                db.upsert_event(conn, {
                    "event_id": "invalid_non_us",
                    "name": "London Retail Expo",
                    "dates": "September 15-17, 2099",
                    "location": "London, UK",
                    "region": "EMEA",
                    "focus_area": "Retail",
                    "est_attendees": "Unknown",
                    "lineup_status": "Unconfirmed",
                    "speaker_source_url": "",
                    "event_url": "https://example.com/london",
                })
                conn.commit()
            finally:
                conn.close()

            workbook_path = temp_path / "Event Hunter.xlsx"
            export_xlsx.export(str(workbook_path))
            workbook = load_workbook(workbook_path, read_only=True)
            rows = list(workbook["Events Calendar"].iter_rows(min_row=5, values_only=True))
            workbook.close()
            self.assertEqual([row[0] for row in rows], ["Future Retail Expo"])
        db.DB_PATH = original_db_path


if __name__ == "__main__":
    unittest.main()
