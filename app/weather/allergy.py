"""Allergies: the reader's pollen in the score (2026-12-13).

Someone with hay fever has a bad day out when the birch is flying, whatever
the weather does. With an allergy chosen (``?allergy=birch,grasses`` on
/api/summary, travelling beside ``?suit=``), every hour gets one more part,
pollen, from the worst of the chosen species on that day:

    none (next to nothing in the air)   10
    low                                   8
    moderate                              5
    high                                  2
    very high                             1

Like heat and rain it caps the hour instead of joining the mean
(app/fsi.compute): a strong pollen day is not averaged away by a pleasant
breeze. The levels are the site's own pollen bands (app/dwd/pollen.thresholds,
with DWD's "high" edge), read off the day's mean, because daily means are what
those bands are drawn for.

Where the numbers come from, as for the pollen block (service._pollen_here):

* Germany: DWD's ICON-ART, daily means for the run day and five more. A
  species out of its season has nothing in the air, so it scores "none".
* Elsewhere in Europe: CAMS Europe via Open-Meteo, hourly for four days,
  averaged per day. The same call the pollen block already makes.
* Anywhere else there is no open pollen forecast: the score is the weather's
  alone, and the page says "no pollen data here". So is an hour past the
  pollen forecast's reach.

No allergy is the index exactly as it always was.
"""

from __future__ import annotations

import logging
import math
import re
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from app.config import settings
from app.dwd import pollen as dwd_pollen
from app.dwd.client import cache

logger = logging.getLogger(__name__)

#: Every species anyone can name, in the order the page lists them. DWD has
#: five of them, CAMS six; ``species_of`` says which the place has.
SPECIES: Tuple[str, ...] = ("hazel", "alder", "birch", "grasses", "mugwort", "olive", "ragweed")

#: What a day at each level is worth to someone allergic to it. Kept to five
#: round numbers on purpose: the bands are coarse, and so is this.
LEVEL_SCORES: Dict[str, float] = {"none": 10.0, "low": 8.0, "moderate": 5.0, "high": 2.0, "very_high": 1.0}

#: The per-place readings are cheap to cut out of files that are cached for
#: hours anyway (DWD 6 h, CAMS 3 h); half an hour keeps them close to those.
TTL = 1800


def parse(text: Optional[str]) -> Tuple[str, ...]:
    """``"birch,grasses"`` -> ("birch", "grasses"), in the page's order.
    Empty or "none" is no allergy. An unknown name is a ValueError (a 422)."""
    words = [w for w in re.split(r"[,\s]+", (text or "").strip().lower()) if w]
    if not words or words == ["none"]:
        return ()
    unknown = [w for w in words if w not in SPECIES]
    if unknown:
        raise ValueError(f"Unknown allergy {unknown[0]!r}: one or more of {', '.join(SPECIES)}")
    return tuple(key for key in SPECIES if key in words)


def source_for(place: Any) -> Optional[str]:
    """"dwd", "cams" or None: whose pollen forecast covers the place, by the
    same rule as the pollen block (instance.pollen_source)."""
    if not settings.pollen.enabled:
        return None
    from app.cons import instance  # noqa: PLC0415
    from app.providers import cams  # noqa: PLC0415

    choice = instance.pollen_source()
    if choice == "off":
        return None
    lat, lon = place.latitude, place.longitude
    south, west, north, east = dwd_pollen.DOMAIN
    inside = south <= lat <= north and west <= lon <= east
    country = str(getattr(place, "country", "") or "").upper()
    if choice == "dwd" or (choice == "auto" and inside and country in ("", "DE")):
        return "dwd" if inside else None
    return "cams" if cams.covers(lat, lon) else None


def species_of(source: Optional[str]) -> List[str]:
    """The species a source forecasts, in the page's order."""
    from app.providers import cams  # noqa: PLC0415

    have = dwd_pollen.SPECIES if source == "dwd" else cams.SPECIES if source == "cams" else {}
    return [key for key in SPECIES if key in have]


def _dwd_days(lat: float, lon: float) -> Dict[str, Dict[str, float]]:
    """Daily means at the place, per UTC day and species in season."""
    days: Dict[str, Dict[str, float]] = {}
    for key in dwd_pollen.SPECIES:
        if not dwd_pollen.in_season(key):
            continue
        try:
            forecast = dwd_pollen.fetch(key)
            row = int(np.argmin(np.abs(forecast.lats - lat)))
            column = int(np.argmin(np.abs(forecast.lons - lon)))
            for step, when in enumerate(forecast.times):
                value = float(forecast.grid(step)[row, column])
                if math.isfinite(value):
                    days.setdefault(when.date().isoformat(), {})[key] = value
        except Exception as exc:  # noqa: BLE001 - one species, not the whole allergy
            logger.warning("Allergy: DWD pollen for %s unavailable: %s", key, exc)
    return days


