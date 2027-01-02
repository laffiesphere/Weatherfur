"""A forecast for a place and a stretch of time.

What the embeddable widget shows and ``/api/v1/point`` publishes. Two questions
it answers, depending on what it is asked:

* **No time range** -- "what is it like here, the next 24 hours": the index now
  and its course through the day.
* **A time range** -- "what will it be like during our meet-up": the hours of
  the event, plus a margin either side (four hours by default) for the people
  who travel there and back, with the event's own hours marked as such.

Without coordinates it is the venue, and "now" is the station's measurement.
With them (since 2026-11-29) it is the instance's own chain of models at that
point (``app.providers.chain``), in the point's own time zone, the same as
an event's: anywhere in the world, not only near a DWD MOSMIX station. A
station within reach is still named, for orientation and because a chain
that leans on MOSMIX needs one; without one MOSMIX is left out of the chain.
"Now" there is the forecast for this hour.

Everything is scored by the same engine as the rest of the site
(``service.scored_series``), so the index means the same thing everywhere.
"""

from __future__ import annotations

import contextlib
import contextvars
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from app.cons import profiles
from app.weather import fsi, service, verdict
from app.config import settings
from app.dwd import mosmix, stations
from app.dwd import warnings as dwd_warnings
from app.providers import openmeteo
from app.cons.places import venue as venue_place
from app.ratelimit import SlidingWindowLimiter

logger = logging.getLogger(__name__)

HOUR = timedelta(hours=1)

#: Either side of the event, for getting there and getting home again.
DEFAULT_MARGIN_HOURS = 4
MAX_MARGIN_HOURS = 12
#: Long enough for a whole convention (EF runs five days), short enough that
#: one request cannot ask for a strip of a thousand hours.
MAX_RANGE_HOURS = 7 * 24
LIVE_HOURS = 24

#: Warnings come from the venue's Warncell. A point this close to the venue sits
#: inside the same one (Hansestadt Hamburg is ~15 km across from the centre);
#: further out they would be somebody else's warnings, so none are attached.
WARNINGS_RADIUS_KM = 15.0

#: Stations nobody has asked for in the last half hour cost a download from DWD.
#: Cached ones are free; this caps the uncached ones across all callers, so
#: walking through the catalogue cannot turn this server into a DWD scraper.
_new_station_budget = SlidingWindowLimiter(limit=30, window=60)


#: Where a chain without MOSMIX turns when the instance's own cannot serve a
#: point (it is MOSMIX alone and no station is near): the two global models.
WORLD_CHAIN = {"forecast": ["ecmwf_ifs", "gfs"], "probability": ["ecmwf_ens", "gefs"]}

#: A point's name and time zone, per ~1 km, looked up once (the zone costs a
#: request to Open-Meteo).
_point_cache: Dict[tuple, Any] = {}
#: Points asked for lately, by the time of the last charge: a new one costs a few
#: requests to Open-Meteo, so they share the station budget above. The budget is
#: charged again after ``CHARGE_AGAIN_S``. A forecast is held for up to
#: ``LOADED_S`` (openmeteo.CONFIRMED_TTL); until then the place counts as loaded
#: and the daily stop does not apply to it.
_seen_points: Dict[tuple, float] = {}
CHARGE_AGAIN_S = 3600
LOADED_S = 12 * 3600
MAX_SEEN_POINTS = 2048


class PointError(Exception):
    """A request we can answer only with an explanation."""

    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


#: The timezone of the place being asked about, for this request only: an
#: event's own, or (unset) the venue's. A context variable rather than an
#: argument through every helper below.
_place_tz: contextvars.ContextVar = contextvars.ContextVar("point_place_tz", default=None)


def _tz():
    return _place_tz.get() or service._local_tz()


