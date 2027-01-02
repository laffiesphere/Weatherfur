"""The Open-Meteo family: ICON, ECMWF and their ensembles through one API.

What Open-Meteo serves is model output, not MOS, but it is processed on the way.
By default it picks a grid cell "on land with similar elevation" (from a 90 m
terrain model, possibly kilometres away), corrects for the difference in height,
blends models (`best_match`) and interpolates coarser output steps to hourly.
This adapter turns off what can be turned off:

* one model per request (``models=<upstream>``), never ``best_match``;
* ``cell_selection=nearest``: the nearest grid cell, whatever it is;
* ``elevation=nan``: no downscaling, the cell's own model elevation.

What remains Open-Meteo's is the hourly interpolation of 3- and 6-hourly steps
and the stitching of elapsed hours from earlier runs. The interpolated hours
are reported (``interpolated``: from the catalogue's ``steps`` and the run's
start), so the chain can prefer a model with real output for them. Which run a
forecast comes from is read from Open-Meteo's model metadata; for the DWD
models that is the ``*_native`` dataset (the older ids stopped updating on
2026-10-06). Metadata that cannot be right -- its data ends before now --
reports the run as not confirmed.

Free use is for non-commercial sites -- a volunteer site with a tip jar is named
as one in their terms -- up to 10,000 calls a day. Self-hosting Open-Meteo or a
paid key only changes the URLs and ``api_key`` in ``providers.openmeteo``.
"""

from __future__ import annotations

import contextlib
import contextvars
import logging
import math
import threading
import time
from collections import deque
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import requests

from app.weather import outages
from app.config import settings
from app.dwd.client import TTLCache, cache, get_session
from app.weather.meteo import relative_humidity
from app.models import WeatherPoint
from app.providers.catalogue import Model

logger = logging.getLogger(__name__)

#: Open-Meteo hourly variable -> (WeatherPoint field, converter).
HOURLY = {
    "temperature_2m": ("temperature", float),
    "dew_point_2m": ("dewpoint", float),
    "relative_humidity_2m": ("humidity", float),
    "wind_speed_10m": ("wind_speed", float),  # m/s: wind_speed_unit=ms
    "wind_gusts_10m": ("wind_gust", float),  # max of the preceding hour
    "wind_direction_10m": ("wind_direction", float),
    "pressure_msl": ("pressure", float),
    "cloud_cover": ("cloud_cover", float),  # total, where MOSMIX gives effective
    "precipitation": ("precipitation", float),  # sum of the preceding hour
    "shortwave_radiation": ("solar_radiation", float),  # mean of the preceding hour
    "sunshine_duration": ("sunshine_minutes", lambda v: v / 60.0),  # s -> min
    "visibility": ("visibility", float),
    "weather_code": ("weather_code", int),  # WMO 4677 subset, like MOSMIX ww
}

#: A metadata answer is trusted for this long; a new run lands every 1-6 h.
META_TTL = 600
#: A forecast whose run is confirmed is keyed by that run and kept until the
#: next one; one whose run cannot be confirmed is refreshed on this clock.
UNCONFIRMED_TTL = 1800
CONFIRMED_TTL = 12 * 3600

#: Each entry is one model at one point, a few hundred points of a few fields.
forecast_cache = TTLCache(max_entries=96)

#: The same for places that only an API or widget caller asked about (app/weather/
#: point.py). Apart from the one above, so that a crowd of strangers' places cannot
#: push an event's forecast out of it.
adhoc_cache = TTLCache(max_entries=96)
_adhoc_last_run: Dict[str, str] = {}
_adhoc: contextvars.ContextVar = contextvars.ContextVar("openmeteo_adhoc", default=False)


@contextlib.contextmanager
def adhoc_places():
    """Inside it, a forecast is for a place of an outside caller: kept in its own
    cache and never brought up to date ahead of the hour. One that an event
    already holds is still read from there, so that a place which is loaded
    costs nothing."""
    token = _adhoc.set(True)
    try:
        yield
    finally:
        _adhoc.reset(token)


