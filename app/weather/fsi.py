"""The Fursuitability Index.

Author: laffiesphere.

A 0-10 score for how pleasant (and how safe) it is to be outdoors -- in a full
fursuit by default, or in whatever part of one a person wears (see
``app/cons/profiles.py``; with no suit at all it is an ordinary outdoor comfort
score). Four weighted sub-scores feed the result:

    thermal_humidity  heat stress -- wet-bulb temperature plus a solar load,
                      because a suit blocks evaporative cooling and soaks up sun
    precipitation     rain now and the odds of rain, plus a "wet ground" penalty
    wind              U-shaped: still air traps heat, gales knock heads off
    stickiness        dew point, i.e. how clammy the air feels

The result is then held to the *lower* of that mean and the heat and rain
sub-scores, because a weighted mean would otherwise let a perfect rain score
rescue an hour nobody should be suited in -- and, from the other side, let a
mild sunny afternoon carry a wet one. Neither of those two can be averaged away:
whichever is worse is the number the hour gets.

With an allergy chosen (app/weather/allergy.py) a fifth part, pollen, joins them. It
has no weight in the mean: like heat and rain it holds the hour down on its
own, so a strong pollen day cannot be averaged away either. Without one the
index is exactly what it always was.

Official DWD warnings deliberately do *not* affect the score. They are published
alongside it -- marked on the hourly bars over the hours they cover -- and left
for the reader to weigh, rather than folded into a single number.
"""

from __future__ import annotations

from datetime import datetime
from math import sqrt
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from app.cons import profiles
from app.config import settings
from app.i18n import t
from app.weather.meteo import (
    apparent_solar_load,
    dewpoint as calc_dewpoint,
    relative_humidity,
    wetbulb,
    wind_chill,
)
from app.models import OBSERVED_SOURCES, FSIResult, WeatherPoint
from app.cons.profiles import SuitProfile
from app.weather.weather_codes import describe as describe_code, is_thunderstorm, wet_rate

#: (minimum score, i18n key, colour). Checked from the top down.
#:
#: The single source of truth for the scale -- the service reuses it for the
#: hourly series and the API publishes it so the frontend never keeps its own
#: copy to drift out of step. Colours come from the festival palette, with the
#: two "go outside" greens kept clean and clearly apart.
BANDS: List[Tuple[float, str, str]] = [
    (8.5, "excellent", "#40ad3e"),  # clean green
    (7.0, "good", "#7cc243"),  # lighter green
    (5.0, "fair", "#ffd633"),  # Festival Amber
    (3.0, "poor", "#ff8a3d"),  # amber -> alarm transition
    (0.0, "bad", "#f13ca3"),  # Hot Pink
]


def band_color(score: float) -> str:
    for threshold, _key, color in BANDS:
        if score >= threshold:
            return color
    return BANDS[-1][2]


def _advice_key(key: str, profile: Optional[SuitProfile]) -> str:
    """Suit advice ("bring a handler") for anyone in suit, plain advice for the
    rest: telling someone in a T-shirt to stay out of suit is no advice at all."""
    if profile is not None and not profile.suited:
        return f"advice_plain.{key}"
    return f"advice.{key}"


def band_scale(lang: str = "en", profile: Optional[SuitProfile] = None) -> List[Dict]:
    """The scale as the API publishes it, for legends and client-side colouring.

    The advice rides along so a client showing a forecast hour -- which carries
    only its score -- can still say what that score means for the reader. It says
    how good the hour is and nothing about the weather, which a score does not
    know: advice such as "drink water" comes from app/weather/verdict.py.
    """
    return [
        {
            "min": threshold,
            "key": key,
            "label": t(lang, f"band.{key}"),
            "color": color,
            "advice": t(lang, _advice_key(key, profile)),
        }
        for threshold, key, color in BANDS
    ]


EASTER_EGGS: Dict[float, str] = {
    6.9: "nice",
    6.7: "ravi67",
}

#: The parts of the score, in the order they are reported, and the phrase book
#: entry each one's name comes from. The hourly series does not repeat the
#: names -- they are the same for all 120 hours -- so the summary publishes them
#: once from here, and a score carries the very same strings.
SUBSCORE_LABELS: Dict[str, str] = {
    "thermal_humidity": "sub.thermal",
    "precipitation": "sub.precipitation",
    "wind": "sub.wind",
    "stickiness": "sub.stickiness",
}


