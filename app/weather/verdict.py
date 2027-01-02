"""Verdicts: a short headline and one line that fit the weather (2026-12-13).

Author: laffiesphere.

The index card used to say the band and one fixed sentence per band, so every
excellent hour read "Perfect suiting conditions", sun or fog, July or February.
This module looks at the weather behind a score and writes something that fits
it, for one hour or for a stretch of hours (a day, a part of a day, a con):

    {"situation": "mild_clear", "headline": "Bright and mild",
     "line": "A great day for the fursuit parade.", "safety": False,
     "cause": "precipitation"}

How it works, in three steps:

1. ``gather`` boils the hours down to plain facts: how warm, how cloudy, how
   wet, how windy, which part of the score cost the most (``fsi.costliest``).
2. ``SITUATIONS`` is a table of situations, each with its condition. It is read
   top-down and the first one whose condition holds wins.
3. ``PHRASES`` holds a few ways to say each situation, in English and German,
   for a full suit, a partial or no suit, and for day, evening or night. One is
   picked from the place, the date and the part of the day, so a page says the
   same thing on every reload but the days of a con do not all read alike.

The hours are the ones ``service.scored_series`` returns (or ``entry_of`` for a
single reading), so the verdict and the score are made from the same numbers.
"""

from __future__ import annotations

import zlib
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple
from zoneinfo import ZoneInfo

from app.cons import profiles
from app.weather import fsi
from app.i18n import normalise, t
from app.weather.meteo import is_daylight, wind_chill
from app.models import FSIResult, WeatherPoint
from app.cons.profiles import SuitProfile
from app.worldwarn import policy

# ------------------------------------------------------------------ facts

#: Parts of a day by the place's clock, as the event page draws them
#: (static/app.js, DAY_PARTS).
DAY_PARTS: Tuple[Tuple[str, int, int], ...] = (("morning", 6, 12), ("afternoon", 12, 18), ("evening", 18, 24))

#: The night after a day: midnight to six of the NEXT calendar day (2026-12-21,
#: the owner), so its hours come from the following day's entries.
NIGHT_PART: Tuple[str, int, int] = ("night", 0, 6)

#: Moves the pick along by part, so the morning and the afternoon of one day
#: do not both open with the same words when the weather stays the same.
PART_OFFSET: Dict[str, int] = {"day": 0, "event": 0, "morning": 0, "afternoon": 1, "evening": 2, "night": 3}

#: Sky words need numbers behind them: "sunny" only with little cloud.
CLEAR_MAX = 40.0  # % cloud cover, at most
GREY_MIN = 75.0  # % cloud cover, at least

#: Wind in m/s, the units of app/weather/fsi.py: a strong gust (~7 Bft) can take a
#: suit head off; a severe one (~9 Bft) brings branches down for everybody.
GUST_STRONG, GUST_SEVERE = 15.0, 20.0
WIND_STRONG, WIND_GALE = 8.0, 13.9
WIND_FRESH, GUST_FRESH = 5.4, 10.0
WIND_STILL = 1.5

#: WMO ww codes for moderate or heavy rain. A report of "light rain" with no
#: amount beside it (a METAR says what falls, not how much) reads as light.
MODERATE_RAIN = (63, 64, 65)

#: deg C: "hot" whatever anyone wears (see _hot).
HOT_FOR_ANYONE = 30.0

#: deg C: from here on water and shade are worth a word even when the heat part
#: of the score is still perfect; up to here a jacket is (Facts.cooling, .jacket).
COOLING_FROM, JACKET_MAX = 22.0, 18.0


def _kind(code: Optional[int]) -> Optional[str]:
    """What a WMO ww code means for us (app/weather/weather_codes.py)."""
    if code is None:
        return None
    code = int(code)
    if 95 <= code <= 99:
        return "thunder"
    if code in (56, 57, 66, 67):
        return "freezing"
    if 70 <= code <= 79 or 85 <= code <= 88:
        return "snow"
    if 40 <= code <= 49:
        return "fog"
    if 50 <= code <= 59:
        return "drizzle"
    if 60 <= code <= 69:
        return "rain"
    if 80 <= code <= 94:
        return "showers"
    return None


def _number(value: Any) -> Optional[float]:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _part_score(entry: Dict[str, Any], key: str) -> Optional[float]:
    part = (entry.get("subscores") or {}).get(key)
    return _number(part.get("score") if isinstance(part, dict) else part)


def _time_of_day(hour: int) -> str:
    """Which words fit an hour of the local clock: day, evening or night."""
    if 6 <= hour < 18:
        return "day"
    if 18 <= hour < 22:
        return "evening"
    return "night"


def part_of(hour: int) -> str:
    """The part of the day an hour belongs to: morning, afternoon, evening or night."""
    for key, start, end in DAY_PARTS:
        if start <= hour < end:
            return key
    return "night"


def group_of(profile: Optional[SuitProfile]) -> str:
    """full (a body suit), partial (suit parts with normal clothes) or none."""
    profile = profile or profiles.default()
    if not profile.suited:
        return "none"
    return "full" if "body" in profile.parts else "partial"


@dataclass
class Facts:
    """The weather of one hour or a stretch of hours, in the terms the
    situations ask about. Temperatures in deg C, wind in m/s, chances in %."""

    group: str  # full | partial | none
    when: str  # day | evening | night
    date: Any  # the local date of the first hour, for the pick
    hours: int
    score: float  # the mean index of the hours
    band: str  # excellent | good | fair | poor | bad
    cause: Optional[str]  # the part of the score that cost the most
    temp_high: float
    temp_low: float
    cloud: Optional[float]  # mean cover; None when no hour says
    clear: bool  # little cloud: "sunny" by day, "clear" by night
    grey: bool  # overcast
    rain_known: bool  # whether any hour says anything about rain
    wet_share: float  # share of hours it is likely to rain in
    wet_rate: float  # the heaviest rate of those hours, mm/h
    wet_kinds: Counter  # rain / drizzle / showers ... among those hours
    wet_heavy: bool  # one of them coded moderate or heavy rain
    chance: float  # the highest chance of rain, % (0 when none is given)
    thunder: bool
    freezing_rain: bool
    snow_share: float
    fog_share: float
    wind: float  # strongest mean wind
    gust: float  # strongest gust
    chill: float  # lowest wind chill
    heat: float  # lowest heat part of the score on a warm hour (10: none)
    sticky: float  # lowest humidity part
    pollen: Optional[Dict[str, Any]]  # the worst pollen part, with an allergy
    wet_ground: bool = False  # it rained enough before, for most of the hours

    @property
    def temp(self) -> float:
        """The temperature that names the stretch: the high by day, the low
        once the evening cools it."""
        return self.temp_high if self.when == "day" else self.temp_low

    @property
    def cooling(self) -> bool:
        """Whether heat is a topic at all, so that water and shade are advice:
        heat or humidity cost points on a mild hour, or the air itself is warm."""
        felt = self.heat < 10 or self.sticky <= 6.5
        return (felt and self.temp_high >= 15) or self.temp_high >= COOLING_FROM

    @property
    def jacket(self) -> bool:
        """Cool enough that a jacket is advice."""
        return self.temp_low <= JACKET_MAX

    @property
    def sunny(self) -> bool:
        return self.clear and self.when == "day"

    @property
    def dry(self) -> bool:
        """Dry is a claim: it needs a forecast that says so."""
        return self.rain_known and self.wet_share == 0 and self.snow_share == 0 and self.chance < 20


def _wet(entry: Dict[str, Any]) -> bool:
    """Likely to rain (or snow) in this hour: some falls, and the chance, if
    there is one, is at least even."""
    rate = _number(entry.get("precipitation")) or 0.0
    kind = _kind((entry.get("weather") or {}).get("code"))
    chance = _number(entry.get("precipitation_prob"))
    falls = rate >= 0.1 or kind in ("rain", "drizzle", "showers", "snow", "freezing", "thunder")
    return falls and (chance is None or chance >= 50)