def _space(key: str) -> tuple:
    """The cache and the last-run table a forecast lives in."""
    if _adhoc.get() and forecast_cache.peek(key, HELD_MAX_AGE) is None:
        return adhoc_cache, _adhoc_last_run
    return forecast_cache, _last_run


#: A forecast's key without its run -> the key of the last run that answered.
_last_run: Dict[str, str] = {}
#: How old that answer may be when it stands in for a run that will not load.
PREVIOUS_RUN_MAX_AGE = 24 * 3600

#: Open-Meteo refuses a client with too many requests open ("429: Too many
#: concurrent requests", 2026-12-23, when a new run emptied every place's key
#: at once). A request that waited this long for its turn goes ahead anyway.
MAX_CONCURRENT = 4
TURN_WAIT_S = 5
_turns = threading.BoundedSemaphore(MAX_CONCURRENT)


#: The minutes in which Open-Meteo is overloaded: of the six times it answered
#: 503 in our logs (December 2026), four were 0 to 7 minutes past a full hour
#: and one a second past a half one, when everybody's timers go off. Then a
#: forecast that is at hand is kept a little longer instead of asking for a
#: newer one ...
RUSH_MIN = frozenset({57, 58, 59, *range(0, 10), 28, 29, *range(30, 35)})
#: ... and so is the answer which run is the newest, up to this age ...
RUSH_META_S = 30 * 60
#: ... if the forecast is no older than this.
HELD_MAX_AGE = 12 * 3600
#: And shortly before, at these minutes, the forecasts people have looked at
#: are brought up to date (``Ahead``).
AHEAD_MIN = (17, 47)
#: How long a page waits for a new run while it holds the one before it: not at
#: all. The list of events took 9 seconds when a run had just come out, one
#: fetch after the other (2026-12-28).
NEW_RUN_WAIT_S = 0.0
#: One second try, this much later, when there is nothing to show at all.
RETRY_S = 1.5


def _rush(now: Optional[datetime] = None) -> bool:
    return (now or datetime.now(timezone.utc)).minute in RUSH_MIN


class ProviderError(RuntimeError):
    pass


class Busy(ProviderError):
    """Open-Meteo is overloaded or wants fewer requests: the next try may work."""


class Paused(Busy):
    """Nothing more is fetched today for a place nobody listed (ADHOC_STOP_SHARE)."""


# ---------------------------------------------------------------- usage

#: The free tier, from open-meteo.com/en/terms: calls a minute, an hour, a
#: day and a month. A paid key or an own server lifts them.
LIMITS = {"minute": 600, "hour": 5_000, "day": 10_000, "month": 300_000}

_calls: Dict[date, int] = {}
_minute: "deque[float]" = deque()
_calls_lock = threading.Lock()


def _count_call() -> None:
    """One request sent: counted here (today, the last minute) and per hour
    in the store, which keeps a month for the admin's health page."""
    now = datetime.now(timezone.utc)
    today = now.date()
    with _calls_lock:
        for old in [d for d in _calls if d != today]:
            del _calls[old]
        _calls[today] = _calls.get(today, 0) + 1
        _minute.append(time.monotonic())
        while _minute and _minute[0] < time.monotonic() - 60:
            _minute.popleft()
    try:
        from app import store  # noqa: PLC0415 - the store imports config, not us

        store.add_call("openmeteo", now)
    except Exception as exc:  # noqa: BLE001 - counting must never cost a forecast
        logger.debug("Could not count the Open-Meteo call: %s", exc)


def calls_today() -> int:
    """API calls made today (UTC), against the free tier's 10,000."""
    return _calls.get(datetime.now(timezone.utc).date(), 0)


