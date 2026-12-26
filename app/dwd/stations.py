"""The MOSMIX station catalogue, and the station nearest to a point.

MOSMIX is a point forecast: DWD publishes it for ~5,600 named stations, not on a
grid. A forecast "for these coordinates" is therefore the forecast of the
nearest station, and the honest thing is to say which one and how far away it
is -- the embed and ``/api/v1/point`` both do.

The catalogue is a fixed-width text file on www.dwd.de. Two traps in it:

* Coordinates are **degrees and minutes**, not decimal degrees: Hamburg-
  Fuhlsbüttel is listed as ``53.38 10.00``, meaning 53°38' N -- 53.633°. Read
  as decimals, every station lands up to 40 km from where it really is.
* Ids are not all numeric (``P0026``, `` C720``) and some carry a leading space.

A copy ships with the code (``mosmix_stations.cfg``) so a lookup still works
when www.dwd.de does not answer; the live file is preferred and cached for a
week, since stations come and go a few times a year at most.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from app.dwd.client import cache, fetch_bytes

logger = logging.getLogger(__name__)

CATALOGUE_URL = (
    "https://www.dwd.de/DE/leistungen/met_verfahren_mosmix/"
    "mosmix_stationskatalog.cfg?view=nasPublication&nn=16102"
)
BUNDLED = Path(__file__).resolve().parent / "mosmix_stations.cfg"
CATALOGUE_TTL = 7 * 24 * 3600

#: Past this, the nearest station says nothing useful about the point: the
#: weather 60 km away is a different place's weather, so we decline rather than
#: hand over a forecast that only looks like an answer.
MAX_DISTANCE_KM = 60.0

EARTH_RADIUS_KM = 6371.0


@dataclass(frozen=True)
class Station:
    id: str
    name: str
    latitude: float
    longitude: float
    elevation: Optional[float]

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "elevation": self.elevation,
        }


def _degrees_minutes(token: str) -> float:
    """``"53.38"`` -> 53.633..., ``"-8.40"`` -> -8.666...

    Parsed from the text rather than as a float: 53.38 is not exactly
    representable, and multiplying its fraction by 100 can come out as 37.999.
    """
    negative = token.startswith("-")
    whole, _, minutes = token.lstrip("-+").partition(".")
    value = int(whole or 0) + int((minutes or "0").ljust(2, "0")[:2]) / 60.0
    return round(-value if negative else value, 4)


def parse_catalogue(text: str) -> List[Station]:
    stations: List[Station] = []
    for line in text.splitlines():
        if len(line) < 32 or not line[:5].strip() or line.startswith(("ID", "-----")):
            continue
        fields = line[31:].split()
        if len(fields) < 2:
            continue
        try:
            latitude = _degrees_minutes(fields[0])
            longitude = _degrees_minutes(fields[1])
            elevation = float(fields[2]) if len(fields) > 2 else None
        except ValueError:
            continue
        stations.append(
            Station(
                id=line[:5].strip(),
                name=line[11:31].strip(),
                latitude=latitude,
                longitude=longitude,
                elevation=elevation,
            )
        )
    return stations


def _load() -> List[Station]:
    def fetch() -> List[Station]:
        try:
            text = fetch_bytes(CATALOGUE_URL, timeout=30).decode("latin-1")
            stations = parse_catalogue(text)
            if len(stations) < 1000:  # an error page, not a catalogue
                raise ValueError(f"only {len(stations)} stations in the download")
            return stations
        except Exception as exc:  # noqa: BLE001 - the bundled copy is the answer
            logger.warning("MOSMIX catalogue unavailable (%s); using the bundled copy", exc)
            return parse_catalogue(BUNDLED.read_text(encoding="latin-1"))

    return cache.get_or_fetch("mosmix:catalogue", CATALOGUE_TTL, fetch)


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance (haversine)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


#: The catalogue the answers below were looked up in, and the answers: every
#: page view of an event without a station of its own went through all 5,700.
_nearest_in: Tuple[Optional[List[Station]], Dict[Tuple[float, float, float], Tuple]] = (None, {})


def nearest(latitude: float, longitude: float, max_km: float = MAX_DISTANCE_KM):
    """The closest station and its distance, or ``(None, None)`` past ``max_km``."""
    global _nearest_in
    catalogue = _load()
    known_in, known = _nearest_in
    if known_in is not catalogue or len(known) > 2000:
        known = {}
        _nearest_in = (catalogue, known)
    key = (latitude, longitude, max_km)
    if key not in known:
        known[key] = _nearest(catalogue, latitude, longitude, max_km)
    return known[key]


def _nearest(catalogue: List[Station], latitude: float, longitude: float, max_km: float):
    best: Optional[Station] = None
    best_km = float("inf")
    for station in catalogue:
        km = distance_km(latitude, longitude, station.latitude, station.longitude)
        if km < best_km:
            best, best_km = station, km
    if best is None or best_km > max_km:
        return None, None
    return best, round(best_km, 1)


def by_id(station_id: str) -> Optional[Station]:
    return next((s for s in _load() if s.id == station_id), None)
