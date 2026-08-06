import logging
import unittest

from adapters import confs_tech_aggregator as aggregator


FUTURE_HTML = """
<html><body>
  <ul>
    <li class="event-card">
      <a href="/retail-expo">Retail Commerce Expo 2099</a>
      <span>September 15-17, 2099</span>
      <span>Chicago, IL</span>
    </li>
  </ul>
</body></html>
"""


class DirectoryAggregatorTests(unittest.TestCase):
    def test_academic_conference_is_rejected_before_relevance(self):
        html = """
        <li><a href="/jcdl">Joint Conference on Digital Libraries</a>
        <span>September 15-17, 2099</span><span>Chicago, IL</span></li>
        """
        with self.assertLogs("scraper.confs_tech_aggregator", level=logging.WARNING) as logs:
            events = aggregator.scrape_events(html, "https://directory.example/events")
        self.assertEqual(events, [])
        self.assertIn("academic exclusion pattern: joint conference on", " ".join(logs.output).casefold())

    def test_candidate_without_parseable_date_is_rejected(self):
        html = """
        <li><a href="/expo">Retail Marketing Expo</a>
        <span>Chicago, IL</span></li>
        """
        events = aggregator.scrape_events(html, "https://directory.example/events")
        self.assertEqual(events, [])

    def test_non_us_candidate_is_rejected(self):
        html = """
        <li><a href="/expo">Retail Marketing Expo 2099</a>
        <span>September 15-17, 2099</span><span>London, UK</span></li>
        """
        events = aggregator.scrape_events(html, "https://directory.example/events")
        self.assertEqual(events, [])

    def test_valid_candidate_has_real_metadata_and_configured_focus(self):
        events = aggregator.scrape_events(FUTURE_HTML, "https://directory.example/events")
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].dates, "September 15-17, 2099")
        self.assertIn("IL", events[0].location)
        self.assertEqual(events[0].focus_area, aggregator.AGGREGATOR.focus_area)
        self.assertEqual(events[0].directory_source_url, "https://directory.example/events")
        self.assertNotIn("TBD", events[0].dates)


if __name__ == "__main__":
    unittest.main()