def subscore_labels(lang: str = "en") -> Dict[str, str]:
    """What each part of the score is called, for a client that draws them."""
    return {key: t(lang, phrase) for key, phrase in SUBSCORE_LABELS.items()}


def weight_scale(lang: str = "en") -> List[Dict[str, Any]]:
    """How much each part counts, heaviest first: the ring on the front page.
    The same numbers the score is computed with (``fsi.weights``)."""
    labels = subscore_labels(lang)
    weights = settings.fsi.weights
    parts = [
        {"key": key, "label": labels.get(key, key), "weight": float(weights.get(key, 0.0))}
        for key in SUBSCORE_LABELS
    ]
    return sorted((p for p in parts if p["weight"] > 0), key=lambda p: -p["weight"])


def _band(score: float, lang: str, profile: Optional[SuitProfile] = None) -> Tuple[str, str, str]:
    for threshold, key, color in BANDS:
        if score >= threshold:
            return t(lang, f"band.{key}"), color, t(lang, _advice_key(key, profile))
    key = BANDS[-1][1]
    return t(lang, f"band.{key}"), BANDS[-1][2], t(lang, _advice_key(key, profile))


def _suit_setting(name: str, default: float) -> float:
    try:
        return float(settings.fsi.suit.get(name, default))
    except (TypeError, ValueError):
        return default


def _num(value: float) -> str:
    """A penalty or cap as people write it: "2", "1.4", never "2.0"."""
    return f"{value:.1f}".rstrip("0").rstrip(".")


def _blend(unsuited: float, suited: float, exposure: float) -> float:
    """Between the out-of-suit value and the full-suit one, by exposure."""
    return unsuited + (suited - unsuited) * exposure


def effective_heat(
    wetbulb_c: float, solar_load: float, profile: SuitProfile
) -> Tuple[float, float, float]:
    """(effective wet-bulb, sun load as felt, relief) for this profile.

    The thresholds are drawn for a full suit, with the suit itself in the sun
    load. Out of suit, sweat evaporates and bare skin soaks up less sun, so the
    same air feels cooler: the relief moves the reading down the same scale
    rather than keeping a second set of thresholds that could drift apart.
    """
    heat = profile.exposure("heat")
    sun = profile.exposure("sun")
    sun_floor = _suit_setting("sun_floor", 0.35)
    felt_sun = solar_load * _blend(sun_floor, 1.0, sun)
    relief = (1.0 - heat) * _suit_setting("heat_relief", 3.0)
    return wetbulb_c + felt_sun - relief, felt_sun, relief


#: (wind chill in deg C at the bottom of the step, score) for someone out of
#: suit and dressed for the season. A suit is warm, so a full suit never loses
#: points to the cold; see _cold_score.
COLD_STEPS: List[Tuple[float, float]] = [
    (10.0, 10.0),
    (5.0, 9.0),
    (0.0, 8.0),
    (-5.0, 6.5),
    (-10.0, 5.0),
    (-15.0, 3.5),
    (-25.0, 2.0),
]


def _cold_score(point: WeatherPoint, profile: SuitProfile) -> Tuple[float, Optional[float]]:
    """How much the cold costs someone not wrapped in fur, or 10 in a full suit."""
    exposure = profile.exposure("heat")
    if exposure >= 1.0 or point.temperature is None or point.temperature > 10.0:
        return 10.0, None
    chill = wind_chill(point.temperature, point.wind_speed)
    unsuited = 0.5
    for floor, score in COLD_STEPS:
        if chill >= floor:
            unsuited = score
            break
    return _blend(unsuited, 10.0, exposure), chill


