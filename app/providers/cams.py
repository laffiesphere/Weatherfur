"""Pollen from CAMS, the Copernicus Atmosphere Monitoring Service (2026-11-29).

The CAMS European air quality forecast (an ensemble of eleven models, about
0.1 degree, four days, hourly) carries six pollen species over all of Europe:
alder, birch, grass, mugwort, olive and ragweed, in grains per cubic metre.
DWD's ICON-ART pollen (app/dwd/pollen.py) covers Germany only; this covers the
rest of Europe. Outside Europe there is no open pollen model at all: NOAA runs
none, and Google's, Ambee's and The Weather Company's are paid.

Two ways in, both Open-Meteo's, so no key and no new client:

* the point forecast for an event's page: the air quality API, one call;
* the maps: the same spatial open data the weather maps read
  (``data_spatial/cams_europe``), so CAMS is one more "model" on the Maps tab
  whose parameters are the six species (app/mapping/maps.py).

Copernicus data is free to use with the credit "Generated using Copernicus
Atmosphere Monitoring Service information" (CC BY 4.0 terms via Open-Meteo).
The bands are the same as DWD's (app/dwd/pollen.thresholds), so "high" means
the same on both. Not for clinical use.
"""

from __future__ import annotations

import logging
import math
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.dwd import pollen as dwd_pollen
from app.dwd.client import cache

logger = logging.getLogger(__name__)

URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
DATASET = "cams_europe"
#: The CAMS European domain (south, west, north, east), from the dataset.
BBOX = (30.05, -24.95, 71.95, 44.95)
TTL = 3 * 3600
ATTRIBUTION = "Generated using Copernicus Atmosphere Monitoring Service information, via Open-Meteo.com"
LICENCE = "CC BY 4.0"

#: This site's key -> CAMS's variable. "grasses" is DWD's key for grass, so
#: one species has one name everywhere on the page.
SPECIES: Dict[str, str] = {
    "alder": "alder_pollen",
    "birch": "birch_pollen",
    "grasses": "grass_pollen",
    "mugwort": "mugwort_pollen",
    "olive": "olive_pollen",
    "ragweed": "ragweed_pollen",
}


def covers(lat: float, lon: float) -> bool:
    south, west, north, east = BBOX
    return south <= lat <= north and west <= lon <= east


def _hourly(lat: float, lon: float) -> Dict[str, Any]:
    from app.providers import openmeteo  # noqa: PLC0415 - counted with the forecast calls

    def fetch() -> Dict[str, Any]:
        return openmeteo._get(URL, {
            "latitude": f"{lat:.3f}", "longitude": f"{lon:.3f}",
            "hourly": ",".join(SPECIES.values()), "domains": DATASET,
            # Four days, all CAMS Europe has: the allergy scores read them
            # (app/weather/allergy.py); the pollen block only the next 24 hours.
            "timezone": "UTC", "forecast_days": 4,
        })

    return cache.get_or_fetch(f"cams:pollen:{lat:.2f},{lon:.2f}", TTL, fetch)


def at_point(lat: float, lon: float, now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """The next 24 hours' mean per species, in DWD's shape (dwd_pollen.at_point):
    heaviest first. Species with next to nothing in the air are left out, the
    way DWD leaves out species out of season: CAMS answers all year round."""
    if not covers(lat, lon):
        return []
    body = _hourly(lat, lon)
    hourly = body.get("hourly") or {}
    times = hourly.get("time") or []
    now = now or datetime.now(timezone.utc)
    stamp = now.strftime("%Y-%m-%dT%H:00")
    start = next((i for i, t in enumerate(times) if t >= stamp), 0)
    readings: List[Dict[str, Any]] = []
    for key, variable in SPECIES.items():
        values = [v for v in (hourly.get(variable) or [])[start:start + 24] if isinstance(v, (int, float))]
        if not values:
            continue
        value = sum(values) / len(values)
        if not math.isfinite(value) or value < dwd_pollen.draw_floor(key):
            continue
        index = min(dwd_pollen.level_index(key, value), len(dwd_pollen.LEVELS) - 1)
        readings.append({
            "key": key,
            "value": round(value, 1),
            "level": dwd_pollen.LEVELS[index][0],
            "level_index": index,
            "color": dwd_pollen.LEVELS[index][1],
            "warn": index >= dwd_pollen.WARN_FROM_LEVEL,
            "valid": now.date().isoformat(),
            "source": "cams",
        })
    readings.sort(key=lambda r: (-r["level_index"], -r["value"]))
    return readings