def _cause(hours: List[Dict[str, Any]]) -> Optional[str]:
    """The part that cost the hours the most points, summed over the hours."""
    lost: Counter = Counter()
    for entry in hours:
        worst = fsi.costliest(entry.get("subscores") or {})
        if worst:
            lost[worst["key"]] += worst["lost"]
    return max(lost, key=lambda key: lost[key]) if lost else None


def _band(score: float) -> str:
    for threshold, key, _color in fsi.BANDS:
        if score >= threshold:
            return key
    return fsi.BANDS[-1][1]


def gather(
    entries: Iterable[Dict[str, Any]], tz: Optional[ZoneInfo] = None, profile: Optional[SuitProfile] = None
) -> Optional[Facts]:
    """The facts of some scored hours, or None when none has a temperature."""
    hours = [
        e for e in entries
        if _number(e.get("score")) is not None and _number(e.get("temperature")) is not None
    ]
    if not hours:
        return None
    local = [datetime.fromisoformat(e["time"]).astimezone(tz) if tz else datetime.fromisoformat(e["time"]) for e in hours]
    times = Counter(_time_of_day(moment.hour) for moment in local)
    when = "day" if times["day"] * 2 >= len(hours) else ("evening" if times["evening"] >= times["night"] else "night")

    temps = [float(e["temperature"]) for e in hours]
    clouds = [c for c in (_number(e.get("cloud_cover")) for e in hours) if c is not None]
    kinds = [_kind((e.get("weather") or {}).get("code")) for e in hours]
    codes = [(e.get("weather") or {}).get("code") for e in hours]
    cloud = sum(clouds) / len(clouds) if clouds else None
    if cloud is not None:
        clear, grey = cloud <= CLEAR_MAX, cloud >= GREY_MIN
    else:  # no cover given: the sky codes, if there are any
        known = [c for c in codes if c is not None and c <= 3]
        clear = bool(known) and sum(c <= 1 for c in known) * 2 >= len(hours)
        grey = bool(known) and sum(c == 3 for c in known) * 2 >= len(hours)

    wet = [e for e in hours if _wet(e)]
    chances = [c for c in (_number(e.get("precipitation_prob")) for e in hours) if c is not None]
    rates = [r for r in (_number(e.get("precipitation")) for e in hours) if r is not None]
    winds = [w / 3.6 for w in (_number(e.get("wind_speed_kmh")) for e in hours) if w is not None]
    gusts = [g / 3.6 for g in (_number(e.get("wind_gust_kmh")) for e in hours) if g is not None]
    chills = [
        wind_chill(float(e["temperature"]), (_number(e.get("wind_speed_kmh")) or 0.0) / 3.6) for e in hours
    ]
    warm_heat = [
        s for s in (_part_score(e, "thermal_humidity") for e in hours if float(e["temperature"]) >= 15.0)
        if s is not None
    ]
    sticky = [s for s in (_part_score(e, "stickiness") for e in hours) if s is not None]
    pollens = [
        e["subscores"]["pollen"] for e in hours
        if isinstance((e.get("subscores") or {}).get("pollen"), dict)
    ]
    snowy = [
        e for e, kind in zip(hours, kinds)
        if kind == "snow" and (_number(e.get("precipitation_prob")) is None or e["precipitation_prob"] >= 40)
    ]
    score = sum(float(e["score"]) for e in hours) / len(hours)

    return Facts(
        group=group_of(profile),
        when=when,
        date=local[0].date(),
        hours=len(hours),
        score=round(score, 1),
        band=_band(round(score, 1)),
        cause=_cause(hours),
        temp_high=max(temps),
        temp_low=min(temps),
        cloud=cloud,
        clear=clear,
        grey=grey,
        rain_known=bool(chances or rates),
        wet_share=len(wet) / len(hours),
        wet_rate=max((_number(e.get("precipitation")) or 0.0 for e in wet), default=0.0),
        wet_kinds=Counter(_kind((e.get("weather") or {}).get("code")) for e in wet),
        wet_heavy=any((e.get("weather") or {}).get("code") in MODERATE_RAIN for e in wet),
        chance=max(chances, default=0.0),
        thunder="thunder" in kinds,
        freezing_rain="freezing" in kinds,
        snow_share=len(snowy) / len(hours),
        fog_share=kinds.count("fog") / len(hours),
        wind=max(winds, default=0.0),
        gust=max(gusts, default=0.0),
        chill=min(chills),
        heat=min(warm_heat, default=10.0),
        sticky=min(sticky, default=10.0),
        pollen=min(pollens, key=lambda p: p.get("score", 10.0), default=None),
        wet_ground=sum(bool(e.get("wet_ground")) for e in hours) * 2 >= len(hours),
    )


# ------------------------------------------------------------- situations


@dataclass(frozen=True)
class Situation:
    key: str
    test: Callable[[Facts], bool]
    #: Safety texts are plain and direct: no jokes, no fandom fluff.
    safety: bool = False
    #: Only ever true by day (it needs the sun), so it has day texts only.
    day_only: bool = False


def _hot(f: Facts) -> bool:
    """Hot for this outfit by the score's heat part, or hot for anyone: out of
    suit 31 deg C still scores "fair", but nobody would call it merely warm."""
    return (f.heat <= 4.5 and f.temp_high >= 20) or f.temp_high >= HOT_FOR_ANYONE


def _steady_rain(f: Facts) -> bool:
    """Rain in a good part of the hours, more than a drizzle and not just showers."""
    showers_only = f.wet_kinds and set(f.wet_kinds) <= {"showers"}
    return f.wet_share >= 0.4 and not showers_only and (f.wet_rate >= 0.3 or f.wet_heavy)


#: Read from the top; the first situation whose condition holds is the one.
#:
#: Safety comes first, on purpose. An hour with lightning, a gale or dangerous
#: heat must say so even when the rest of it is lovely: if a cheerful row came
#: first, its condition could also be true ("mild", "sunny") and it would win.
#: Below the safety rows come the weather that changes plans (pollen for an
#: allergy, snow, rain, wind, muggy or warm air), then the light ones named
#: after what cost a fine score its points (``Facts.cause``: a chance of rain,
#: a breeze, still air), and last the pleasant ones by temperature and sky.
#: The band rows at the end catch anything left, so there is always an answer.
SITUATIONS: Tuple[Situation, ...] = (
    # -- safety: clear words
    Situation("thunder", lambda f: f.thunder, safety=True),
    Situation("storm", lambda f: f.gust >= GUST_SEVERE or f.wind >= WIND_GALE, safety=True),
    Situation("heat_danger", lambda f: f.heat <= 2.5 and f.temp_high >= 20, safety=True),
    Situation("freezing_rain", lambda f: f.freezing_rain, safety=True),
    Situation("bitter_cold", lambda f: f.chill <= -15, safety=True),
    Situation("hot_sun", lambda f: _hot(f) and f.sunny, safety=True, day_only=True),
    Situation("hot", _hot, safety=True),
    # -- weather that changes plans
    Situation("pollen", lambda f: f.cause == "pollen" and f.pollen is not None and f.pollen.get("score", 10) <= 5),
    Situation("snow", lambda f: f.snow_share >= 0.25),
    Situation("rain", _steady_rain),
    # wet a good part of the time, but lighter than "rain"
    Situation("drizzle", lambda f: f.wet_share >= 0.4 and not set(f.wet_kinds) <= {"showers"}),
    # wet now and then
    Situation("showers", lambda f: f.wet_share > 0),
    Situation("windy", lambda f: f.gust >= GUST_STRONG or f.wind >= WIND_STRONG),
    Situation(
        "muggy",
        lambda f: f.temp_high >= 15 and (f.sticky <= 4.5 or (f.cause == "stickiness" and f.sticky <= 6.5)),
    ),
    Situation("warm_sun", lambda f: f.heat <= 6.5 and f.temp_high >= 18 and f.sunny, day_only=True),
    Situation("warm", lambda f: f.heat <= 6.5 and f.temp_high >= 18),
    # too cool to call it warm, and heat still collects in a suit
    Situation("stuffy", lambda f: f.heat <= 6.5),
    # -- what cost a fine score its points
    Situation("rain_risk", lambda f: f.chance >= 40 or (f.cause == "precipitation" and f.chance >= 20)),
    # it has stopped raining, but the ground still costs points (below zero it
    # is ice, and the frosty row says so)
    Situation("wet_ground", lambda f: f.cause == "precipitation" and f.wet_ground and f.temp_low > 0 and f.band != "excellent"),
    Situation("breezy", lambda f: f.cause == "wind" and (f.wind >= WIND_FRESH or f.gust >= GUST_FRESH)),
    Situation("still", lambda f: f.cause == "wind" and f.band != "excellent" and f.wind <= WIND_STILL and f.temp_high >= 15),
    Situation("fog", lambda f: f.fog_share >= 1 / 3),
    # -- pleasant: by temperature and sky. "Dry" needs a forecast that says so.
    Situation("frosty", lambda f: f.temp <= 0 and f.dry),
    Situation("cold_dry", lambda f: f.temp <= 5 and f.dry),
    Situation("cold", lambda f: f.temp <= 5),
    Situation("cool", lambda f: f.temp <= 12 and f.score >= 7),
    Situation("warm_fine", lambda f: f.temp > 23 and f.score >= 7),
    # Every row above took the cold, the cool and the warm, so from here on
    # it is between 12 and 23 deg C: "mild" is true.
    Situation("mild_clear", lambda f: f.clear and f.score >= 7),
    Situation("mild_grey", lambda f: f.grey and f.score >= 7),
    Situation("mild", lambda f: f.score >= 7),
    # -- anything left: by the band, like the old advice
    Situation("band_excellent", lambda f: f.band == "excellent"),
    Situation("band_good", lambda f: f.band == "good"),
    Situation("band_fair", lambda f: f.band == "fair"),
    Situation("band_poor", lambda f: f.band == "poor"),
    Situation("band_bad", lambda f: True),
)

