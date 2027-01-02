"""The long-range outlook: what can honestly be said about an event's days
before the hourly forecast reaches them, from two weeks to months ahead.

An event's page has always opened ``events.access_days`` (14) days ahead with
"long range: coming soon" for the days beyond MOSMIX. This package fills them,
and the pages of events still further away, which until now said nothing
until two weeks before.

What it is made of (``sources.py``): ECMWF's extended range (EC46, 46 days)
and seasonal system (SEAS5, 7 months) through Open-Meteo, ECMWF's weather
regime chart, a station NAO index, and ERA5's past years at the place. How
they are put together: ``outlook.py``. What is fetched when: ``state.py``.

``status(event, days, profile, lang)`` is the one entry point the pages use;
it never fetches anything.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from app.config import settings

logger = logging.getLogger(__name__)

#: Days ahead the hourly forecast covers well enough not to need this.
REACH_DAYS = 9

#: Beyond these many days to its first day, an event's outlook is not called
#: a forecast at all: a "crystal ball" (climate, nudged), and past a month a
#: "super crystal ball" (hardly more than climate).
CRYSTAL_BALL_DAYS = 14
SUPER_CRYSTAL_BALL_DAYS = 30


def tier(event: Any, today: Any = None) -> str:
    """long_range, crystal_ball or super_crystal_ball, by how far away the
    event's first own day is."""
    from datetime import datetime  # noqa: PLC0415

    today = today or datetime.now(event.tz).date()
    lead = (event.local_dates()[0] - today).days
    if lead > SUPER_CRYSTAL_BALL_DAYS:
        return "super_crystal_ball"
    if lead > CRYSTAL_BALL_DAYS:
        return "crystal_ball"
    return "long_range"


def page_days(event: Any) -> List[Dict[str, Any]]:
    """An event's days as the pages list them (arrival, event days,
    departure), with the hours each is scored over."""
    out = []
    for day in event.days():
        lo, hi = event.core_hours(day["date"])
        out.append(
            {
                "date": day["date"].isoformat(),
                "role": day["role"],
                "number": day["number"],
                "from": lo.astimezone(event.tz).isoformat(),
                "to": hi.astimezone(event.tz).isoformat(),
            }
        )
    return out


def status(
    event: Any,
    days: List[Dict[str, Any]],
    profile: Any = None,
    lang: str = "en",
) -> Optional[Dict[str, Any]]:
    """What the page says about the days only a long-range outlook can cover.

    None when there are no such days. Otherwise which days they are, whether
    an outlook is ready (``available``) or still being fetched
    (``preparing``), how serious it is (``tier``), and when it is ready the
    outlook itself (``outlook.compute``: ``weeks``, ``context``, ``climate``,
    ``credits``).
    """
    if not days:
        return None
    from app.worldwarn import policy  # noqa: PLC0415

    if not policy.allows((getattr(event, "country", "") or ""), "longrange"):
        # A country whose law keeps forecasts to its own service: no crystal
        # ball for its events (2026-12-22).
        return None
    out: Dict[str, Any] = {
        "available": False,
        "preparing": False,
        "tier": tier(event),
        "dates": [d["date"] for d in days],
    }
    if not settings.longrange.enabled:
        return out
    from app.cons import profiles  # noqa: PLC0415
    from app.longrange import outlook  # noqa: PLC0415

    try:
        result = outlook.compute(event, days, profile or profiles.default(), lang)
    except Exception:  # noqa: BLE001 - an outlook problem must not take the page down
        logger.exception("Long-range outlook for %s failed", getattr(event, "slug", "?"))
        return out
    if result is None:
        from app.longrange import state  # noqa: PLC0415

        # In the admin's low spec mode nothing new is fetched (app/switches.py):
        # say so rather than "preparing" for good.
        if state._low_spec():
            out["low_spec"] = True
        else:
            out["preparing"] = True
        return out
    out.update(result)
    out["available"] = bool(result["weeks"])
    return out