def parse_moment(text: Optional[str], *, end: bool = False) -> Optional[datetime]:
    """An ISO date or date-time from the query string, as an aware UTC instant.

    A bare date means the whole day: ``start=2027-08-19&end=2027-08-23`` covers
    the 19th from midnight through the end of the 23rd. A time without an offset
    is read in the venue's timezone, which is what an organiser typing "14:00"
    means.
    """
    if not text:
        return None
    text = text.strip().replace(" ", "T")
    try:
        if len(text) == 10:
            day = date.fromisoformat(text)
            moment = datetime(day.year, day.month, day.day, tzinfo=_tz())
            if end:
                moment += timedelta(days=1)
        else:
            moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
            if moment.tzinfo is None:
                moment = moment.replace(tzinfo=_tz())
    except ValueError as exc:
        raise PointError(422, f"Not a date or time: {text!r}. Use ISO 8601, e.g. 2027-08-20T14:00") from exc
    return moment.astimezone(timezone.utc)


def _floor_hour(moment: datetime) -> datetime:
    return moment.replace(minute=0, second=0, microsecond=0)


def _ceil_hour(moment: datetime) -> datetime:
    floored = _floor_hour(moment)
    return floored if floored == moment else floored + HOUR


def _hour_entry(raw: Optional[Dict[str, Any]], at: datetime, in_range: bool) -> Dict[str, Any]:
    """One slot of the strip. A slot the forecast does not reach keeps its place
    with ``score: None`` -- see contiguous() in chart.js for why it must."""
    local = at.astimezone(_tz()).isoformat()
    if raw is None:
        return {"time": local, "score": None, "in_range": in_range}
    band = _band(raw["score"])
    weather = raw.get("weather") or {}
    return {
        "time": local,
        "score": raw["score"],
        "band": raw.get("label") or band["label"],
        "band_key": band["key"],
        "color": raw.get("color") or band["color"],
        "temperature_c": raw.get("temperature"),
        "precipitation_probability": raw.get("precipitation_prob"),
        "precipitation_mm": raw.get("precipitation"),
        "thunder_probability": raw.get("thunder_prob"),
        "wind_speed_kmh": raw.get("wind_speed_kmh"),
        "wind_gust_kmh": raw.get("wind_gust_kmh"),
        "weather": {"code": weather.get("code"), "text": weather.get("text"), "icon": weather.get("icon")},
        # The sun at that hour and place (service._is_day), for a sun or a moon.
        "is_day": raw.get("is_day"),
        "in_range": in_range,
    }


_SCALE_CACHE: Dict[tuple, List[Dict[str, Any]]] = {}


def _band(score: float, lang: str = "en", profile=None) -> Dict[str, Any]:
    suited = profile is None or profile.suited
    scale = _SCALE_CACHE.get((lang, suited))
    if scale is None:
        scale = _SCALE_CACHE[(lang, suited)] = fsi.band_scale(lang, profile)
    for band in scale:
        if score >= band["min"]:
            return band
    return scale[-1]


def _runs(hours: List[Dict[str, Any]], keep) -> List[Dict[str, Any]]:
    """Unbroken stretches of hours whose score passes ``keep``."""
    runs: List[List[Dict[str, Any]]] = []
    previous_kept = False
    for entry in hours:
        kept = entry["score"] is not None and keep(entry["score"])
        if kept and previous_kept:
            runs[-1].append(entry)
        elif kept:
            runs.append([entry])
        previous_kept = kept
    out = []
    for run in runs:
        last = datetime.fromisoformat(run[-1]["time"])
        out.append(
            {
                "start": run[0]["time"],
                "end": (last + HOUR).isoformat(),
                "hours": len(run),
                "score": max(e["score"] for e in run),
            }
        )
    return out


def _said(entries: List[Dict[str, Any]], lang: str, profile, place) -> Optional[str]:
    """The advice that fits these hours' weather (app/weather/verdict.py), or None
    where the place's law keeps our own words out."""
    seed = verdict.seed_of(place.latitude, place.longitude)
    return verdict.advice_of(verdict.for_hours(entries, lang, profile, place.tz, seed), None, place.country)


