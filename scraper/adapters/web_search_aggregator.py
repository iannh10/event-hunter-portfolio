"""Deprecated compatibility alias for the directory discovery adapter.

Discovery no longer uses Google/Bing search APIs. New code should import
``confs_tech_aggregator`` directly.
"""

from .confs_tech_aggregator import *  # noqa: F401,F403
