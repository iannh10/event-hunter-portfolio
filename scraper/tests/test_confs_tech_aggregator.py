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

MEDIAPOST_HTML = """
<html>
  <head><title>MediaPost 2099 Events Calendar</title></head>
  <body>
    <ul class="events">
      <li class="event-card">
        <a href="https://events.mediapost.com/retail-2099" onclick="events_upcoming">
          Brand Insider Summit: Retail
          <em>August 12-15, 2099, Olympic Valley</em>
        </a>
      </li>
      <li class="event-card">
        <a href="https://events.mediapost.com/academic-2099" onclick="events_upcoming">
          International Conference on Marketing Research
          <em>September 15-17, 2099, Chicago, IL</em>
        </a>
      </li>
    </ul>
  </body>
</html>
"""

CPGMEDIA_HTML = """
<div class="upcoming-event_div">
  <h6>Nosh Live LA 2099</h6>
  <div class="date-location_div"><p>December 3 + 4, 2099</p></div>
  <div class="date-location_div"><p>Marina del Rey, CA</p></div>
  <a href="https://app.bevnet.com/event/noshlive2099/register">Register</a>
</div>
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

    def test_mediapost_calendar_parser_handles_city_only_locations(self):
        events = aggregator.scrape_events(
            MEDIAPOST_HTML,
            "https://www.mediapost.com/events/2099/",
        )
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].name, "Brand Insider Summit: Retail")
        self.assertEqual(events[0].location, "Olympic Valley, CA")
        self.assertEqual(events[0].dates, "August 12-15, 2099")

    def test_cpg_media_parser_accepts_plus_separated_dates(self):
        events = aggregator.scrape_events(CPGMEDIA_HTML, "https://www.cpgmedia.com/events")
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].name, "Nosh Live LA 2099")
        self.assertEqual(events[0].dates, "December 3 + 4, 2099")
        self.assertEqual(events[0].location, "Marina del Rey, CA")

    def test_mediapost_detail_url_variants_are_canonicalized(self):
        self.assertEqual(
            aggregator._canonical_event_url(
                "https://events.mediapost.com/event/retail-tahoe-2099/home",
                "https://www.mediapost.com/events/2099/",
            ),
            "https://events.mediapost.com/retail-tahoe-2099",
        )


if __name__ == "__main__":
    unittest.main()