#: When this share of the free day is used, a place nobody loaded yet waits for the
#: next day (app/weather/point.py). One place costs 2 to 7 calls; the event pages
#: need the rest of the day for the runs that come out.
NEW_PLACES_STOP_SHARE = 0.6
#: From this share on, nothing at all is fetched for such a place. One that was
#: looked at lately may have left the cache since, and a new run costs again.
ADHOC_STOP_SHARE = 0.8
#: The count is read from the store at most this often.
DAY_COUNT_CACHE_S = 30
_day_count: tuple = (0.0, None, 0)  # read at, day, calls


def own_server_or_key() -> bool:
    """Whether the free tier's limits do not apply: an own server or a paid key."""
    options = _options()
    return bool(options.get("api_key") or options.get("forecast_url"))


def calls_sent_today() -> int:
    """Calls made today (UTC) that a restart does not forget: the store's hours,
    read through a short cache so that a request does not ask the store. Never
    below the count in memory."""
    global _day_count
    from app import store  # noqa: PLC0415

    now = datetime.now(timezone.utc)
    read_at, day, calls = _day_count
    if day != now.date() or time.monotonic() - read_at > DAY_COUNT_CACHE_S:
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        try:
            calls = sum(n for _hour, n in store.calls("openmeteo", start))
        except Exception as exc:  # noqa: BLE001 - the count in memory will do
            logger.debug("Could not read today's Open-Meteo calls: %s", exc)
            calls = 0
        _day_count = (time.monotonic(), now.date(), calls)
    return max(calls, calls_today())


def new_places_stopped() -> bool:
    """Whether the free day is used so far that only places already loaded may
    be asked for. Never with an own server or a key."""
    if own_server_or_key():
        return False
    return calls_sent_today() >= NEW_PLACES_STOP_SHARE * LIMITS["day"]


def calls_last_minute() -> int:
    with _calls_lock:
        while _minute and _minute[0] < time.monotonic() - 60:
            _minute.popleft()
        return len(_minute)


def usage(now: Optional[datetime] = None) -> Dict[str, Any]:
    """Requests against the free tier's limits: this minute (since the start,
    in memory), this hour, today, this month and each of the last 30 days
    (from the store, so they survive a restart). Open-Meteo itself may count
    a request with many variables as more than one call, so these are a
    lower bound."""
    from app import store  # noqa: PLC0415

    now = now or datetime.now(timezone.utc)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    since = min(month_start, now - timedelta(days=30))
    rows = store.calls("openmeteo", since)
    hour_key = now.strftime("%Y-%m-%dT%H")
    day_key = now.strftime("%Y-%m-%d")
    month_key = now.strftime("%Y-%m")
    by_day: Dict[str, int] = {}
    hours_today: Dict[str, int] = {}
    for hour, n in rows:
        by_day[hour[:10]] = by_day.get(hour[:10], 0) + n
        if hour.startswith(day_key):
            hours_today[hour[11:13]] = n
    days = []
    for back in range(29, -1, -1):
        key = (now - timedelta(days=back)).strftime("%Y-%m-%d")
        days.append({"day": key, "calls": by_day.get(key, 0)})
    return {
        "limits": LIMITS,
        "own_server_or_key": own_server_or_key(),
        "minute": calls_last_minute(),
        "hour": sum(n for hour, n in rows if hour == hour_key),
        "day": by_day.get(day_key, 0),
        "month": sum(n for hour, n in rows if hour.startswith(month_key)),
        "days": days,
        "hours_today": [{"hour": f"{h:02d}", "calls": hours_today.get(f"{h:02d}", 0)} for h in range(24)],
    }


# ---------------------------------------------------------------- http


def _options() -> Dict[str, Any]:
    return settings.providers.get("openmeteo") or {}


def _get(url: str, params: Dict[str, Any]) -> Dict[str, Any]:
    key = _options().get("api_key")
    if key:
        params = {**params, "apikey": key}
    if _adhoc.get() and not own_server_or_key() and calls_sent_today() >= ADHOC_STOP_SHARE * LIMITS["day"]:
        raise Paused("today's free calls are kept for the events")
    source = f"{url} {params.get('models', '')}"
    try:
        payload = _ask(url, params)
    except (Busy, requests.RequestException) as exc:
        outages.failed(source, exc)
        raise
    outages.worked(source)
    return payload