BY_KEY: Dict[str, Situation] = {s.key: s for s in SITUATIONS}


def classify(facts: Facts) -> Situation:
    return next(s for s in SITUATIONS if s.test(facts))


# ---------------------------------------------------------------- phrases


@dataclass(frozen=True)
class Phrase:
    """One way to say a situation: (headline, line) in English and German.
    Headlines at most six words, lines at most fourteen and a full sentence.

    ``needs`` names the fact (a property of ``Facts``) that has to hold for the
    advice to make sense: "drink water" needs "cooling", so a dry 6 deg C never
    reads it, however low the score is."""

    en: Tuple[str, str]
    de: Tuple[str, str]
    needs: Optional[str] = None


def P(en_head: str, en_line: str, de_head: str, de_line: str, needs: Optional[str] = None) -> Phrase:
    return Phrase((en_head, en_line), (de_head, de_line), needs)


#: Situation -> who and when -> ways to say it.
#:
#: Who: "full" (a body suit), "partial", "none", "suit" (either suit) or "any".
#: When: "@day", "@evening", "@night"; a list without one must fit any time of
#: day (no sun, no "today"). See ``phrases`` for the order they are looked up.
PHRASES: Dict[str, Dict[str, List[Phrase]]] = {
    "thunder": {
        "any": [
            P("Thunder possible", "Stay near shelter and go inside at the first rumble.",
              "Gewitter möglich", "Bleib in der Nähe eines Gebäudes und geh beim ersten Donner rein."),
            P("Thunderstorms around", "Keep outdoor plans short and stay close to a building.",
              "Gewitter in der Gegend", "Halte Pläne draußen kurz und bleib nah an einem Gebäude."),
            P("Risk of thunderstorms", "When you hear thunder, head indoors and wait it out.",
              "Gewittergefahr", "Wenn du Donner hörst, geh rein und warte drinnen ab."),
        ],
    },
    "storm": {
        "any": [
            P("Storm gusts", "Stay indoors if you can and keep away from trees.",
              "Sturmböen", "Bleib möglichst drinnen und halte Abstand zu Bäumen."),
            P("Stormy wind", "Postpone outdoor plans, because loose things may fly around.",
              "Stürmischer Wind", "Verschieb Pläne für draußen, denn lose Dinge können herumfliegen."),
        ],
        "suit": [
            P("Storm gusts", "Leave the suit indoors and keep away from trees.",
              "Sturmböen", "Lass den Suit drinnen und halte Abstand zu Bäumen."),
            P("Too windy for suiting outside", "Gusts like these can lift a suit head off, so stay inside.",
              "Zu stürmisch für den Suit draußen", "Bei solchen Böen hält kein Suit-Kopf sicher, also bleib drinnen."),
        ],
    },
    "heat_danger": {
        "full": [
            P("Too hot for a fursuit", "There is a risk of heatstroke, so do not suit outdoors.",
              "Zu heiß für einen Fursuit", "Es droht ein Hitzschlag, also trag den Suit nicht im Freien."),
            P("Dangerous heat in suit", "Suit up indoors only, drink plenty and watch out for each other.",
              "Gefährliche Hitze im Suit", "Trag den Suit nur drinnen, trink viel und achtet aufeinander."),
            P("Heat risk for suiters", "Do not suit outdoors, and cool down in the headless lounge.",
              "Hitzegefahr für Suiter", "Trag draußen keinen Suit und kühl dich in der Headless Lounge ab."),
        ],
        "partial": [
            P("Dangerous heat", "Wear the suit head indoors only, drink plenty and stay in the shade.",
              "Gefährliche Hitze", "Trag den Kopf nur drinnen, trink viel und bleib im Schatten."),
            P("Too hot for suit parts", "Keep head and paws off outside and drink plenty.",
              "Zu heiß für Suit-Teile", "Leg Kopf und Pfoten draußen ab und trink viel."),
        ],
        "none": [
            P("Dangerous heat", "Stay in the shade, drink plenty and rest somewhere cool.",
              "Gefährliche Hitze", "Bleib im Schatten, trink viel und ruh dich an einem kühlen Ort aus."),
            P("Very hot", "Avoid effort outside and check on each other.",
              "Sehr heiß", "Vermeide Anstrengung im Freien und achtet aufeinander."),
        ],
    },
    "freezing_rain": {
        "any": [
            P("Freezing rain possible", "Paths can turn to ice, so stay indoors if you can.",
              "Gefrierender Regen möglich", "Wege können vereisen, also bleib möglichst drinnen."),
            P("Risk of black ice", "Paths are slippery, so walk slowly and wear shoes with grip.",
              "Glättegefahr", "Die Wege sind rutschig, also geh langsam und trag Schuhe mit Profil."),
        ],
        "full": [
            P("Freezing rain possible", "Feetpaws have no grip on ice, so keep the suit indoors.",
              "Gefrierender Regen möglich", "Feetpaws haben auf Eis keinen Halt, also lass den Suit drinnen."),
            P("Risk of black ice", "Paths are slippery and fur gets wet, so suit up indoors only.",
              "Glättegefahr", "Die Wege sind glatt und Fell wird nass, also bleib im Suit drinnen."),
        ],
    },
    "bitter_cold": {
        "any": [
            P("Bitter cold", "Cover all skin, keep trips outside short and warm up often.",
              "Eisige Kälte", "Bedeck deine Haut, geh nur kurz raus und wärm dich oft auf."),
            P("Severe cold", "Bare skin can get frostbite, so wear a hat and gloves.",
              "Strenge Kälte", "Nackte Haut kann erfrieren, also trag Mütze und Handschuhe."),
        ],
        "full": [
            P("Bitter cold", "The suit helps, but keep trips short and warm up often.",
              "Eisige Kälte", "Der Suit hilft, aber geh nur kurz raus und wärm dich oft auf."),
            P("Severe cold", "Fur keeps the worst off, but handlers need several warm layers.",
              "Strenge Kälte", "Das Fell hält einiges ab, aber Handler brauchen mehrere warme Schichten."),
        ],
    },
    "hot_sun": {
        "full@day": [
            P("Hot sun", "Keep your rounds in suit short and take headless lounge breaks.",
              "Heiße Sonne", "Halte die Runden im Suit kurz und mach Pausen in der Headless Lounge."),
            P("Strong sun, hot suit", "Stay in the shade and visit the headless lounge often.",
              "Starke Sonne, heißer Suit", "Bleib im Schatten und geh oft in die Headless Lounge."),
            P("Hot and sunny", "Keep rounds short, stay in the shade and bring a handler.",
              "Heiß und sonnig", "Halte die Runden kurz, bleib im Schatten und nimm einen Handler mit."),
        ],
        "partial@day": [
            P("Hot sun", "Take the head off in the shade often and drink plenty.",
              "Heiße Sonne", "Nimm den Kopf im Schatten oft ab und trink viel."),
            P("Hot and sunny", "Put the head on for photos, then cool down in the shade.",
              "Heiß und sonnig", "Setz den Kopf für Fotos auf und kühl dich danach im Schatten ab."),
        ],
        "none@day": [
            P("Hot sun", "Find some shade, wear a hat and drink plenty of water.",
              "Heiße Sonne", "Such dir Schatten, trag einen Hut und trink viel Wasser."),
            P("Hot and sunny", "Use sun cream, drink water and rest in the shade.",
              "Heiß und sonnig", "Nimm Sonnencreme, trink Wasser und mach Pausen im Schatten."),
        ],
    },
    "hot": {
        "full": [
            P("Hot in a suit", "Keep rounds short and plan headless lounge breaks.",
              "Heiß im Suit", "Halte die Runden kurz und plane Pausen in der Headless Lounge."),
            P("Heat in a suit", "Keep rounds short, drink plenty and have a handler nearby.",
              "Hitze im Suit", "Halte die Runden kurz, trink viel und bleib bei einem Handler."),
            P("Hot for suiting", "Plan breaks in the headless lounge and drink often.",
              "Heiß für den Suit", "Plane Pausen in der Headless Lounge und trink oft."),
        ],
        "partial": [
            P("Hot under the head", "Take the head off often and keep water close.",
              "Heiß unter dem Kopf", "Nimm den Kopf oft ab und halte Wasser griffbereit."),
            P("Hot in a partial", "Keep rounds short and take the head off during breaks.",
              "Heiß im Partial", "Halte die Runden kurz und nimm in den Pausen den Kopf ab."),
        ],
        "none": [
            P("Hot", "Take it easy, drink plenty and rest somewhere cool.",
              "Heiß", "Lass es ruhig angehen, trink viel und ruh dich im Kühlen aus."),
            P("Hot air", "Wear light clothes, drink plenty and find a cool place to rest.",
              "Heiße Luft", "Trag leichte Kleidung, trink viel und such dir einen kühlen Ort."),
        ],
    },
    "pollen": {
        "any": [
            P("Pollen: {species}, {level}", "Keep your allergy medicine at hand.",
              "Pollen: {species}, {level}", "Halte dein Allergiemittel griffbereit."),
            P("Pollen: {species}, {level}", "Take a break indoors if your eyes or nose start to itch.",
              "Pollen: {species}, {level}", "Mach drinnen Pause, wenn Augen oder Nase jucken."),
        ],
    },
    "snow": {
        "suit": [
            P("Snowy", "Snow looks lovely in photos, but dry the suit well afterwards.",
              "Schnee", "Schnee macht sich gut auf Fotos, aber trockne den Suit danach gründlich."),
            P("Snow falling", "Snow melts into the fur, so plan time to dry it.",
              "Es schneit", "Schnee taut im Fell, also plane Zeit zum Trocknen ein."),
        ],
        "full": [
            P("Snowy", "Snow looks lovely in photos, but dry the suit well afterwards.",
              "Schnee", "Schnee macht sich gut auf Fotos, aber trockne den Suit danach gründlich."),
            P("Snow falling", "Snow melts into the fur, so plan time to dry it.",
              "Es schneit", "Schnee taut im Fell, also plane Zeit zum Trocknen ein."),
            P("Snowy and wintry", "Paths can be slippery, and feetpaws get wet quickly.",
              "Winterlich mit Schnee", "Wege können glatt sein, und Feetpaws werden schnell nass."),
        ],
        "none": [
            P("Snowy", "Wrap up warm and watch out for slippery paths.",
              "Schnee", "Zieh dich warm an und pass auf glatten Wegen auf."),
            P("Snow falling", "Wear warm boots and something with a hood.",
              "Es schneit", "Zieh warme Stiefel und etwas mit Kapuze an."),
        ],
    },
    "rain": {
        "suit": [
            P("Rainy", "Keep the suit indoors, because wet fur takes hours to dry.",
              "Regnerisch", "Lass den Suit drinnen, denn nasses Fell braucht Stunden zum Trocknen."),
            P("Steady rain", "This is a good time for indoor suiting and the dealers' den.",
              "Anhaltender Regen", "Das ist eine gute Zeit für den Suit drinnen und den Dealers' Den."),
            P("Wet outside", "Suit up indoors, or bring a rain cover and a towel.",
              "Nass draußen", "Trag den Suit drinnen oder nimm Regenschutz und Handtuch mit."),
        ],
        "none": [
            P("Rainy", "Bring an umbrella or a rain jacket.",
              "Regnerisch", "Nimm einen Schirm oder eine Regenjacke mit."),
            P("Steady rain", "This is a good time for the dealers' den and indoor panels.",
              "Anhaltender Regen", "Das ist eine gute Zeit für den Dealers' Den und Panels drinnen."),
        ],
        "suit@evening": [
            P("Rainy evening", "Keep the suit indoors, because wet fur takes hours to dry.",
              "Regnerischer Abend", "Lass den Suit drinnen, denn nasses Fell braucht Stunden zum Trocknen."),
        ],
        "suit@night": [
            P("Rainy night", "Keep the suit indoors tonight.",
              "Regnerische Nacht", "Lass den Suit heute Nacht drinnen."),
        ],
        "any@evening": [
            P("Rainy evening", "Bring an umbrella or a rain jacket.",
              "Regnerischer Abend", "Nimm einen Schirm oder eine Regenjacke mit."),
        ],
        "any@night": [
            P("Rainy night", "Bring an umbrella if you head out.",
              "Regnerische Nacht", "Nimm einen Schirm mit, wenn du rausgehst."),
        ],
    },
    # Drizzle or light rain: a little, but fur soaks it up.
    "drizzle": {
        "suit": [
            P("Light drizzle", "Wear a rain cover to keep the fur dry.",
              "Leichter Nieselregen", "Zieh einen Regenschutz über, damit das Fell trocken bleibt."),
            P("A little rain", "It is not much, but fur soaks it up, so bring a cover.",
              "Ein bisschen Regen", "Es ist nicht viel, aber Fell saugt es auf: Nimm Regenschutz mit."),
            P("Drizzly", "Fur slowly soaks up light rain, so bring a cover and a towel.",
              "Nieselig", "Fell saugt leichten Regen langsam auf, also nimm Regenschutz und Handtuch mit."),
        ],
        "none": [
            P("Light drizzle", "A light rain jacket is enough.",
              "Leichter Nieselregen", "Eine leichte Regenjacke reicht."),
            P("A little rain", "A hood or a small umbrella will do.",
              "Ein bisschen Regen", "Eine Kapuze oder ein kleiner Schirm reicht."),
        ],
    },
    "showers": {
        "suit": [
            P("Showers at times", "Stay close to a roof and keep a rain cover handy.",
              "Zeitweise Schauer", "Bleib nah an einem Dach und halte Regenschutz griffbereit."),
            P("On-and-off showers", "Use the dry spells and stay close to a roof.",
              "Mal Schauer, mal trocken", "Nutze die trockenen Phasen und bleib nah an einem Dach."),
            P("A few showers", "Pack a towel and a rain cover.",
              "Einzelne Schauer", "Pack ein Handtuch und einen Regenschutz ein."),
        ],
        "none": [
            P("Showers at times", "Keep an umbrella handy.",
              "Zeitweise Schauer", "Halte einen Schirm bereit."),
            P("A few showers", "A light rain jacket is enough.",
              "Einzelne Schauer", "Eine leichte Regenjacke reicht."),
        ],
    },
    "windy": {
        "suit": [
            P("Gusty", "Gusts can catch your head and tail, so watch out for both.",
              "Böig", "Böen können Kopf und Schwanz erfassen, also pass auf beides auf."),
            P("Windy", "Hold on to your suit head in open spaces.",
              "Windig", "Halt auf offenen Flächen deinen Suit-Kopf fest."),
            P("Strong gusts", "Keep one hand free for your head and a handler close by.",
              "Kräftige Böen", "Halte eine Hand für den Kopf frei und bleib bei deinem Handler."),
        ],
        "none": [
            P("Windy", "Hold on to your hat and con badge.",
              "Windig", "Halt Hut und Con-Badge gut fest."),
            P("Gusty", "A windproof jacket helps.",
              "Böig", "Eine winddichte Jacke hilft.", needs="jacket"),
        ],
    },
    "muggy": {
        "full": [
            P("Muggy", "You will heat up quickly in a suit, so pace yourself.",
              "Schwül", "Im Suit wird dir schnell warm, also teil dir deine Kräfte ein."),
            P("Sticky air", "Humid air makes it harder to cool down, so take breaks and drink.",
              "Drückende Luft", "Feuchte Luft bremst das Abkühlen, also mach Pausen und trink oft."),
        ],
        "partial": [
            P("Muggy", "It gets stuffy under the head, so take it off during breaks.",
              "Schwül", "Unter dem Kopf wird es stickig, also nimm ihn in Pausen ab."),
            P("Sticky air", "Take the head off now and then, and drink often.",
              "Drückende Luft", "Nimm ab und zu den Kopf ab und trink oft."),
        ],
        "none": [
            P("Muggy", "Wear light clothes and keep some water with you.",
              "Schwül", "Trag leichte Kleidung und hab Wasser dabei."),
            P("Humid", "Take it easy and drink enough.",
              "Feuchte Luft", "Lass es ruhig angehen und trink genug."),
        ],
    },
    "warm_sun": {
        "full@day": [
            P("Warm sunshine", "A suit heats up quickly in the sun, so take breaks in the shade.",
              "Warmer Sonnenschein", "In der Sonne heizt sich ein Suit schnell auf, also such oft Schatten."),
            P("Sunny and warm", "Keep your rounds shorter and stay close to water and shade.",
              "Sonnig und warm", "Dreh kürzere Runden und bleib in der Nähe von Wasser und Schatten."),
        ],
        "partial@day": [
            P("Sunny and warm", "Take the head off in the shade now and then.",
              "Sonnig und warm", "Nimm ab und zu im Schatten den Kopf ab."),
            P("Warm sunshine", "Drink often and take the head off during breaks.",
              "Warmer Sonnenschein", "Trink oft und nimm in den Pausen den Kopf ab."),
        ],
        "none@day": [
            P("Sunny and warm", "Put on sun cream, bring water and enjoy it.",
              "Sonnig und warm", "Nimm Sonnencreme und Wasser mit und genieß es."),
            P("Warm sunshine", "A hat and a bottle of water are all you need.",
              "Warmer Sonnenschein", "Ein Hut und eine Flasche Wasser reichen."),
        ],
    },
    "warm": {
        "full": [
            P("Warm in a suit", "Plan breaks and drink water between rounds.",
              "Warm im Suit", "Plane Pausen ein und trink zwischen den Runden Wasser."),
            P("Getting warm", "Keep your rounds shorter and have water close by.",
              "Es wird warm", "Dreh kürzere Runden und halte Wasser bereit."),
        ],
        "full@evening": [
            P("Warm evening", "It is still warm in a suit, so take breaks and drink water.",
              "Warmer Abend", "Im Suit ist es noch warm, also mach Pausen und trink Wasser."),
            P("Warm in a suit", "Plan breaks and drink water between rounds.",
              "Warm im Suit", "Plane Pausen ein und trink zwischen den Runden Wasser."),
        ],
        "partial": [
            P("Warm under the head", "Take the head off during breaks and drink water.",
              "Warm unter dem Kopf", "Nimm in den Pausen den Kopf ab und trink Wasser."),
            P("Getting warm", "Short breaks without the head keep it comfortable.",
              "Es wird warm", "Kurze Pausen ohne Kopf halten es angenehm."),
        ],
        "none": [
            P("Warm", "Wear light clothes and bring a bottle of water.",
              "Warm", "Trag leichte Kleidung und nimm eine Flasche Wasser mit."),
            P("Warm air", "Drink enough and take it easy.",
              "Warme Luft", "Trink genug und lass es ruhig angehen."),
        ],
    },
    "stuffy": {
        "suit": [
            P("Stuffy in a suit", "Heat builds up in the suit, so take breaks and drink enough.",
              "Stickig im Suit", "Im Suit staut sich die Wärme, also mach Pausen und trink genug."),
            P("Close air", "A suit cools badly in this air, so keep your rounds shorter.",
              "Stickige Luft", "Bei dieser Luft kühlt der Suit schlecht, also dreh kürzere Runden."),
        ],
        "none": [
            P("Close air", "It feels warmer than it is, so take it easy.",
              "Stickige Luft", "Es fühlt sich wärmer an, als es ist, also lass es ruhig angehen."),
        ],
    },
    "rain_risk": {
        "suit": [
            P("Rain possible", "Keep a rain cover handy and know where the nearest roof is.",
              "Regen möglich", "Halte Regenschutz bereit und merk dir das nächste Dach."),
            P("A chance of rain", "You can suit up, but stay close to shelter.",
              "Regen nicht ausgeschlossen", "Du kannst in den Suit, aber bleib in der Nähe eines Dachs."),
            P("Maybe a shower", "Pack a rain cover just in case.",
              "Vielleicht ein Schauer", "Pack für alle Fälle einen Regenschutz ein."),
        ],
        "none": [
            P("Rain possible", "Put an umbrella in your bag.",
              "Regen möglich", "Pack einen Schirm ein."),
            P("A chance of rain", "Take a light rain jacket with you.",
              "Regen nicht ausgeschlossen", "Nimm eine leichte Regenjacke mit."),
        ],
    },
    "wet_ground": {
        "full": [
            P("Wet ground", "It has rained, so protect your feetpaws and keep your tail up.",
              "Nasser Boden", "Es hat geregnet, also schütz deine Feetpaws und halt den Schwanz hoch."),
            P("Puddles about", "Feetpaws soak up puddles, so stay on paved paths.",
              "Pfützen auf den Wegen", "Feetpaws saugen Pfützen auf, also bleib auf festen Wegen."),
        ],
        "partial": [
            P("Wet ground", "It has rained, so keep your tail off the ground.",
              "Nasser Boden", "Es hat geregnet, also halt den Schwanz vom Boden fern."),
            P("Puddles about", "Watch where you sit and put your suit parts down.",
              "Pfützen auf den Wegen", "Achte darauf, wo du sitzt und deine Suit-Teile ablegst."),
        ],
        "none": [
            P("Wet ground", "It has rained, so wear shoes that can get wet.",
              "Nasser Boden", "Es hat geregnet, also trag Schuhe, die nass werden dürfen."),
        ],
    },
    "breezy": {
        "suit": [
            P("Breezy", "The breeze cools the suit, but hold on to your head.",
              "Frischer Wind", "Der Wind kühlt den Suit, aber halt den Kopf gut fest."),
            P("A fresh breeze", "It is nice and airy in suit, but watch your tail in gusts.",
              "Frische Brise", "Im Suit ist es schön luftig, aber achte bei Böen auf den Schwanz."),
        ],
        "none": [
            P("Breezy", "A light jacket helps against the wind.",
              "Frischer Wind", "Eine leichte Jacke hilft gegen den Wind.", needs="jacket"),
            P("A fresh breeze", "Hold on to anything light, such as your con badge.",
              "Frische Brise", "Halt leichte Sachen wie deinen Con-Badge fest."),
        ],
    },
    "still": {
        "suit": [
            P("Still air", "No breeze cools the suit, so take breaks somewhere cool.",
              "Kein Wind", "Kein Wind kühlt den Suit, also mach Pausen an einem kühlen Ort."),
            P("No wind", "A suit warms up faster without wind, so plan some breaks.",
              "Windstill", "Ohne Wind wird es im Suit schneller warm, also plane Pausen ein."),
        ],
        "none": [
            P("Calm air", "There is hardly any wind, so it is pleasant outside.",
              "Windstill", "Es weht kaum Wind, also ist es draußen angenehm."),
            P("Still air", "It is calm and easy to be outside.",
              "Kein Wind", "Draußen ist es ruhig und angenehm."),
        ],
    },
    "fog": {
        "suit": [
            P("Foggy", "Fog looks great in photos, but the damp settles in the fur.",
              "Neblig", "Nebel wirkt toll auf Fotos, aber die Feuchtigkeit legt sich ins Fell."),
            P("Misty and grey", "Damp air settles in the fur, so dry the suit afterwards.",
              "Neblig und grau", "Feuchte Luft legt sich ins Fell, also trockne den Suit danach."),
        ],
        "none": [
            P("Foggy", "You will not see far, so allow a little more time.",
              "Neblig", "Die Sicht ist schlecht, also plane etwas mehr Zeit ein."),
            P("Misty", "Take care when you cross a road, because drivers see less.",
              "Diesig", "Sei an Straßen vorsichtig, denn Autofahrer sehen weniger."),
        ],
    },
    "frosty": {
        "full": [
            P("Frosty and dry", "It is cosy in a suit, but icy paths are slippery in feetpaws.",
              "Frostig und trocken", "Im Suit ist es kuschelig, aber mit Feetpaws rutschst du auf Eis."),
            P("Freezing but dry", "The fur keeps you warm, but handlers need thick coats.",
              "Frostig, aber trocken", "Das Fell hält dich warm, aber Handler brauchen dicke Jacken."),
        ],
        "partial": [
            P("Frosty and dry", "Head and paws stay warm, but the rest needs warm layers.",
              "Frostig und trocken", "Kopf und Pfoten bleiben warm, aber der Rest braucht warme Schichten."),
            P("Freezing but dry", "Wear thermal layers with the partial to stay warm.",
              "Frostig, aber trocken", "Trag Thermowäsche zum Partial, damit dir warm bleibt."),
        ],
        "none": [
            P("Frosty and dry", "Wear a hat, gloves and a warm coat.",
              "Frostig und trocken", "Trag Mütze, Handschuhe und eine warme Jacke."),
            P("Freezing but dry", "Wrap up warm and watch out for icy patches.",
              "Frostig, aber trocken", "Zieh dich warm an und achte auf glatte Stellen."),
        ],
    },
    "cold_dry": {
        "full": [
            P("Crisp and dry", "It is cosy in a suit, but everyone else needs a warm coat.",
              "Knackig kalt und trocken", "Im Suit ist es kuschelig, alle anderen brauchen eine warme Jacke."),
            P("Cold and dry", "This is proper suiting weather, because the fur keeps you warm.",
              "Kalt und trocken", "Das ist bestes Suit-Wetter, denn das Fell hält dich warm."),
            P("Chilly and dry", "Long walks in suit are comfortable, but handlers should wrap up.",
              "Frisch und trocken", "Lange Runden im Suit sind angenehm, aber Handler brauchen warme Kleidung."),
        ],
        "partial": [
            P("Crisp and dry", "Head and paws stay warm, so dress warmly for the rest.",
              "Knackig kalt und trocken", "Kopf und Pfoten bleiben warm, also zieh dich sonst warm an."),
            P("Cold and dry", "This is good partial weather if you wear a warm jacket.",
              "Kalt und trocken", "Mit einer warmen Jacke ist das gutes Partial-Wetter."),
        ],
        "none": [
            P("Crisp and dry", "Wrap up warm and enjoy the fresh air.",
              "Knackig kalt und trocken", "Zieh dich warm an und genieß die frische Luft."),
            P("Cold and dry", "Wear a coat, a hat and gloves.",
              "Kalt und trocken", "Zieh Jacke, Mütze und Handschuhe an."),
        ],
        "suit@evening": [
            P("Chilly evening", "It is cosy in a suit, but handlers need a warm coat.",
              "Kalter Abend", "Im Suit ist es kuschelig, aber Handler brauchen eine warme Jacke."),
            P("Crisp and dry", "The fur keeps you warm, but everyone else should wrap up.",
              "Knackig kalt und trocken", "Das Fell hält dich warm, alle anderen brauchen warme Kleidung."),
        ],
        "suit@night": [
            P("Cold night", "It is cosy in a suit, but everyone else needs a warm coat.",
              "Kalte Nacht", "Im Suit ist es kuschelig, alle anderen brauchen eine warme Jacke."),
        ],
        "none@evening": [
            P("Chilly evening", "Bring a warm coat and a hat.",
              "Kalter Abend", "Nimm eine warme Jacke und eine Mütze mit."),
        ],
        "none@night": [
            P("Cold night", "Wrap up warm if you head out.",
              "Kalte Nacht", "Zieh dich warm an, wenn du rausgehst."),
        ],
    },
    "cold": {
        "suit": [
            P("Cold outside", "It is cosy in a suit, but handlers need a warm coat.",
              "Kalt draußen", "Im Suit ist es kuschelig, aber Handler brauchen eine warme Jacke."),
            P("Chilly", "Fur keeps you warm, but everyone else should wrap up.",
              "Frisch", "Fell hält warm, aber alle anderen brauchen warme Kleidung."),
        ],
        "none": [
            P("Cold outside", "Wear a warm coat, a hat and gloves.",
              "Kalt draußen", "Trag eine warme Jacke, Mütze und Handschuhe."),
            P("Chilly", "Wrap up warm before you head out.",
              "Frisch", "Zieh dich warm an, bevor du rausgehst."),
        ],
    },
    "cool": {
        "suit": [
            P("Cool and comfy", "This is good suiting weather, and you can stay out a while.",
              "Kühl und angenehm", "Das ist gutes Suit-Wetter, du kannst länger draußen bleiben."),
            P("Fresh air", "It is cool enough for long rounds in suit.",
              "Frische Luft", "Es ist kühl genug für lange Runden im Suit."),
            P("Nice and cool", "The suit stays comfortable for a good long while.",
              "Schön kühl", "Im Suit bleibt es lange angenehm."),
        ],
        "none": [
            P("Cool and fresh", "Bring a jacket and enjoy being outside.",
              "Kühl und frisch", "Nimm eine Jacke mit und genieß die Zeit draußen."),
            P("A bit cool", "Put on a warm layer and you are set.",
              "Etwas kühl", "Mit einer warmen Schicht bist du gut angezogen."),
        ],
        "suit@evening": [
            P("Cool evening", "It is comfortable in suit for an evening walk.",
              "Kühler Abend", "Im Suit ist es angenehm für einen Abendspaziergang."),
            P("Fresh evening air", "It is cool enough for a long evening round in suit.",
              "Frische Abendluft", "Es ist kühl genug für eine lange Abendrunde im Suit."),
        ],
        "suit@night": [
            P("Cool night", "It is comfortable in suit if you head out.",
              "Kühle Nacht", "Im Suit ist es angenehm, falls du rausgehst."),
        ],
        "none@evening": [
            P("Cool evening", "Bring a jacket if you head out.",
              "Kühler Abend", "Nimm eine Jacke mit, wenn du rausgehst."),
        ],
        "none@night": [
            P("Cool night", "Bring a jacket if you head out.",
              "Kühle Nacht", "Nimm eine Jacke mit, wenn du rausgehst."),
        ],
    },
    "warm_fine": {
        "suit": [
            P("Warm but comfortable", "Keep water close and take breaks.",
              "Warm, aber angenehm", "Halte Wasser bereit und mach Pausen."),
            P("Pleasantly warm", "It is comfortable in suit, but drink between rounds.",
              "Angenehm warm", "Im Suit ist es angenehm, aber trink zwischen den Runden."),
        ],
        "none": [
            P("Warm and pleasant", "Wear light clothes, bring water and enjoy it.",
              "Warm und angenehm", "Trag leichte Kleidung, nimm Wasser mit und genieß es."),
            P("Lovely and warm", "This is a great time to be outside.",
              "Schön warm", "Das ist eine herrliche Zeit für draußen."),
        ],
    },
    "mild_clear": {
        "suit@day": [
            P("Bright and mild", "It is a great day for the fursuit parade.",
              "Hell und mild", "Es ist ein toller Tag für die Fursuit-Parade."),
            P("Sunny and pleasant", "These are good hours to suit up.",
              "Sonnig und angenehm", "Das sind gute Stunden für den Suit."),
            P("Blue sky, easy suiting", "Enjoy it, and rest in the shade now and then.",
              "Blauer Himmel, bestes Suit-Wetter", "Genieß es und mach ab und zu im Schatten Pause.", needs="cooling"),
            P("Clear sky, easy suiting", "Enjoy the sunshine while it is comfortable in suit.",
              "Klarer Himmel, gutes Suit-Wetter", "Genieß die Sonne, solange es im Suit angenehm ist."),
        ],
        "none@day": [
            P("Bright and mild", "This is lovely weather to be outside.",
              "Hell und mild", "Das ist herrliches Wetter für draußen."),
            P("Sunny and pleasant", "It is perfect weather for watching the fursuit parade.",
              "Sonnig und angenehm", "Das Wetter ist perfekt, um die Fursuit-Parade anzuschauen."),
        ],
        "suit@evening": [
            P("Clear and mild evening", "It is a lovely evening for a walk in suit.",
              "Klarer, milder Abend", "Es ist ein schöner Abend für einen Spaziergang im Suit."),
            P("Mild, clear evening", "This is a good time for photos in suit.",
              "Milder, klarer Abend", "Das ist eine gute Zeit für Fotos im Suit."),
        ],
        "none@evening": [
            P("Clear and mild evening", "It is a lovely evening for a walk.",
              "Klarer, milder Abend", "Es ist ein schöner Abend für einen Spaziergang."),
        ],
        "any@night": [
            P("Clear, mild night", "It is a nice night for a late walk.",
              "Klare, milde Nacht", "Es ist eine schöne Nacht für einen späten Spaziergang."),
            P("Mild and clear", "It is a pleasant night to be out.",
              "Mild und klar", "Es ist eine angenehme Nacht für draußen."),
        ],
    },
    "mild_grey": {
        "suit": [
            P("Cloudy and mild", "It is comfortable in suit for a good while.",
              "Bewölkt und mild", "Im Suit ist es eine ganze Weile angenehm."),
            P("Grey but mild", "It is easy going in suit, but take water with you.",
              "Grau, aber mild", "Im Suit ist es entspannt, aber nimm Wasser mit.", needs="cooling"),
        ],
        "suit@day": [
            P("Grey but mild", "It is comfortable in suit, with no strong sun on the fur.",
              "Grau, aber mild", "Im Suit ist es angenehm, weil keine starke Sonne aufs Fell scheint."),
            P("Cloudy and mild", "It is comfortable in suit, because clouds keep the sun off.",
              "Bewölkt und mild", "Im Suit ist es angenehm, weil Wolken die Sonne abhalten."),
        ],
        "none": [
            P("Cloudy and mild", "It is pleasant enough, and a light jacket will do.",
              "Bewölkt und mild", "Es ist angenehm, und eine leichte Jacke reicht.", needs="jacket"),
            P("Grey but mild", "It is pleasant outside, even without a clear sky.",
              "Grau, aber mild", "Draußen ist es auch ohne klaren Himmel angenehm."),
        ],
    },
    "mild": {
        "suit": [
            P("Mild and pleasant", "This is good suiting weather, but drink water between rounds.",
              "Mild und angenehm", "Das ist gutes Suit-Wetter, aber trink zwischen den Runden Wasser.", needs="cooling"),
            P("Nice and mild", "It is comfortable in suit for a good while.",
              "Schön mild", "Im Suit ist es eine ganze Weile angenehm."),
            P("Good suiting weather", "The air is mild, so enjoy the con in suit.",
              "Gutes Suit-Wetter", "Die Luft ist mild, also genieß die Con im Suit."),
        ],
        "none": [
            P("Mild and pleasant", "This is nice weather to be outside.",
              "Mild und angenehm", "Das ist schönes Wetter für draußen."),
            P("Nice and mild", "You need a light jacket at most.",
              "Schön mild", "Du brauchst höchstens eine leichte Jacke."),
        ],
        "suit@evening": [
            P("Mild evening", "It is pleasant for an evening walk in suit.",
              "Milder Abend", "Es ist angenehm für einen Abendspaziergang im Suit."),
        ],
        "none@evening": [
            P("Mild evening", "It is pleasant for an evening walk.",
              "Milder Abend", "Es ist angenehm für einen Abendspaziergang."),
        ],
        "any@night": [
            P("Mild night", "It is pleasant if you head out late.",
              "Milde Nacht", "Es ist angenehm, falls du spät noch rausgehst."),
        ],
    },
    # The band rows know the score and nothing else, so they may only say how
    # good the hour is. Water, shade, layers and umbrellas need a reason in
    # the forecast, and belong to the rows above.
    "band_excellent": {
        "suit": [P("Great suiting weather", "It is very comfortable in suit.",
                   "Bestes Suit-Wetter", "Im Suit ist es sehr angenehm.")],
        "none": [P("Lovely weather", "This is a great time to be outside.",
                   "Herrliches Wetter", "Das ist eine tolle Zeit für draußen.")],
    },
    "band_good": {
        "suit": [P("Good suiting weather", "It is comfortable in suit.",
                   "Gutes Suit-Wetter", "Im Suit ist es angenehm.")],
        "none": [P("Pleasant outside", "This is a good time to be outside.",
                   "Angenehm draußen", "Das ist eine gute Zeit für draußen.")],
    },
    "band_fair": {
        "suit": [P("Okay for suiting", "You can suit up, but it is not ideal.",
                   "Okay für den Suit", "Du kannst in den Suit, aber es ist nicht ideal.")],
        "none": [P("Okay outside", "You can be outside, but it is not ideal.",
                   "Draußen okay", "Du kannst rausgehen, aber es ist nicht ideal.")],
    },
    "band_poor": {
        "suit": [P("Hard going in suit", "Keep your time in suit outside short.",
                   "Anstrengend im Suit", "Halte die Zeit im Suit draußen kurz.")],
        "none": [P("Unpleasant outside", "Keep your time outdoors short.",
                   "Draußen unangenehm", "Halte die Zeit im Freien kurz.")],
    },
    "band_bad": {
        "suit": [P("Not a time for suiting", "Stay out of suit or keep to indoor areas.",
                   "Keine Zeit für den Suit", "Lass den Suit aus oder bleib damit drinnen.")],
        "none": [P("Better indoors", "Stay inside if you can.",
                   "Lieber drinnen", "Bleib drinnen, wenn du kannst.")],
    },
}

