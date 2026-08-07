import unittest

from date_utils import parse_event_date
from event_validation import is_us_location, validate_event_metadata


class DateAndValidationTests(unittest.TestCase):
    def test_shared_date_parser_accepts_source_formats(self):
        self.assertEqual(parse_event_date("September 15-17, 2099").isoformat(), "2099-09-15T00:00:00")
        self.assertEqual(parse_event_date("2099-09-15").isoformat(), "2099-09-15T00:00:00")
        self.assertEqual(parse_event_date("09/15/2099").isoformat(), "2099-09-15T00:00:00")

    def test_quality_rules_reject_unknown_and_non_us_metadata(self):
        self.assertFalse(is_us_location("London, UK"))
        self.assertTrue(is_us_location("Virtual (US-hosted)"))
        self.assertIn(
            "no parseable event date",
            validate_event_metadata({"name": "Retail Expo", "dates": "TBD", "location": "Chicago, IL"}),
        )
        self.assertIn(
            "non-U.S. location: London, UK",
            validate_event_metadata({"name": "Retail Expo", "dates": "Sep 15, 2099", "location": "London, UK"}),
        )


if __name__ == "__main__":
    unittest.main()
