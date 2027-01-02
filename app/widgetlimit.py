"""How many different places one reader may put in the widget in a day.

The widget has an address of its own (``/api/embed``), so the API's daily limit
does not hold it, and a program could read the widget in the API's place. A
widget for an event or for the venue has no limit. One for coordinates has this:
``PLACES_PER_DAY`` different squares of 0.01 degree for each caller and UTC day.
A place that was counted is free to load again, so a page with a widget never
meets it. The count is in memory; a restart starts the day again.

A caller is the anonymised address (``ratelimit.anonymised``), never the address
itself. An IPv6 caller counts by its /64 network: one subscriber holds all of it.
"""

from __future__ import annotations

import ipaddress
import threading
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional, Set

from fastapi import Request

from app import ratelimit
from app.weather import point

PLACES_PER_DAY = 20
#: Callers held at a time. When a crowd of addresses fills it, the oldest go first.
MAX_CALLERS = 10_000

_lock = threading.Lock()
_day: Optional[str] = None
_callers: Dict[str, Set[int]] = {}


def caller_of(request: Request) -> str:
    """The handle of the caller: its address, or its /64 network for IPv6."""
    key = ratelimit.client_key(request)
    try:
        address = ipaddress.ip_address(key)
    except ValueError:
        return ratelimit.anonymised(key)
    if address.version == 6:
        if address.ipv4_mapped:
            return ratelimit.anonymised(str(address.ipv4_mapped))
        key = str(ipaddress.ip_network(f"{address}/64", strict=False))
    return ratelimit.anonymised(key)


def admit(request: Request, latitude: float, longitude: float) -> Optional[int]:
    """None when the caller may load this place; else the seconds until the
    day starts again. A place already counted is always let through."""
    cell = point.cell_of(latitude, longitude)
    # One number for a square: 0.01 degree steps, so lat and lon fit in 5 digits each.
    square = round((cell[0] + 90) * 100) * 100_000 + round((cell[1] + 180) * 100)
    who = caller_of(request)
    now = datetime.now(timezone.utc)
    today = now.date().isoformat()
    global _day
    with _lock:
        if _day != today:
            _callers.clear()
            _day = today
        places = _callers.pop(who, None)
        if places is None:
            places = set()
        _callers[who] = places  # last used last, so the oldest is first
        while len(_callers) > MAX_CALLERS:
            _callers.pop(next(iter(_callers)))
        if square in places:
            return None
        if len(places) >= PLACES_PER_DAY:
            tomorrow = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
            return max(1, int((tomorrow - now).total_seconds()))
        places.add(square)
        return None


def reset() -> None:
    """Start every caller's day again (the tests)."""
    global _day
    with _lock:
        _callers.clear()
        _day = None