def _thermal_score(
    point: WeatherPoint,
    wetbulb_c: float,
    solar_load: float,
    lang: str,
    profile: Optional[SuitProfile] = None,
) -> Tuple[float, str]:
    profile = profile or profiles.default()
    mapping = settings.fsi.thermal_mapping
    effective, felt_sun, relief = effective_heat(wetbulb_c, solar_load, profile)
    solar_load = felt_sun

    if effective <= mapping["optimal_max"]:
        score = 10.0
    elif effective <= mapping["good_max"]:
        score = 8.5
    elif effective <= mapping["fair_max"]:
        score = 6.5
    elif effective <= mapping["poor_max"]:
        score = 4.5
    elif effective <= mapping["bad_max"]:
        score = 2.5
    else:
        score = 0.5

    reasons = [t(lang, "reason.wetbulb", value=f"{effective:.1f}")]
    if solar_load >= 0.5:
        reasons.append(t(lang, "reason.sunload", value=f"{solar_load:.1f}"))
    if relief >= 0.05:
        reasons.append(t(lang, "reason.suitrelief", value=f"{relief:.1f}"))

    # Still air on a warm day removes the last bit of convective cooling -- of
    # which a suit has very little to spare, and bare skin plenty.
    if point.wind_speed is not None and point.wind_speed < 1.0 and effective >= mapping["fair_max"]:
        penalty = 2.0 * profile.exposure("heat")
        if penalty >= 0.05:
            score = max(0.0, score - penalty)
            reasons.append(t(lang, "reason.nowind", value=_num(penalty)))

    cold, chill = _cold_score(point, profile)
    if cold < score:
        score = cold
        reasons.append(t(lang, "reason.cold", value=f"{chill:.0f}"))

    return score, f"{t(lang, 'reason.heat')}: " + ", ".join(reasons)


#: (rate in mm/h at the top of the step, score). The 0.0 entry is what a bare
#: chance of rain is worth when the forecast puts no amount against it.
RAIN_IF_IT_FALLS: List[Tuple[float, float]] = [
    (0.0, 6.0),
    (0.1, 5.0),
    (0.3, 3.5),
    (0.5, 2.5),
    (1.0, 1.5),
    (2.0, 0.5),
]

#: The same for someone out of suit: a jacket and an umbrella take light rain,
#: and only a downpour ends a walk. Beyond the last step, 0.5.
RAIN_IF_IT_FALLS_UNSUITED: List[Tuple[float, float]] = [
    (0.0, 8.0),
    (0.1, 7.5),
    (0.3, 6.5),
    (0.5, 5.5),
    (1.0, 4.5),
    (2.0, 3.0),
    (4.0, 1.5),
]


def _step(table: List[Tuple[float, float]], rate: float, beyond: float) -> float:
    for threshold, score in table:
        if rate <= threshold:
            return score
    return beyond


def _wet_hour_score(rate: float, exposure: float = 1.0) -> float:
    """What an hour is worth *if* the rain falls, by rate in mm/h.

    Steep at the bottom on purpose. A suit soaks rain up and stays wet long
    after it stops, so there is no "light enough to ignore" here the way there
    is in ordinary clothes: 0.3 mm in an hour is already enough to end a walk.
    ``exposure`` is how much of that suit is being worn (see profiles).
    """
    suited = _step(RAIN_IF_IT_FALLS, rate, 0.0)
    if exposure >= 1.0:
        return suited
    return _blend(_step(RAIN_IF_IT_FALLS_UNSUITED, rate, 0.5), suited, exposure)


#: mm in 24 h from which the ground counts as wet.
WET_GROUND_MM = 2.0


def wet_ground(point: WeatherPoint) -> bool:
    return (point.precipitation_24h or 0.0) >= WET_GROUND_MM


