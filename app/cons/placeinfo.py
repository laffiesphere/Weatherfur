"""What the admin fills in by itself once a place is on the map (2026-11-29).

* **City and country** -- OpenStreetMap's Nominatim, reverse geocoding. Its
  usage policy allows light use with an identifying User-Agent and at most one
  request a second: the admin asks once per pin drop, cached, and waits its
  turn. If Nominatim does not answer, the country still comes from Natural
  Earth's 1:10m outlines shipped with the site (app/geo, never a city).
* **Time zone** -- Open-Meteo's ``timezone=auto`` (2026-11-29): one call,
  counted with the forecasts' calls, no data asked for.
* **DWD warning area** -- DWD's own GeoServer: the district ("Kreis") warning
  cell that contains the point. It is also how the admin knows a place is in
  Germany, and so whether DWD's stations, MOSMIX and warnings are offered.

Admin only: nothing here runs for a visitor.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlencode

from app.dwd.client import get_session

logger = logging.getLogger(__name__)

NOMINATIM_URL = "https://nominatim.openstreetmap.org/reverse"
SEARCH_URL = "https://nominatim.openstreetmap.org/search"
WARNCELL_URL = "https://maps.dwd.de/geoserver/dwd/ows"
TIMEOUT = 12

_lock = threading.Lock()
_last_call = 0.0
_cache: Dict[Tuple[float, float], Dict[str, Any]] = {}
_cities: "OrderedDict[str, str]" = OrderedDict()
_searched: "OrderedDict[str, List[Dict[str, Any]]]" = OrderedDict()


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


def city_at(lat: float, lon: float) -> str:
    """The city at a point; "" when Nominatim does not know or answer."""
    key = f"{lat:.3f},{lon:.3f}"
    with _lock:
        if key in _cities:
            return _cities[key]
    city = _nominatim(lat, lon).get("city", "")[:80]
    if city:
        with _lock:
            _cities[key] = city
            while len(_cities) > 200:
                _cities.popitem(last=False)
    return city


def search(words: str) -> Optional[List[Dict[str, Any]]]:
    """Up to five places for a venue or an address; None when Nominatim does
    not answer. For a person who pressed a button, never while they type: its
    usage policy forbids that. The last 200 answers are kept."""
    global _last_call
    key = words.lower()
    query = urlencode({"format": "jsonv2", "q": words, "limit": 5, "addressdetails": 1, "accept-language": "en"})
    with _lock:
        if key in _searched:
            return _searched[key]
        wait = 1.05 - (time.monotonic() - _last_call)
        if wait > 0:
            time.sleep(wait)
        _last_call = time.monotonic()
        try:
            response = get_session().get(f"{SEARCH_URL}?{query}", timeout=TIMEOUT)
            response.raise_for_status()
            rows = response.json()
            found = []
            for row in rows:
                address = row.get("address") or {}
                city = next((address[k] for k in ("city", "town", "village", "municipality") if address.get(k)), "")
                name = str(row.get("name") or "")
                found.append({
                    "label": str(row["display_name"])[:200], "latitude": float(row["lat"]), "longitude": float(row["lon"]),
                    # A street or a town is where it is, not the venue's name.
                    "venue": name[:120] if row.get("category") not in ("place", "boundary", "highway") else "",
                    "city": str(city)[:80],
                })
        except Exception as exc:  # noqa: BLE001 -- the pin can still be put by hand
            # The class only: the message would hold what the person typed.
            logger.warning("Nominatim search failed: %s", exc.__class__.__name__)
            return None
        _searched[key] = found
        while len(_searched) > 200:
            _searched.popitem(last=False)
    return found


def nominatim_details(lat: float, lon: float, zoom: int = 10) -> Optional[Dict[str, Any]]:
    """Nominatim's answer with its extra tags (the official division code
    of a Chinese county is one, app/worldwarn/areas.py), or None."""
    global _last_call
    query = urlencode({"format": "jsonv2", "lat": f"{lat:.5f}", "lon": f"{lon:.5f}", "zoom": zoom,
                       "extratags": 1, "accept-language": "en"})
    with _lock:  # one request a second, as the usage policy asks
        wait = 1.05 - (time.monotonic() - _last_call)
        if wait > 0:
            time.sleep(wait)
        _last_call = time.monotonic()
        try:
            response = get_session().get(f"{NOMINATIM_URL}?{query}", timeout=TIMEOUT)
            response.raise_for_status()
            return response.json()
        except Exception as exc:  # noqa: BLE001
            logger.warning("Nominatim reverse failed: %s", exc)
            return None


def country_offline(lat: float, lon: float) -> str:
    """The two-letter code from Natural Earth 1:10m (app/geo), or ""."""
    from app import geo  # noqa: PLC0415

    return geo.country_at(lat, lon)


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
    if country == "CN":
        # OpenStreetMap files Hong Kong and Macao under China (Nominatim
        # answers "cn" there); their weather and their laws are their own.
        own = country_offline(lat, lon)
        if own in ("HK", "MO", "TW"):
            country = own
    if cells is None:  # DWD did not answer: fall back on the country alone
        in_germany = country == "DE"
    else:
        in_germany = bool(cells)
    # Outside Germany, the codes of the warning areas the point lies in,
    # where the country's warnings name areas by code (app/worldwarn/areas.py).
    from app.worldwarn import areas  # noqa: PLC0415

    codes = areas.find(lat, lon, country) if country in areas.NEEDS else {"codes": [], "label": "", "source": ""}
    result = {
        "city": named.get("city", ""),
        "country": country,
        "warn_codes": (codes or {}).get("codes") or [],
        "warn_codes_label": (codes or {}).get("label") or "",
        "warn_codes_source": (codes or {}).get("source") or "",
        "warn_codes_known": codes is not None,
        "in_germany": in_germany,
        "warncells": cells or [],
        "warncells_known": cells is not None,
        "timezone": zone,
        "source": "nominatim" if named else "offline",
    }
    if named and cells is not None and zone and codes is not None:  # only a full answer is kept
        _cache[key] = result
    return result