def _ask(url: str, params: Dict[str, Any]) -> Dict[str, Any]:
    _count_call()
    my_turn = _turns.acquire(timeout=TURN_WAIT_S)
    try:
        response = get_session().get(url, params=params, timeout=settings.request_timeout)
    finally:
        if my_turn:
            _turns.release()
    try:
        payload = response.json()
    except ValueError:
        payload = None
    if response.status_code != 200 or not isinstance(payload, dict) or payload.get("error"):
        reason = (payload or {}).get("reason") if isinstance(payload, dict) else None
        kind = Busy if response.status_code == 429 or response.status_code >= 500 else ProviderError
        raise kind(f"Open-Meteo {response.status_code}: {reason or 'no usable answer'}")
    return payload


def _stamp(value: Any) -> Optional[datetime]:
    if value is None:
        return None
    try:
        return datetime.fromtimestamp(int(value), timezone.utc)
    except (TypeError, ValueError, OverflowError):
        return None


def meta_ttl() -> int:
    """How long a run check holds: ten minutes, or three hours in the admin's
    low spec mode (app/switches.py), so a forecast takes a new run at most
    that often. The age is judged at each read, so the switch acts at once."""
    from app import switches  # noqa: PLC0415 - switches reads the admin database

    try:
        ttl = switches.LOW_SPEC_RUN_CHECK_S if switches.low_spec() else META_TTL
        return max(ttl, RUSH_META_S) if _rush() else ttl
    except Exception:  # noqa: BLE001 - a switch must never stop a forecast
        return META_TTL


def _meta(model: Model) -> Dict[str, Any]:
    """``model``'s metadata, cached. An overloaded or silent Open-Meteo is
    reported only when it lasts (app/weather/outages.py): after a restart nothing is
    at hand yet, so even the busy minutes ask (three alerts on 2026-12-29 and 30)."""

    def _fetch() -> Dict[str, Any]:
        url = _options().get("meta_url", "https://api.open-meteo.com/data/{meta}/static/meta.json").format(meta=model.meta)
        try:
            response = get_session().get(url, timeout=settings.request_timeout)
            response.raise_for_status()
        except requests.RequestException as exc:
            status = exc.response.status_code if exc.response is not None else None
            if status is None or status == 429 or status >= 500:
                outages.failed(url, exc)
            raise
        outages.worked(url)
        return response.json()

    return cache.get_or_fetch(f"om:meta:{model.meta}", meta_ttl(), _fetch)


def meta_of(model: Model) -> Optional[Dict[str, Any]]:
    """Open-Meteo's metadata for ``model`` (cached ten minutes), or None."""
    if not model.meta:
        return None

    try:
        return _meta(model)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Open-Meteo metadata for %s unavailable: %s", model.id, exc)
        return None


def model_health(model: Model) -> Dict[str, Any]:
    from app.providers import health  # noqa: PLC0415

    return health.model_health(model)


def run_info(model: Model) -> Dict[str, Any]:
    """Which run Open-Meteo is serving for ``model``, as far as it says.

    ``confirmed`` is False when the metadata cannot be right: its data ends
    before now, while the API is plainly serving current hours."""
    if not model.meta:
        return {"init": None, "available": None, "confirmed": False}

    try:
        meta = _meta(model)
    except Exception as exc:  # noqa: BLE001 - the forecast stands without it
        logger.warning("Open-Meteo metadata for %s unavailable: %s", model.id, exc)
        return {"init": None, "available": None, "confirmed": False}
    init = _stamp(meta.get("last_run_initialisation_time"))
    end = _stamp(meta.get("data_end_time"))
    now = datetime.now(timezone.utc)
    confirmed = init is not None and end is not None and end > now
    return {
        "init": init if confirmed else None,
        "available": _stamp(meta.get("last_run_availability_time")) if confirmed else None,
        "confirmed": confirmed,
    }