def _precipitation_score(
    point: WeatherPoint, lang: str, profile: Optional[SuitProfile] = None
) -> Tuple[float, str]:
    profile = profile or profiles.default()
    exposure = profile.exposure("rain")
    # A station that says it is raining but measures no amount (a METAR's
    # "-RA", most POI hours) was read as dry: 0 mm at no stated chance, a 10,
    # while the forecast for the same hour said "Bad" (2026-12-21, Paris). The
    # report is the observation; its code stands in for the missing amount.
    reported = (
        point.precipitation is None
        and point.source in OBSERVED_SOURCES
        and wet_rate(point.weather_code) is not None
    )
    rate = wet_rate(point.weather_code) if reported else (point.precipitation or 0.0)
    rate_score = _wet_hour_score(rate, exposure)

    # Rain with no probability beside it is one of two things. An observation
    # (the station's report filling an elapsed hour) is certain. A forecast from
    # a model without a probability of its own, and no ensemble to supply one,
    # is counted as certain too -- the cautious reading for a suit -- but said
    # so, rather than passed off as measured. Telling the two apart by the
    # missing number alone made every drizzle hour of a deterministic model
    # read as "measured".
    unknown = point.precipitation_prob is None and rate > 0.0
    observed = unknown and point.source in OBSERVED_SOURCES
    if unknown or reported:
        probability = 1.0
    else:
        # The square root of the chance, not the chance itself: being caught out
        # in a suit is far worse than a dry hour is good, so a 40 % chance has to
        # weigh more than 40 %. It is also a decision made an hour in advance.
        # Out of suit, being caught out costs a wet jacket, and the chance counts
        # as what it is: the power runs from 1/2 in a full suit to 1 in none.
        chance = min(100.0, max(0.0, point.precipitation_prob or 0.0)) / 100.0
        probability = sqrt(chance) if exposure >= 1.0 else chance ** _blend(1.0, 0.5, exposure)
    score = (1.0 - probability) * 10.0 + probability * rate_score
    if reported:
        what = describe_code(point.weather_code, True, lang)["text"]
        reasons = [t(lang, "reason.rainreported", what=what, rate=f"{rate:.1f}")]
    elif observed:
        reasons = [t(lang, "reason.rainmeasured", rate=f"{rate:.1f}")]
    elif unknown:
        reasons = [t(lang, "reason.rainnoprob", rate=f"{rate:.1f}")]
    else:
        reasons = [
            t(
                lang,
                "reason.rainrate",
                rate=f"{rate:.1f}",
                prob=f"{(point.precipitation_prob or 0):.0f}",
            )
        ]

    # Wet ground means muddy paws for hours after the rain stops -- feet paws
    # and tails first, shoes hardly at all.
    if wet_ground(point):
        penalty = 2.0 * profile.exposure("ground")
        if penalty >= 0.05:
            score -= penalty
            reasons.append(t(lang, "reason.wetground", value=_num(penalty)))

    # Lightning does not care what anyone is wearing.
    if is_thunderstorm(point.weather_code):
        score = min(score, 2.0)
        reasons.append(t(lang, "reason.thunder_cap"))

    return max(0.0, min(10.0, score)), f"{t(lang, 'reason.rain')}: " + ", ".join(reasons)


def _wind_score(
    point: WeatherPoint, lang: str, profile: Optional[SuitProfile] = None
) -> Tuple[float, str]:
    profile = profile or profiles.default()
    wind = point.wind_speed
    if wind is None:
        return 8.0, f"{t(lang, 'reason.wind')}: {t(lang, 'reason.nodata_wind')}"

    # Dead calm only hurts inside a suit: out of one it is simply a still day.
    heat = profile.exposure("heat")
    if wind <= 0.5:
        score = _blend(10.0, 4.0, heat)
    elif wind <= 1.5:
        score = _blend(10.0, 7.0, heat)
    elif wind <= 3.3:
        score = 10.0
    elif wind <= 5.4:
        score = 9.5
    elif wind <= 7.9:
        score = 7.0
    elif wind <= 10.7:
        score = 5.5
    elif wind <= 13.8:
        score = 2.0
    elif wind <= 17.1:
        score = 0.5
    else:
        score = 0

    reasons = [t(lang, "reason.windspeed", value=f"{wind:.1f}")]
    gust = point.wind_gust or 0.0
    if gust >= 20.0:  # ~9 Bft: branches come down, for everybody
        score = min(score, 1.0)
        reasons.append(t(lang, "reason.gusts_severe"))
    elif gust >= 15.0:  # ~7 Bft: enough to take a head off
        cap = round(_blend(_suit_setting("strong_gust_cap", 6.0), 3.0, profile.exposure("gust")), 1)
        score = min(score, cap)
        reasons.append(t(lang, "reason.gusts_strong", value=_num(cap)))

    return score, f"{t(lang, 'reason.wind')}: " + ", ".join(reasons)