#: Who falls back to whom: a partial reads the suit texts when it has none
#: of its own, and everybody reads "any" last.
GROUP_CHAIN: Dict[str, Tuple[str, ...]] = {
    "full": ("full", "suit", "any"),
    "partial": ("partial", "suit", "any"),
    "none": ("none", "any"),
}


def phrases(situation: str, group: str, when: str) -> List[Phrase]:
    """The ways to say a situation, for whom and when.

    Every list for the time of day is tried before any list without one: a
    timeless "suit" text must never beat a "none@night" one just because it
    names the suit, and a daytime text ("sunny") must never reach the night.
    """
    table = PHRASES[situation]
    chain = GROUP_CHAIN[group]
    for key in [f"{who}@{when}" for who in chain] + list(chain):
        if key in table:
            return table[key]
    raise KeyError(f"no phrase for {situation} / {group} / {when}")


def fitting(options: List[Phrase], facts: Facts) -> List[Phrase]:
    """The ways whose advice this weather gives a reason for. Every list has
    one that needs nothing (tests/test_verdict.py)."""
    return [phrase for phrase in options if phrase.needs is None or getattr(facts, phrase.needs)]


def seed_of(latitude: float, longitude: float) -> str:
    """The place, as the pick's seed: the event page and the front page
    describe the same day of the same con in the same words."""
    return f"{latitude:.2f},{longitude:.2f}"


