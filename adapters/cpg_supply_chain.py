"""
CPG & Beauty Supply Chain Trade Shows — stub adapters

This module groups several related trade shows that share a common profile:
  - Attendees are *brand buyers* (CPG brands, personal care companies, indie beauty)
    rather than marketers or pure vendors.
  - Focus is supply chain: ingredients, contract manufacturing, packaging, machinery.
  - Lower vendor saturation than traditional marketing conferences → higher lead quality.

Per team guidance (Jul 2026), these events are prioritised for in-person lead-gen
outreach specifically because cosmetics/CPG brand buyers attend — not CMOs.

Events in this file
───────────────────
• SupplySide Global 2026       — Las Vegas, Oct 26-30, 2026
• PACK EXPO International 2026 — Chicago,   Oct 18-21, 2026
• Luxe Pack New York 2026      — New York,   May 6-7, 2026  (PAST — track 2027)
• MakeUp in LA / Luxe Pack LA  — Los Angeles, March 4-5, 2026 (PAST — track 2027)
• PACK EXPO Las Vegas 2027     — Las Vegas, Sep 27-29, 2027

All scrape() calls intentionally return [] — these are trade shows with exhibitor
directories, not speaker-list conferences. Exhibitor directories are typically
JS-rendered and require dedicated DOM research before a real scraper can be built.
When a site is verified, graduate it to its own adapter module following the
pattern in adapters/groceryshop.py.
"""
from .base import EventMeta


# ─── SupplySide Global ───────────────────────────────────────────────────────

SUPPLYSIDE_GLOBAL_2026 = EventMeta(
    event_id="supplyside_global_2026",
    name="SupplySide Global 2026 (formerly SupplySide West)",
    dates="Oct 26-30, 2026 (Expo Hall: Oct 28-30)",
    location="Las Vegas, NV (Mandalay Bay Convention Center)",
    focus_area="CPG / Personal care: ingredients, contract manufacturing, formulation, dietary supplements",
    est_attendees="20,000+ (1,600+ exhibiting companies)",
    lineup_status="Unconfirmed",
    speaker_source_url="",
    directory_type="exhibitors",
    directory_source_url="https://exhibitor.supplysideglobal.com/supplysideglobal26/Public/Exhibitors.aspx",
    event_url="https://www.supplysideglobal.com/",
    notes=(
        "One of the largest CPG ingredient and supply-chain shows in North America. "
        "Personal care is a major track alongside dietary supplements and functional food/beverage. "
        "Brand buyer attendees include Abbott, Amway/Nutrilite, Bayer Consumer Health, Church & Dwight, Danone. "
        "Attendee profile: brand owners, R&D, product development, procurement — not marketers. "
        "Education sessions run Oct 26-30; exhibitor hall Oct 28-30. "
        "High-priority for lead-gen per Jul 2026 team guidance. "
        "Public exhibitor directory is tracked with a dedicated company parser."
    ),
    render=False,
)


# ─── PACK EXPO International 2026 ────────────────────────────────────────────

PACK_EXPO_INTL_2026 = EventMeta(
    event_id="pack_expo_intl_2026",
    name="PACK EXPO International 2026",
    dates="Oct 18-21, 2026",
    location="Chicago, IL (McCormick Place)",
    focus_area="CPG packaging & processing: machinery, materials, automation — all verticals including beauty/personal care",
    est_attendees="50,000+ (2,500+ exhibiting companies)",
    lineup_status="Unconfirmed",
    speaker_source_url="",
    directory_type="exhibitors",
    directory_source_url="https://packexpo26.mapyourshow.com/8_0/exhview/index.cfm",
    event_url="https://www.packexpointernational.com/",
    notes=(
        "Largest packaging and processing trade show in North America. "
        "Covers 40+ vertical industries; cosmetics/personal care is a significant segment. "
        "Attendees include CPG brand packaging engineers, procurement managers, operations leads. "
        "Less beauty-brand-buyer density than Cosmopack/SupplySide (broader CPG audience) — "
        "but scale makes it worth tracking. "
        "Runs every other year in Chicago (alternates with PACK EXPO Las Vegas). "
        "Public exhibitor directory is hosted on PMMI's MapYourShow platform."
    ),
    render=True,
)


# ─── PACK EXPO Las Vegas 2027 ─────────────────────────────────────────────────

