"""The crystal ball for the widget (2026-11-29): a place and a range of days
that are not an event of the catalogue.

``outlook.compute`` reads an event: its place, its time zone and its days.
``Span`` is the smallest thing shaped like one, so a widget for any place in
Europe and any dates gets the same outlook as an event page: past years at
the place (ERA5), tilted by ECMWF's extended range (EC46) or seasonal system
(SEAS5), one look per week.

Nothing of this is fetched in advance for a place only a widget asks about.
The first ask starts the fetch in the background (a few kB from ECMWF via
Open-Meteo, and the place's ERA5 window, a few hundred kB, once) and says
"preparing"; a later ask finds it. New places share a small daily budget, so
a stream of made-up coordinates cannot make this server a downloader.

Only for Europe: ECMWF's extended range is verified best there, and the
site's long range was built for it.
"""

from __future__ import annotations

import logging
import threading
from datetime import date, datetime, time, timedelta
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from app.config import settings
from app.ratelimit import SlidingWindowLimiter

logger = logging.getLogger(__name__)

#: Europe, roughly: Iceland to the Urals' foot, Svalbard's south to Crete.
EUROPE = {"lat": (34.0, 72.0), "lon": (-25.0, 45.0)}
#: New places a day whose ECMWF and ERA5 data a widget may start fetching.
NEW_PLACES_PER_DAY = 24
#: The daytime hours a widget's whole days are scored over (as an event's).
DAY_FROM, DAY_TO = 7, 23

_budget = SlidingWindowLimiter(limit=NEW_PLACES_PER_DAY, window=24 * 3600)
_running: Dict[str, threading.Thread] = {}
_lock = threading.Lock()


def in_europe(latitude: float, longitude: float) -> bool:
    return EUROPE["lat"][0] <= latitude <= EUROPE["lat"][1] and EUROPE["lon"][0] <= longitude <= EUROPE["lon"][1]


class Span:
    """A widget's range at a place, shaped like an event for the outlook."""

    def __init__(self, latitude: float, longitude: float, timezone: str, start: datetime, end: datetime) -> None:
        self.latitude = round(latitude, 3)
        self.longitude = round(longitude, 3)
        self.timezone = timezone
        self.tz = ZoneInfo(timezone)
        self.start = start
        self.end = end
        self.slug = f"widget:{self.latitude:.3f},{self.longitude:.3f}"

    def local_dates(self) -> List[date]:
        first = self.start.astimezone(self.tz).date()
        last = (self.end - timedelta(seconds=1)).astimezone(self.tz).date()
        out, day = [], first
        while day <= last:
            out.append(day)
            day += timedelta(days=1)
        return out

    def days(self) -> List[Dict[str, Any]]:
        return [{"date": d, "role": "day", "number": i + 1} for i, d in enumerate(self.local_dates())]

    def core_hours(self, day: date):
        lo = datetime.combine(day, time(DAY_FROM), tzinfo=self.tz)
        hi = datetime.combine(day, time(0), tzinfo=self.tz) + timedelta(hours=DAY_TO)
        lo, hi = max(lo, self.start), min(hi, self.end)
        if hi <= lo:  # an evening range: its own hours
            lo, hi = max(self.start, datetime.combine(day, time(0), tzinfo=self.tz)), min(
                self.end, datetime.combine(day, time(0), tzinfo=self.tz) + timedelta(days=1)
            )
        return lo, hi


def _missing(span: Span) -> List[str]:
    from app.longrange import climate as clim  # noqa: PLC0415
    from app.longrange import state  # noqa: PLC0415

    key = state.place_key(span.latitude, span.longitude)
    out = []
    for kind in ("ec46", "seas5"):
        age = state.age_hours(kind, key)
        if age is None or age >= settings.longrange.refresh_hours:
            out.append(kind)
    if clim.find(clim.Window.around(span.latitude, span.longitude, span.timezone, span.local_dates())) is None:
        out.append("climate")
    return out


def _fetch(span: Span, kinds: List[str]) -> None:
    from app.longrange import climate as clim  # noqa: PLC0415
    from app.longrange import sources, state  # noqa: PLC0415

    key = state.place_key(span.latitude, span.longitude)
    try:
        if "ec46" in kinds:
            state.put("ec46", key, sources.ec46_weekly(span.latitude, span.longitude, span.timezone))
        if "seas5" in kinds:
            state.put("seas5", key, sources.seas5_monthly(span.latitude, span.longitude, span.timezone))
        if "climate" in kinds:
            clim.fetch(clim.Window.around(span.latitude, span.longitude, span.timezone, span.local_dates()))
    except Exception as exc:  # noqa: BLE001 - the widget says "preparing" and tries again later
        logger.warning("Widget long range for %s failed: %s", key, exc)
    finally:
        with _lock:
            _running.pop(key, None)


def prepare(span: Span) -> bool:
    """True when everything the outlook needs is there; else start fetching
    it (budget allowing) and return False."""
    kinds = _missing(span)
    if not kinds:
        return True
    from app.longrange import state  # noqa: PLC0415

    key = state.place_key(span.latitude, span.longitude)
    # Data that is only stale (an EC46 run old) still answers while it is
    # refreshed; only a place with nothing yet waits.
    usable = "climate" not in kinds and all(state.get(k, key) is not None for k in ("ec46", "seas5"))
    if state._low_spec():
        # Low spec mode (app/switches.py): what is stored, nothing new.
        return usable
    with _lock:
        if key in _running:
            return usable
        allowed, _remaining, _retry = _budget.check("all")
        if not allowed:
            logger.info("Widget long range budget spent; %s waits", key)
            return usable
        thread = threading.Thread(target=_fetch, args=(span, kinds), name=f"lr-widget-{key}", daemon=True)
        _running[key] = thread
        thread.start()
    return usable


def outlook(span: Span, profile: Any, lang: str = "en") -> Dict[str, Any]:
    """The crystal ball for the span, in the shape ``longrange.status`` gives
    an event: ``available``, ``preparing``, ``tier``, and when available the
    ``weeks``, ``climate`` and ``credits``."""
    from app import longrange  # noqa: PLC0415
    from app.longrange import outlook as lr_outlook  # noqa: PLC0415

    days = longrange.page_days(span)
    out: Dict[str, Any] = {"available": False, "preparing": False, "tier": longrange.tier(span), "dates": [d["date"] for d in days]}
    if not settings.longrange.enabled or not days:
        return out
    if not prepare(span):
        from app.longrange import state  # noqa: PLC0415

        if state._low_spec():
            out["low_spec"] = True  # nothing is coming: no "preparing" that never ends
        else:
            out["preparing"] = True
        return out
    try:
        result = lr_outlook.compute(span, days, profile, lang)
    except Exception:  # noqa: BLE001
        logger.exception("Widget long range for %s failed", span.slug)
        return out
    if result is None:
        from app.longrange import state  # noqa: PLC0415

        if state._low_spec():
            out["low_spec"] = True
        else:
            out["preparing"] = True
        return out
    out.update(result)
    out["available"] = bool(result["weeks"])
    return out
