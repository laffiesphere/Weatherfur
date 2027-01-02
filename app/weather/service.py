"""Assembles observations, forecast, warnings and FSI into one API payload.

The frontend makes a single request to ``/api/summary`` and gets everything it
needs, so a page load is one round trip and the DWD sources stay behind the
cache.
"""

from __future__ import annotations

import logging
import math
from collections import Counter
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from app.cons import profiles
from app.weather import allergy, fsi, measurements, verdict
from app.config import settings
from app.dwd import mosmix, observations, pollen, radar
from app.weather import observing, outages
from app.dwd import warnings as dwd_warnings
from app import worldwarn
from app.worldwarn import meteoalarm
from app.weather.meteo import beaufort, is_daylight, sun_times, wind_direction_name
from app.models import OBSERVED_SOURCES, WeatherPoint, Warning
from app.cons.places import Place, venue
from app.cons.profiles import SuitProfile
from app.providers import chain
from app.i18n import normalise as normalise_lang, t
from app.weather.weather_codes import describe

logger = logging.getLogger(__name__)


@lru_cache(maxsize=4)
def _tz(name: str) -> ZoneInfo:
    return ZoneInfo(name)


def _local_tz() -> ZoneInfo:
    return _tz(settings.location.timezone)


def _total(values: List[Optional[float]]) -> Optional[float]:
    """The sum of the known values, None if there are none."""
    known = [v for v in values if v is not None]
    return round(sum(known), 1) if known else None


def _scaled_max(values: List[Optional[float]], factor: float) -> Optional[float]:
    """The largest known value times ``factor``, None if there are none."""
    known = [v for v in values if v is not None]
    return round(max(known) * factor, 1) if known else None


#: Where a forecast is for, as (latitude, longitude): enough to know when the
#: sun is up there.
Where = Optional[Tuple[float, float]]


@lru_cache(maxsize=2048)
def _sun(day: str, tz: ZoneInfo, where: Tuple[float, float]) -> Dict[str, Optional[str]]:
    """A local day's sunrise and sunset, for the night in the hourly chart."""
    found = sun_times(datetime.fromisoformat(day).date(), tz, where[0], where[1])
    return {name: at.isoformat(timespec="seconds") if at else None for name, at in found.items()}


def _is_day(moment: datetime, tz: Optional[ZoneInfo] = None, where: Where = None) -> bool:
    """Whether the sun is up, for a sun or a moon icon and the hour's
    ``is_day``. With the place's coordinates it is the sun's real height
    (sunset at 16:00 in a Berlin December, 22:00 in a Helsinki June); without
    them the old rough guess, 06:00 to 21:00 local."""
    if where is not None:
        return is_daylight(moment, where[0], where[1])
    return 6 <= moment.astimezone(tz or _local_tz()).hour < 21


def hour_now() -> datetime:
    """The hour we are currently in. Shared with the public API.

    The forecast keeps the hours of today that have already gone by so the
    charts can grey them out, which means anything that answers "what should I
    do next" -- the best and worst stretches, a day's best hour -- has to say
    explicitly that it means from here on.
    """
    return datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)


def _serialise_point(
    point: WeatherPoint, lang: str = "en", tz: Optional[ZoneInfo] = None, where: Where = None
) -> Dict[str, Any]:
    tz = tz or _local_tz()
    data = point.to_dict()
    local = point.time.astimezone(tz)
    data["time_local"] = local.isoformat()
    data["hour"] = local.strftime("%H:%M")
    day = _is_day(point.time, tz, where)
    data["is_day"] = day
    data["weather"] = describe(point.weather_code, day, lang)
    data["beaufort"] = beaufort(point.wind_speed)
    data["wind_direction_name"] = wind_direction_name(point.wind_direction)
    if point.wind_speed is not None:
        data["wind_speed_kmh"] = round(point.wind_speed * 3.6, 1)
    if point.wind_gust is not None:
        data["wind_gust_kmh"] = round(point.wind_gust * 3.6, 1)
    return data


def _series_detail(
    point: WeatherPoint, lang: str = "en", tz: Optional[ZoneInfo] = None, where: Where = None
) -> Dict[str, Any]:
    """The conditions behind one bar of the hourly chart.

    Clicking a bar opens these, so every hour the frontend draws carries them,
    day cards included -- and the public forecast reads them too, which is why
    it no longer runs out of weather detail past +48 h. Only the fields that
    panel shows, to keep the aggregate from doubling in size.
    """
    tz = tz or _local_tz()
    local = point.time.astimezone(tz)
    day = _is_day(point.time, tz, where)
    weather = describe(point.weather_code, day, lang)
    return {
        "time_local": local.isoformat(),
        "hour": local.strftime("%H:%M"),
        # Sun up or down in this hour, for a night icon on the page: the
        # place's real sunrise and sunset when the caller says where.
        "is_day": day,
        "icon": weather["icon"],
        "weather": weather,
        "temperature": point.temperature,
        "humidity": point.humidity,
        "wind_speed_kmh": round(point.wind_speed * 3.6, 1)
        if point.wind_speed is not None
        else None,
        "wind_gust_kmh": round(point.wind_gust * 3.6, 1)
        if point.wind_gust is not None
        else None,
        "wind_direction_name": wind_direction_name(point.wind_direction),
        "precipitation": point.precipitation,
        "precipitation_prob": point.precipitation_prob,
        "thunder_prob": point.thunder_prob,
        "cloud_cover": point.cloud_cover,
        # Only where it is: most hours are not worth the extra key.
        **({"wet_ground": True} if fsi.wet_ground(point) else {}),
    }


def _mean(values: List[float]) -> Optional[float]:
    return round(sum(values) / len(values), 1) if values else None