def _cams_days(lat: float, lon: float) -> Dict[str, Dict[str, float]]:
    """CAMS's hours averaged per UTC day and species."""
    from app.providers import cams  # noqa: PLC0415

    hourly = (cams._hourly(lat, lon) or {}).get("hourly") or {}
    times = hourly.get("time") or []
    days: Dict[str, Dict[str, float]] = {}
    for key, variable in cams.SPECIES.items():
        per_day: Dict[str, List[float]] = {}
        for when, value in zip(times, hourly.get(variable) or []):
            if isinstance(value, (int, float)) and math.isfinite(value):
                per_day.setdefault(str(when)[:10], []).append(float(value))
        for day, values in per_day.items():
            days.setdefault(day, {})[key] = sum(values) / len(values)
    return days


def daily(place: Any, source: str) -> Dict[str, Dict[str, float]]:
    """{"2026-05-10": {"birch": 61.2, ...}} at the place: one cached series
    per place and source, whatever combination of species is asked for."""
    lat, lon = place.latitude, place.longitude
    build = (lambda: _dwd_days(lat, lon)) if source == "dwd" else (lambda: _cams_days(lat, lon))
    return cache.get_or_fetch(f"allergy:{source}:{lat:.2f},{lon:.2f}", TTL, build)


def day_load(
    days: Dict[str, Dict[str, float]], source: Optional[str], chosen: Tuple[str, ...], day: date
) -> Optional[Dict[str, Any]]:
    """The worst of the chosen species on one day, as fsi.compute takes it:
    ``{"species", "level", "value", "score"}``. None when nothing is known
    about any of them that day (no data here, or past the forecast)."""
    have = species_of(source)
    values = days.get(day.isoformat()) or {}
    known = False
    worst: Optional[Tuple[Tuple[int, float], str, int, float]] = None
    for key in chosen:
        if key not in have:
            continue
        if source == "dwd" and not dwd_pollen.in_season(key, day):
            known = True  # DWD publishes no season it has no pollen for
            continue
        value = values.get(key)
        if value is None:
            continue
        known = True
        if value < dwd_pollen.draw_floor(key):
            continue
        index = min(dwd_pollen.level_index(key, value), len(dwd_pollen.LEVELS) - 1)
        rank = (index, value / dwd_pollen.thresholds(key)[1])
        if worst is None or rank > worst[0]:
            worst = (rank, key, index, value)
    if not known:
        return None
    if worst is None:
        return {"species": None, "level": "none", "value": 0.0, "score": LEVEL_SCORES["none"]}
    _rank, key, index, value = worst
    level = dwd_pollen.LEVELS[index][0]
    return {"species": key, "level": level, "value": round(value, 1), "score": LEVEL_SCORES[level]}


class Loads:
    """The chosen allergy at one place: an hour's pollen, for fsi.compute."""

    def __init__(self, place: Any, chosen: Tuple[str, ...]):
        self.chosen = tuple(chosen)
        self.source = source_for(place) if self.chosen else None
        self.days: Dict[str, Dict[str, float]] = {}
        self.used = False  # whether any hour was scored with pollen
        self._memo: Dict[date, Optional[Dict[str, Any]]] = {}
        if self.source:
            try:
                self.days = daily(place, self.source)
            except Exception as exc:  # noqa: BLE001 - the weather still scores
                logger.warning("Allergy: pollen at %s unavailable: %s", getattr(place, "name", "?"), exc)

    def at(self, when: datetime) -> Optional[Dict[str, Any]]:
        if not self.source:
            return None
        day = when.astimezone(timezone.utc).date()
        if day not in self._memo:
            self._memo[day] = day_load(self.days, self.source, self.chosen, day)
        load = self._memo[day]
        if load is not None:
            self.used = True
        return load


def describe(place: Any, chosen: Tuple[str, ...], loads: Optional[Loads] = None) -> Dict[str, Any]:
    """The ``allergy`` block of an event page: what the reader chose, which
    species the place has a forecast for (the menu's checkboxes), whose
    forecast that is, and whether the scores took it in."""
    source = loads.source if loads is not None else source_for(place)
    return {
        "chosen": list(chosen),
        "species": species_of(source),
        "source": source,
        "applied": bool(loads is not None and loads.used),
        "levels": dict(LEVEL_SCORES),
    }