def _common(model: Model, latitude: float, longitude: float, hours: int) -> Dict[str, Any]:
    return {
        "latitude": round(latitude, 4),
        "longitude": round(longitude, 4),
        "models": model.upstream,
        "cell_selection": _options().get("cell_selection", "nearest"),
        "timeformat": "unixtime",
        "timezone": "GMT",
        "past_days": 1,
        # Days counted from today, so a horizon reaching into the day after
        # next needs one more than hours/24 suggests.
        "forecast_days": max(1, min(16, math.ceil(hours / 24) + 1)),
    }


def _cache_key(kind: str, model: Model, latitude: float, longitude: float, hours: int, run: Dict[str, Any]) -> tuple:
    if run["confirmed"]:
        when, ttl = run["init"].isoformat(), CONFIRMED_TTL
    else:
        when, ttl = "unconfirmed", UNCONFIRMED_TTL
    return f"om:{kind}:{model.id}:{latitude:.3f}:{longitude:.3f}:{hours}:{when}", ttl


def _fetch_or_previous(key: str, ttl: int, fetch) -> Dict[str, Any]:
    """The run the metadata names or, when Open-Meteo is too busy to send it,
    the one before it. Every new run starts with an empty key, so without this
    a hiccup in that minute cost the model although a forecast from a few
    hours earlier was still in memory (2026-12-23). It keeps its own ``issued``,
    so the page names the run it really shows."""
    # om:<kind>:<model>:<lat>:<lon>:<hours>:<run>
    series_key = ":".join(key.split(":")[:6])
    kept, last_run = _space(key)
    if kept.peek(key, ttl) is None and not ahead.running():
        # Something to show meanwhile?
        for held in (key, last_run.get(series_key)):
            value = kept.peek(held, HELD_MAX_AGE) if held else None
            if value is None:
                continue
            if _rush():
                return value  # not now
            if held == key:
                break  # the cache itself renews it behind the page
            _load_behind(key, lambda: _load(key, series_key, ttl, fetch))
            if kept.age(key) is None and last_run.get(series_key):
                return value
            break  # it came meanwhile, or was refused: see below
    return _load(key, series_key, ttl, fetch)


_loading: set = set()
_loading_lock = threading.Lock()
#: A new run is new for every place at once: not all of them together, and
#: leaving a turn for a page that has nothing to show.
_behind = threading.BoundedSemaphore(max(1, MAX_CONCURRENT - 1))


def _load_behind(key: str, load) -> None:
    """``load()`` in the background, once at a time for each ``key``."""
    with _loading_lock:
        if key in _loading:
            return
        _loading.add(key)
    done = threading.Event()
    context = contextvars.copy_context()

    def run() -> None:
        try:
            with _behind:
                context.run(load)
        except Exception as exc:  # noqa: BLE001
            # An answer, not a hiccup: this model has nothing here any more.
            # Without its last run the next page asks, and hears that itself.
            logger.warning("New run %s refused: %s", key, exc)
            context.run(_space, key)[1].pop(":".join(key.split(":")[:6]), None)
        finally:
            with _loading_lock:
                _loading.discard(key)
            done.set()

    try:
        threading.Thread(target=run, name="furweather-new-run", daemon=True).start()
    except RuntimeError:  # no more threads
        with _loading_lock:
            _loading.discard(key)
        return
    done.wait(NEW_RUN_WAIT_S)


def _load(key: str, series_key: str, ttl: int, fetch) -> Dict[str, Any]:
    kept, last_run = _space(key)

    def _previous(exc: Exception) -> Optional[Dict[str, Any]]:
        if not isinstance(exc, (Busy, requests.RequestException)):
            return None  # an answer, not a hiccup: this model has nothing here
        before = last_run.get(series_key)
        return kept.peek(before, PREVIOUS_RUN_MAX_AGE) if before else None

    def _twice() -> Dict[str, Any]:
        try:
            return fetch()
        except Paused:
            raise  # a second try would hear the same
        except Busy:
            if kept.age(key) is not None or last_run.get(series_key):
                raise  # an older answer is at hand
            time.sleep(RETRY_S)
            return fetch()

    value = kept.get_or_fetch(key, ttl, _twice, _previous)
    if kept.age(key) is not None:
        last_run[series_key] = key
        while len(last_run) > 512:
            last_run.pop(next(iter(last_run)), None)
    return value