def _mean_wind_direction(points: List[WeatherPoint]) -> Optional[float]:
    """Where the wind blew from over a day, as one bearing.

    Averaged as vectors and weighted by speed: the arithmetic mean of 350 deg
    and 10 deg is due south, the exact opposite of the truth, and a calm hour
    should not pull the figure around as hard as a windy one.
    """
    east = north = 0.0
    for point in points:
        if point.wind_direction is None:
            continue
        speed = point.wind_speed if point.wind_speed is not None else 1.0
        angle = math.radians(point.wind_direction)
        east += speed * math.sin(angle)
        north += speed * math.cos(angle)

    # Winds that cancel out exactly leave no direction worth naming.
    if abs(east) < 1e-9 and abs(north) < 1e-9:
        return None
    # Wrapped again after rounding: a hair under north rounds up to 360.0, and
    # the API should report that as 0.
    return round(math.degrees(math.atan2(east, north)) % 360.0, 1) % 360.0


#: How far below the day's peak an hour may sit and still belong to the same
#: stretch. Half a point is inside the noise of the forecast itself.
PEAK_TOLERANCE = 0.5


def _peak_window(
    scored: List[tuple], best: bool, tz: ZoneInfo
) -> Optional[Dict[str, Any]]:
    """The stretch of hours around the day's best (or worst) hour.

    A single hour is a poor answer to "when should I suit up": the hours either
    side are usually just as good, and naming only the peak made the row read
    like a train departure. Grow outwards from the peak while the score stays
    within ``PEAK_TOLERANCE`` of it, so the row names a window to plan around.
    """
    if not scored:
        return None

    order = range(len(scored))
    index = (max if best else min)(order, key=lambda i: scored[i][1])
    peak = scored[index][1]
    inside = (
        (lambda score: score >= peak - PEAK_TOLERANCE)
        if best
        else (lambda score: score <= peak + PEAK_TOLERANCE)
    )

    def adjacent(earlier: WeatherPoint, later: WeatherPoint) -> bool:
        # Elapsed hours are filtered out before we get here, but a gap in the
        # forecast must still break the stretch rather than be papered over.
        return later.time - earlier.time == timedelta(hours=1)

    first = last = index
    while first > 0 and inside(scored[first - 1][1]) and adjacent(
        scored[first - 1][0], scored[first][0]
    ):
        first -= 1
    while last + 1 < len(scored) and inside(scored[last + 1][1]) and adjacent(
        scored[last][0], scored[last + 1][0]
    ):
        last += 1

    return {
        # ISO, not "HH:MM": the reader chooses 24- or 12-hour clock, and only
        # the frontend knows which.
        "start": scored[first][0].time.astimezone(tz).isoformat(),
        "end": (scored[last][0].time + timedelta(hours=1)).astimezone(tz).isoformat(),
        "hours": last - first + 1,
        # Named as in _longest_run, so both kinds of window read the same.
        "peak_score": peak,
    }


def _good_from() -> float:
    """The lowest score that counts as good for suiting: the "good" band."""
    return settings.fsi.thresholds.get("good", 7.0)


def _avoid_below() -> float:
    """Below this an hour is one to avoid: the "poor" and "bad" bands."""
    return settings.fsi.thresholds.get("fair", 5.0)


def _band_runs(scored: List[tuple], keep, good: bool, tz: ZoneInfo) -> List[Dict[str, Any]]:
    """Every unbroken stretch of hours whose score passes ``keep``, in order.

    Absolute, where the day's "best" and "worst" stretches were relative: on a
    day that never gets past Fair, the best stretch was still called the best,
    and on a perfect day the worst stretch was still a warning. These name hours
    by what they are -- good for suiting, or ones to avoid -- or nothing at all.
    """
    runs: List[List[tuple]] = []
    previous = None  # the last hour looked at, kept or not
    for point, score in scored:
        if keep(score):
            # An hour that failed, or a gap in the forecast, ends the stretch.
            joins = (
                runs
                and previous is not None
                and previous[0] is runs[-1][-1][0]
                and point.time - previous[0].time == timedelta(hours=1)
            )
            if joins:
                runs[-1].append((point, score))
            else:
                runs.append([(point, score)])
        previous = (point, score)

    return [
        {
            "start": run[0][0].time.astimezone(tz).isoformat(),
            "end": (run[-1][0].time + timedelta(hours=1)).astimezone(tz).isoformat(),
            "hours": len(run),
            # Named as in the other windows: the best hour of a good stretch,
            # the worst of one to avoid.
            "peak_score": (max if good else min)(score for _, score in run),
        }
        for run in runs
    ]


def _good_runs(scored: List[tuple], tz: ZoneInfo) -> List[Dict[str, Any]]:
    return _band_runs(scored, lambda score: score >= _good_from(), True, tz)


def _avoid_runs(scored: List[tuple], tz: ZoneInfo) -> List[Dict[str, Any]]:
    return _band_runs(scored, lambda score: score < _avoid_below(), False, tz)


def _windows_overlap(a: Optional[Dict[str, Any]], b: Optional[Dict[str, Any]]) -> bool:
    """True when two windows share at least one hour."""
    if not a or not b:
        return False
    # Parsed, not compared as text: on the night the clocks change, one day's
    # timestamps carry two different offsets and stop sorting as strings.
    start_a, end_a, start_b, end_b = (
        datetime.fromisoformat(w[k]) for w, k in ((a, "start"), (a, "end"), (b, "start"), (b, "end"))
    )
    return start_a < end_b and start_b < end_a


