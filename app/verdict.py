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

from app import fsi, profiles
from app.i18n import normalise, t
from app.meteo import is_daylight, wind_chill
from app.models import FSIResult, WeatherPoint
from app.profiles import SuitProfile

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

#: Wind in m/s, the units of app/fsi.py: a strong gust (~7 Bft) can take a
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


def _kind(code: Optional[int]) -> Optional[str]:
    """What a WMO ww code means for us (app/weather_codes.py)."""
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

    @property
    def temp(self) -> float:
        """The temperature that names the stretch: the high by day, the low
        once the evening cools it."""
        return self.temp_high if self.when == "day" else self.temp_low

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
    Situation("muggy", lambda f: f.sticky <= 4.5 or (f.cause == "stickiness" and f.sticky <= 6.5)),
    Situation("warm_sun", lambda f: f.heat <= 6.5 and f.temp_high >= 18 and f.sunny, day_only=True),
    Situation("warm", lambda f: f.heat <= 6.5 and f.temp_high >= 18),
    # -- what cost a fine score its points
    Situation("rain_risk", lambda f: f.chance >= 40 or (f.cause == "precipitation" and f.chance >= 20)),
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
    Headlines at most six words, lines at most fourteen."""

    en: Tuple[str, str]
    de: Tuple[str, str]


def P(en_head: str, en_line: str, de_head: str, de_line: str) -> Phrase:
    return Phrase((en_head, en_line), (de_head, de_line))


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
            P("Thunderstorms around", "Keep outdoor plans short and close to a building.",
              "Gewitter in der Gegend", "Halte Pläne draußen kurz und bleib nah an einem Gebäude."),
            P("Risk of thunderstorms", "When you hear thunder, head indoors and wait it out.",
              "Gewittergefahr", "Hörst du Donner, geh rein und warte es drinnen ab."),
        ],
    },
    "storm": {
        "any": [
            P("Storm gusts", "Stay indoors if you can and keep away from trees.",
              "Sturmböen", "Bleib möglichst drinnen und halte Abstand zu Bäumen."),
            P("Stormy wind", "Outdoor plans can wait; loose things may fly around.",
              "Stürmischer Wind", "Pläne draußen können warten; lose Dinge können herumfliegen."),
        ],
        "suit": [
            P("Storm gusts", "Leave the suit indoors and keep away from trees.",
              "Sturmböen", "Lass den Suit drinnen und halte Abstand zu Bäumen."),
            P("Too windy for suiting outside", "Gusts like these can lift a suit head off; stay inside.",
              "Zu stürmisch für den Suit draußen", "Bei solchen Böen sitzt kein Suit-Kopf sicher; bleib drinnen."),
        ],
    },
    "heat_danger": {
        "full": [
            P("Too hot for a fursuit", "Risk of heatstroke: stay out of suit outdoors.",
              "Zu heiß für einen Fursuit", "Gefahr eines Hitzschlags: draußen bleibt der Suit aus."),
            P("Dangerous heat in suit", "Suit up indoors only, drink plenty and watch each other.",
              "Gefährliche Hitze im Suit", "Nur drinnen in den Suit, viel trinken und aufeinander achten."),
            P("Heat risk for suiters", "Skip outdoor suiting; shade, water and the headless lounge.",
              "Hitzegefahr für Suiter", "Draußen kein Suit; Schatten, Wasser und die Headless Lounge."),
        ],
        "partial": [
            P("Dangerous heat", "Wear the suit head only indoors; drink plenty, stay in the shade.",
              "Gefährliche Hitze", "Den Kopf nur drinnen tragen; viel trinken, im Schatten bleiben."),
            P("Too hot for suit parts", "Keep head and paws off outside and drink plenty.",
              "Zu heiß für Suit-Teile", "Kopf und Pfoten draußen ablegen und viel trinken."),
        ],
        "none": [
            P("Dangerous heat", "Stay in the shade, drink plenty and rest somewhere cool.",
              "Gefährliche Hitze", "Bleib im Schatten, trink viel und ruh dich an einem kühlen Ort aus."),
            P("Very hot", "Avoid effort outside and check on each other.",
              "Sehr heiß", "Draußen Anstrengung meiden und aufeinander achten."),
        ],
    },
    "freezing_rain": {
        "any": [
            P("Freezing rain possible", "Paths can turn to ice: walk carefully, stay indoors if you can.",
              "Gefrierender Regen möglich", "Wege können vereisen: vorsichtig gehen, möglichst drinnen bleiben."),
            P("Risk of black ice", "Slippery paths: take it slow and wear shoes with grip.",
              "Glättegefahr", "Rutschige Wege: langsam gehen und Schuhe mit Profil tragen."),
        ],
        "full": [
            P("Freezing rain possible", "Feetpaws have no grip on ice: keep the suit indoors.",
              "Gefrierender Regen möglich", "Feetpaws haben auf Eis keinen Halt: lass den Suit drinnen."),
            P("Risk of black ice", "Slippery paths and wet fur: suit up indoors only.",
              "Glättegefahr", "Glatte Wege und nasses Fell: nur drinnen in den Suit."),
        ],
    },
    "bitter_cold": {
        "any": [
            P("Bitter cold", "Cover all skin, keep trips outside short and warm up often.",
              "Eisige Kälte", "Haut bedecken, nur kurz nach draußen und oft aufwärmen."),
            P("Severe cold", "Frostbite risk on bare skin: hat, gloves, short trips.",
              "Strenge Kälte", "Erfrierungsgefahr an nackter Haut: Mütze, Handschuhe, kurze Wege."),
        ],
        "full": [
            P("Bitter cold", "The suit helps, but keep trips short and warm up often.",
              "Eisige Kälte", "Der Suit hilft, trotzdem nur kurz raus und oft aufwärmen."),
            P("Severe cold", "Fur keeps the worst off; handlers need warm layers and short trips.",
              "Strenge Kälte", "Das Fell hält einiges ab; Handler brauchen warme Schichten und kurze Wege."),
        ],
    },
    "hot_sun": {
        "full@day": [
            P("Hot sun", "Keep suit-up rounds short and take headless lounge breaks.",
              "Heiße Sonne", "Kurze Runden im Suit, Pausen in der Headless Lounge."),
            P("Strong sun, hot suit", "Stay in the shade and visit the headless lounge often.",
              "Starke Sonne, heißer Suit", "Bleib im Schatten und geh oft in die Headless Lounge."),
            P("Hot and sunny", "Short rounds only, with a handler, water and shade.",
              "Heiß und sonnig", "Nur kurze Runden, mit Handler, Wasser und Schatten."),
        ],
        "partial@day": [
            P("Hot sun", "Take the head off in the shade often and drink plenty.",
              "Heiße Sonne", "Nimm den Kopf im Schatten oft ab und trink viel."),
            P("Hot and sunny", "Head on for photos, then off and into the shade.",
              "Heiß und sonnig", "Kopf auf für Fotos, danach ab damit und in den Schatten."),
        ],
        "none@day": [
            P("Hot sun", "Find shade, wear a hat and drink plenty of water.",
              "Heiße Sonne", "Such Schatten, trag einen Hut und trink viel Wasser."),
            P("Hot and sunny", "Sun cream, a hat and water; rest in the shade.",
              "Heiß und sonnig", "Sonnencreme, Hut und Wasser; Pausen im Schatten."),
        ],
    },
    "hot": {
        "full": [
            P("Hot in a suit", "Keep rounds short and plan headless lounge breaks.",
              "Heiß im Suit", "Halte die Runden kurz und plane Pausen in der Headless Lounge."),
            P("Heat in a suit", "Short rounds, plenty of water and a handler nearby.",
              "Hitze im Suit", "Kurze Runden, viel Wasser und ein Handler in der Nähe."),
            P("Hot for suiting", "Plan breaks in the headless lounge and drink often.",
              "Heiß für den Suit", "Plane Pausen in der Headless Lounge und trink oft."),
        ],
        "partial": [
            P("Hot under the head", "Take the head off often and keep water close.",
              "Heiß unter dem Kopf", "Nimm den Kopf oft ab und halte Wasser griffbereit."),
            P("Hot in a partial", "Short rounds, head off in breaks, plenty of water.",
              "Heiß im Partial", "Kurze Runden, Kopf ab in den Pausen, viel Wasser."),
        ],
        "none": [
            P("Hot", "Take it easy, drink plenty and rest somewhere cool.",
              "Heiß", "Lass es ruhig angehen, trink viel und ruh dich kühl aus."),
            P("Hot air", "Light clothes, plenty of water and a cool place to rest.",
              "Heiße Luft", "Leichte Kleidung, viel Wasser und ein kühler Ort zum Ausruhen."),
        ],
    },
    "pollen": {
        "any": [
            P("Pollen: {species}, {level}", "Keep your allergy medicine at hand.",
              "Pollen: {species}, {level}", "Halte dein Allergiemittel griffbereit."),
            P("Pollen: {species}, {level}", "Plan indoor breaks if eyes and nose start to itch.",
              "Pollen: {species}, {level}", "Plane Pausen drinnen ein, wenn Augen und Nase jucken."),
        ],
    },
    "snow": {
        "suit": [
            P("Snowy", "Lovely for photos; dry the suit well afterwards.",
              "Schnee", "Schön für Fotos; den Suit danach gut trocknen."),
            P("Snow falling", "Snow melts into the fur, so plan time to dry it.",
              "Es schneit", "Schnee taut ins Fell, also Zeit zum Trocknen einplanen."),
        ],
        "full": [
            P("Snowy", "Lovely for photos; dry the suit well afterwards.",
              "Schnee", "Schön für Fotos; den Suit danach gut trocknen."),
            P("Snow falling", "Snow melts into the fur, so plan time to dry it.",
              "Es schneit", "Schnee taut ins Fell, also Zeit zum Trocknen einplanen."),
            P("Snowy and wintry", "Mind wet feetpaws and slippery paths.",
              "Winterlich mit Schnee", "Vorsicht mit nassen Feetpaws und glatten Wegen."),
        ],
        "none": [
            P("Snowy", "Wrap up warm and mind slippery paths.",
              "Schnee", "Zieh dich warm an und pass auf glatten Wegen auf."),
            P("Snow falling", "Warm boots and a hood help.",
              "Es schneit", "Warme Stiefel und eine Kapuze helfen."),
        ],
    },
    "rain": {
        "suit": [
            P("Rainy", "Keep the suit indoors; wet fur takes hours to dry.",
              "Regnerisch", "Lass den Suit drinnen; nasses Fell braucht Stunden zum Trocknen."),
            P("Steady rain", "A time for indoor suiting and the dealers' den.",
              "Anhaltender Regen", "Zeit für den Suit drinnen und den Dealers' Den."),
            P("Wet out", "Suit up inside; outdoors, a rain cover and a towel help.",
              "Nass draußen", "Lieber drinnen in den Suit; draußen helfen Regenschutz und Handtuch."),
        ],
        "none": [
            P("Rainy", "Bring an umbrella or a rain jacket.",
              "Regnerisch", "Nimm einen Schirm oder eine Regenjacke mit."),
            P("Steady rain", "A good time for the dealers' den and indoor panels.",
              "Anhaltender Regen", "Gute Zeit für den Dealers' Den und Panels drinnen."),
        ],
        "suit@evening": [
            P("Rainy evening", "Keep the suit indoors; wet fur takes hours to dry.",
              "Regnerischer Abend", "Lass den Suit drinnen; nasses Fell braucht Stunden zum Trocknen."),
        ],
        "suit@night": [
            P("Rainy night", "Keep the suit indoors tonight.",
              "Regnerische Nacht", "Der Suit bleibt heute Nacht drinnen."),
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
            P("Light drizzle", "A rain cover keeps the fur dry.",
              "Leichter Nieselregen", "Ein Regenschutz hält das Fell trocken."),
            P("A little rain", "Not much, but fur soaks it up: bring a cover.",
              "Ein bisschen Regen", "Nicht viel, aber das Fell saugt es auf: Regenschutz mitnehmen."),
            P("Drizzly", "Light rain adds up in fur; a cover and a towel help.",
              "Nieselig", "Leichter Regen sammelt sich im Fell; Regenschutz und Handtuch helfen."),
        ],
        "none": [
            P("Light drizzle", "A light rain jacket is enough.",
              "Leichter Nieselregen", "Eine leichte Regenjacke reicht."),
            P("A little rain", "A hood or a small umbrella will do.",
              "Ein bisschen Regen", "Eine Kapuze oder ein kleiner Schirm reichen."),
        ],
    },
    "showers": {
        "suit": [
            P("Showers at times", "Suit up near cover and keep a rain cover handy.",
              "Zeitweise Schauer", "Im Suit nah am Dach bleiben, Regenschutz griffbereit."),
            P("On-and-off showers", "Use the dry spells and stay close to a roof.",
              "Mal Schauer, mal trocken", "Nutze die trockenen Phasen und bleib nah an einem Dach."),
            P("A few showers", "Keep a towel and a rain cover in the bag.",
              "Einzelne Schauer", "Handtuch und Regenschutz gehören in die Tasche."),
        ],
        "none": [
            P("Showers at times", "Keep an umbrella handy.",
              "Zeitweise Schauer", "Halte einen Schirm bereit."),
            P("A few showers", "A light rain jacket covers it.",
              "Einzelne Schauer", "Eine leichte Regenjacke reicht."),
        ],
    },
    "windy": {
        "suit": [
            P("Gusty", "Mind your head and tail out there.",
              "Böig", "Pass draußen auf Kopf und Schwanz auf."),
            P("Windy", "Hold on to your suit head in open spaces.",
              "Windig", "Halt auf offenen Flächen den Suit-Kopf fest."),
            P("Strong gusts", "Keep a hand free for your head and a handler close.",
              "Kräftige Böen", "Eine Hand frei für den Kopf, einen Handler in der Nähe."),
        ],
        "none": [
            P("Windy", "Hold on to your hat and con badge.",
              "Windig", "Halt Hut und Con-Badge gut fest."),
            P("Gusty", "A windproof jacket helps.",
              "Böig", "Eine winddichte Jacke hilft."),
        ],
    },
    "muggy": {
        "full": [
            P("Muggy", "You'll be warm fast in a suit: pace yourself.",
              "Schwül", "Im Suit wird dir schnell warm: teil dir die Kräfte ein."),
            P("Sticky air", "Humid air slows cooling down: plan breaks and drink often.",
              "Drückende Luft", "Feuchte Luft bremst das Abkühlen: Pausen einplanen, oft trinken."),
        ],
        "partial": [
            P("Muggy", "It gets stuffy under the head fast: take breaks to air out.",
              "Schwül", "Unter dem Kopf wird es schnell stickig: Pausen zum Lüften."),
            P("Sticky air", "Head off now and then, and drink often.",
              "Drückende Luft", "Ab und zu den Kopf ab und oft trinken."),
        ],
        "none": [
            P("Muggy", "Sticky air: light clothes and water help.",
              "Schwül", "Drückende Luft: leichte Kleidung und Wasser helfen."),
            P("Humid", "Take it easy and drink enough.",
              "Feuchtwarm", "Lass es ruhig angehen und trink genug."),
        ],
    },
    "warm_sun": {
        "full@day": [
            P("Warm sunshine", "A suit heats up fast in the sun: plan shade breaks.",
              "Warmer Sonnenschein", "In der Sonne heizt sich ein Suit schnell auf: Schattenpausen einplanen."),
            P("Sunny and warm", "Good in shorter rounds; keep water and shade close.",
              "Sonnig und warm", "Gut in kürzeren Runden; Wasser und Schatten in der Nähe."),
        ],
        "partial@day": [
            P("Sunny and warm", "Take the head off in the shade now and then.",
              "Sonnig und warm", "Nimm ab und zu im Schatten den Kopf ab."),
            P("Warm sunshine", "Drink often and air out under the head in breaks.",
              "Warmer Sonnenschein", "Trink oft und lüfte in den Pausen unter dem Kopf."),
        ],
        "none@day": [
            P("Sunny and warm", "Sun cream and water, and enjoy it.",
              "Sonnig und warm", "Sonnencreme und Wasser, und dann genießen."),
            P("Warm sunshine", "A hat and a bottle of water are all you need.",
              "Warmer Sonnenschein", "Ein Hut und eine Flasche Wasser reichen."),
        ],
    },
    "warm": {
        "full": [
            P("Warm in a suit", "Plan breaks and drink water between rounds.",
              "Warm im Suit", "Plane Pausen ein und trink zwischen den Runden Wasser."),
            P("Getting warm", "Fine in shorter rounds; keep water close.",
              "Es wird warm", "Gut in kürzeren Runden; Wasser in der Nähe behalten."),
        ],
        "full@evening": [
            P("Warm evening", "Still warm in a suit: breaks and water.",
              "Warmer Abend", "Im Suit noch warm: Pausen und Wasser."),
            P("Warm in a suit", "Plan breaks and drink water between rounds.",
              "Warm im Suit", "Plane Pausen ein und trink zwischen den Runden Wasser."),
        ],
        "partial": [
            P("Warm under the head", "Take the head off in breaks and drink water.",
              "Warm unter dem Kopf", "Nimm in den Pausen den Kopf ab und trink Wasser."),
            P("Getting warm", "Short breaks without the head keep it comfortable.",
              "Es wird warm", "Kurze Pausen ohne Kopf halten es angenehm."),
        ],
        "none": [
            P("Warm", "Light clothes and a bottle of water help.",
              "Warm", "Leichte Kleidung und eine Flasche Wasser helfen."),
            P("Warm air", "Drink enough and take it easy.",
              "Warme Luft", "Trink genug und lass es ruhig angehen."),
        ],
    },
    "rain_risk": {
        "suit": [
            P("Rain possible", "Keep a rain cover handy and know where the nearest roof is.",
              "Regen möglich", "Regenschutz griffbereit und das nächste Dach im Blick."),
            P("A chance of rain", "Suit up, but stay close to shelter.",
              "Regen nicht ausgeschlossen", "Ab in den Suit, aber bleib in der Nähe eines Dachs."),
            P("Maybe a shower", "Fine for suiting; pack a rain cover just in case.",
              "Vielleicht ein Schauer", "Gut für den Suit; Regenschutz für alle Fälle einpacken."),
        ],
        "none": [
            P("Rain possible", "An umbrella in the bag won't hurt.",
              "Regen möglich", "Ein Schirm in der Tasche schadet nicht."),
            P("A chance of rain", "Take a light rain jacket along.",
              "Regen nicht ausgeschlossen", "Nimm eine leichte Regenjacke mit."),
        ],
    },
    "breezy": {
        "suit": [
            P("Breezy", "The breeze keeps the suit cool; hold on to your head.",
              "Frischer Wind", "Der Wind kühlt den Suit; halt den Kopf gut fest."),
            P("A fresh breeze", "Nice and airy in suit; mind your tail in gusts.",
              "Frische Brise", "Schön luftig im Suit; in Böen auf den Schwanz achten."),
        ],
        "none": [
            P("Breezy", "A light jacket helps against the wind.",
              "Frischer Wind", "Eine leichte Jacke hilft gegen den Wind."),
            P("A fresh breeze", "Bring a layer; the wind makes it feel cooler.",
              "Frische Brise", "Nimm eine Schicht mehr mit; der Wind kühlt."),
        ],
    },
    "still": {
        "suit": [
            P("Still air", "No breeze to cool the suit: take breaks somewhere cool.",
              "Kein Wind", "Keine Brise kühlt den Suit: Pausen an einem kühlen Ort."),
            P("Calm and close", "Without wind a suit warms up faster; plan breaks.",
              "Windstill", "Ohne Wind wird es im Suit schneller warm; Pausen einplanen."),
        ],
        "none": [
            P("Calm air", "Hardly a breeze; light clothes are enough.",
              "Windstill", "Kaum ein Lüftchen; leichte Kleidung reicht."),
            P("Still air", "A calm, easy time to be outside.",
              "Kein Wind", "Ruhig und angenehm für draußen."),
        ],
    },
    "fog": {
        "suit": [
            P("Foggy", "Moody light for photos; damp air settles in the fur.",
              "Neblig", "Stimmungsvolles Licht für Fotos; feuchte Luft legt sich ins Fell."),
            P("Misty and grey", "Comfortable in suit; a dry towel helps afterwards.",
              "Neblig-grau", "Angenehm im Suit; danach hilft ein trockenes Handtuch."),
        ],
        "none": [
            P("Foggy", "Damp and grey; a warm layer helps.",
              "Neblig", "Feucht und grau; eine warme Schicht hilft."),
            P("Misty", "Take care crossing roads; drivers see less.",
              "Diesig", "Vorsicht beim Überqueren von Straßen; Autofahrer sehen weniger."),
        ],
    },
    "frosty": {
        "full": [
            P("Frosty and dry", "Cosy in a suit; mind icy paths in feetpaws.",
              "Frostig und trocken", "Im Suit kuschelig; mit Feetpaws Vorsicht auf glatten Wegen."),
            P("Freezing but dry", "The fur keeps you warm; handlers need thick coats.",
              "Frostig, aber trocken", "Das Fell hält warm; Handler brauchen dicke Jacken."),
        ],
        "partial": [
            P("Frosty and dry", "Warm head and paws; wear warm layers with the partial.",
              "Frostig und trocken", "Kopf und Pfoten warm; zum Partial warme Schichten anziehen."),
            P("Freezing but dry", "Thermal layers under the partial keep the rest warm.",
              "Frostig, aber trocken", "Thermowäsche unter dem Partial hält den Rest warm."),
        ],
        "none": [
            P("Frosty and dry", "Hat, gloves and a warm coat.",
              "Frostig und trocken", "Mütze, Handschuhe und eine warme Jacke."),
            P("Freezing but dry", "Wrap up warm and watch for icy patches.",
              "Frostig, aber trocken", "Zieh dich warm an und achte auf glatte Stellen."),
        ],
    },
    "cold_dry": {
        "full": [
            P("Crisp and dry", "Cosy in a suit, cold paws for everyone else.",
              "Knackig kalt und trocken", "Im Suit kuschelig, alle anderen kriegen kalte Pfoten."),
            P("Cold and dry", "Proper suiting weather: the fur keeps you warm.",
              "Kalt und trocken", "Bestes Suit-Wetter: das Fell hält dich warm."),
            P("Chilly and dry", "Great for long walks in suit; handlers, wrap up.",
              "Frisch und trocken", "Super für lange Runden im Suit; Handler, zieht euch warm an."),
        ],
        "partial": [
            P("Crisp and dry", "Head and paws stay warm; dress warmly underneath.",
              "Knackig kalt und trocken", "Kopf und Pfoten bleiben warm; drunter warm anziehen."),
            P("Cold and dry", "Good partial weather with a warm jacket.",
              "Kalt und trocken", "Gutes Partial-Wetter mit warmer Jacke."),
        ],
        "none": [
            P("Crisp and dry", "Wrap up warm and enjoy the fresh air.",
              "Knackig kalt und trocken", "Zieh dich warm an und genieß die frische Luft."),
            P("Cold and dry", "Coat, hat and gloves, and off you go.",
              "Kalt und trocken", "Jacke, Mütze, Handschuhe, und los geht's."),
        ],
        "suit@evening": [
            P("Chilly evening", "Cosy in a suit; handlers want a warm coat.",
              "Kalter Abend", "Im Suit kuschelig; Handler brauchen eine warme Jacke."),
            P("Crisp and dry", "Cosy in a suit, cold paws for everyone else.",
              "Knackig kalt und trocken", "Im Suit kuschelig, alle anderen kriegen kalte Pfoten."),
        ],
        "suit@night": [
            P("Cold night", "Cosy in a suit; everyone else wants a warm coat.",
              "Kalte Nacht", "Im Suit kuschelig; alle anderen brauchen eine warme Jacke."),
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
            P("Cold out", "Cosy in a suit; handlers want a warm coat.",
              "Kalt draußen", "Im Suit kuschelig; Handler brauchen eine warme Jacke."),
            P("Chilly", "Warm in fur; everyone else, wrap up.",
              "Frisch", "Im Fell warm; alle anderen: warm anziehen."),
        ],
        "none": [
            P("Cold out", "A warm coat, hat and gloves.",
              "Kalt draußen", "Warme Jacke, Mütze und Handschuhe."),
            P("Chilly", "Wrap up warm before you head out.",
              "Frisch", "Zieh dich warm an, bevor du rausgehst."),
        ],
    },
    "cool": {
        "suit": [
            P("Cool and comfy", "Good suiting weather; you can stay out a while.",
              "Kühl und angenehm", "Gutes Suit-Wetter; du kannst länger draußen bleiben."),
            P("Fresh air", "Cool enough for long rounds in suit.",
              "Frische Luft", "Kühl genug für lange Runden im Suit."),
            P("Nice and cool", "The suit stays comfortable for a good long while.",
              "Schön kühl", "Im Suit bleibt es lange angenehm."),
        ],
        "none": [
            P("Cool and fresh", "Bring a jacket and enjoy being outside.",
              "Kühl und frisch", "Nimm eine Jacke mit und genieß die Zeit draußen."),
            P("A bit cool", "A warm layer and you're set.",
              "Etwas kühl", "Eine warme Schicht, und es passt."),
        ],
        "suit@evening": [
            P("Cool evening", "Comfortable in suit for an evening walk.",
              "Kühler Abend", "Angenehm im Suit für einen Abendspaziergang."),
            P("Fresh evening air", "Cool enough for a long evening round in suit.",
              "Frische Abendluft", "Kühl genug für eine lange Abendrunde im Suit."),
        ],
        "suit@night": [
            P("Cool night", "Comfortable in suit if you head out.",
              "Kühle Nacht", "Angenehm im Suit, falls du rausgehst."),
        ],
        "none@evening": [
            P("Cool evening", "Bring a jacket for later.",
              "Kühler Abend", "Nimm für später eine Jacke mit."),
        ],
        "none@night": [
            P("Cool night", "Bring a jacket if you head out.",
              "Kühle Nacht", "Nimm eine Jacke mit, wenn du rausgehst."),
        ],
    },
    "warm_fine": {
        "suit": [
            P("Warm but comfortable", "Keep water close and take breaks.",
              "Warm, aber angenehm", "Wasser in der Nähe behalten und Pausen machen."),
            P("Pleasantly warm", "Dry air helps; still drink between rounds.",
              "Angenehm warm", "Trockene Luft hilft; trotzdem zwischen den Runden trinken."),
        ],
        "none": [
            P("Warm and pleasant", "Light clothes and water, and enjoy it.",
              "Warm und angenehm", "Leichte Kleidung, Wasser, und genießen."),
            P("Lovely and warm", "A great time to be outside.",
              "Schön warm", "Herrliche Zeit für draußen."),
        ],
    },
    "mild_clear": {
        "suit@day": [
            P("Bright and mild", "A great day for the fursuit parade.",
              "Hell und mild", "Ein toller Tag für die Fursuit-Parade."),
            P("Sunny and pleasant", "Good hours to suit up; keep water close.",
              "Sonnig und angenehm", "Gute Stunden für den Suit; Wasser griffbereit."),
            P("Blue sky, easy suiting", "Enjoy it, and take a shade break now and then.",
              "Blauer Himmel, bestes Suit-Wetter", "Genieß es, und ab und zu eine Pause im Schatten."),
        ],
        "none@day": [
            P("Bright and mild", "Lovely weather to be outside.",
              "Hell und mild", "Herrliches Wetter für draußen."),
            P("Sunny and pleasant", "Perfect for watching the fursuit parade.",
              "Sonnig und angenehm", "Perfekt, um bei der Fursuit-Parade zuzuschauen."),
        ],
        "suit@evening": [
            P("Clear and mild evening", "Lovely for an evening walk in suit.",
              "Klarer, milder Abend", "Schön für einen Abendspaziergang im Suit."),
            P("Mild, clear evening", "Good for photos at dusk; it cools off later.",
              "Milder, klarer Abend", "Gut für Fotos in der Dämmerung; später wird es kühler."),
        ],
        "none@evening": [
            P("Clear and mild evening", "Lovely for an evening walk.",
              "Klarer, milder Abend", "Schön für einen Abendspaziergang."),
        ],
        "any@night": [
            P("Clear, mild night", "Nice for a late walk.",
              "Klare, milde Nacht", "Schön für einen späten Spaziergang."),
            P("Mild and clear", "A pleasant night to be out.",
              "Mild und klar", "Eine angenehme Nacht für draußen."),
        ],
    },
    "mild_grey": {
        "suit": [
            P("Cloudy and mild", "Comfortable in suit for a good while.",
              "Bewölkt und mild", "Im Suit eine ganze Weile angenehm."),
            P("Grey but mild", "Easy going in suit; take water along.",
              "Grau, aber mild", "Entspannt im Suit; Wasser mitnehmen."),
        ],
        "suit@day": [
            P("Grey but mild", "Comfortable in suit: no strong sun to heat the fur.",
              "Grau, aber mild", "Angenehm im Suit: keine starke Sonne heizt das Fell auf."),
            P("Cloudy and mild", "Comfortable in suit; the clouds keep the sun off.",
              "Bewölkt und mild", "Angenehm im Suit; die Wolken halten die Sonne ab."),
        ],
        "none": [
            P("Cloudy and mild", "Pleasant enough; a light jacket will do.",
              "Bewölkt und mild", "Angenehm genug; eine leichte Jacke reicht."),
            P("Grey but mild", "A light layer is all you need.",
              "Grau, aber mild", "Eine leichte Schicht reicht."),
        ],
    },
    "mild": {
        "suit": [
            P("Mild and pleasant", "Good suiting weather; drink water between rounds.",
              "Mild und angenehm", "Gutes Suit-Wetter; zwischen den Runden Wasser trinken."),
            P("Nice and mild", "Comfortable in suit for a good while.",
              "Schön mild", "Im Suit eine ganze Weile angenehm."),
            P("Good suiting weather", "Mild air; enjoy the con and keep water close.",
              "Gutes Suit-Wetter", "Milde Luft; genieß die Con und hab Wasser dabei."),
        ],
        "none": [
            P("Mild and pleasant", "Nice weather to be outside.",
              "Mild und angenehm", "Schönes Wetter für draußen."),
            P("Nice and mild", "A light jacket at most.",
              "Schön mild", "Höchstens eine leichte Jacke."),
        ],
        "suit@evening": [
            P("Mild evening", "Pleasant for an evening walk in suit.",
              "Milder Abend", "Angenehm für einen Abendspaziergang im Suit."),
        ],
        "none@evening": [
            P("Mild evening", "Pleasant for an evening walk.",
              "Milder Abend", "Angenehm für einen Abendspaziergang."),
        ],
        "any@night": [
            P("Mild night", "Pleasant if you head out late.",
              "Milde Nacht", "Angenehm, falls du spät noch rausgehst."),
        ],
    },
    # The band rows: what the old advice said, a little shorter.
    "band_excellent": {
        "suit": [P("Great suiting weather", "Enjoy the con, and keep water close.",
                   "Bestes Suit-Wetter", "Genieß die Con und hab Wasser dabei.")],
        "none": [P("Lovely weather", "A great time to be outside.",
                   "Herrliches Wetter", "Eine tolle Zeit für draußen.")],
    },
    "band_good": {
        "suit": [P("Good suiting weather", "Comfortable in suit; still take water with you.",
                   "Gutes Suit-Wetter", "Angenehm im Suit; trotzdem Wasser mitnehmen.")],
        "none": [P("Pleasant outside", "Dress for the weather and bring water.",
                   "Angenehm draußen", "Passend anziehen und Wasser mitnehmen.")],
    },
    "band_fair": {
        "suit": [P("Okay for suiting", "Plan breaks and drink enough water.",
                   "Okay für den Suit", "Plane Pausen ein und trink genug.")],
        "none": [P("Okay outside", "Plan for the weather: a layer or an umbrella.",
                   "Draußen okay", "Auf das Wetter einstellen: eine Schicht mehr oder ein Schirm.")],
    },
    "band_poor": {
        "suit": [P("Hard going in suit", "Keep rounds short and bring a handler.",
                   "Anstrengend im Suit", "Halte die Runden kurz und nimm einen Handler mit.")],
        "none": [P("Unpleasant outside", "Keep time outdoors short.",
                   "Draußen unangenehm", "Halte die Zeit im Freien kurz.")],
    },
    "band_bad": {
        "suit": [P("Not a time for suiting", "Stay out of suit or stick to indoor areas.",
                   "Keine Zeit für den Suit", "Bleib aus dem Suit oder halte dich drinnen auf.")],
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
    phrase = _pick(phrases(situation.key, facts.group, facts.when), situation.key, seed, facts.date, part)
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
    at the middle of each hour (app/meteo.py). None without hours or a place."""
    if not hours or where is None:
        return None
    dark = sum(
        not is_daylight(datetime.fromisoformat(h["time"]) + timedelta(minutes=30), where[0], where[1])
        for h in hours
    )
    return dark * 2 > len(hours)