def interpolated(model: Model, times, run: Optional[datetime]) -> frozenset:
    """The hours Open-Meteo filled in between the model's own steps: further
    from the run's start than its output is hourly (``steps`` in the
    catalogue). Without a confirmed run the start is assumed to be the newest
    one that would normally be out by now.

    For ICON-EU a short run (03/09/15/21 UTC, to 51 h) is stitched onto the
    previous long run beyond its end, so the hourly reach can be off by those
    three hours there."""
    reach = model.hourly_until_h
    if reach >= model.horizon_h:
        return frozenset()
    if run is None:
        guess = datetime.now(timezone.utc) - timedelta(hours=model.update_h + 3)
        run = guess.replace(minute=0, second=0, microsecond=0, hour=guess.hour - guess.hour % model.update_h)
    limit = run + timedelta(hours=reach)
    return frozenset(at for at in times if at > limit)


def _window(hours: int) -> tuple:
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    return now - timedelta(hours=36), now + timedelta(hours=hours)


def has_future(times, now: Optional[datetime] = None) -> bool:
    """Whether any hour is from the last one on. A model that stopped (NOAA's
    NAM on 2026-11-03, BoM's ACCESS-G in 2025, KMA's in 2026) still answers
    with HTTP 200, nulls from its last run on: its past hours alone must not
    pass for a working model (2026-12-22)."""
    now = now or datetime.now(timezone.utc)
    return any(t >= now - timedelta(hours=1) for t in times)


# ---------------------------------------------------------------- deterministic


def parse_forecast(payload: Dict[str, Any], model: Model, hours: int) -> List[WeatherPoint]:
    """The hourly answer as WeatherPoints. Public for the tests."""
    hourly = payload.get("hourly") or {}
    times = hourly.get("time") or []
    lo, hi = _window(hours)
    points: List[WeatherPoint] = []
    for index, raw_time in enumerate(times):
        at = _stamp(raw_time)
        if at is None or not (lo <= at <= hi):
            continue
        point = WeatherPoint(time=at, source=model.id)
        for name, (field, convert) in HOURLY.items():
            values = hourly.get(name)
            if not values or index >= len(values) or values[index] is None:
                continue
            setattr(point, field, round(convert(values[index]), 2) if field != "weather_code" else convert(values[index]))
        if point.temperature is None:
            continue  # beyond this model's reach: Open-Meteo pads with nulls
        # The same humidity MOSMIX's points carry, from the same two numbers.
        if point.dewpoint is not None:
            point.humidity = relative_humidity(point.temperature, point.dewpoint)
        points.append(point)
    return points


def fetch(model: Model, latitude: float, longitude: float, hours: int) -> Dict[str, Any]:
    run = run_info(model)
    key, ttl = _cache_key("fc", model, latitude, longitude, hours, run)
    ttl = ahead.asked(key, ttl, fetch, (model, latitude, longitude, hours))

    def _fetch() -> Dict[str, Any]:
        params = _common(model, latitude, longitude, hours)
        params.update(
            {
                "hourly": ",".join(HOURLY),
                "wind_speed_unit": "ms",
            }
        )
        if not _options().get("downscaling", False):
            params["elevation"] = "nan"
        url = _options().get("forecast_url", "https://api.open-meteo.com/v1/forecast")
        payload = _get(url, params)
        points = parse_forecast(payload, model, hours)
        if not points:
            raise ProviderError(f"Open-Meteo returned no {model.name} hours for this point")
        if not has_future([p.time for p in points]):
            raise ProviderError(f"Open-Meteo has only past {model.name} hours: the model stopped or was retired")
        logger.info(
            "Open-Meteo %s at %.3f,%.3f: %d hours, run %s",
            model.id, latitude, longitude, len(points),
            run["init"].isoformat() if run["init"] else "not confirmed",
        )
        return {
            "points": points,
            "issued": run["init"],
            "run_confirmed": run["confirmed"],
            "interpolated": interpolated(model, [p.time for p in points], run["init"]),
            "grid": {
                "latitude": payload.get("latitude"),
                "longitude": payload.get("longitude"),
                "elevation": payload.get("elevation"),
            },
        }

    return _fetch_or_previous(key, ttl, _fetch)