def _pick(options: List[Phrase], situation: str, seed: str, date: Any, part: str) -> Phrase:
    """One of the options, the same on every reload.

    The place and the situation decide where to start, the date moves one on
    each day: the same weather on four con days reads four ways (as far as
    there are four), and the part of the day moves it on again. crc32, not
    hash(): Python salts string hashes per process.
    """
    start = zlib.crc32(f"{seed}|{situation}".encode("utf-8"))
    ordinal = date.toordinal() if hasattr(date, "toordinal") else 0
    return options[(start + ordinal + PART_OFFSET.get(part, 0)) % len(options)]


def _render(phrase: Phrase, lang: str, facts: Facts) -> Tuple[str, str]:
    head, line = phrase.de if lang == "de" else phrase.en
    if facts.pollen and "{" in head + line:
        words = {
            "species": t(lang, f"pollen.{facts.pollen.get('species')}"),
            "level": t(lang, f"pollen.level.{facts.pollen.get('level')}"),
        }
        head, line = head.format(**words), line.format(**words)
    return head, line


# ------------------------------------------------------------------- out


def for_hours(
    entries: Iterable[Dict[str, Any]],
    lang: str = "en",
    profile: Optional[SuitProfile] = None,
    tz: Optional[ZoneInfo] = None,
    seed: str = "",
    part: str = "day",
) -> Optional[Dict[str, Any]]:
    """The verdict for some scored hours (``service.scored_series`` entries):
    a day, a part of a day, a con. None when no hour has a temperature.

    ``part`` (day, morning, afternoon, evening, night, event) only moves the
    pick along; whether it reads as day or night comes from the hours."""
    lang = normalise(lang)
    facts = gather(entries, tz, profile)
    if facts is None:
        return None
    situation = classify(facts)
    phrase = _pick(fitting(phrases(situation.key, facts.group, facts.when), facts), situation.key, seed, facts.date, part)
    headline, line = _render(phrase, lang, facts)
    return {
        "situation": situation.key,
        "headline": headline,
        "line": line,
        "safety": situation.safety,
        # What cost the score the most (fsi.costliest): thermal_humidity,
        # precipitation, wind, stickiness or pollen; None at a perfect 10.
        "cause": facts.cause,
    }