def _stickiness_score(
    point: WeatherPoint, dew: float, lang: str, profile: Optional[SuitProfile] = None
) -> Tuple[float, str]:
    profile = profile or profiles.default()
    heat = profile.exposure("heat")
    # Out of suit the same steps sit a little higher: muggy air is merely
    # unpleasant on bare skin, and stifling inside fur.
    felt = dew - (1.0 - heat) * _suit_setting("dew_relief", 2.0)
    reasons = [t(lang, "reason.dewpoint", value=f"{dew:.1f}")]
    dew = felt
    if dew <= 12.0:
        score = 10.0
    elif dew <= 16.0:
        score = 8.5
    elif dew <= 18.0:
        score = 6.5
    elif dew <= 20.0:
        score = 4.5
    elif dew <= 22.0:
        score = 2.5
    else:
        score = 0.5

    if point.wind_speed is not None and point.wind_speed < 1.0:
        penalty = 2.0 * heat
        if penalty >= 0.05:
            score = max(0.0, score - penalty)
            reasons.append(t(lang, "reason.nowind", value=_num(penalty)))

    return score, f"{t(lang, 'reason.humidity')}: " + ", ".join(reasons)


#: The parts that hold an hour down on their own rather than through the mean.
CAPPING: Tuple[str, ...] = ("thermal_humidity", "precipitation", "pollen")


def _pollen_score(pollen: Dict[str, Any], lang: str) -> Tuple[float, str]:
    """The allergy's part (app/allergy.day_load): the worst chosen species'
    level that day. Its reason names the species and the level."""
    score = float(pollen.get("score", 10.0))
    species = pollen.get("species")
    if not species or pollen.get("level") == "none":
        return score, f"{t(lang, 'reason.pollen')}: {t(lang, 'reason.pollen_none')}"
    level = t(lang, f"pollen.level.{pollen.get('level')}")
    return score, f"{t(lang, 'reason.pollen')}: " + t(lang, "reason.pollen_level", species=t(lang, f"pollen.{species}"), level=level)


