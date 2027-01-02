"""Where a forecast is for.

The site used to know exactly one place: the venue in config.json. Every event
on the overview now has its own, so the summary is built for a ``Place`` -- the
DWD station whose forecast it reads, the warning areas it watches, and the
timezone its days are cut in. ``venue()`` is the one config.json describes,
which the ConOps board, the widget and ``/api/v1`` still default to.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Optional, Tuple
from zoneinfo import ZoneInfo

from app.config import settings


@dataclass(frozen=True)
class Place:
    name: str
    latitude: float
    longitude: float
    timezone: str
    station_id: str
    station_name: str = ""
    #: DWD Warncell ids. Empty outside Germany, or where nobody looked one up,
    #: and then the page simply shows no warnings -- it never borrows another
    #: place's.
    warncells: Tuple[str, ...] = field(default_factory=tuple)
    elevation: Optional[float] = None
    #: The configured venue: the only place your own sensors report from, and
    #: the only one whose elapsed hours are remembered across forecast runs.
    is_venue: bool = False
    #: Which models the forecast comes from (app/providers/sources.Sources).
    #: None: config.json's default chain.
    sources: Optional[Any] = None
    #: Where "Right now" is measured, chosen in the admin: ("dwd" | "noaa" |
    #: "own", id). Empty: automatic (app/weather/observing.py).
    observed: Tuple[str, ...] = field(default_factory=tuple)
    #: Two letters, "" when not known: "Right now" comes from the country's
    #: own service when there is one (DWD in Germany, else NOAA's METARs).
    country: str = ""
    #: Warning area codes outside Germany (app/worldwarn), for feeds whose
    #: warnings name areas by code rather than draw them (BoM's AMOC codes).
    warn_codes: Tuple[str, ...] = field(default_factory=tuple)

    @property
    def tz(self) -> ZoneInfo:
        return _zone(self.timezone)


@lru_cache(maxsize=16)
def _zone(name: str) -> ZoneInfo:
    return ZoneInfo(name)


def venue() -> Place:
    location, dwd = settings.location, settings.dwd
    return Place(
        name=location.name,
        latitude=location.latitude,
        longitude=location.longitude,
        timezone=location.timezone,
        station_id=dwd.station_id,
        station_name=dwd.station_name,
        warncells=tuple(dwd.warncells),
        elevation=location.elevation,
        is_venue=True,
    )