# ---------------------------------------------------------------- ensembles


def parse_probability(
    payload: Dict[str, Any], model: Model, hours: int, threshold: float
) -> Dict[datetime, float]:
    """Hour -> share of members (%) with at least ``threshold`` mm.

    Open-Meteo lists the control run as ``precipitation`` and the others as
    ``precipitation_memberNN``. An hour where fewer than half the members
    answer is left out rather than computed from a remnant."""
    hourly = payload.get("hourly") or {}
    times = hourly.get("time") or []
    series = [values for name, values in hourly.items() if name == "precipitation" or name.startswith("precipitation_member")]
    expected = model.members or len(series)
    lo, hi = _window(hours)
    out: Dict[datetime, float] = {}
    for index, raw_time in enumerate(times):
        at = _stamp(raw_time)
        if at is None or not (lo <= at <= hi):
            continue
        values = [s[index] for s in series if index < len(s) and s[index] is not None]
        if not values or len(values) < expected / 2:
            continue
        # A hair under the threshold: the values arrive rounded to 0.1 mm.
        wet = sum(1 for v in values if v >= threshold - 1e-6)
        out[at] = round(100.0 * wet / len(values), 1)
    return out


#: WMO weather codes for a thunderstorm (95 to 99; app/weather/weather_codes.py).
THUNDER_CODES = range(95, 100)


def parse_thunder(payload: Dict[str, Any], model: Model, hours: int) -> Dict[datetime, float]:
    """Hour -> share of members (%) whose weather code is a thunderstorm.

    Asked in the same request as the rain (2026-12-21, the owner wanted the
    chance of a thunderstorm beside the chance of rain): Open-Meteo lists the
    control run as ``weather_code`` and the others as
    ``weather_code_memberNN``. For most models the code's thunderstorm is
    derived from instability (``thunder`` in models.toml), member by member.
    Like the rain, an hour where fewer than half the members answer is left
    out."""
    hourly = payload.get("hourly") or {}
    times = hourly.get("time") or []
    series = [values for name, values in hourly.items() if name == "weather_code" or name.startswith("weather_code_member")]
    if not series:
        return {}
    expected = model.members or len(series)
    lo, hi = _window(hours)
    out: Dict[datetime, float] = {}
    for index, raw_time in enumerate(times):
        at = _stamp(raw_time)
        if at is None or not (lo <= at <= hi):
            continue
        values = [s[index] for s in series if index < len(s) and s[index] is not None]
        if not values or len(values) < expected / 2:
            continue
        stormy = sum(1 for v in values if int(v) in THUNDER_CODES)
        out[at] = round(100.0 * stormy / len(values), 1)
    return out


def fetch_probability(
    model: Model, latitude: float, longitude: float, hours: int, threshold: float
) -> Dict[str, Any]:
    run = run_info(model)
    # "w": the answer carries the members' weather codes too (2026-12-21), so
    # answers cached before that are not taken for ones without thunder.
    key, ttl = _cache_key(f"ens{threshold:g}w", model, latitude, longitude, hours, run)
    ttl = ahead.asked(key, ttl, fetch_probability, (model, latitude, longitude, hours, threshold))

    def _fetch() -> Dict[str, Any]:
        params = _common(model, latitude, longitude, hours)
        params["hourly"] = "precipitation,weather_code"
        url = _options().get("ensemble_url", "https://ensemble-api.open-meteo.com/v1/ensemble")
        payload = _get(url, params)
        probability = parse_probability(payload, model, hours, threshold)
        if not probability:
            raise ProviderError(f"Open-Meteo returned no {model.name} members for this point")
        if not has_future(list(probability)):
            raise ProviderError(f"Open-Meteo has only past {model.name} hours: the model stopped or was retired")
        return {
            "probability": probability,
            "thunder": parse_thunder(payload, model, hours),
            "issued": run["init"],
            "run_confirmed": run["confirmed"],
            "interpolated": interpolated(model, list(probability), run["init"]),
            "members": model.members,
        }

    return _fetch_or_previous(key, ttl, _fetch)