def _dominant_code(points: List[WeatherPoint]) -> Optional[int]:
    """Pick the ww code that best represents a day.

    Rain and thunder are what people need to know about, so they outrank cloud
    cover -- but only once they last more than a single hour, otherwise one
    passing shower would label an otherwise sunny day as wet. With no
    significant weather we take the most common sky condition, not the worst,
    so a day with eleven hours of sun does not get filed as "Overcast".
    """
    codes = [p.weather_code for p in points if p.weather_code is not None]
    if not codes:
        return None

    significant = [c for c in codes if c >= 45]
    if len(significant) >= 2:
        return max(significant)

    counts = Counter(codes)
    most_common = max(counts.values())
    return min(code for code, count in counts.items() if count == most_common)


def _daily_summary(
    points: List[WeatherPoint],
    scores: Dict[str, float],
    extremes: Dict[str, Dict[str, float]],
    lang: str = "en",
    tz: Optional[ZoneInfo] = None,
    pollen_at: Optional[Any] = None,
    *,
    series: Optional[List[Dict[str, Any]]] = None,
    profile: Optional[SuitProfile] = None,
    seed: str = "",
    where: Where = None,
) -> List[Dict[str, Any]]:
    """Group the hourly forecast into per-day cards.

    Daytime figures (07:00-22:00 local) drive the fursuiting numbers, because
    that is when anyone is actually outside in suit. With an allergy
    (``pollen_at``, app/allergy.Loads.at) each day also says its worst pollen.
    With the scored ``series`` each day also gets its words (app/weather/verdict.py):
    a verdict for the hours still ahead, and its morning, afternoon and evening.
    """
    scored_hours = {entry["time"]: entry for entry in series or []}
    tz = tz or _local_tz()
    now = hour_now()
    by_day: Dict[str, List[WeatherPoint]] = {}
    for point in points:
        by_day.setdefault(point.time.astimezone(tz).date().isoformat(), []).append(point)

    days: List[Dict[str, Any]] = []
    for day, day_points in sorted(by_day.items()):
        temps = [p.temperature for p in day_points if p.temperature is not None]
        daytime = [p for p in day_points if 7 <= p.time.astimezone(tz).hour <= 22]
        # "Best hour" is advice, so an hour that has already gone by cannot win
        # it -- the bars still show those hours, greyed, for context.
        pool = daytime or day_points
        ahead = [p for p in pool if p.time >= now] or pool
        scored = [(p, scores[p.time.isoformat()]) for p in ahead if p.time.isoformat() in scores]
        best = max(scored, key=lambda item: item[1], default=None)
        worst = min(scored, key=lambda item: item[1], default=None)

        dominant = _dominant_code(daytime or day_points)

        # Every hour of the day, so each card can carry its own bar chart.
        series = [
            {
                "time": p.time.isoformat(),
                "hour": p.time.astimezone(tz).strftime("%H"),
                "score": scores[p.time.isoformat()],
                "color": _score_color(scores[p.time.isoformat()]),
                "temperature": p.temperature,
                # Icons above the bars show how the weather builds through the day.
                "icon": describe(p.weather_code, _is_day(p.time, tz, where), lang)["icon"],
                "is_day": _is_day(p.time, tz, where),
            }
            for p in day_points
            if p.time.isoformat() in scores
        ]

        recorded = extremes.get(day, {})
        direction = _mean_wind_direction(day_points)

        best_window = _peak_window(scored, True, tz)
        worst_window = _peak_window(scored, False, tz)
        # On a flat day -- or late in one, with only a few hours left to forecast
        # -- the two windows grow over the same hours, and the row read "Best
        # 20:00-23:00, Worst 20:00-23:00". Comparing the whole dicts missed it,
        # because the two still differ in their peak score. Any shared hour means
        # there is no distinct worst stretch, and the day is reported as steady.
        if _windows_overlap(best_window, worst_window):
            worst_window = None

        good = _good_runs(scored, tz)

        days.append(
            {
                "date": day,
                "weekday": datetime.fromisoformat(day).strftime("%A"),  # frontend re-formats per locale
                # The first and last day of the horizon are only part-covered,
                # so the frontend can label them instead of showing a
                # misleading one-hour "high and low".
                "hour_count": len(day_points),
                "partial": len(day_points) < 12,
                "series": series,
                "temp_max": recorded.get("temp_max", max(temps) if temps else None),
                "temp_min": recorded.get("temp_min", min(temps) if temps else None),
                # None, not 0, when no hour says (2026-11-29): a MOSMIX
                # station outside Europe has no rain at all, and "0 mm, 0 %"
                # was a dry forecast nobody made.
                "precipitation": _total([p.precipitation for p in day_points]),
                "precipitation_prob": max(
                    (p.precipitation_prob for p in day_points if p.precipitation_prob is not None),
                    default=None,
                ),
                "thunder_prob": max(
                    (p.thunder_prob for p in day_points if p.thunder_prob is not None),
                    default=None,
                ),
                "wind_speed_kmh": _mean(
                    [p.wind_speed * 3.6 for p in day_points if p.wind_speed is not None]
                ),
                "wind_gust_kmh": _scaled_max([p.wind_gust for p in day_points], 3.6),
                "wind_direction": direction,
                "wind_direction_name": wind_direction_name(direction),
                "humidity": _mean([p.humidity for p in day_points if p.humidity is not None]),
                # None, not 0, for a day no source says anything about: native
                # ICON output has no sunshine duration, and "0 h of sun" would
                # be a forecast it never made.
                "sunshine_hours": round(
                    sum(p.sunshine_minutes or 0.0 for p in day_points) / 60.0, 1
                )
                if any(p.sunshine_minutes is not None for p in day_points)
                else None,
                "weather": describe(dominant, True, lang),
                # Best and worst are taken from 07:00-22:00, the hours anyone is
                # realistically outside in suit.
                "fsi_max": best[1] if best else None,
                "fsi_best_hour": best[0].time.astimezone(tz).strftime("%H:%M") if best else None,
                "fsi_min": worst[1] if worst else None,
                "fsi_worst_hour": worst[0].time.astimezone(tz).strftime("%H:%M") if worst else None,
                # The stretch each peak sits in, which is what the day row shows.
                "fsi_best_window": best_window,
                "fsi_worst_window": worst_window,
                # What the day row shows: the stretches good for suiting and the
                # ones to avoid, by the band they are in rather than by how they
                # compare with the rest of the day. Fair hours are neither.
                "fsi_good_windows": good,
                "fsi_good_all_day": bool(scored) and len(good) == 1 and good[0]["hours"] == len(scored),
                "fsi_avoid_windows": _avoid_runs(scored, tz),
                "fsi_avg": _mean([score for _, score in scored]),
            }
        )
        if where is not None:
            days[-1]["sun"] = _sun(day, tz, where)
        if series is not None:
            # In words: the rest of the day as its row is scored, and its parts.
            ahead_hours = [scored_hours[p.time.isoformat()] for p, _score in scored]
            day_hours = [scored_hours[p.time.isoformat()] for p in day_points if p.time.isoformat() in scored_hours]
            days[-1]["verdict"] = verdict.for_hours(ahead_hours, lang, profile, tz, seed, "day")
            # The night after the day is the next date's 00:00 to 06:00.
            after = (datetime.fromisoformat(day) + timedelta(days=1)).date().isoformat()
            night_hours = [
                scored_hours[p.time.isoformat()]
                for p in by_day.get(after, [])
                if p.time.isoformat() in scored_hours and p.time.astimezone(tz).hour < 6
            ]
            days[-1]["day_parts"] = verdict.day_parts(day_hours, lang, profile, tz, seed, night_hours, where)
        if pollen_at is not None:
            loads = [load for load in (pollen_at(p.time) for p in day_points) if load]
            worst = min(loads, key=lambda load: load["score"], default=None)
            days[-1]["pollen"] = (
                {"species": worst["species"], "level": worst["level"]} if worst else None
            )
    return days


