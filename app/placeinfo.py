"""What the admin fills in by itself once a place is on the map (2026-11-29).

* **City and country** -- OpenStreetMap's Nominatim, reverse geocoding. Its
  usage policy allows light use with an identifying User-Agent and at most one
  request a second: the admin asks once per pin drop, cached, and waits its
  turn. If Nominatim does not answer, the country still comes from Natural
  Earth's outlines shipped with the site (coarse near borders, never a city).
* **Time zone** -- Open-Meteo's ``timezone=auto`` (2026-11-29): one call,
  counted with the forecasts' calls, no data asked for.
* **DWD warning area** -- DWD's own GeoServer: the district ("Kreis") warning
  cell that contains the point. It is also how the admin knows a place is in
  Germany, and so whether DWD's stations, MOSMIX and warnings are offered.

Admin only: nothing here runs for a visitor.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlencode

from app.dwd.client import get_session

logger = logging.getLogger(__name__)

NOMINATIM_URL = "https://nominatim.openstreetmap.org/reverse"
WARNCELL_URL = "https://maps.dwd.de/geoserver/dwd/ows"
COUNTRIES = Path(__file__).resolve().parent.parent / "static" / "vendor" / "world.countries.json"
TIMEOUT = 12

_lock = threading.Lock()
_last_call = 0.0
_cache: Dict[Tuple[float, float], Dict[str, Any]] = {}
_countries: Optional[List[Dict[str, Any]]] = None


def _key(lat: float, lon: float) -> Tuple[float, float]:
    return (round(lat, 3), round(lon, 3))


def _nominatim(lat: float, lon: float) -> Dict[str, str]:
    """City and two-letter country code, or {} when Nominatim is not there."""
    global _last_call
    query = urlencode({"format": "jsonv2", "lat": f"{lat:.5f}", "lon": f"{lon:.5f}", "zoom": 10,
                       "accept-language": "en"})
    with _lock:  # one request a second, as the usage policy asks
        wait = 1.05 - (time.monotonic() - _last_call)
        if wait > 0:
            time.sleep(wait)
        _last_call = time.monotonic()
        try:
            response = get_session().get(f"{NOMINATIM_URL}?{query}", timeout=TIMEOUT)
            response.raise_for_status()
            body = response.json()
        except Exception as exc:  # noqa: BLE001 -- a missing helper is not an error
            logger.warning("Nominatim reverse failed: %s", exc)
            return {}
    address = body.get("address") or {}
    city = (address.get("city") or address.get("town") or address.get("village")
            or address.get("municipality") or address.get("county") or "")
    return {"city": city, "country": str(address.get("country_code") or "").upper()}


def _inside(ring: List[float], lon: float, lat: float) -> bool:
    inside = False
    n = len(ring) // 2
    j = n - 1
    for i in range(n):
        xi, yi = ring[2 * i], ring[2 * i + 1]
        xj, yj = ring[2 * j], ring[2 * j + 1]
        if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-12) + xi:
            inside = not inside
        j = i
    return inside


def country_offline(lat: float, lon: float) -> str:
    """The two-letter code from Natural Earth 1:110m, or ""."""
    global _countries
    if _countries is None:
        try:
            _countries = json.loads(COUNTRIES.read_text(encoding="utf-8"))["countries"]
        except (OSError, ValueError, KeyError):
            _countries = []
    for country in _countries:
        if any(_inside(ring, lon, lat) for ring in country.get("rings") or []):
            code = str(country.get("iso2") or "")
            return code if len(code) == 2 and code.isalpha() else ""
    return ""


def warncells(lat: float, lon: float) -> Optional[List[Dict[str, Any]]]:
    """DWD's district warning cells containing the point: [] outside Germany,
    None when DWD could not be asked."""
    query = urlencode({
        "service": "WFS", "version": "2.0.0", "request": "GetFeature",
        "typeName": "dwd:Warngebiete_Kreise", "outputFormat": "application/json",
        "propertyName": "WARNCELLID,NAME",
        "CQL_FILTER": f"INTERSECTS(SHAPE,POINT({lat:.5f} {lon:.5f}))",
    })
    try:
        response = get_session().get(f"{WARNCELL_URL}?{query}", timeout=TIMEOUT)
        response.raise_for_status()
        features = response.json().get("features") or []
    except Exception as exc:  # noqa: BLE001
        logger.warning("DWD warncell lookup failed: %s", exc)
        return None
    cells = []
    for feature in features:
        props = feature.get("properties") or {}
        if props.get("WARNCELLID"):
            cells.append({"id": str(props["WARNCELLID"]), "name": str(props.get("NAME") or "")})
    return cells


def timezone_of(lat: float, lon: float) -> str:
    """The IANA time zone at the point, from Open-Meteo, or ""."""
    from app.providers import openmeteo

    url = (openmeteo._options().get("forecast_url") or "https://api.open-meteo.com/v1/forecast")
    try:
        body = openmeteo._get(url, {"latitude": f"{lat:.4f}", "longitude": f"{lon:.4f}",
                                    "timezone": "auto", "forecast_days": 1})
    except Exception as exc:  # noqa: BLE001
        logger.warning("Open-Meteo time zone lookup failed: %s", exc)
        return ""
    zone = str(body.get("timezone") or "")
    return zone if "/" in zone or zone == "UTC" else ""


def lookup(lat: float, lon: float) -> Dict[str, Any]:
    """Everything the editor fills in for a place. Cached per ~100 m."""
    key = _key(lat, lon)
    if key in _cache:
        return _cache[key]
    # The three services at once: one after another took ten seconds.
    with ThreadPoolExecutor(max_workers=3) as pool:
        asked_name = pool.submit(_nominatim, lat, lon)
        asked_cells = pool.submit(warncells, lat, lon)
        asked_zone = pool.submit(timezone_of, lat, lon)
        named, cells, zone = asked_name.result(), asked_cells.result(), asked_zone.result()
    country = named.get("country") or country_offline(lat, lon)
    if cells is None:  # DWD did not answer: fall back on the country alone
        in_germany = country == "DE"
    else:
        in_germany = bool(cells)
    result = {
        "city": named.get("city", ""),
        "country": country,
        "in_germany": in_germany,
        "warncells": cells or [],
        "warncells_known": cells is not None,
        "timezone": zone,
        "source": "nominatim" if named else "offline",
    }
    if named and cells is not None and zone:  # only a full answer is kept
        _cache[key] = result
    return result
