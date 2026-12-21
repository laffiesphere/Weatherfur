"""English and German strings for everything the API returns.

The frontend owns its own static labels; this module covers the text that is
generated from data -- index bands, score reasoning, weather codes and warning
types -- so a language switch only needs one round trip to ``/api/summary``.

The verdicts (a headline and a line that fit the weather) keep their English
and German side by side in their own phrase book: app/verdict.py, PHRASES.
"""

from __future__ import annotations

from typing import Dict

LANGUAGES = ("en", "de")
DEFAULT_LANGUAGE = "en"


def normalise(lang: str | None) -> str:
    lang = (lang or "").lower()[:2]
    return lang if lang in LANGUAGES else DEFAULT_LANGUAGE


STRINGS: Dict[str, Dict[str, str]] = {
    "en": {
        # Index bands
        "band.excellent": "Excellent",
        "band.good": "Good",
        "band.fair": "Okay",
        "band.poor": "Poor",
        "band.bad": "Bad",
        "band.nodata": "No data",
        "advice.excellent": "Perfect suiting conditions. Touch grass and enjoy the festival!",
        "advice.good": "Comfortable in suit! Still take water with you.",
        "advice.fair": "Suitable. Plan breaks and stay hydrated.",
        "advice.poor": "Hard going. Keep it short, find shade, bring a handler.",
        "advice.bad": "Not recommended. Stay out of suit or stick to indoor areas.",
        "advice.nodata": "No temperature reading available for this hour.",
        # The same bands for someone out of suit
        "advice_plain.excellent": "Lovely weather to be outside. Enjoy it!",
        "advice_plain.good": "Pleasant outside. Dress for the day and bring water.",
        "advice_plain.fair": "Okay outside. Plan for the weather: a layer, shade or an umbrella.",
        "advice_plain.poor": "Unpleasant outside. Keep time outdoors short.",
        "advice_plain.bad": "Better to stay indoors if you can.",
        # Sub-scores
        "sub.thermal": "Temperature",
        "sub.precipitation": "Rain",
        "sub.wind": "Wind",
        "sub.stickiness": "Humidity",
        "sub.pollen": "Pollen",
        # Reasoning fragments
        "reason.heat": "Heat",
        "reason.rain": "Rain",
        "reason.wind": "Wind",
        "reason.humidity": "Humidity",
        "reason.wetbulb": "effective wet-bulb {value} °C",
        "reason.sunload": "+{value} °C sun load",
        "reason.nowind": "no wind, -{value}",
        "reason.suitrelief": "-{value} °C out of suit",
        "reason.cold": "wind chill {value} °C",
        "reason.rainrate": "{rate} mm/h, {prob}% chance",
        "reason.rainmeasured": "{rate} mm/h measured",
        "reason.rainreported": "{what} reported, counted as {rate} mm/h",
        "reason.rainnoprob": "{rate} mm/h forecast, no probability (counted as certain)",
        "reason.wetground": "wet ground, -{value}",
        "reason.thunder_cap": "thunderstorm, capped at 2",
        "reason.windspeed": "{value} m/s",
        "reason.gusts_severe": "severe gusts, capped at 1",
        "reason.gusts_strong": "strong gusts, capped at {value}",
        "reason.dewpoint": "dew point {value} °C",
        "reason.nodata_wind": "no data, assumed light",
        # Allergy (app/allergy.py): the worst chosen species of the day
        "reason.pollen": "Pollen",
        "reason.pollen_none": "none of yours in the air",
        "reason.pollen_level": "{species} {level}",
        "pollen.hazel": "hazel",
        "pollen.alder": "alder",
        "pollen.birch": "birch",
        "pollen.grasses": "grasses",
        "pollen.mugwort": "mugwort",
        "pollen.olive": "olive",
        "pollen.ragweed": "ragweed",
        "pollen.level.low": "low",
        "pollen.level.moderate": "moderate",
        "pollen.level.high": "high",
        "pollen.level.very_high": "very high",
        # Warning kinds
        "kind.thunderstorm": "Thunderstorm",
        "kind.wind": "Wind and storm",
        "kind.rain": "Heavy rain",
        "kind.snow": "Snow",
        "kind.fog": "Fog",
        "kind.frost": "Frost",
        "kind.ice": "Black ice",
        "kind.thaw": "Thaw",
        "kind.heat": "Heat",
        "kind.uv": "UV radiation",
        "kind.ice_rain": "Freezing rain",
        "kind.ground_frost": "Ground frost",
        "kind.coast": "Coastal weather",
        "kind.other": "Weather",
        "warning.label": "{kind} warning ({severity})",
        "warning.advance": "Advance notice: {kind}",
        "severity.minor": "minor",
        "severity.moderate": "moderate",
        "severity.severe": "severe",
        "severity.extreme": "extreme",
        "easter.nice": "Nice.",
    },
    "de": {
        "band.excellent": "Ausgezeichnet",
        "band.good": "Gut",
        "band.fair": "Okay",
        "band.poor": "Schlecht",
        "band.bad": "Kritisch",
        "band.nodata": "Keine Daten",
        "advice.excellent": "Perfektes Fursuit-Wetter. Viel Spaß draußen!",
        "advice.good": "Für einen längeren Zeitraum angenehm. Wasser trinken nicht vergessen.",
        "advice.fair": "In kürzeren Etappen empfehlenswert. Plane Pausen ein und trinke genug.",
        "advice.poor": "Gefährlich. Halte es kurz, suche Schatten, nimm einen Handler mit.",
        "advice.bad": "Nicht empfohlen. Bleib aus dem Suit oder halte dich drinnen auf.",
        "advice.nodata": "Für diese Stunde liegt keine Temperaturmessung vor.",
        "advice_plain.excellent": "Herrliches Wetter für draußen. Genieß es!",
        "advice_plain.good": "Angenehm draußen. Passend anziehen und Wasser mitnehmen.",
        "advice_plain.fair": "Draußen okay. Auf das Wetter einstellen: Jacke, Schatten oder Schirm.",
        "advice_plain.poor": "Draußen unangenehm. Halte die Zeit im Freien kurz.",
        "advice_plain.bad": "Wenn möglich besser drinnen bleiben.",
        "sub.thermal": "Temperatur",
        "sub.precipitation": "Regen",
        "sub.wind": "Wind",
        "sub.stickiness": "Schwüle",
        "sub.pollen": "Pollen",
        "reason.heat": "Hitze",
        "reason.rain": "Regen",
        "reason.wind": "Wind",
        "reason.humidity": "Schwüle",
        "reason.wetbulb": "effektive Feuchtkugeltemperatur {value} °C",
        "reason.sunload": "+{value} °C Sonneneinstrahlung",
        "reason.nowind": "kein Wind, -{value}",
        "reason.suitrelief": "-{value} °C ohne Suit",
        "reason.cold": "gefühlt {value} °C (Windchill)",
        "reason.rainrate": "{rate} mm/h, {prob}% Wahrscheinlichkeit",
        "reason.rainmeasured": "{rate} mm/h gemessen",
        "reason.rainreported": "{what} gemeldet, als {rate} mm/h gezählt",
        "reason.rainnoprob": "{rate} mm/h vorhergesagt, ohne Wahrscheinlichkeit (als sicher gezählt)",
        "reason.wetground": "nasser Boden, -{value}",
        "reason.thunder_cap": "Gewitter, begrenzt auf 2",
        "reason.windspeed": "{value} m/s",
        "reason.gusts_severe": "schwere Böen, begrenzt auf 1",
        "reason.gusts_strong": "starke Böen, begrenzt auf {value}",
        "reason.dewpoint": "Taupunkt {value} °C",
        "reason.nodata_wind": "keine Daten, leichter Wind angenommen",
        "reason.pollen": "Pollen",
        "reason.pollen_none": "keine deiner Pollen in der Luft",
        "reason.pollen_level": "{species} {level}",
        "pollen.hazel": "Hasel",
        "pollen.alder": "Erle",
        "pollen.birch": "Birke",
        "pollen.grasses": "Gräser",
        "pollen.mugwort": "Beifuß",
        "pollen.olive": "Olive",
        "pollen.ragweed": "Ambrosia",
        "pollen.level.low": "gering",
        "pollen.level.moderate": "mäßig",
        "pollen.level.high": "hoch",
        "pollen.level.very_high": "sehr hoch",
        "kind.thunderstorm": "Gewitter",
        "kind.wind": "Wind und Sturm",
        "kind.rain": "Starkregen",
        "kind.snow": "Schnee",
        "kind.fog": "Nebel",
        "kind.frost": "Frost",
        "kind.ice": "Glätte",
        "kind.thaw": "Tauwetter",
        "kind.heat": "Hitze",
        "kind.uv": "UV-Strahlung",
        "kind.ice_rain": "Gefrierender Regen",
        "kind.ground_frost": "Bodenfrost",
        "kind.coast": "Küstenwetter",
        "kind.other": "Wetter",
        "warning.label": "{kind}-Warnung ({severity})",
        "warning.advance": "Vorabinformation: {kind}",
        "severity.minor": "gering",
        "severity.moderate": "mäßig",
        "severity.severe": "schwer",
        "severity.extreme": "extrem",
        "easter.nice": "Nice.",
    },
}


def t(lang: str, key: str, **kwargs) -> str:
    """Look up a string, falling back to English then to the key itself."""
    table = STRINGS.get(normalise(lang), STRINGS[DEFAULT_LANGUAGE])
    template = table.get(key) or STRINGS[DEFAULT_LANGUAGE].get(key) or key
    return template.format(**kwargs) if kwargs else template