SUITABLE = 5.0  # at or above this an hour counts as worth going out in

#: Colours live in app/weather/fsi.py so the scale is defined exactly once.
_score_color = fsi.band_color


def _longest_run(
    points: List[WeatherPoint],
    scores: Dict[str, float],
    suitable: bool,
    within_hours: int,
    tz: Optional[ZoneInfo] = None,
) -> Optional[Dict[str, Any]]:
    """Longest unbroken stretch of hours that is (or is not) worth going out in.

    ``suitable=True`` gives the best window to plan around; ``suitable=False``
    gives the stretch to warn people away from.
    """
    tz = tz or _local_tz()
    now = hour_now()
    cutoff = now + timedelta(hours=within_hours)
    # Bounded at both ends: the series carries elapsed hours for the charts, and
    # a window that opened this morning is no use to anyone reading this now.
    candidates = [p for p in points if now <= p.time <= cutoff and p.time.isoformat() in scores]

    best_run: List[WeatherPoint] = []
    current: List[WeatherPoint] = []
    for point in candidates:
        if (scores[point.time.isoformat()] >= SUITABLE) == suitable:
            current.append(point)
            if len(current) > len(best_run):
                best_run = list(current)
        else:
            current = []

    if not best_run:
        return None

    run_scores = [scores[p.time.isoformat()] for p in best_run]
    start = best_run[0].time.astimezone(tz)
    end = (best_run[-1].time + timedelta(hours=1)).astimezone(tz)
    return {
        # ISO, not a formatted string: weekday names have to follow the
        # reader's language, which only the frontend knows.
        "start": start.isoformat(),
        "end": end.isoformat(),
        "same_day": end.date() == start.date(),
        "hours": len(best_run),
        "peak_score": max(run_scores) if suitable else min(run_scores),
    }


def _next_day_runs(
    points: List[WeatherPoint], scores: Dict[str, float], tz: Optional[ZoneInfo] = None
) -> Dict[str, Any]:
    tz = tz or _local_tz()
    now = hour_now()
    cutoff = now + timedelta(hours=24)
    scored = [
        (p, scores[p.time.isoformat()])
        for p in points
        if now <= p.time < cutoff and p.time.isoformat() in scores
    ]
    return {"good_windows": _good_runs(scored, tz), "avoid_windows": _avoid_runs(scored, tz)}


def _collect(fetch, label: str, default):
    """Run one upstream fetch, degrading to a default instead of failing the page."""
    try:
        return fetch(), None
    except Exception as exc:  # noqa: BLE001
        # No station reports here: "now" is the forecast then, which is not an
        # error. Anything else, and any other source without data, is.
        quiet = label == "observations" and type(exc) is LookupError
        logger.log(logging.WARNING if quiet else outages.level(exc), "Source %s unavailable: %s", label, exc)
        return default, f"{label} unavailable"


def _warnings_issuer(place: Place) -> Optional[Dict[str, str]]:
    """Who the place's official warnings come from: the credit under them."""
    if place.warncells:
        return {"name": "Deutscher Wetterdienst", "short": "DWD", "url": "https://www.dwd.de/warnungen"}
    found = worldwarn.policy.country(place.country)
    if found is None or found.kind == "none":
        return None
    return {"name": found.issuer, "short": found.issuer, "url": found.home,
            **({"credit": found.extra["credit"]} if "credit" in found.extra else {}),
            # The link and the words MeteoAlarm's terms ask for.
            **({"via": {"name": meteoalarm.CREDIT, "url": meteoalarm.HOME, "note": meteoalarm.DISCLAIMER}}
               if found.kind == "meteoalarm" else {})}