def costliest(subscores: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The part that cost an hour the most points, as the event page's
    "What set each hour" rings it (static/app.js, pointsLost).

    The score is the weighted mean of the parts unless heat, rain or (with an
    allergy) pollen is lower on its own (``compute``): then that part decides
    alone and takes all the lost points. Otherwise each part loses weight x (10 - its score). None
    when nothing lost a twentieth of a point."""
    def value(key: str) -> float:
        entry = subscores.get(key)
        score = entry.get("score") if isinstance(entry, dict) else entry
        return float(score) if isinstance(score, (int, float)) else 10.0

    if not subscores:
        return None
    weights = settings.fsi.weights
    mean = sum(float(weights.get(key, 0.0)) * value(key) for key in subscores)
    alone = [key for key in CAPPING if key in subscores and value(key) < mean - 0.05]
    if alone:
        key = min(alone, key=value)
        cost = {"key": key, "lost": 10.0 - value(key), "alone": True}
    else:
        key = max(subscores, key=lambda k: float(weights.get(k, 0.0)) * (10.0 - value(k)))
        cost = {"key": key, "lost": float(weights.get(key, 0.0)) * (10.0 - value(key)), "alone": False}
    if cost["lost"] < 0.05:
        return None
    cost["lost"] = round(cost["lost"], 1)
    return cost


def compute(
    point: WeatherPoint,
    lang: str = "en",
    profile: Optional[SuitProfile] = None,
    pollen: Optional[Dict[str, Any]] = None,
) -> FSIResult:
    """Score a single observation or forecast step, for a suit profile.

    No profile is the full suit: the index as it has always been. ``pollen``
    is the reader's allergy on this hour's day (app/allergy.Loads.at); None,
    with no allergy or no pollen forecast, leaves the score untouched.
    """
    profile = profile or profiles.default()
    temperature = point.temperature
    if temperature is None:
        return FSIResult(
            score=0.0,
            label=t(lang, "band.nodata"),
            color="#94a3b8",
            advice=t(lang, "advice.nodata"),
        )

    # DWD always gives us at least one of humidity / dew point; derive the other.
    humidity, dew = point.humidity, point.dewpoint
    if humidity is None:
        humidity = relative_humidity(temperature, dew) if dew is not None else 70.0
    if dew is None:
        dew = calc_dewpoint(temperature, humidity)

    wetbulb_c = wetbulb(temperature, humidity)
    solar_load = apparent_solar_load(point.cloud_cover, point.solar_radiation, point.time.hour)

    thermal, thermal_reason = _thermal_score(point, wetbulb_c, solar_load, lang, profile)
    precipitation, precipitation_reason = _precipitation_score(point, lang, profile)
    wind, wind_reason = _wind_score(point, lang, profile)
    sticky, sticky_reason = _stickiness_score(point, dew, lang, profile)

    weights = settings.fsi.weights
    weighted = (
        weights["thermal_humidity"] * thermal
        + weights["precipitation"] * precipitation
        + weights["wind"] * wind
        + weights["stickiness"] * sticky
    )
    # Heat and rain each decide an hour on their own, so neither is allowed to be
    # averaged away: the index is the worst of the mean and those two sub-scores.
    # One decimal, not half points: the score is reported to a tenth, which is
    # also what makes the 6.9 / 6.7 easter eggs below reachable at all.
    caps = [thermal, precipitation]
    if pollen is not None:
        allergy, allergy_reason = _pollen_score(pollen, lang)
        caps.append(allergy)
    total = max(0.0, min(10.0, round(min(weighted, *caps), 1)))

    effective_wetbulb = round(effective_heat(wetbulb_c, solar_load, profile)[0], 1)
    label, color, advice = _band(total, lang, profile)

    easter_egg = EASTER_EGGS.get(total)
    if easter_egg == "nice":
        advice = f"{advice} {t(lang, 'easter.nice')}"

    labels = subscore_labels(lang)
    subscores = {
        "thermal_humidity": {
            "score": round(thermal, 1),
            "weight": weights["thermal_humidity"],
            "label": labels["thermal_humidity"],
            "reason": thermal_reason,
        },
        "precipitation": {
            "score": round(precipitation, 1),
            "weight": weights["precipitation"],
            "label": labels["precipitation"],
            "reason": precipitation_reason,
        },
        "wind": {
            "score": round(wind, 1),
            "weight": weights["wind"],
            "label": labels["wind"],
            "reason": wind_reason,
        },
        "stickiness": {
            "score": round(sticky, 1),
            "weight": weights["stickiness"],
            "label": labels["stickiness"],
            "reason": sticky_reason,
        },
    }
    if pollen is not None:
        # No weight: it only ever holds the hour down (CAPPING).
        subscores["pollen"] = {
            "score": round(allergy, 1),
            "weight": 0.0,
            "label": t(lang, "sub.pollen"),
            "reason": allergy_reason,
            "species": pollen.get("species"),
            "level": pollen.get("level"),
        }
    return FSIResult(
        score=round(total, 1),
        label=label,
        color=color,
        advice=advice,
        subscores=subscores,
        easter_egg=easter_egg,
        wetbulb=wetbulb_c,
        effective_wetbulb=effective_wetbulb,
        dewpoint=dew,
    )


def compute_series(
    points: Iterable[WeatherPoint],
    lang: str = "en",
    profile: Optional[SuitProfile] = None,
    pollen: Optional[Callable[[datetime], Optional[Dict[str, Any]]]] = None,
) -> List[Dict]:
    """Score a whole forecast so the frontend can plot when to suit up.
    ``pollen`` gives each hour its allergy load (app/allergy.Loads.at)."""
    series: List[Dict] = []
    for point in points:
        result = compute(point, lang, profile, pollen(point.time) if pollen else None)
        entry = {
            "time": point.time.isoformat(),
            "score": result.score,
            "label": result.label,
            "color": result.color,
            # Carried per hour so clicking a bar can show what is behind it.
            "wetbulb": result.wetbulb,
            "dewpoint": result.dewpoint,
            # The parts the hour's score is made of, so picking a bar can move
            # the breakdown onto that hour rather than leaving it on "now".
            # Trimmed to what changes hour by hour: the names are published once
            # as ``subscore_labels`` and the weights are the same throughout,
            # and repeated over 120 hours either would cost more than the
            # numbers themselves.
            "subscores": {
                key: {"score": sub["score"], "reason": sub["reason"]}
                for key, sub in result.subscores.items()
            },
        }
        allergy = result.subscores.get("pollen")
        if allergy:
            # Which species and how bad, for the page's own words and marks.
            entry["subscores"]["pollen"].update(species=allergy["species"], level=allergy["level"])
        series.append(entry)
    return series