PACK_EXPO_LV_2027 = EventMeta(
    event_id="pack_expo_lv_2027",
    name="PACK EXPO Las Vegas 2027",
    dates="Sep 27-29, 2027",
    location="Las Vegas, NV (Las Vegas Convention Center)",
    focus_area="CPG packaging & processing: machinery, materials, automation",
    est_attendees="30,000+",
    lineup_status="Unconfirmed",
    speaker_source_url="",
    directory_type="exhibitors",
    directory_source_url="https://packexpo27.mapyourshow.com/8_0/exhview/index.cfm",
    event_url="https://www.packexpolasvegas.com/",
    notes=(
        "Alternating-year Las Vegas edition of PACK EXPO (Chicago is in even years). "
        "Closer to the beauty/personal care cluster due to Las Vegas venue overlap with "
        "Cosmopack and SupplySide Global. "
        "Track once the 2026 Chicago edition scraper is validated."
    ),
    render=True,
)


# ─── Luxe Pack New York ───────────────────────────────────────────────────────

LUXE_PACK_NY_2026 = EventMeta(
    event_id="luxe_pack_ny_2026",
    name="Luxe Pack New York 2026",
    dates="May 6-7, 2026",
    location="New York, NY (Javits Center)",
    focus_area="Premium beauty packaging: luxury primary/secondary packaging for beauty, fragrance, spirits",
    est_attendees="220+ exhibitors (attendee count not publicly disclosed)",
    lineup_status="Unconfirmed",
    speaker_source_url="",  # 2026 program page is down (event has passed); update for 2027 edition
    event_url="https://www.luxepacknewyork.com/",
    notes=(
        "NOTE: May 6-7, 2026 has already passed. This entry tracks the event for historical "
        "context and future editions (typically held each May). Update event_id to luxe_pack_ny_2027 "
        "once 2027 dates are confirmed. "
        "Premium packaging show: exhibitors are packaging manufacturers; attendees are brand packaging "
        "buyers from major houses (Chanel, L'Oreal, Estee Lauder) and indie beauty brands. "
        "High brand-buyer density — excellent lead-gen profile for supply-chain-adjacent outreach."
    ),
    render=False,
)


# ─── MakeUp in LA / Luxe Pack Los Angeles ────────────────────────────────────

MAKEUP_IN_LA_2026 = EventMeta(
    event_id="makeup_in_la_2026",
    name="MakeUp in Los Angeles + Luxe Pack LA 2026",
    dates="Mar 4-5, 2026",
    location="Los Angeles, CA (Los Angeles Convention Center)",
    focus_area="Beauty supply chain: contract manufacturing (OEM/ODM), formulation, packaging, ingredients",
    est_attendees="200+ exhibitors; brand attendees from Chanel, L'Oreal, Rare Beauty, Rhode, Haus Labs, Kosas",
    lineup_status="Unconfirmed",
    speaker_source_url="",  # 2026 program page is down (event has passed); update for 2027 edition
    event_url="https://www.makeup-in-losangeles.com/",
    notes=(
        "NOTE: Mar 4-5, 2026 has already passed. Track for 2027 edition (typically held March). "
        "Co-located dual event: MakeUp in LA (formulation/contract manufacturing) + Luxe Pack LA (premium packaging). "
        "Exhibitors: Albea, Ancorotti, Cosmax, FusionPKG, Toly, Asquan. "
        "Brand attendees skew indie/DTC beauty — high density of brand buyers for outreach. "
        "Strong West Coast / LA beauty brand community. Update event_id to makeup_in_la_2027 once confirmed."
    ),
    render=False,
)


EVENTS = [
    SUPPLYSIDE_GLOBAL_2026,
    PACK_EXPO_INTL_2026,
    PACK_EXPO_LV_2027,
    LUXE_PACK_NY_2026,
    MAKEUP_IN_LA_2026,
]


def scrape(html: str) -> list[dict]:
    """
    Intentional no-op stub.

    All events in this module are trade shows with exhibitor directories, not
    speaker-list conferences. Exhibitor search UIs are JS-rendered and have not
    yet had their DOM selectors verified.

    TODO for each event: inspect the live exhibitor directory, identify CSS selectors
    for company name / category / booth, then build a dedicated adapter module
    following the pattern in adapters/groceryshop.py.
    """
    return []