def respect_law(payload: Any, country: str) -> Any:
    """The payload as the place's country lets this site show it (app/
    worldwarn/policy.py): without our own words about the weather where
    those would count as a forecast of ours (Japan). In place, returned."""
    if worldwarn.policy.allows(country, "words"):
        return payload

    def strip(node: Any) -> None:
        if isinstance(node, dict):
            node.pop("verdict", None)
            for value in node.values():
                strip(value)
        elif isinstance(node, list):
            for value in node:
                strip(value)

    strip(payload)
    return payload


def _pollen_here(place: Optional[Place] = None) -> List[Dict[str, Any]]:
    """Today's pollen over the place, heaviest species first: DWD's ICON-ART
    in Germany, CAMS Europe elsewhere in Europe, as the admin chose
    (2026-11-29, instance.pollen_source)."""
    from app.cons import instance  # noqa: PLC0415
    from app.providers import cams  # noqa: PLC0415

    place = place or venue()
    source = instance.pollen_source()
    if source == "off":
        return []
    lat, lon = place.latitude, place.longitude
    south, west, north, east = pollen.DOMAIN
    country = str(getattr(place, "country", "") or "").upper()
    german = country == "DE" or (not country and south <= lat <= north and west <= lon <= east)
    if source == "dwd" or (source == "auto" and german):
        return [{**r, "source": "dwd"} for r in pollen.at_point(lat, lon)]
    return cams.at_point(lat, lon)


def _fill_elapsed_gaps(
    points: List[WeatherPoint], place: Optional[Place] = None
) -> List[WeatherPoint]:
    """Put back elapsed hours of today that no forecast we hold covers.

    ``mosmix._merge_history`` remembers the hours a newer run dropped, but only
    for as long as the process lives. After a restart -- a deploy, a reboot, a
    crash -- today's chart begins wherever the current run begins, so a restart
    at 17:00 loses the whole morning until midnight retires the day. That is the
    "the greyed-out hours are sometimes missing" bug: it does not depend on the
    weather or the hour, only on whether this process happened to be running
    when those hours went by.

    The POI report already carries the last ~24 h of *measured* hourly readings,
    so the hole can be filled from what actually happened rather than from
    memory. Only genuine gaps are filled, so a page load with a complete day
    fetches nothing extra, and observed hours are never used to overwrite a
    forecast hour we already have.
    """
    if not points:
        return points
    place = place or venue()
    if not place.station_id:
        return points
    if not place.is_venue and observing.dwd_reports(place.station_id) is False:
        return points  # this station publishes no reports to fill from

    now = hour_now()
    # Same boundary the forecast parser uses, so the two cannot disagree about
    # where "today" starts.
    floor = mosmix.first_hour(now, place.timezone)

    have = {p.time for p in points}
    wanted = []
    stamp = floor
    while stamp <= now:
        if stamp not in have:
            wanted.append(stamp)
        stamp += timedelta(hours=1)
    if not wanted:
        return points

    observed, _ = _collect(
        lambda: observations.fetch_recent(place.station_id), "observations", []
    )
    by_hour = {
        p.time.replace(minute=0, second=0, microsecond=0): p for p in observed or []
    }
    recovered = [by_hour[stamp] for stamp in wanted if stamp in by_hour]
    if not recovered:
        logger.warning(
            "%d elapsed hour(s) of today missing and not in the POI report either",
            len(wanted),
        )
        return points

    logger.info(
        "Filled %d of %d missing elapsed hour(s) from POI observations",
        len(recovered),
        len(wanted),
    )
    return sorted(points + recovered, key=lambda p: p.time)


def _site_settings() -> Dict[str, Any]:
    """The mascot and the basemap, resolved so the frontend has no fallbacks to know."""
    mascot = settings.mascot
    basemap = settings.map
    return {
        "name": settings.site.name,
        "public_url": settings.site.public_url,
        "tip_url": settings.site.tip_url,
        "mascot": {
            "enabled": mascot.enabled,
            "name": mascot.name,
            # Every band gets an answer, so a band nobody drew yet still shows
            # the placeholder rather than a broken image.
            # "danger" is not a band: it stands in for any band while an
            # official warning that is a real hazard -- not fog -- is in force
            # (see MascotSettings).
            "images": {
                key: mascot.images.get(key) or mascot.placeholder
                for key in [band for _, band, _ in fsi.BANDS] + ["danger"]
            },
        },
        "basemap": {
            "url": basemap.basemap_url,
            "attribution": basemap.basemap_attribution,
            "max_zoom": basemap.basemap_max_zoom,
            "invert": basemap.basemap_invert,
        },
    }


#: DWD is credited on every page whatever the chain: the warnings, the radar
#: and the observations are theirs.
DWD_CREDIT = {"text": "Deutscher Wetterdienst (DWD)", "url": "https://opendata.dwd.de", "licence": "GeoNutzV"}


#: "Right now" from an airport report (app/weather/observing.py) rather than DWD.
METAR_CREDIT = {
    "text": "NOAA Aviation Weather Center (METAR)",
    "url": "https://aviationweather.gov",
    "licence": "Public domain (US government)",
}


METEOALARM_CREDIT = {"text": meteoalarm.CREDIT, "url": meteoalarm.HOME, "licence": "CC BY 4.0"}


def credits(
    sources: Optional[Dict[str, Any]], observed: Optional[Dict[str, Any]] = None
) -> List[Dict[str, str]]:
    """Everyone whose data is on the page, DWD first: the models the forecast
    is stitched from, and whoever measured "Right now" when that is not DWD."""
    out = [DWD_CREDIT]
    extra = list((sources or {}).get("credits") or [])
    if (observed or {}).get("source") == "noaa":
        extra.append(METAR_CREDIT)
    for credit in extra:
        if all(credit["text"] != c["text"] for c in out):
            out.append(credit)
    return out


