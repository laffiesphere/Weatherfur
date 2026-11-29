"""The DWD MOSMIX family: the station forecast the site was built on.

A thin layer over ``app.dwd.mosmix``. It always goes through that module's
attributes, never a copy of them, so whatever replaces ``mosmix.fetch_station``
(a test, a future cache) is what the chain reads.
"""

from __future__ import annotations

from typing import Any, Dict, Tuple

from app.dwd import mosmix


def covers(place: Any) -> Tuple[bool, str]:
    if not place.station_id:
        return False, "no MOSMIX station within reach"
    return True, ""


def fetch(place: Any, hours: int) -> Dict[str, Any]:
    """The place's MOSMIX run. The venue keeps today's elapsed hours across
    runs (``mosmix._merge_history``); every other place is a plain lookup."""
    if place.is_venue:
        return mosmix.fetch_forecast(place.station_id, hours)
    return mosmix.fetch_station(place.station_id, max(hours, mosmix.FULL_HORIZON_HOURS))
