"""The next two hours of rain at an event, from DWD's radar forecast (RV).

The radar map needs nothing from here: DWD's map service draws any time of the
RV product, forecast included, and the browser asks it directly. This is the
row of numbers under the map: mm per 5 minutes at one point, two hours ahead,
which the same map service answers in one request of about 5 kB.

That answer takes DWD 4 to 13 seconds (measured 2026-12-27: it opens one grid
per time), too slow and too costly to have every visitor ask. So the server
asks, only while somebody looks at a radar page, once per event and 5-minute
product, and holds nothing but those 25 numbers until the next one.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from app.config import settings
from app.dwd.client import get_session

logger = logging.getLogger(__name__)

#: How far ahead RV reaches, and its step.
MINUTES = 120
STEP = 5
#: A product is out about 4 minutes after its time; the forecast's last times
#: are asked for only when they surely exist.
LATE = 10
#: Seconds one answer is kept: one product.
TTL = 300
#: DWD's answer may take long; the page shows its buttons meanwhile.
TIMEOUT = 40
#: mm in 5 minutes no cloud has rained: a hole in the radar.
NOT_RAIN = 100.0

#: After a failure DWD is left alone this long.
RETRY = 60
#: Numbers older than this are not shown: the forecast has moved on.
MAX_AGE = 1200
MAX_PLACES = 64


def _iso(at: datetime) -> str:
    return at.strftime("%Y-%m-%dT%H:%M:00.000Z")


def params(lat: float, lon: float, now: datetime) -> Dict[str, str]:
    """GetFeatureInfo for one point and every 5 minutes from just before now."""
    start = now.replace(minute=now.minute - now.minute % STEP, second=0, microsecond=0)
    end = start + timedelta(minutes=MINUTES - LATE)
    d = 0.01
    return {
        "service": "WMS", "version": "1.1.1", "request": "GetFeatureInfo", "styles": "",
        "layers": settings.dwd.radar_layer, "query_layers": settings.dwd.radar_layer,
        "srs": "EPSG:4326", "bbox": f"{lon - d:.4f},{lat - d:.4f},{lon + d:.4f},{lat + d:.4f}",
        "width": "3", "height": "3", "x": "1", "y": "1",
        "info_format": "application/json", "feature_count": "60",
        "time": f"{_iso(start - timedelta(minutes=STEP))}/{_iso(end)}",
    }


def parse(body: Dict[str, Any]) -> List[List[Optional[float]]]:
    """[[unix time, mm in the 5 minutes before it], ...] in order; None where
    the radar has no value. DWD stores a dry cell as -0.001."""
    out = []
    for feature in body.get("features") or []:
        p = feature.get("properties") or {}
        value = next((v for k, v in p.items() if k.startswith("RV")), None)
        if "TIME" not in p:
            continue
        at = datetime.fromisoformat(p["TIME"].replace("Z", "+00:00")).astimezone(timezone.utc)
        known = isinstance(value, (int, float)) and value < NOT_RAIN
        out.append([int(at.timestamp()), round(max(0.0, value), 3) if known else None])
    return sorted(out, key=lambda pair: pair[0])


def _fetch(lat: float, lon: float) -> List[List[Optional[float]]]:
    from app.dwd.radar import WMS_URL  # noqa: PLC0415 -- radar imports this module

    response = get_session().get(WMS_URL, params=params(lat, lon, datetime.now(timezone.utc)), timeout=TIMEOUT)
    response.raise_for_status()
    values = parse(response.json())
    if not values:
        raise ValueError("DWD's radar forecast came back empty")
    return values


class _Place:
    """What is known for one event: the numbers, when they came, when they
    were last asked for, and whether an answer is on its way."""

    __slots__ = ("values", "got", "asked", "busy")

    def __init__(self) -> None:
        self.values: Optional[List[List[Optional[float]]]] = None
        self.got = self.asked = float("-inf")
        self.busy = False


_places: "OrderedDict[str, _Place]" = OrderedDict()
_lock = threading.Lock()


def _refresh(place: _Place, lat: float, lon: float) -> None:
    try:
        values = _fetch(lat, lon)
        with _lock:
            place.values, place.got = values, time.monotonic()
    except Exception as exc:  # noqa: BLE001 -- the row stays without its bars
        logger.warning("DWD radar forecast unavailable: %s", exc)
    finally:
        with _lock:
            place.busy = False


def at_point(lat: float, lon: float) -> Dict[str, Any]:
    """What is held for a place, at once. When it is due, DWD is asked in the
    background and ``pending`` tells the page to look again in a moment: were
    the readers to wait here, a crowd could hold every thread the site has."""
    key = f"{lat:.3f},{lon:.3f}"
    now = time.monotonic()
    with _lock:
        place = _places.setdefault(key, _Place())
        _places.move_to_end(key)
        while len(_places) > MAX_PLACES:
            _places.popitem(last=False)
        due = not place.busy and now - place.got >= TTL and now - place.asked >= RETRY
        if due:
            place.busy, place.asked = True, now
        values = place.values if now - place.got < MAX_AGE else None
        pending = place.busy
    if due:
        threading.Thread(target=_refresh, args=(place, lat, lon), daemon=True, name="raincast").start()
    return {"step_minutes": STEP, "unit": "mm", "values": values or [], "pending": pending}
