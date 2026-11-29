"""The native DWD ICON families: ``dwd_icon`` and ``dwd_icon_ensemble``.

Pages never download model fields. The worker (``app/worker.py``) does, on the
model's schedule, and leaves the nearest grid cell of every event in the store
(``app/store.py``); this module only reads that back.

While the store has nothing for a place -- an event added since the last run,
a fresh install, native fetching switched off, or a run so old the worker has
clearly stopped -- the model's ``fallback`` (Open-Meteo, the same model) answers,
and the result says ``via: openmeteo`` with the reason, so the page can tell.

Settings, ``providers.dwd_icon`` in config.json::

    "dwd_icon": {
      "enabled": false,         # fetch natively at all (off: Open-Meteo)
      "every_h": 6,             # take a new run at most this often
      "every_h_by_model": {"icon_d2": 3},
      "max_mb_per_day": 6000,   # download budget across all models
      "include_samples": false, # fetch for "sample": true events too
      "poll_minutes": 10,       # how often the worker looks for new runs
      "stale_after_h": 18       # older than this after its run time: fall back
    }
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Tuple

from app import store
from app.config import settings
from app.models import WeatherPoint
from app.providers import openmeteo
from app.providers.catalogue import Model

logger = logging.getLogger(__name__)

DEFAULTS: Dict[str, Any] = {
    # Off by default: a native run is hundreds of MB (whole fields), where
    # Open-Meteo answers the same model's same grid cell in a few kB. For an
    # instance with the bandwidth to spare, and a reason to.
    "enabled": False,
    "every_h": 6,
    "every_h_by_model": {},
    "max_mb_per_day": 6000,
    "include_samples": False,
    "poll_minutes": 10,
    "stale_after_h": 18,
}

#: Fields of a stored deterministic series, by their name on WeatherPoint.
FIELDS = (
    "temperature", "dewpoint", "humidity", "wind_speed", "wind_direction", "wind_gust",
    "cloud_cover", "precipitation", "solar_radiation", "weather_code",
)


class NativeUnavailable(RuntimeError):
    pass


def options() -> Dict[str, Any]:
    raw = settings.providers.get("dwd_icon") or {}
    merged = {**DEFAULTS, **{k: v for k, v in raw.items() if k in DEFAULTS}}
    merged["every_h"] = max(1, int(merged["every_h"]))
    return merged


def every_h(model_id: str) -> int:
    opts = options()
    return max(1, int((opts.get("every_h_by_model") or {}).get(model_id, opts["every_h"])))


def _window(hours: int):
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    return now - timedelta(hours=36), now + timedelta(hours=hours)


def _stored(model: Model, place: Any):
    """The newest stored run for the place, or (None, reason)."""
    if not options()["enabled"]:
        return None, "native fetching is off"
    found = store.latest(model.id, store.place_key(place.latitude, place.longitude))
    if found is None:
        return None, "not fetched yet"
    run, payload = found
    age = datetime.now(timezone.utc) - run
    if age > timedelta(hours=options()["stale_after_h"]) + timedelta(hours=every_h(model.id)):
        return None, f"newest native run is {age.total_seconds() / 3600:.0f} h old"
    return found, ""


def points(model: Model, payload: Dict[str, Any], hours: int) -> List[WeatherPoint]:
    """A stored deterministic series as WeatherPoints, within the window."""
    lo, hi = _window(hours)
    fields = payload.get("fields") or {}
    out = []
    for index, stamp in enumerate(payload.get("times") or []):
        at = datetime.fromtimestamp(stamp, timezone.utc)
        if not (lo <= at <= hi):
            continue
        values = {name: _at(fields.get(name), index) for name in FIELDS}
        if values["temperature"] is None:
            continue
        if values["weather_code"] is not None:
            values["weather_code"] = int(values["weather_code"])
        out.append(WeatherPoint(time=at, source=model.id, **values))
    return out


def _at(values, index):
    return values[index] if values and index < len(values) else None


def probability(payload: Dict[str, Any], hours: int, threshold: float) -> Dict[datetime, float]:
    """Hour -> share of members (%) with at least ``threshold`` mm in it. An
    hour fewer than half the members answer is left out."""
    lo, hi = _window(hours)
    members = payload.get("members") or []
    out: Dict[datetime, float] = {}
    for index, stamp in enumerate(payload.get("times") or []):
        at = datetime.fromtimestamp(stamp, timezone.utc)
        if not (lo <= at <= hi):
            continue
        values = [m[index] for m in members if index < len(m) and m[index] is not None]
        if not values or len(values) < len(members) / 2:
            continue
        wet = sum(1 for v in values if v >= threshold - 1e-6)
        out[at] = round(100.0 * wet / len(values), 1)
    return out


#: Earlier runs read to fill the elapsed hours before the newest run's start.
EARLIER_RUNS = 4


def merged_points(model: Model, place: Any, hours: int) -> List[WeatherPoint]:
    """The newest run, with the hours before it taken from earlier runs.

    A run begins at its own start, so on its own it would leave today's
    elapsed hours to the next model in the chain -- the chart's morning in
    another model's weather. Each hour comes from the newest stored run that
    covers it *after* its own start: step 0 of a run has no rain, radiation or
    gust of its own (those are over the hour before it); the run before has.
    """
    key = store.place_key(place.latitude, place.longitude)
    chosen: Dict[datetime, Tuple[datetime, WeatherPoint]] = {}
    for run, payload in store.recent(model.id, key, EARLIER_RUNS):  # newest first
        for point in points(model, payload, hours):
            held = chosen.get(point.time)
            if held is None:
                chosen[point.time] = (run, point)
            elif point.time == held[0] and point.time > run:
                chosen[point.time] = (run, point)  # replaces a step 0
    return [chosen[at][1] for at in sorted(chosen)]


def fetch(model: Model, place: Any, hours: int) -> Dict[str, Any]:
    found, reason = _stored(model, place)
    if found is not None:
        run, payload = found
        series = merged_points(model, place, hours)
        if series:
            return {
                "points": series,
                "issued": run,
                "run_confirmed": True,
                "via": "dwd",
                "attribution": model.attribution,
                "grid": payload.get("cell"),
            }
        reason = "stored run has no hours in the window"
    return _fallback(model, place, hours, reason)


def fetch_probability(model: Model, place: Any, hours: int, threshold: float) -> Dict[str, Any]:
    found, reason = _stored(model, place)
    if found is not None:
        run, payload = found
        values = probability(payload, hours, threshold)
        if values:
            return {
                "probability": values,
                "issued": run,
                "run_confirmed": True,
                "members": len(payload.get("members") or []),
                "via": "dwd",
                "attribution": model.attribution,
            }
        reason = "stored run has no hours in the window"
    return _fallback(model, place, hours, reason, threshold)


def _fallback(model: Model, place: Any, hours: int, reason: str, threshold: float = None) -> Dict[str, Any]:
    if not model.fallback:
        raise NativeUnavailable(f"{model.name}: native data {reason}")
    if model.fallback == "openmeteo_ensemble":
        result = openmeteo.fetch_probability(model, place.latitude, place.longitude, hours, threshold)
    else:
        result = openmeteo.fetch(model, place.latitude, place.longitude, hours)
    return {
        **result,
        "via": "openmeteo",
        "fallback_reason": reason,
        "attribution": model.fallback_attribution,
    }
