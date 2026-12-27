"""The next hour on the US radar: Canada's own forecast of it.

NOAA's service shows what has fallen. Canada's weather service (ECCC) publishes
a forecast from the radars of both countries on MSC GeoMet: every 6 minutes,
72 minutes ahead in 6-minute steps, 1 km, free to use with credit. Its map
service sends any of those pictures straight to the browser, as DWD's does.
Only the times on offer and the rain at the event are asked for here, a few
small answers per event and only while somebody looks at its radar page.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.dwd.client import get_session

logger = logging.getLogger(__name__)

URL = "https://geo.weather.gc.ca/geomet"
#: The pictures (reflectivity, as NOAA's) and the numbers (mm/h).
LAYER, RATE_LAYER = "Radar_1km_dBZ-Extrapolation", "Radar_1km_RainPrecipRate-Extrapolation"
ATTRIBUTION = "Data Source: Environment and Climate Change Canada"

#: The buttons' step: the smallest that is on the 6-minute times and not a crowd.
STEP = 12
TTL = 360
RETRY = 60
TIMEOUT = 15
MAX_PLACES = 32
#: ECCC writes "undetected" as 0.04 mm/h.
DRY = 0.05

_TIMES = re.compile(r'<Dimension name="time"[^>]*>([^/<]+)/([^/<]+)/PT6M<')


def offered() -> Dict[str, str]:
    """What the map needs to ask for a picture itself."""
    return {"url": URL, "layer": LAYER, "attribution": ATTRIBUTION}


def parse_times(xml: str) -> Tuple[datetime, datetime]:
    found = _TIMES.search(xml)
    if not found:
        raise ValueError("GeoMet names no times for the radar forecast")
    first, last = (datetime.fromisoformat(t.replace("Z", "+00:00")) for t in found.groups())
    return first, last


def steps(first: datetime, last: datetime) -> List[datetime]:
    """The times on offer, every twelve minutes of the clock."""
    at = first.replace(minute=first.minute - first.minute % STEP, second=0, microsecond=0)
    out = []
    while at <= last:
        if at >= first:
            out.append(at)
        at += timedelta(minutes=STEP)
    return out


def iso(at: datetime) -> str:
    return at.strftime("%Y-%m-%dT%H:%M:%SZ")


def _rate(lat: float, lon: float, at: datetime) -> Optional[float]:
    d = 0.01
    response = get_session().get(URL, params={
        "service": "WMS", "version": "1.1.1", "request": "GetFeatureInfo", "styles": "",
        "layers": RATE_LAYER, "query_layers": RATE_LAYER, "srs": "EPSG:4326",
        "bbox": f"{lon - d:.4f},{lat - d:.4f},{lon + d:.4f},{lat + d:.4f}",
        "width": 3, "height": 3, "x": 1, "y": 1, "info_format": "application/json", "time": iso(at),
    }, timeout=TIMEOUT)
    response.raise_for_status()
    features = response.json().get("features") or []
    value = features[0]["properties"].get("value") if features else None
    if not isinstance(value, (int, float)) or value < 0:
        return None
    return 0.0 if value < DRY else float(value)


def _fetch(lat: float, lon: float) -> List[Tuple[datetime, Optional[float]]]:
    response = get_session().get(URL, params={
        "service": "WMS", "version": "1.3.0", "request": "GetCapabilities", "layer": LAYER,
    }, timeout=TIMEOUT)
    response.raise_for_status()
    times = steps(*parse_times(response.text))
    if not times:
        raise ValueError("GeoMet's radar forecast is empty")
    return [(at, _rate(lat, lon, at)) for at in times]


class _Place:
    __slots__ = ("frames", "got", "next", "busy")

    def __init__(self) -> None:
        self.frames: List[Tuple[datetime, Optional[float]]] = []
        self.got = self.next = float("-inf")
        self.busy = False


_places: "OrderedDict[str, _Place]" = OrderedDict()
_lock = threading.Lock()


def reset() -> None:
    with _lock:
        _places.clear()


def _refresh(place: _Place, lat: float, lon: float) -> None:
    wait = RETRY
    try:
        frames = _fetch(lat, lon)
        with _lock:
            place.frames, place.got = frames, time.monotonic()
        wait = TTL
    except Exception as exc:  # noqa: BLE001 -- the map keeps NOAA's radar, without a row
        logger.warning("North American radar forecast unavailable: %s", exc)
    finally:
        with _lock:
            place.busy, place.next = False, time.monotonic() + wait


def at_point(lat: float, lon: float, now: Optional[datetime] = None) -> Dict[str, Any]:
    """The buttons for an event, at once; see app/dwd/raincast.at_point."""
    now = now or datetime.now(timezone.utc)
    key = f"{lat:.3f},{lon:.3f}"
    with _lock:
        place = _places.setdefault(key, _Place())
        _places.move_to_end(key)
        while len(_places) > MAX_PLACES:
            _places.popitem(last=False)
        due = not place.busy and time.monotonic() >= place.next
        if due:
            place.busy = True
        held, pending = list(place.frames), place.busy
    if due:
        threading.Thread(target=_refresh, args=(place, lat, lon), daemon=True, name="geomet").start()

    def frame(at: datetime, rate: Optional[float]) -> Dict[str, Any]:
        return {"t": int(at.timestamp()), "mm": None if rate is None else round(rate / 6, 3)}

    later = [{**frame(at, rate), "time": iso(at)} for at, rate in held if at > now]
    if not later:
        return {"state": "", "frames": [], "pending": pending}
    # The first button is NOAA's radar itself; its rain is the last time gone by.
    passed = [rate for at, rate in held if at <= now]
    return {"state": "moving", "frames": [frame(now, passed[-1] if passed else None), *later], "pending": pending}