def uses_dwd(sources: Optional[Dict[str, Any]]) -> bool:
    """Whether DWD's forecast data (MOSMIX) is in the answer the chain gave."""
    chain = (sources or {}).get("chain") or {}
    return bool(
        (sources or {}).get("mosmix_only", sources is None)
        or any(
            (link.get("model") if isinstance(link, dict) else link) == "mosmix"
            for link in chain.get("forecast") or []
        )
    )


def attribution(sources: Optional[Dict[str, Any]], dwd: bool = True) -> str:
    """The one-line credit the API carries. Unchanged for MOSMIX alone.
    ``dwd`` False: none of DWD's data is in the answer (a point abroad on
    global models), so it is not credited."""
    rest = [c["text"] for c in credits(sources)[1:]]
    if not dwd:
        return f"Data: {'; '.join(rest) or 'the models named in the answer'}"
    line = "Data: Deutscher Wetterdienst (DWD) OpenData"
    return f"{line}; {'; '.join(rest)}" if rest else line


def scored_series(
    points: List[WeatherPoint],
    lang: str = "en",
    profile: Optional[SuitProfile] = None,
    tz: Optional[ZoneInfo] = None,
    pollen_at: Optional[Any] = None,
    where: Where = None,
) -> List[Dict[str, Any]]:
    """Every hour scored, with the conditions behind it -- see _series_detail.

    Shared by the summary and the point forecast (app/weather/point.py), so an hour at
    the venue and an hour anywhere else are the same shape and the same maths.
    ``pollen_at``: the reader's allergy, hour by hour (app/allergy.Loads.at).
    """
    series = fsi.compute_series(points, lang, profile, pollen_at)
    detail = {p.time.isoformat(): p for p in points}
    for entry in series:
        point = detail.get(entry["time"])
        if point is not None:
            entry.update(_series_detail(point, lang, tz, where))
    return series


def _station_forecast(place: Place, hours: int) -> Dict[str, Any]:
    """The place's forecast from its chain of models (app/providers/chain.py).

    With the default chain -- MOSMIX alone -- this is the MOSMIX run exactly as
    before: the venue keeps today's elapsed hours across runs
    (mosmix._merge_history), every other place is a plain lookup."""
    return chain.forecast(place, hours)


def place_forecast(place: Place) -> Dict[str, Any]:
    """The whole MOSMIX horizon (~10 days) for a place, for event outlooks."""
    return _station_forecast(place, mosmix.FULL_HORIZON_HOURS)


#: Stations whose POI report could not be fetched, and when that was. Most
#: MOSMIX stations publish no observations at all, so without remembering this
#: every page load for an event there would ask DWD for a file that is not
#: there. Retried after an hour, in case it was only a hiccup.
_no_observations: Dict[str, float] = {}
NO_OBSERVATIONS_RETRY = 3600

#: Beyond this a station's latest report no longer stands for "now".
OBSERVATION_MAX_AGE = timedelta(hours=3)


def _current_observation(place: Place) -> Tuple[WeatherPoint, Optional[Dict[str, Any]]]:
    """The newest reading for the place, and the station it is from.

    The configured venue reads its DWD station as it always has. Any other
    place asks app/weather/observing.py: the event's chosen station, or its DWD
    station if that publishes reports, or the nearest METAR."""
    if place.is_venue:
        if not place.station_id:
            raise LookupError(f"no observing station for {place.name}")
        station = {"source": "dwd", "id": place.station_id, "name": place.station_name or place.station_id,
                   "label": "DWD", "km": None, "chosen": True}
        return observations.fetch_current(place.station_id), station
    import time as _time

    key = place.station_id if not place.observed else ":".join(place.observed)
    failed = _no_observations.get(key)
    if failed is not None and _time.time() - failed < NO_OBSERVATIONS_RETRY:
        raise LookupError(f"no observations for {key}")
    try:
        return observing.current(place)
    except Exception:
        _no_observations[key] = _time.time()
        raise


def empty_summary(
    lang: str, place: Place, profile: Optional[SuitProfile] = None
) -> Dict[str, Any]:
    """The summary's shape with no weather in it, built without asking DWD.

    For an event whose forecast has not opened yet, or is over: the page still
    draws its header, its dates and its partner, and says when to come back.
    """
    lang = normalise_lang(lang)
    profile = profile or profiles.default()
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "language": lang,
        "bands": fsi.band_scale(lang, profile),
        "subscore_labels": fsi.subscore_labels(lang),
        "profile": profile.to_dict(),
        "event": {"name": settings.event.name, "short_name": settings.event.short_name},
        "location": {
            "name": place.name,
            "latitude": place.latitude,
            "longitude": place.longitude,
            "timezone": place.timezone,
            "station_id": place.station_id or None,
            "station_name": place.station_name or None,
        },
        "current": None,
        "fsi": None,
        "fsi_series": [],
        "best_window": None,
        "worst_window": None,
        "good_windows": [],
        "avoid_windows": [],
        "daily": [],
        "warnings": [],
        "warnings_scope": None,
        "warnings_old_since": None,
        "pollen": [],
        "radar": radar.radar_info(place.latitude, place.longitude),
        "site": _site_settings(),
        "measurements": [],
        "forecast_issued": None,
        "degraded": [],
        "sources": None,
        "credits": credits(None),
        "attribution": attribution(None),
    }