def _summary(hours: List[Dict[str, Any]], lang: str, profile=None, advice: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """The event's hours in a few numbers. The margins are context, not the event."""
    core = [h for h in hours if h["in_range"] and h["score"] is not None]
    if not core:
        return None

    scores = [h["score"] for h in core]
    average = round(sum(scores) / len(scores), 1)
    band = _band(average, lang, profile)
    lowest = min(core, key=lambda h: h["score"])
    highest = max(core, key=lambda h: h["score"])
    temps = [h["temperature_c"] for h in core if h.get("temperature_c") is not None]
    rain = [h["precipitation_probability"] for h in core if h.get("precipitation_probability") is not None]
    good_from = settings.fsi.thresholds.get("good", 7.0)
    return {
        "score_avg": average,
        "band": band["label"],
        "band_key": band["key"],
        "color": band["color"],
        "advice": advice or band.get("advice", ""),
        "score_min": lowest["score"],
        "score_min_at": lowest["time"],
        "score_max": highest["score"],
        "score_max_at": highest["time"],
        "temperature_max_c": max(temps) if temps else None,
        "temperature_min_c": min(temps) if temps else None,
        "precipitation_probability_max": max(rain) if rain else None,
        "good_windows": _runs([h for h in hours if h["in_range"]], lambda s: s >= good_from),
        "hours_covered": len(core),
        "hours_total": sum(1 for h in hours if h["in_range"]),
    }


def _warnings_for(
    window_from: datetime,
    window_to: datetime,
    lang: str,
    payload: Optional[Dict[str, Any]] = None,
    place: Optional[Any] = None,
) -> List[Dict[str, Any]]:
    payload = payload or service.build_summary(lang, place)
    out = []
    for warning in payload.get("warnings") or []:
        start = datetime.fromisoformat(warning["start"]) if warning.get("start") else None
        end = datetime.fromisoformat(warning["end"]) if warning.get("end") else None
        if start and start >= window_to:
            continue
        if end and end <= window_from:
            continue
        out.append(
            {
                "label": warning.get("event_en") or warning.get("event"),
                "kind": warning.get("kind"),
                "severity": warning.get("severity"),
                "hazard": warning.get("hazard", warning.get("kind") != "fog"),
                "advance": warning.get("advance", False),
                "color": warning.get("color"),
                "start": warning.get("start"),
                "end": warning.get("end"),
            }
        )
    return out


def _zone_by_longitude(longitude: float) -> str:
    """A rough zone when none can be looked up: whole hours by longitude."""
    hours = int(round(longitude / 15.0))
    if hours == 0:
        return "UTC"
    return f"Etc/GMT{'-' if hours > 0 else '+'}{abs(hours)}"


def cell_of(latitude: float, longitude: float) -> tuple:
    """The ~1 km square a point belongs to: as fine as the finest model we use.
    Every ad-hoc place is looked up at the middle of its square, so neighbours
    share one forecast and one charge."""
    return round(latitude, 2) + 0.0, round(longitude, 2) + 0.0


def _listed_spot(cell: tuple) -> Optional[tuple]:
    """The exact position of the venue or an event of this instance in the same
    square, else None. Its forecast is loaded anyway: looking it up at the same
    coordinates reads it from memory and costs nothing."""
    from app.cons import events  # noqa: PLC0415

    spots = [(settings.location.latitude, settings.location.longitude)]
    try:
        spots += [(event.latitude, event.longitude) for event in events.local_catalogue()]
    except Exception as exc:  # noqa: BLE001 - the venue alone will do
        logger.debug("No events to compare a point with: %s", exc)
    for spot in spots:
        if cell_of(*spot) == cell:
            return spot
    return None


def locate(latitude: float, longitude: float) -> Any:
    """The way in for every ad-hoc place (the widget, ``/api/v1/point``, ``/api/v2``):
    checks the coordinates, rounds them to the square, charges the budget. Returns
    (Place, station, distance_km). Anything that fetches a forecast for a caller's
    coordinates goes through here first, inside ``openmeteo.adhoc_places()``."""
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise PointError(422, "lat must be within ±90 and lon within ±180")
    return _point_place(latitude, longitude)


def _point_place(latitude: float, longitude: float) -> Any:
    """An ad-hoc Place for a point: its nearest station if any, its zone and
    country, and the chain it can be forecast with.

    The place sits at the middle of the point's 0.01 degree square, and the
    budget is charged before anything is asked of Open-Meteo, the zone included."""
    from dataclasses import replace  # noqa: PLC0415

    from app.cons import placeinfo  # noqa: PLC0415
    from app.cons.places import Place  # noqa: PLC0415
    from app.providers.chain import default_sources  # noqa: PLC0415
    from app.providers.sources import parse  # noqa: PLC0415

    cell = cell_of(latitude, longitude)
    listed = _listed_spot(cell)
    latitude, longitude = listed or cell
    hit = _point_cache.get(cell)
    if hit is None:
        station, distance = stations.nearest(*cell)
        try:
            country = placeinfo.country_offline(*cell)
        except Exception:  # noqa: BLE001
            country = ""
        hit = {"station": station, "distance": distance, "zone": None, "country": country}
    station = hit["station"]
    sources = default_sources(latitude, longitude, hit["country"])
    if station is None and sources.uses_mosmix:
        kept = tuple(link for link in sources.forecast if link.model != "mosmix")
        if kept:
            sources = replace(sources, forecast=kept, fill=tuple(m for m in sources.fill if m != "mosmix"))
        else:
            sources = parse(WORLD_CHAIN, "point world chain")
    _budget_point(cell, sources, station, listed=listed is not None, zone_needed=hit["zone"] is None)
    if hit["zone"] is None:
        zone = ""
        try:
            zone = placeinfo.timezone_of(latitude, longitude)
        except Exception:  # noqa: BLE001 - a rough zone will do
            zone = ""
        hit["zone"] = zone or _zone_by_longitude(longitude)
        if len(_point_cache) > 512:
            _point_cache.clear()
        _point_cache[cell] = hit
    if station is not None:
        name = station.name.title()
    else:
        ns = "N" if cell[0] >= 0 else "S"
        ew = "E" if cell[1] >= 0 else "W"
        name = f"{abs(cell[0]):.2f}° {ns}, {abs(cell[1]):.2f}° {ew}"
    place = Place(
        name=name,
        latitude=latitude,
        longitude=longitude,
        timezone=hit["zone"],
        station_id=station.id if station is not None else "",
        station_name=station.name.title() if station is not None else "",
        sources=sources,
        country=hit["country"],
    )
    return place, station, hit["distance"]


def _budget_point(cell: tuple, sources: Any, station: Any, *, listed: bool = False, zone_needed: bool = False) -> None:
    """A point nobody asked for lately costs downloads: share the budget.

    A place of the venue or an event is loaded already and is free. A new place
    is refused when the free day is used (``openmeteo.new_places_stopped``);
    one that was looked at within ``LOADED_S`` goes on."""
    import time as clock  # noqa: PLC0415

    if listed:
        return
    now = clock.time()
    age = now - _seen_points.get(cell, now - LOADED_S - 1)
    # A place on MOSMIX alone costs Open-Meteo nothing but its zone, once.
    asks_openmeteo = zone_needed or not sources.mosmix_only
    if asks_openmeteo and age > LOADED_S and openmeteo.new_places_stopped():
        raise PointError(
            503,
            "New places are paused until 00:00 UTC, because today's free weather data is almost used. "
            "Events and places that were looked up lately still work.",
        )
    if sources.mosmix_only:
        # Only a download from DWD, and the zone: one request to Open-Meteo.
        if (station is not None and not mosmix.is_cached(station.id)) or zone_needed:
            _charge()
        return
    if age > CHARGE_AGAIN_S:
        _charge()
        _seen_points.pop(cell, None)
        _seen_points[cell] = now
        while len(_seen_points) > MAX_SEEN_POINTS:
            _seen_points.pop(next(iter(_seen_points)))


def _charge() -> None:
    allowed, _remaining, retry = _new_station_budget.check("all")
    if not allowed:
        raise PointError(503, f"Many places are being looked up at once. Try again in {retry} s.")


def forecast(
    *,
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
    start: Optional[str] = None,
    end: Optional[str] = None,
    margin: int = DEFAULT_MARGIN_HOURS,
    lang: str = "en",
    profile: Optional[profiles.SuitProfile] = None,
    place: Optional[Any] = None,
) -> Dict[str, Any]:
    """The whole answer. Raises PointError for anything the caller must be told.

    ``place`` is an event's place (``Event.place()``): its forecast chain, its
    station, its warning areas and its timezone stand in for the venue's."""
    if place is not None and latitude is not None:
        raise PointError(422, "Give an event or coordinates, not both")
    point_place = None
    if latitude is not None and longitude is not None:
        point_place = locate(latitude, longitude)
    zone = place.tz if place is not None else (point_place[0].tz if point_place else None)
    token = _place_tz.set(zone)
    try:
        # A place of an outside caller has a cache of its own in openmeteo.
        with openmeteo.adhoc_places() if point_place is not None else contextlib.nullcontext():
            return _forecast(
                latitude=latitude, longitude=longitude, start=start, end=end, margin=margin,
                lang=lang, profile=profile, place=place, point_place=point_place,
            )
    finally:
        _place_tz.reset(token)


def _forecast(
    *,
    latitude: Optional[float],
    longitude: Optional[float],
    start: Optional[str],
    end: Optional[str],
    margin: int,
    lang: str,
    profile: Optional[profiles.SuitProfile],
    place: Optional[Any],
    point_place: Optional[tuple] = None,
) -> Dict[str, Any]:
    profile = profile or profiles.default()
    if (latitude is None) != (longitude is None):
        raise PointError(422, "Give both lat and lon, or neither")
    margin = max(0, min(MAX_MARGIN_HOURS, int(margin)))

    begin, finish = parse_moment(start), parse_moment(end, end=True)
    ranged = begin is not None or finish is not None
    now = service.hour_now()
    if ranged:
        if begin is None or finish is None:
            raise PointError(422, "A time range needs both start and end")
        core_from, core_to = _floor_hour(begin), _ceil_hour(finish)
        if core_to <= core_from:
            raise PointError(422, "end has to be after start")
        if core_to - core_from > timedelta(hours=MAX_RANGE_HOURS):
            raise PointError(422, f"The range can be at most {MAX_RANGE_HOURS // 24} days long")
    else:
        margin = 0
        core_from, core_to = now, now + timedelta(hours=LIVE_HOURS)
    window_from = core_from - timedelta(hours=margin)
    window_to = core_to + timedelta(hours=margin)

    # ------------------------------------------------------------ where
    venue = latitude is None
    distance = None
    observed_now = None
    degraded: List[str] = []
    if venue:
        # The venue in config.json, or the event asked for: the same questions,
        # answered from its own station, chain and warning areas.
        home = place or venue_place()
        try:
            listed = stations.by_id(home.station_id) if home.station_id else None
        except Exception:  # noqa: BLE001 - only its position is wanted
            listed = None
        station = stations.Station(
            id=home.station_id,
            name=home.station_name or home.station_id or home.name,
            latitude=listed.latitude if listed else home.latitude,
            longitude=listed.longitude if listed else home.longitude,
            elevation=listed.elevation if listed else home.elevation,
        )
        place_name = home.name
        near_venue = True
    else:
        if point_place is None:
            point_place = _point_place(latitude, longitude)
        here, station, distance = point_place
        place_name = here.name
        near_venue = (
            stations.distance_km(
                latitude, longitude, settings.location.latitude, settings.location.longitude
            )
            <= WARNINGS_RADIUS_KM
        )

    # ------------------------------------------------------------ what
    issued = None
    sources: Optional[Dict[str, Any]] = None
    payload: Optional[Dict[str, Any]] = None
    if venue and not ranged:
        # The site's own aggregate: the station's measurement for "now", and the
        # forecast it already scored, so the widget and the page never disagree.
        payload = service.build_summary(lang, place, profile=profile)
        series = payload.get("fsi_series") or []
        issued = payload.get("forecast_issued")
        degraded = list(payload.get("degraded") or [])
        sources = payload.get("sources")
        current, current_fsi = payload.get("current"), payload.get("fsi")
        if current and current_fsi:
            band = _band(current_fsi["score"], lang, profile)
            observed_now = {
                "time": current.get("time_local"),
                "source": "observed" if current.get("source") == "poi" else "forecast",
                "score": current_fsi["score"],
                "band": current_fsi.get("label") or band["label"],
                "band_key": band["key"],
                "color": current_fsi.get("color") or band["color"],
                "advice": current_fsi.get("advice") or band.get("advice", ""),
                "temperature_c": current.get("temperature"),
                "weather": current.get("weather"),
            }
    elif place is not None:
        # An event's range: the whole horizon of its chain, which may not be
        # MOSMIX at all.
        try:
            raw = service._station_forecast(place, mosmix.FULL_HORIZON_HOURS)
        except Exception as exc:  # noqa: BLE001 - every model of the chain failed
            logger.error("Forecast for %s unavailable: %s", place.name, exc)
            raise PointError(502, "The forecast for this event is unavailable right now") from exc
        sources = raw.get("sources")
        series = service.scored_series(raw.get("points") or [], lang, profile, place.tz, where=(place.latitude, place.longitude))
        issued = raw["issued"].isoformat() if raw.get("issued") else None
    else:
        # A point: the instance's chain there, as for an event (2026-11-29);
        # the venue's own time range: the venue's.
        if point_place is not None:
            here = point_place[0]
        else:
            here = venue_place()
        try:
            if point_place is None and (here.sources is None or here.sources.mosmix_only):
                # The venue alone on MOSMIX: its station's whole run, as before.
                if not mosmix.is_cached(station.id):
                    _charge()
                raw = mosmix.fetch_station(station.id)
            else:
                raw = service._station_forecast(here, mosmix.FULL_HORIZON_HOURS)
        except PointError:
            raise
        except Exception as exc:  # noqa: BLE001 - every model of the chain failed
            logger.error("Forecast for point %s unavailable: %s", here.name, exc)
            raise PointError(502, "The forecast for this place is unavailable right now") from exc
        sources = raw.get("sources")
        series = service.scored_series(raw.get("points") or [], lang, profile, here.tz, where=(here.latitude, here.longitude))
        issued = raw["issued"].isoformat() if raw.get("issued") else None
        coords = raw.get("coordinates")
        if coords and station is not None:
            # The KML's decimal position beats the catalogue's whole minutes.
            station = stations.Station(
                id=station.id,
                name=station.name,
                latitude=coords["latitude"],
                longitude=coords["longitude"],
                elevation=coords.get("elevation", station.elevation),
            )
            distance = round(stations.distance_km(latitude, longitude, station.latitude, station.longitude), 1)

    by_hour = {datetime.fromisoformat(entry["time"]).astimezone(timezone.utc): entry for entry in series}

    hours: List[Dict[str, Any]] = []
    at = window_from
    while at < window_to:
        hours.append(_hour_entry(by_hour.get(at), at, core_from <= at < core_to))
        at += HOUR

    spot = place or (point_place[0] if point_place is not None else venue_place())
    # "Now" outside the venue is the forecast for the hour we are in -- said so.
    if observed_now is None:
        current_hour = by_hour.get(now)
        if current_hour is not None:
            entry = _hour_entry(current_hour, now, True)
            observed_now = {
                "time": entry["time"],
                "source": "forecast",
                "score": entry["score"],
                "band": entry["band"],
                "band_key": entry["band_key"],
                "color": entry["color"],
                "advice": _said([current_hour], lang, profile, spot) or _band(entry["score"], lang, profile).get("advice", ""),
                "temperature_c": entry["temperature_c"],
                "weather": entry["weather"],
            }

    # ------------------------------------------------------------ status
    known = sorted(by_hour)
    covered = sum(1 for h in hours if h["in_range"] and h["score"] is not None)
    total = sum(1 for h in hours if h["in_range"])
    available_from = None
    if not ranged:
        status = "live"
    elif covered == total:
        status = "complete"
    elif covered:
        status = "partial"
    elif core_to <= now:
        status = "past"
    else:
        status = "pending"
        # MOSMIX reaches ~240 h past each run, and runs land a few hours after
        # they are issued: the event's first hour comes into view about then.
        horizon = (known[-1] - known[0]) if len(known) > 1 else timedelta(hours=mosmix.FULL_HORIZON_HOURS)
        horizon = max(horizon, timedelta(hours=mosmix.FULL_HORIZON_HOURS))
        available_from = (core_from - horizon + timedelta(hours=4)).astimezone(_tz()).isoformat()

    warnings: List[Dict[str, Any]] = []
    if near_venue:
        try:
            warnings = _warnings_for(window_from, window_to, lang, payload, place)
        except Exception as exc:  # noqa: BLE001 - the forecast stands without them
            logger.error("Warnings for the point forecast unavailable: %s", exc)
            degraded.append("warnings unavailable")

    if place is not None:
        checked = place.warncells and not dwd_warnings.old_since(list(place.warncells), lang)
        warnings_scope = place.name if checked else None
    else:
        warnings_scope = settings.location.name if near_venue else None

    local = lambda moment: moment.astimezone(_tz()).isoformat()  # noqa: E731
    if venue:
        zone_name = place.timezone if place is not None else settings.location.timezone
    else:
        zone_name = point_place[0].timezone
    # DWD is credited where its data is in the answer: MOSMIX, its warnings,
    # or the venue's own station; a point abroad on global models is not.
    uses_dwd = venue or bool(warnings) or service.uses_dwd(sources)
    return {
        "mode": ("event" if place is not None else "venue") if venue else "point",
        "place": place_name,
        "station": {**station.to_dict(), "distance_km": distance} if station is not None else None,
        "models": _models_used(sources),
        "credits": service.credits(sources)[0 if uses_dwd else 1:],
        "requested": None if venue else {"latitude": latitude, "longitude": longitude},
        "window": {
            "ranged": ranged,
            "start": local(core_from),
            "end": local(core_to),
            "from": local(window_from),
            "to": local(window_to),
            "margin_hours": margin,
        },
        "status": status,
        "available_from": available_from,
        "now": observed_now,
        "summary": _summary(
            hours, lang, profile,
            _said([e for at, e in by_hour.items() if core_from <= at < core_to], lang, profile, spot),
        ),
        "profile": profile.to_dict(),
        "hours": hours,
        "warnings": warnings,
        "warnings_scope": warnings_scope,
        "issued_at": issued,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "timezone": zone_name,
        "language": lang,
        "degraded": degraded,
        "attribution": service.attribution(sources, dwd=uses_dwd),
    }


def _models_used(sources: Optional[Dict[str, Any]]) -> List[str]:
    """The forecast models the hours came from, in order, by name; MOSMIX
    alone when there is no chain."""
    if not sources or sources.get("mosmix_only", False) and not sources.get("segments"):
        return ["DWD MOSMIX-L"]
    names: List[str] = []
    for segment in sources.get("segments") or []:
        name = segment.get("name") or segment.get("model")
        if name and name not in names:
            names.append(name)
    return names or ["DWD MOSMIX-L"]
