"""The climate view: what an event's days were like, are like, and are
heading for. The orange part of the site (/climate), beside the violet
crystal ball.

Why it exists (the user, 2026-11-28): beyond a month nobody can forecast a
con's weather, and the site says so with a crystal ball, a gag that stays.
But what *can* be said that far ahead is not guesswork, it is climate, and
the climate of every con on the site is moving: warmer air holds about 7 %
more water per degree (Clausius-Clapeyron), so muggy hours, heat stress in
suit and the heaviest downpours all grow faster than the average temperature
suggests. This package puts that into the site's own number, the
Fursuitability Index, for each event's place and time of year.

Three periods, each scored exactly as a forecast hour is (``fsi.compute``,
the visitor's suit), over the event's days and a week either side:

* **then** -- ERA5 as it was measured, ``climate.then_years`` (1961-1980).
* **now** -- ERA5, the long-range outlook's base years (the last 20).
* **soon** -- the same hours of "now", moved the way seven CMCC/EC-Earth/MPI/
  ... CMIP6 HighResMIP models (via Open-Meteo, 1950-2050) move this place and
  season from "now" to ``climate.future_years`` (2036-2050). The delta
  method: the models' own biases cancel, only their change is used.

  * Daytime temperature by quantile: a hot day warms by what the models'
    hot days warm by, a cool day by what their cool days warm by. That is
    how hot extremes can rise faster than the mean.
  * Night temperature by the change of the daily minimum; the hours between
    are blended along the day.
  * Dew point by the models' own change, so the humidity follows them.
  * Rain: every wet hour heavier by 7 % per degree of warming (the
    Clausius-Clapeyron rate, which hourly extremes reach or exceed); how
    often it rains is left alone, because the models do not agree on it
    here. Their verdict on rainy days is reported beside, not applied.

  The centre is the models' median change, the range the coolest and the
  warmest model.

What is fetched (``data.py``) is fetched once per place and kept; nothing
here is fetched by a page. ``status`` is the one entry point the pages use.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from app.config import settings

logger = logging.getLogger(__name__)


def places(now: Any = None) -> List[Any]:
    """The events the climate view covers: every one still to come with
    real dates. Test entries counted from today ("+0") move every day and
    have no season of their own; events listed from another instance are
    that instance's to show."""
    from app.cons import events  # noqa: PLC0415 - events imports a lot

    relative = set()
    for raw in events.raw_entries():
        start = str(raw.get("start") or "")
        if events.RELATIVE.match(start.strip()):
            relative.add(str(raw.get("slug") or "").lower())
    return [e for e in events.listed(now) if not e.remote and e.slug not in relative]


def status(event: Any, profile: Any = None, lang: str = "en") -> Dict[str, Any]:
    """What /climate shows for one event: ``available`` with the periods, or
    ``preparing`` while its data is still being fetched."""
    out: Dict[str, Any] = {"slug": event.slug, "available": False, "preparing": False}
    if not settings.climate.enabled:
        out["disabled"] = True
        return out
    from app.cons import profiles  # noqa: PLC0415
    from app.climate import projection  # noqa: PLC0415

    try:
        result = projection.compute(event, profile or profiles.default(), lang)
    except Exception:  # noqa: BLE001 - one place's trouble must not take the page down
        logger.exception("Climate for %s failed", event.slug)
        return out
    if result is None:
        from app.longrange import state  # noqa: PLC0415

        if state._low_spec():
            # Low spec mode (app/switches.py): nothing for this place is
            # coming, so the page says the view is off, not "preparing".
            out["disabled"] = True
            out["low_spec"] = True
        else:
            out["preparing"] = True
        return out
    out.update(result)
    out["available"] = True
    return out