def _current_with_pressure(
    current_point: Optional[WeatherPoint], points: List[WeatherPoint], lang: str, tz, where: Where = None
) -> Optional[Dict[str, Any]]:
    """"Now", with the air pressure and where it is heading.

    A station report often has no pressure (DWD's POI feed rarely does); the
    forecast's hour stands in then. The tendency is the forecast's change over
    the next day, in hPa (2026-11-23: three hours was a detail few care about;
    whether the pressure falls by tomorrow says if the weather turns).
    """
    if current_point is None:
        return None
    data = _serialise_point(current_point, lang, tz, where)
    now = hour_now()
    ahead = [p for p in points if p.time >= now and p.pressure is not None]
    if data.get("pressure") is None and ahead:
        data["pressure"] = ahead[0].pressure
    later = next((p for p in ahead if p.time >= ahead[0].time + timedelta(hours=24)), None) if ahead else None
    data["pressure_tendency_24h"] = (
        round(later.pressure - ahead[0].pressure, 1) if later is not None else None
    )
    return data


def _rain_for_score(current_point: WeatherPoint, points: List[WeatherPoint]) -> WeatherPoint:
    """The point "now" is scored on: the observation, unless it says nothing
    at all about rain.

    A station report without an amount *and* without a weather code (an own
    sensor, a POI hour with gaps) used to score as dry: 0 mm at no stated
    chance, a 10 for rain. The forecast's hour is the better guess then: its
    amount and chance stand in, for the score only -- "current" still shows
    what was measured. A report with a wet code is handled in the index itself
    (fsi._precipitation_score); a dry code means dry, and is kept.
    """
    if (
        current_point.source not in OBSERVED_SOURCES
        or current_point.precipitation is not None
        or current_point.weather_code is not None
    ):
        return current_point
    hour = next(
        (p for p in points if p.time == current_point.time and p.precipitation is not None),
        None,
    )
    if hour is None:
        return current_point
    return replace(
        current_point,
        precipitation=hour.precipitation,
        precipitation_prob=hour.precipitation_prob,
        thunder_prob=hour.thunder_prob,
        # Scored as the forecast it is, so the reason says "chance", not
        # "measured".
        source=hour.source,
    )


