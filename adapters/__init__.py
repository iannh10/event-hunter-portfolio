"""
Central registry. run.py iterates this list -- it doesn't know or care
which file an adapter lives in. Adding a new conference: write a new
adapter module, then add one line below.
"""
from . import cmworld
from . import shoptalk_fall
from . import martech_conf
from . import groceryshop
from . import money2020
from . import stubs
from . import confs_tech_aggregator
from . import cosmopack
from . import cpg_supply_chain
from . import cpg_operations
from . import exhibitors
from functools import partial


def _tag(events, industry: str) -> None:
    for event in events:
        event.industry = industry


_tag(
    [
        cmworld.EVENT,
        shoptalk_fall.EVENT,
        *martech_conf.EVENTS,
        groceryshop.EVENT,
        money2020.EVENT,
        *stubs.EVENTS,
    ],
    "marketing",
)
_tag(
    [
        cosmopack.EVENT_LV,
        cosmopack.EVENT_MIAMI,
        *cpg_supply_chain.EVENTS,
        *cpg_operations.SCRAPABLE_EVENTS,
        *cpg_operations.TRACKING_EVENTS,
    ],
    "cpg_beauty",
)

# Each entry: (EventMeta, scrape_function)
REGISTRY = [
    (cmworld.EVENT, cmworld.scrape),
    (shoptalk_fall.EVENT, shoptalk_fall.scrape),
    (martech_conf.EVENT_SEPT, martech_conf.scrape),
    (martech_conf.EVENT_NOV, martech_conf.scrape),
    (groceryshop.EVENT, groceryshop.scrape),
    (money2020.EVENT, money2020.scrape),
    # CPG / Beauty supply-chain trade shows (added Jul 2026)
    (cosmopack.EVENT_LV, cosmopack.scrape),
    (cosmopack.EVENT_MIAMI, cosmopack.scrape),
] + [(event, cpg_supply_chain.scrape) for event in cpg_supply_chain.EVENTS] \
  + [(stubs.UNBOUND_2026, stubs.scrape_unbound)] \
  + [(event, stubs.scrape) for event in stubs.EVENTS if event.event_id not in {
      stubs.UNBOUND_2026.event_id, stubs.FORRESTER_EMEA_2026.event_id
  }] \
  + [(event, cpg_operations.scrape) for event in cpg_operations.SCRAPABLE_EVENTS] \
  + [(event, cpg_operations.scrape_metadata_only) for event in cpg_operations.TRACKING_EVENTS]


# Each entry: (EventMeta, exhibitor_scrape_function)
EXHIBITOR_REGISTRY = [
    (cosmopack.EVENT_LV, exhibitors.scrape_cosmoprof),
    (cosmopack.EVENT_MIAMI, exhibitors.scrape_cosmoprof),
    (cpg_supply_chain.SUPPLYSIDE_GLOBAL_2026, exhibitors.scrape_supplyside),
    (cpg_supply_chain.PACK_EXPO_INTL_2026, exhibitors.scrape_packexpo),
    (cpg_supply_chain.PACK_EXPO_LV_2027, exhibitors.scrape_packexpo),
]


# Aggregator registry: (AggregatorMeta, scrape_events_function)
AGGREGATOR_REGISTRY = [
    (aggregator, partial(confs_tech_aggregator.scrape_events, aggregator=aggregator))
    for aggregator in confs_tech_aggregator.AGGREGATORS
]
