"""The example day behind "How it works" on the front page (2026-11-29).

The front page used to wait for /api/events (every event scored, the featured
one for all 32 outfits) before it could draw the ring, the figure and the
hour-by-hour bar, and a cold server takes seconds for that. Those three only
explain the score, so they now show one made-up summer day instead: warm in
the morning, hot by mid-afternoon, a thunder shower at six, a mild night.
That day teaches more than whatever the featured con has today (in November
every outfit scores the same), and it needs no weather data at all.

The weather is fixed; the scores are not. Everything is scored by the same
code as a real forecast (service.scored_series, events._stats), so the demo
moves with every change to the score. Answers are cached per language.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Any, Dict, List, Tuple
from zoneinfo import ZoneInfo

from app.cons import profiles
from app.weather import fsi, service
from app.models import WeatherPoint

#: The example day starts at this local hour and runs for 24 hours.
START_HOUR = 8
#: A fixed date, only so the maths has one: the page moves the hours onto
#: today's date (overview.js, demoHours).
DAY = datetime(2026, 7, 18, START_HOUR, tzinfo=timezone.utc)
EXAMPLE_SUITS = ("fullsuit", "partial", "none")
#: The hours are clock hours wherever the visitor is: no zone of their own.
CLOCK = ZoneInfo("UTC")

# Local hour -> temperature, dewpoint (deg C), wind, gust (m/s), rain (mm),
# rain probability (%), cloud (%), WMO weather code.
_HOURS: Tuple[Tuple[int, float, float, float, float, float, float, float, int], ...] = (
    (8, 20.5, 15.5, 2.0, 4.0, 0.0, 5, 15, 1),
    (9, 22.5, 15.8, 2.5, 5.0, 0.0, 5, 15, 1),
    (10, 24.5, 15.8, 3.0, 6.0, 0.0, 5, 20, 1),
    (11, 26.5, 15.5, 3.0, 7.0, 0.0, 5, 20, 1),
    (12, 28.0, 15.5, 3.5, 7.5, 0.0, 10, 25, 2),
    (13, 29.5, 15.5, 3.5, 8.0, 0.0, 10, 30, 2),
    (14, 30.5, 16.0, 3.5, 8.5, 0.0, 15, 35, 2),
    (15, 31.0, 16.5, 4.0, 9.0, 0.0, 25, 45, 2),
    (16, 30.5, 17.5, 4.0, 10.0, 0.0, 40, 60, 3),
    (17, 28.5, 18.0, 5.0, 14.0, 0.4, 60, 80, 80),
    (18, 22.5, 18.5, 7.0, 19.0, 5.5, 85, 95, 95),
    (19, 21.0, 18.0, 4.5, 11.0, 1.8, 70, 90, 61),
    (20, 21.0, 17.0, 2.5, 6.0, 0.1, 30, 60, 3),
    (21, 20.5, 16.5, 2.0, 4.0, 0.0, 10, 40, 2),
    (22, 20.0, 16.0, 1.5, 3.0, 0.0, 5, 25, 1),
    (23, 19.5, 15.5, 1.5, 3.0, 0.0, 5, 15, 0),
    (0, 19.0, 15.5, 1.5, 3.0, 0.0, 5, 10, 0),
    (1, 18.5, 15.5, 1.5, 3.0, 0.0, 5, 10, 0),
    (2, 18.0, 15.0, 1.5, 3.0, 0.0, 5, 10, 0),
    (3, 17.5, 15.0, 1.5, 2.5, 0.0, 5, 10, 0),
    (4, 17.0, 14.5, 1.0, 2.5, 0.0, 5, 10, 0),
    (5, 17.0, 14.5, 1.0, 2.5, 0.0, 5, 10, 0),
    (6, 17.5, 14.8, 1.5, 3.0, 0.0, 5, 10, 1),
    (7, 19.0, 15.0, 1.5, 3.5, 0.0, 5, 15, 1),
)


def _humidity(temp: float, dew: float) -> float:
    """Relative humidity from temperature and dewpoint (Magnus)."""
    def vapour(t: float) -> float:
        return 6.112 * math.exp(17.62 * t / (243.12 + t))
    return round(min(100.0, 100.0 * vapour(dew) / vapour(temp)), 1)


def _sun(hour: int, cloud: float) -> Tuple[float, float]:
    """Global radiation (W/m^2) and sunshine minutes for a July day in
    central Europe (sunrise ~5, noon ~13 local), dimmed by the cloud."""
    height = math.sin(math.pi * (hour + 0.5 - 5.0) / 16.0) if 5 <= hour < 21 else 0.0
    clear = max(0.0, 880.0 * height)
    share = 1.0 - 0.75 * (cloud / 100.0) ** 3.4
    return round(clear * share), (round(60 * (1 - cloud / 100.0)) if clear > 20 else 0)


def points() -> List[WeatherPoint]:
    """The example day, hour by hour."""
    out = []
    for i, (hour, temp, dew, wind, gust, rain, prob, cloud, code) in enumerate(_HOURS):
        radiation, sunshine = _sun(hour, cloud)
        out.append(WeatherPoint(
            time=DAY + timedelta(hours=i),
            temperature=temp,
            dewpoint=dew,
            humidity=_humidity(temp, dew),
            wind_speed=wind,
            wind_gust=gust,
            wind_direction=250.0,
            pressure=1014.0 - (2.0 if 16 <= hour <= 19 else 0.0),
            cloud_cover=cloud,
            precipitation=rain,
            precipitation_prob=prob,
            solar_radiation=radiation,
            sunshine_minutes=sunshine,
            visibility=30000.0 if not rain else 8000.0,
            weather_code=code,
            source="demo",
        ))
    return out


def _day_score(series: List[Dict[str, Any]], lang: str, profile: profiles.SuitProfile) -> Dict[str, Any]:
    """The outfit's score for the day, as an event day is scored (its core
    hours, events.DAY_FROM to DAY_TO, averaged by events._stats)."""
    from app.cons import events  # late: events imports a lot, and imports us never

    core = [
        entry for entry, (hour, *_rest) in zip(series, _HOURS)
        if events.DAY_FROM <= hour < events.DAY_TO
    ]
    stats = events._stats(core, lang, profile)  # noqa: SLF001 - the same maths on purpose
    return {key: stats[key] for key in ("score", "label", "color", "band_key")}


def _hour_columns(series: List[Dict[str, Any]]) -> Dict[str, Any]:
    """An outfit's own hour by hour (2026-11-30: the bar used to stay the
    full suit's whatever was picked), as columns to keep 35 outfits small:
    the score, each part's score and the part that cost the hour the most.
    The page lays these over next_hours (overview.js, hoursFor)."""
    from app.cons import events

    cards = [events._hour_card(entry) for entry in series]  # noqa: SLF001
    keys = sorted({key for card in cards for key in (card.get("parts") or {})})
    return {
        "score": [card["score"] for card in cards],
        "costs_most": [card["costs_most"] for card in cards],
        "parts": {key: [(card.get("parts") or {}).get(key) for card in cards] for key in keys},
    }


@lru_cache(maxsize=4)
def payload(lang: str = "en") -> Dict[str, Any]:
    """What "How it works" draws: the bands and the parts' weights (the ring
    and the scale), each outfit's score for the day (the ring and the
    figure), and the day hour by hour with each part's own score (the bar
    and the rows under it). The shape of /api/events where they overlap, so
    the page draws either."""
    from app.cons import events

    day = points()
    full = profiles.preset("fullsuit")
    hours = [events._hour_card(entry) for entry in service.scored_series(day, lang, full, CLOCK)]  # noqa: SLF001
    outfits: List[Tuple[str, profiles.SuitProfile]] = [(key, profiles.preset(key)) for key in EXAMPLE_SUITS]
    for mask in range(1 << len(profiles.PARTS)):
        chosen = [part for i, part in enumerate(profiles.PARTS) if mask & (1 << i)]
        outfits.append((",".join(sorted(chosen)) or "-", profiles.from_parts(chosen)))
    suits = {}
    for key, suit in outfits:
        series = service.scored_series(day, lang, suit, CLOCK)
        suits[key] = dict(_day_score(series, lang, suit), hours=_hour_columns(series))
    return {
        "demo": True,
        "start_hour": START_HOUR,
        "bands": fsi.band_scale(lang, full),
        "weights": fsi.weight_scale(lang),
        "featured": {
            "slug": None,
            "next_hours": hours,
            "by_suit": {"basis": "event", "suits": suits},
        },
    }
