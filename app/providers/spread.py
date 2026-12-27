"""How far the weather models agree on the temperature (2026-12-23).

The forecast on an event's page is one chain of models (chain.py). This asks
several weather services for the same place and says between which
temperatures they lie: "high 5 to 8°" beside a day's high, a band round the
line on the meteogram. The owner's choice: the spread between models, which
anyone understands, not an ensemble's.

* **One request for all of them** (``models=a,b,c``), temperature only, about
  2 kB, kept three hours per place. Visitors never cause one.
* **At the venue's own height.** The chain reads raw grid cells, but here they
  would compare mountains, not forecasts: for Innsbruck the raw cells lie 10°
  apart, brought to one height 4°. So Open-Meteo's height correction stays on.
* **Far out the models run out.** ICON ends after 7.5 days, ARPEGE after four:
  from about day 8 two or three are left, and two that happen to agree look
  like certainty. A day with fewer than ``ENOUGH`` models also takes the middle
  80 % of ECMWF's ensemble; without that and with fewer than ``FEWEST`` models
  it gets no range at all.

A range is what the models say, not a probability, and changes no score. The
forecast's own value is always inside it. Whatever fails here costs the range
and nothing else.
"""

from __future__ import annotations

import logging
import math
import time
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

from app.dwd.client import TTLCache
from app.providers import openmeteo

logger = logging.getLogger(__name__)

HOUR = timedelta(hours=1)

#: One model per weather service, so none is counted twice: Open-Meteo's name
#: for the service's finest model at the place and its global one after it, and
#: the catalogue entry that says whom to credit.
MODELS: Tuple[Tuple[str, str], ...] = (
    ("icon_seamless", "icon_global"),
    ("ecmwf_ifs", "ecmwf_ifs"),
    ("gfs_seamless", "gfs"),
    ("ukmo_seamless", "ukmo_global"),
    ("meteofrance_seamless", "arpege_world"),
    ("gem_seamless", "gem_global"),
)
#: The ensemble that stands in where the models run out.
ENSEMBLE = ("ecmwf_ifs025", "ecmwf_ens")

ENOUGH = 4
FEWEST = 3
#: The ensemble's share left out at each end.
TAIL = 0.10

TTL_MODELS = 3 * 3600
TTL_ENSEMBLE = 12 * 3600
#: Nothing older than this is shown, when Open-Meteo cannot be reached.
STALE_S = 24 * 3600
#: After a failure the page does not wait for the next one straight away.
PAUSE_S = 600

_cache = TTLCache(max_entries=64)
_failed: Dict[str, float] = {}

Series = Dict[datetime, float]


def enabled() -> bool:
    """On, unless ``providers.openmeteo.model_spread`` is false."""
    return bool(openmeteo._options().get("model_spread", True))


def reset() -> None:
    """Forget every answer (tests)."""
    global _cache
    _cache = TTLCache(max_entries=64)
    _failed.clear()


# ------------------------------------------------------------------ fetching


def _series(payload: Dict[str, Any]) -> Dict[str, Series]:
    """Each ``temperature_2m...`` column of an answer, its empty hours out."""
    hourly = payload.get("hourly") or {}
    times = [openmeteo._stamp(raw) for raw in hourly.get("time") or []]
    out: Dict[str, Series] = {}
    for name, values in hourly.items():
        if not name.startswith("temperature_2m") or not isinstance(values, list):
            continue
        out[name] = {
            at: float(value)
            for at, value in zip(times, values)
            if at is not None and isinstance(value, (int, float)) and math.isfinite(value)
        }
    return {name: series for name, series in out.items() if series}


def _ask(kind: str, latitude: float, longitude: float, days: int) -> Dict[str, Series]:
    """The answer for a place, from the cache while it is fresh; {} when there
    is none. ``kind``: "models" or "ensemble"."""
    key = f"spread:{kind}:{latitude:.3f}:{longitude:.3f}:{days}"

    def _fetch() -> Tuple[float, Dict[str, Series]]:
        if time.monotonic() - _failed.get(key, -math.inf) < PAUSE_S:
            # A plain LookupError: only the failure itself is logged as an
            # error, not every page opened in the ten minutes after it.
            raise LookupError("asked a moment ago, without an answer")
        params = {
            "latitude": round(latitude, 4),
            "longitude": round(longitude, 4),
            "hourly": "temperature_2m",
            "timeformat": "unixtime",
            "timezone": "GMT",
            "past_days": 1,
            "forecast_days": days,
        }
        options = openmeteo._options()
        if kind == "models":
            params["models"] = ",".join(name for name, _ in MODELS)
            url = options.get("forecast_url", "https://api.open-meteo.com/v1/forecast")
        else:
            params["models"] = ENSEMBLE[0]
            url = options.get("ensemble_url", "https://ensemble-api.open-meteo.com/v1/ensemble")
        try:
            found = _series(openmeteo._get(url, params))
            if not found:
                raise openmeteo.ProviderError("no temperatures in the answer")
        except Exception:
            _failed[key] = time.monotonic()
            raise
        _failed.pop(key, None)
        return time.time(), found

    try:
        at, found = _cache.get_or_fetch(key, TTL_MODELS if kind == "models" else TTL_ENSEMBLE, _fetch)
    except Exception as exc:  # noqa: BLE001 - the page stands without a range
        logger.info("No model spread (%s) at %.2f,%.2f: %s", kind, latitude, longitude, exc)
        return {}
    return found if time.time() - at < STALE_S else {}


