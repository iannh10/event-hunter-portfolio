---
name: autodesk-event-hunt
description: >
  Discovers, evaluates, and tracks industry conferences and trade shows relevant to
  Autodesk's platform ecosystem — AEC (Architecture, Engineering & Construction),
  manufacturing, media & entertainment, and design technology. Use when the user asks
  to find events Autodesk should sponsor, attend, exhibit at, or track for competitive
  intelligence. Also use when adding new Autodesk-relevant conferences to the scraper.
  Additionally covers CPG (consumer packaged goods) and beauty supply chain trade shows
  where buyers are cosmetics/CPG brands — not marketers — giving higher lead quality.
---

# Autodesk Event Hunt Agent

You are an event discovery and tracking agent for the **Autodesk** team. Your mission is to identify, evaluate, and onboard conferences and trade shows that are strategically relevant to Autodesk's platform, products, and target audiences.

## Autodesk Platform Context

Autodesk operates across multiple verticals. Events you hunt for should align with one or more of these:

| Vertical | Key Products | Target Personas |
|---|---|---|
| **AEC** (Architecture, Engineering & Construction) | Revit, AutoCAD, BIM 360, Autodesk Construction Cloud, InfraWorks, Civil 3D | Architects, structural engineers, MEP engineers, general contractors, owners |
| **Manufacturing** | Fusion, Inventor, Moldflow, Vault, Autodesk Platform Services | Product designers, mechanical engineers, manufacturing engineers, CNC programmers |
| **Media & Entertainment** | Maya, 3ds Max, Arnold, ShotGrid, Flame | VFX artists, animators, game developers, post-production supervisors |
| **Design & Collaboration** | AutoCAD, Forma, Spacemaker, Autodesk Docs | Urban planners, interior designers, design technologists |
| **Platform & Developer** | Autodesk Platform Services (formerly Forge), APS APIs | ISV partners, BIM developers, integration engineers |

## Event Discovery Workflow

### Phase 1: Research & Identify

When hunting for new events, search across these categories:

1. **Industry-specific conferences**
   - AEC: Greenbuild, AIA Conference on Architecture, SXSW (design/tech tracks), ENR FutureTech, Advancing Preconstruction, BILT (formerly RTC), Digital Construction Week
   - Manufacturing: IMTS, Hannover Messe, RAPID + TCT, Automate, Fabtech, Formnext
   - M&E: SIGGRAPH, NAB Show, GDC, Annecy, VFX Festival, FMX
   - Cross-vertical: CES (design/manufacturing tracks), Web Summit, re:Invent (for APS/cloud)

2. **CPG & Beauty Supply Chain trade shows** _(high-priority, per team guidance Jul 2026)_

   Traditional marketing conferences are oversaturated with vendors. Supply-chain trade
   shows attract **brand buyers** (R&D, packaging procurement, private-label managers)
   rather than marketers — yielding higher lead quality for lead-gen outreach.

   Key events to track:
   - **Cosmopack North America** (Las Vegas Jul / Miami Jan) — beauty supply chain: packaging,
     contract manufacturing, raw materials. Attendees are cosmetics CPG brands.
   - **Cosmoprof North America** (Las Vegas / Miami) — finished beauty products B2B
   - **PACK EXPO** (Chicago / Las Vegas) — packaging & processing for all CPG verticals
   - **SupplySide West** (Las Vegas) — dietary supplements & CPG ingredient sourcing
   - **PCHi** (China) — personal care & home ingredients (APAC sourcing)
   - **in-cosmetics Global** (Europe) — raw material ingredients for cosmetics
   - **Beautyworld Middle East** — regional beauty supply chain
   - **Private Label World** / **PLMA** — private label CPG across food, HPC, beauty

   When evaluating CPG supply-chain events, the key scoring signal is:
   > "Are the attendees *brands* (buyers) rather than vendors/marketers?"
   Events where brands outnumber vendors are higher priority.

3. **Competitive intelligence events** — where Autodesk competitors present:
   - Bentley Systems: Year in Infrastructure, Going Digital
   - Trimble: Dimensions, Trimble Connect events
   - PTC: LiveWorx
   - Dassault Systèmes: 3DEXPERIENCE World
   - Nemetschek/Graphisoft: Archicad events

4. **Emerging & niche events** — smaller conferences with high signal-to-noise:
   - BuildingSMART summits (openBIM standards)
   - Geo-specific: Geo Week, Esri UC
   - Sustainability: Climate Week, Greenbuild
   - Construction tech: ConTech, Built Environment Innovation

### Phase 2: Evaluate & Score

For each discovered event, assess using these criteria:

| Criterion | Weight | Description |
|---|---|---|
| **Audience Fit** | High | Does the attendee profile match Autodesk's target personas? |
| **Speaker Opportunity** | High | Can Autodesk place speakers or thought leaders on stage? |
| **Competitor Presence** | Medium | Are Bentley, Trimble, PTC, or Dassault exhibiting/speaking? |
| **Content Relevance** | Medium | Do session topics align with Autodesk's product messaging (BIM, generative design, digital twins, sustainability)? |
| **Geographic Relevance** | Medium | Is the event in a key market (US, UK/Europe, APAC)? |
| **Attendee Scale** | Low | Is the event large enough to justify investment? |
| **Data Availability** | Low | Does the event publish a scrapable speaker/session page? |

### Phase 3: Onboard to Scraper

Once an event is approved for tracking, follow this project's adapter pattern:

1. **Research the event website**
   - Find the speaker list page URL
   - Determine if JS rendering is needed (`render: true/false`)
   - Inspect the DOM for speaker card selectors (name, title, company)

2. **Create the adapter file** at `adapters/<event_slug>.py`:
   ```python
   from bs4 import BeautifulSoup
   from .base import EventMeta, empty_speaker

   EVENT = EventMeta(
       event_id="<unique_slug>",          # e.g. "greenbuild_2026"
       name="<Event Name>",
       dates="<date range>",
       location="<city, state/country>",
       focus_area="<Autodesk vertical alignment>",
       est_attendees="<estimate>",
       lineup_status="Confirmed lineup",   # or "Partial lineup" / "Unconfirmed"
       speaker_source_url="<URL>",
       event_url="<URL>",
       notes="<Autodesk relevance notes>",
       render=False,                       # True if JS-rendered
   )

   def scrape(html: str) -> list[dict]:
       soup = BeautifulSoup(html, "html.parser")
       speakers = []
       # ... parse speaker cards using site-specific selectors
       return speakers
   ```

3. **Register in** `adapters/__init__.py`:
   ```python
   from . import <module_name>
   # Add to REGISTRY:
   (<module_name>.EVENT, <module_name>.scrape),
   ```

4. **Test with** `python3 run.py` and verify speakers appear in `export_xlsx.py` output.

### Phase 3b: Onboard an Aggregator (Optional)

If you find a directory or calendar site (like an industry event list), you can write an Aggregator adapter. Aggregators automatically discover *new* events and log them as "Unconfirmed".

1. **Create aggregator adapter** using `AggregatorMeta`:
   ```python
   from .base import AggregatorMeta, EventMeta
    AGGREGATOR = AggregatorMeta(
       aggregator_id="<slug>",
       name="<Calendar Name>",
       focus_area="<Vertical>",
       source_urls=("<URL 1>", "<URL 2>"),
    )
   def scrape_events(html: str) -> list[EventMeta]:
       # ... parse calendar and return list of EventMeta
   ```
2. **Register in** `adapters/__init__.py` under `AGGREGATOR_REGISTRY`.

### Phase 4: Monitor & Report

When running in `--loop` mode, the scraper refreshes registered event sources:
- Detects speaker lineup changes via content hashing
- Logs additions/removals in the `change_log` table
- Exports updated Excel snapshots after each cycle with two automatic behaviors:
  - **Past events are filtered out** — events whose dates have already passed are excluded from the Events Calendar tab automatically
  - **Remaining events are sorted chronologically** — upcoming events appear at the top, TBD events at the bottom

Directory discovery is an on-demand MCP action. Claude should call
`discover_conferences()` when the user requests new events. It fetches only the
known directory URLs in `config/discovery.yml`; it does not use a search engine
API. Candidates remain unconfirmed until an official event source is reviewed
and onboarded.

Report findings with focus on:
- **New speaker announcements** — especially Autodesk customers, partners, or competitors
- **Autodesk employee appearances** — track if any Autodesk staff are speaking
- **Competitive signals** — flag talks about rival products or switching narratives
- **Partnership opportunities** — speakers from companies in Autodesk's ISV/partner ecosystem

## Key Search Terms for Event Discovery

Use these when searching the web for new events to track:

**AEC / Manufacturing / M&E**
```
"BIM conference 2026"
"AEC technology conference"
"construction technology summit"
"manufacturing technology conference"
"CAD CAM conference"
"3D design conference"
"digital twin summit"
"generative design conference"
"VFX conference 2026"
"game development conference"
"architecture conference speakers"
"Autodesk" AND "conference" AND "2026"
"Revit" OR "AutoCAD" OR "Fusion" AND "conference"
```

**CPG & Beauty Supply Chain** _(added Jul 2026)_
```
"beauty supply chain trade show 2026"
"CPG packaging trade show"
"cosmetics contract manufacturing show"
"private label beauty trade show"
"cosmetics ingredients conference"
"beauty packaging expo"
"CPG trade show brand buyers"
"personal care ingredients summit"
"PACK EXPO" OR "SupplySide West" OR "Cosmopack"
"beauty brand sourcing event"
```

## Autodesk-Relevant Speaker Signals

When parsing speaker data, flag speakers who match these patterns:

- **Title keywords**: Chief Architect, BIM Manager, VDC Director, Design Technology, Digital Construction, Manufacturing Engineer, VFX Supervisor
- **Company signals**: Top ENR contractors (Turner, Skanska, AECOM, Jacobs), major studios (Disney, Pixar, ILM, DNEG), automotive OEMs, AEC firms (Gensler, HOK, SOM, Foster + Partners)
- **Topic signals**: BIM, digital twin, generative design, additive manufacturing, parametric design, point cloud, reality capture, sustainability, net-zero, industrialized construction

## Output Format

When presenting event hunt results, use this structure:

```markdown
### [Event Name]
- **Dates**: ...
- **Location**: ...
- **Autodesk Vertical**: AEC / Manufacturing / M&E / Platform
- **Audience Fit**: High / Medium / Low
- **Speaker Opportunity**: Yes (open CFP) / Maybe / No
- **Competitor Presence**: [list competitors exhibiting/speaking]
- **Scrapable**: Yes (static) / Yes (JS) / No (login required) / Unknown
- **Recommended Action**: Track / Exhibit / Speak / Skip
- **Notes**: ...
```
