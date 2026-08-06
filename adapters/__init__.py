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
from . import web_search_aggregator
from . import cosmopack
from . import cpg_supply_chain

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
  + [(event, stubs.scrape) for event in stubs.EVENTS]


# Aggregator registry: (AggregatorMeta, scrape_events_function)
AGGREGATOR_REGISTRY = [
    (web_search_aggregator.AGGREGATOR, web_search_aggregator.scrape_events),
]