def advice_of(said: Optional[Dict[str, Any]], fallback: Optional[str], country: str = "") -> Optional[str]:
    """The ``advice`` of an hour or a day: the verdict's line, which knows the
    weather, where our own words may be shown (app/worldwarn/policy.py); the
    band's fixed sentence, which knows only the score, everywhere else."""
    if said and said.get("line") and policy.allows((country or "").upper(), "words"):
        return said["line"]
    return fallback


def for_hour(
    entry: Dict[str, Any],
    lang: str = "en",
    profile: Optional[SuitProfile] = None,
    tz: Optional[ZoneInfo] = None,
    seed: str = "",
) -> Optional[Dict[str, Any]]:
    """The verdict for one hour, picked like the part of the day it is in,
    so "now" and its afternoon agree when the weather does."""
    local = datetime.fromisoformat(entry["time"])
    local = local.astimezone(tz) if tz else local
    return for_hours([entry], lang, profile, tz, seed, part_of(local.hour))


def entry_of(point: WeatherPoint, result: FSIResult) -> Dict[str, Any]:
    """One reading and its score in the shape of a ``scored_series`` hour, for
    "now", which is scored on its own (a station report or the forecast hour)."""
    return {
        "time": point.time.isoformat(),
        "score": result.score if point.temperature is not None else None,
        "subscores": result.subscores,
        "temperature": point.temperature,
        "precipitation": point.precipitation,
        "precipitation_prob": point.precipitation_prob,
        "cloud_cover": point.cloud_cover,
        "wind_speed_kmh": point.wind_speed * 3.6 if point.wind_speed is not None else None,
        "wind_gust_kmh": point.wind_gust * 3.6 if point.wind_gust is not None else None,
        "weather": {"code": point.weather_code},
        "wet_ground": fsi.wet_ground(point),
    }