def build_summary(
    lang: str = "en",
    place: Optional[Place] = None,
    profile: Optional[SuitProfile] = None,
    hours: Optional[int] = None,
    allergies: Tuple[str, ...] = (),
    lean: bool = False,
) -> Dict[str, Any]:
    """Everything the page draws, for one place and one suit profile.

    Without a place it is the venue in config.json, and without a profile the
    full suit -- which together are the summary this site has always served.
    ``allergies`` (app/weather/allergy.py) adds the reader's pollen to every score;
    none leaves the summary exactly as it was.

    ``lean`` is for a place that an outside caller named by coordinates (the
    API): the forecast alone. No station report, no official warnings and no
    pollen are looked up, because each is a request upstream (CAMS pollen is
    one to Open-Meteo) for a place nobody listed. "Now" is the forecast's hour.
    """
    lang = normalise_lang(lang)
    place = place or venue()
    profile = profile or profiles.default()
    tz = place.tz
    hours = hours or settings.forecast_hours

    observed_now, current_error = (
        (None, None) if lean else _collect(lambda: _current_observation(place), "observations", None)
    )
    current_point, observed_station = observed_now or (None, None)
    forecast, forecast_error = _collect(
        lambda: _station_forecast(place, hours),
        "forecast",
        {"points": [], "issued": None, "extremes": {}},
    )
    warnings_scope = place.name if place.warncells else None
    warnings_old_since: Optional[datetime] = None
    if lean:
        fetched_warnings, warnings_error, warnings_scope = [], None, None
    elif place.warncells:
        fetched_warnings, warnings_error = _collect(
            lambda: dwd_warnings.fetch_warnings(list(place.warncells), lang=lang), "warnings", []
        )
        warnings_old_since = dwd_warnings.old_since(list(place.warncells), lang)
        if warnings_old_since:
            # What was in force then still helps until it ends, with a note of
            # its age; nothing in it no longer means that there is nothing.
            now = datetime.now(timezone.utc)
            fetched_warnings = [w for w in fetched_warnings or [] if w.end and w.end > now]
        if warnings_error or warnings_old_since:
            warnings_scope = None
    elif place.country and place.country != "DE":
        # Outside Germany: the country's own service, where this site reads
        # it (app/worldwarn, 2026-12-22). None for the scope while nothing
        # could be looked at, so the page does not read silence as "none".
        found, warnings_error = _collect(lambda: worldwarn.for_place(place, lang), "warnings", ([], None))
        fetched_warnings, warnings_scope = found
    else:
        # No warning areas known for this place: say nothing rather than
        # borrow somebody else's.
        fetched_warnings, warnings_error = [], None
    # What is in the air here, not the map of where it is worst. Only the
    # species in season answer, so this is two file reads in summer and none at
    # all in December, both of them cached for six hours behind the daily run.
    pollen_here = (
        _collect(lambda: _pollen_here(place), "pollen", [])[0] if settings.pollen.enabled and not lean else []
    )

    points: List[WeatherPoint] = _fill_elapsed_gaps(forecast.get("points", []), place)
    warning_list: List[Warning] = fetched_warnings or []

    # A report that old is not "now". Most stations report hourly and arrive
    # within two hours; synoptic stations abroad (Warszawa-Okecie) only every
    # six, and their 18 UTC reading would otherwise be shown as "right now"
    # until midnight.
    if current_point is not None and current_point.time < hour_now() - OBSERVATION_MAX_AGE:
        logger.info(
            "Observation for %s is from %s -- too old for 'now', using the forecast",
            place.name,
            current_point.time.isoformat(),
        )
        current_point, observed_station = None, None

    # Fall back to the forecast if the station report is missing -- the hour we
    # are in, not points[0], which is now the first hour of *today*.
    if current_point is None and points:
        now = hour_now()
        current_point = next((p for p in points if p.time >= now), points[-1])

    # The reader's allergy, day by day at this place (None: no allergy).
    loads = allergy.Loads(place, allergies) if allergies else None
    pollen_at = loads.at if loads else None

    where = (place.latitude, place.longitude)
    series = scored_series(points, lang, profile, tz, pollen_at, where)
    scores = {entry["time"]: entry["score"] for entry in series}

    # Warnings ride alongside the score, they do not change it: they are marked
    # on the bars and listed for the reader to weigh themselves.
    scored_now = _rain_for_score(current_point, points) if current_point else None
    current_fsi = (
        fsi.compute(scored_now, lang, profile, pollen_at(scored_now.time) if pollen_at else None)
        if scored_now
        else None
    )
    # The score in words that fit this hour's weather (app/weather/verdict.py). Its line
    # is the advice, too: the band's own knows the score, not the weather.
    seed = verdict.seed_of(place.latitude, place.longitude)
    fsi_now = current_fsi.to_dict() if current_fsi else None
    if fsi_now is not None:
        fsi_now["verdict"] = verdict.for_hour(verdict.entry_of(scored_now, current_fsi), lang, profile, tz, seed)
        nice = f" {t(lang, 'easter.nice')}" if fsi_now.get("easter_egg") == "nice" else ""
        line = verdict.advice_of(fsi_now["verdict"], None, place.country)
        if line:
            fsi_now["advice"] = line + nice

    # A station without observations in the POI feed is not a fault worth a
    # notice: most MOSMIX stations have none, and "now" is then the forecast.
    degraded = [
        e
        for e in (current_error if place.is_venue else None, forecast_error, warnings_error)
        if e
    ]
    sources = forecast.get("sources")
    # A model of the chain that failed while another covered for it.
    degraded += [p for p in (sources or {}).get("problems") or [] if p not in degraded]

    # A lean place abroad on global models has none of DWD's data to credit.
    dwd = uses_dwd(sources) if lean else True
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "language": lang,
        "bands": fsi.band_scale(lang, profile),
        # What the four parts of the score are called. Once, rather than on
        # every hour of the series that carries them -- see compute_series.
        "subscore_labels": fsi.subscore_labels(lang),
        # Which suit the numbers are for, so the page can say so.
        "profile": profile.to_dict(),
        "event": {"name": settings.event.name, "short_name": settings.event.short_name},
        "location": {
            "name": place.name,
            "latitude": place.latitude,
            "longitude": place.longitude,
            "timezone": place.timezone,
            "station_id": place.station_id,
            # The operator's name for the station wins: DWD abbreviates its own
            # to fit a fixed field, and "HAMBURG-FU." is not a place anyone can
            # picture. Theirs is the fallback, so an instance that never set one
            # still says something rather than nothing.
            "station_name": place.station_name or forecast.get("station_name"),
            # Where "now" was measured, when it was: DWD, NOAA (a METAR) or
            # one of the instance's own stations (app/weather/observing.py).
            "observed": observed_station,
        },
        "current": _current_with_pressure(current_point, points, lang, tz, where),
        "fsi": fsi_now,
        "fsi_series": series,
        "best_window": _longest_run(points, scores, suitable=True, within_hours=24, tz=tz),
        "worst_window": _longest_run(points, scores, suitable=False, within_hours=24, tz=tz),
        # The same absolute stretches as the day rows, over the next 24 hours:
        # what the ConOps board marks under its bars.
        **_next_day_runs(points, scores, tz),
        # No separate "hourly" list any more: every scored hour carries its own
        # conditions, which the public forecast and the click-a-bar panel both
        # read. The old one stopped at +48 h and repeated 28 kB of it.
        "daily": _daily_summary(
            points, scores, forecast.get("extremes", {}), lang, tz, pollen_at,
            series=series, profile=profile, seed=seed, where=where,
        ),
        "warnings": [w.to_dict() for w in warning_list],
        # Which warning areas were watched, or None when there are none to
        # watch -- "no warnings" and "nobody checked" are different answers.
        "warnings_scope": warnings_scope,
        # When the listed warnings were read, if that is too long ago to call
        # them current (DWD not answering); None otherwise.
        "warnings_old_since": warnings_old_since.isoformat() if warnings_old_since else None,
        # Where the warnings come from, for the credit under them.
        "warnings_issuer": _warnings_issuer(place),
        # What the country's weather law lets this site show (app/worldwarn/
        # policy.py), enforced by the chain and here (respect_law).
        "forecast_policy": worldwarn.policy.mode_of(place.country),
        # Alongside the warnings rather than among them: DWD issues those, this
        # is our own reading of a research forecast, and the two should never be
        # mistaken for one another. `warn` marks the ones heavy enough to say
        # out loud -- see pollen.WARN_FROM_LEVEL.
        "pollen": pollen_here,
        "radar": radar.radar_info(place.latitude, place.longitude),
        # Look and feel an operator sets in config.json, so a fork for another
        # convention changes a file rather than the code.
        "site": _site_settings(),
        # The newest fresh reading of each of your own sensors at the venue.
        "measurements": measurements.fresh_readings() if place.is_venue else [],
        "forecast_issued": forecast.get("issued").isoformat()
        if forecast.get("issued")
        else None,
        "degraded": degraded,
        # Which models the forecast is stitched from, hour by hour, and whom
        # to credit for them (app/providers/chain.py).
        "sources": sources,
        "credits": credits(sources, observed_station)[0 if dwd else 1:] + (
            [METEOALARM_CREDIT] if warning_list and warning_list[0].source == "meteoalarm" else []),
        "attribution": attribution(sources, dwd=dwd),
    }
    if loads is not None:
        # Only with an allergy, so the summary without one is unchanged.
        payload["subscore_labels"] = {**payload["subscore_labels"], "pollen": t(lang, "sub.pollen")}
        payload["allergy"] = allergy.describe(place, allergies, loads)
    if forecast.get("restricted"):
        payload["restricted"] = forecast["restricted"]
    return respect_law(payload, place.country)