# ---------------------------------------------------------------- ahead of the hour


class Ahead:
    """Brings the forecasts in use up to date before the full hour.

    Twice an hour, at ``AHEAD_MIN``, everything a page asked for in the last
    ``USED_S`` is asked for again, one after the other: a new run is fetched
    then, and not by the first visitor after the hour, when Open-Meteo is
    overloaded. What is still the newest run costs no call."""

    USED_S = 3 * 3600
    #: Slowly, for the free tier's 600 a minute: an ensemble counts for several,
    #: and some 200 calls within a minute or two were too many (2026-12-28).
    MOST = 80
    PAUSE_S = 1.0
    #: A forecast whose run is not known is asked again when it is older than
    #: this: it would run out in the busy minutes.
    UNCONFIRMED_S = 15 * 60

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._used: Dict[str, tuple] = {}
        self._own = threading.local()
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()

    def running(self) -> bool:
        """Whether this thread is the one that works ahead."""
        return getattr(self._own, "running", False)

    def asked(self, key: str, ttl: int, fetcher: Any, args: tuple) -> int:
        """Note that a page uses this. Returns how long the answer holds.
        A place of an outside caller is not noted: bringing it up to date would
        spend calls on a place nobody listed."""
        if self.running():
            return min(ttl, self.UNCONFIRMED_S) if key.endswith(":unconfirmed") else ttl
        if _adhoc.get():
            return ttl
        series = ":".join(key.split(":")[:6])
        with self._lock:
            self._used.pop(series, None)
            self._used[series] = (time.monotonic(), fetcher, args)
            while len(self._used) > self.MOST:
                self._used.pop(next(iter(self._used)))
        return ttl

    def cycle(self) -> int:
        """One round; how many forecasts it went through."""
        with self._lock:
            now = time.monotonic()
            self._used = {k: v for k, v in self._used.items() if now - v[0] < self.USED_S}
            jobs = list(self._used.values())
        self._own.running = True
        try:
            for _at, fetcher, args in jobs:
                if self._stop.is_set() or _rush():
                    break
                before = calls_today()
                try:
                    fetcher(*args)
                except Exception as exc:  # noqa: BLE001 - the page's own fetch says so if it lasts
                    logger.info("Ahead of the hour: %s not updated: %s", args[0].id, exc)
                if calls_today() != before:
                    self._stop.wait(self.PAUSE_S)
        finally:
            self._own.running = False
        return len(jobs)

    def _loop(self) -> None:
        while not self._stop.wait(self._until_next()):
            try:
                from app import switches  # noqa: PLC0415

                if not switches.low_spec():
                    self.cycle()
            except Exception:  # noqa: BLE001 - it must outlive a bad round
                logger.exception("Updating the forecasts ahead of the hour failed")

    @staticmethod
    def _until_next(now: Optional[datetime] = None) -> float:
        now = now or datetime.now(timezone.utc)
        times = [now.replace(minute=minute, second=20, microsecond=0) for minute in AHEAD_MIN]
        return min((at if at > now else at + timedelta(hours=1)) - now for at in times).total_seconds()

    def start(self) -> None:
        if self._thread is None or not self._thread.is_alive():
            self._stop.clear()
            self._thread = threading.Thread(target=self._loop, name="furweather-ahead", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()


ahead = Ahead()