def day_parts(
    entries: Iterable[Dict[str, Any]],
    lang: str = "en",
    profile: Optional[SuitProfile] = None,
    tz: Optional[ZoneInfo] = None,
    seed: str = "",
    night_entries: Optional[Iterable[Dict[str, Any]]] = None,
    where: Optional[Tuple[float, float]] = None,
) -> List[Dict[str, Any]]:
    """Morning, afternoon, evening and the night after, of one day's hours,
    each with its index (mean and lowest), its temperatures and its verdict.
    Always the four parts, in order; a part the hours do not reach has
    ``hours: 0`` and Nones. ``night_entries`` are the hours of the next
    calendar day from 00:00 to 06:00 (the night is the lowest temperature,
    which ``temp_min`` carries). With ``where`` (latitude, longitude) each
    part says whether it is ``dark``: the sun below the horizon at the middle
    of most of its hours, worked out here from the place and the time and
    never taken from a forecast source (2026-12-21, the owner)."""
    entries = list(entries)
    night = list(night_entries or [])
    out: List[Dict[str, Any]] = []
    for key, start, end in DAY_PARTS + (NIGHT_PART,):
        hours = []
        for entry in (night if key == "night" else entries):
            moment = datetime.fromisoformat(entry["time"])
            hour = (moment.astimezone(tz) if tz else moment).hour
            if start <= hour < end and _number(entry.get("score")) is not None:
                hours.append(entry)
        scores = [float(e["score"]) for e in hours]
        temps = [float(e["temperature"]) for e in hours if _number(e.get("temperature")) is not None]
        mean = round(sum(scores) / len(scores), 1) if scores else None
        out.append({
            "key": key,
            "from": f"{start:02d}:00",
            "to": f"{end % 24:02d}:00",
            "hours": len(hours),
            "score": mean,
            "score_min": min(scores) if scores else None,
            "color": fsi.band_color(mean) if mean is not None else None,
            "temp_max": round(max(temps), 1) if temps else None,
            "temp_min": round(min(temps), 1) if temps else None,
            "verdict": for_hours(hours, lang, profile, tz, seed, key) if hours else None,
            "dark": _part_dark(hours, where),
        })
    return out


def _part_dark(hours: List[Dict[str, Any]], where: Optional[Tuple[float, float]]) -> Optional[bool]:
    """Whether most of a part's hours are dark at the place: the sun's height
    at the middle of each hour (app/weather/meteo.py). None without hours or a place."""
    if not hours or where is None:
        return None
    dark = sum(
        not is_daylight(datetime.fromisoformat(h["time"]) + timedelta(minutes=30), where[0], where[1])
        for h in hours
    )
    return dark * 2 > len(hours)