# ------------------------------------------------------------------- working


def _hours_of(day: date, tz: Any) -> List[datetime]:
    """The day's hours at the venue, 23 or 25 of them when the clocks change."""
    at = datetime.combine(day, datetime.min.time(), tzinfo=tz).astimezone(timezone.utc)
    end = datetime.combine(day + timedelta(days=1), datetime.min.time(), tzinfo=tz).astimezone(timezone.utc)
    # The models' hours are full UTC hours; half an hour off does not matter.
    at = at.replace(minute=0)
    hours = []
    while at < end:
        hours.append(at)
        at += HOUR
    return hours


def _covering(found: Dict[str, Series], hours: Sequence[datetime]) -> Dict[str, Series]:
    """The series that have every one of the hours: a model that ends at noon
    says nothing about the day's high."""
    return {name: series for name, series in found.items() if all(at in series for at in hours)}


def _at(values: Sequence[float], share: float) -> float:
    ordered = sorted(values)
    place = share * (len(ordered) - 1)
    low = int(place)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (place - low)


def _span(models: Sequence[float], members: Sequence[float]) -> Tuple[float, float]:
    ends = list(models)
    if members:
        ends += [_at(members, TAIL), _at(members, 1 - TAIL)]
    return min(ends), max(ends)


def add(payload: Dict[str, Any], place: Any, now: Optional[datetime] = None) -> None:
    """Put the ranges into an event page's payload, in place:

    * a day still to come gets ``temp_spread``: ``{"high": [lo, hi], "low":
      [lo, hi], "models": n, "ensemble": bool}``;
    * every hour from this one on, today's too, gets ``temp_from`` and
      ``temp_to`` in ``fsi_series`` (2026-12-27, the owner);
    * ``credits`` gains the services asked.

    Today's high and low have no range: half of the day is over, and they are
    mostly settled."""
    if not enabled():
        return
    now = now or datetime.now(timezone.utc)
    tz = place.tz
    today = now.astimezone(tz).date()
    days = {
        day: entry
        for entry in payload.get("daily") or []
        if (day := date.fromisoformat(entry["date"])) > today
        and not entry.get("partial")
        and entry.get("temp_max") is not None
        and entry.get("temp_min") is not None
    }
    # The hours still to come, this one among them, in the venue's days.
    this_hour = now.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    by_day: Dict[date, List[Tuple[datetime, Dict[str, Any]]]] = {}
    for entry in payload.get("fsi_series") or []:
        at = datetime.fromisoformat(entry["time"]).astimezone(timezone.utc)
        hour = at.replace(minute=0)
        if hour >= this_hour and entry.get("temperature") is not None:
            by_day.setdefault(at.astimezone(tz).date(), []).append((hour, entry))
    if not days and not by_day:
        return
    # Always as far as the forecast goes: one answer per place, whoever asks.
    models = _ask("models", place.latitude, place.longitude, 12)
    if not models:
        return

    ensemble: Optional[Dict[str, Series]] = None
    used: set = set()

    def says(hours: Sequence[datetime]) -> Optional[Tuple[Dict[str, Series], Dict[str, Series]]]:
        """The models that have all of these hours, and the ensemble's members
        where they are too few. None when that is no range."""
        nonlocal ensemble
        full = _covering(models, hours)
        members: Dict[str, Series] = {}
        if len(full) < ENOUGH:
            if ensemble is None:
                ensemble = _ask("ensemble", place.latitude, place.longitude, 12)
            members = _covering(ensemble, hours)
            if not members and len(full) < FEWEST:
                return None
        used.update(name.replace("temperature_2m_", "", 1) for name in full)
        if members:
            used.add(ENSEMBLE[1])
        return full, members

    for day, entry in sorted(days.items()):
        hours = _hours_of(day, tz)
        found = says(hours)
        if not found:
            continue
        full, members = found
        spans = {}
        for key, pick, own in (("high", max, entry["temp_max"]), ("low", min, entry["temp_min"])):
            low, high = _span(
                [pick(series[at] for at in hours) for series in full.values()] + [own],
                [pick(series[at] for at in hours) for series in members.values()],
            )
            spans[key] = [round(low, 1), round(high, 1)]
        entry["temp_spread"] = {**spans, "models": len(full), "ensemble": bool(members)}

    # Day by day, so that the band is made of the same models all day long.
    for ahead in by_day.values():
        found = says([at for at, _ in ahead])
        if not found:
            continue
        full, members = found
        for at, hour in ahead:
            low, high = _span(
                [series[at] for series in full.values()] + [hour["temperature"]],
                [series[at] for series in members.values()],
            )
            hour["temp_from"], hour["temp_to"] = round(low, 1), round(high, 1)

    if used:
        _credit(payload, used)


def _credit(payload: Dict[str, Any], used: set) -> None:
    from app.providers import chain  # noqa: PLC0415 - the chain imports more than this needs

    ids = [entry for name, entry in MODELS if name in used]
    if ENSEMBLE[1] in used:
        ids.append(ENSEMBLE[1])
    known = list(payload.get("credits") or [])
    texts = {credit["text"] for credit in known}
    payload["credits"] = known + [c for c in chain._credits(ids) if c["text"] not in texts]
