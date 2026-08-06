import json
import os
import unittest
from unittest.mock import Mock, patch

from adapters import web_search_aggregator as search


class WebSearchAggregatorTests(unittest.TestCase):
    def test_autodesk_terms_are_rejected(self):
        self.assertTrue(search.contains_autodesk_reference("Autodesk Construction Cloud"))
        self.assertTrue(search.contains_autodesk_reference("Revit user conference"))
        self.assertFalse(search.contains_autodesk_reference("Retail Commerce Summit"))

    def test_queries_include_negative_autodesk_terms(self):
        with patch.dict(os.environ, {"EVENT_SEARCH_YEAR": "2026"}, clear=False):
            queries = search._queries()
        self.assertTrue(queries)
        self.assertTrue(all("-Autodesk" in query for query in queries))
        self.assertTrue(all('-"Fusion 360"' in query for query in queries))

    def test_parser_keeps_clean_conference_and_drops_autodesk_result(self):
        payload = json.dumps(
            {
                "provider": "bing",
                "results": [
                    {
                        "name": "Retail Commerce Summit 2026",
                        "url": "https://events.example.com/retail-summit?utm_source=test",
                        "snippet": "A conference for retail and commerce leaders.",
                    },
                    {
                        "name": "Autodesk Design Conference 2026",
                        "url": "https://events.example.com/autodesk",
                        "snippet": "Design technology conference.",
                    },
                    {
                        "name": "Retail software directory",
                        "url": "https://events.example.com/directory",
                        "snippet": "A directory of vendors.",
                    },
                ],
            }
        )
        with patch.dict(os.environ, {"EVENT_SEARCH_VERIFY_PAGES": "0"}, clear=False):
            events = search.scrape_events(payload)
        self.assertEqual([event.name for event in events], ["Retail Commerce Summit 2026"])
        self.assertTrue(events[0].event_id.startswith("search_conf_retail_commerce_summit_"))

    def test_page_verification_rejects_autodesk_reference(self):
        response = Mock()
        response.text = "<html><body>This event is sponsored by Autodesk.</body></html>"
        response.raise_for_status.return_value = None
        with patch.dict(os.environ, {"EVENT_SEARCH_VERIFY_PAGES": "1"}, clear=False):
            with patch.object(search.requests, "get", return_value=response):
                self.assertFalse(search._verify_event_page("https://events.example.com/conf"))


if __name__ == "__main__":
    unittest.main()
