"""The verdict: a headline and a line that fit the weather (app/weather/verdict.py)."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.cons import events, profiles
from app.weather import fsi, service, verdict
from app.main import app
from app.models import WeatherPoint
from tests.test_events import _entry, _today, catalogue, forecast  # noqa: F401 - fixtures

TZ = ZoneInfo("Europe/Berlin")
SEED = verdict.seed_of(53.56, 9.98)
GROUPS = ("full", "partial", "none")
TIMES = ("day", "evening", "night")


def at(hour: int = 14, day: int = 3, **weather) -> WeatherPoint:
    """An hour of a July con day in Hamburg: 17 deg C, half cloudy, dry, light wind."""
    base = dict(
        temperature=17.0,
        humidity=55.0,
        wind_speed=2.5,
        wind_gust=5.0,
        cloud_cover=50.0,
        precipitation=0.0,
        precipitation_prob=5.0,
        weather_code=2,
    )
    base.update(weather)
    return WeatherPoint(time=datetime(2027, 7, day, hour, tzinfo=TZ).astimezone(timezone.utc), **base)


def say(point: WeatherPoint, suit: str = "fullsuit", lang: str = "en", pollen=None, seed: str = SEED):
    profile = profiles.preset(suit)
    result = fsi.compute(point, lang, profile, pollen)
    return verdict.for_hour(verdict.entry_of(point, result), lang, profile, TZ, seed)


def say_hours(points, suit: str = "fullsuit", lang: str = "en", part: str = "day"):
    profile = profiles.preset(suit)
    series = service.scored_series(points, lang, profile, TZ)
    return verdict.for_hours(series, lang, profile, TZ, SEED, part)


def facts_of(point: WeatherPoint, suit: str = "fullsuit"):
    profile = profiles.preset(suit)
    result = fsi.compute(point, "en", profile)
    return verdict.gather([verdict.entry_of(point, result)], TZ, profile)


# ------------------------------------------------------------- situations


@pytest.mark.parametrize(
    "suit, weather, expected",
    [
        ("fullsuit", dict(temperature=17, cloud_cover=10, weather_code=0), "mild_clear"),
        ("fullsuit", dict(temperature=17, cloud_cover=95, weather_code=3), "mild_grey"),
        ("fullsuit", dict(temperature=9), "cool"),
        ("fullsuit", dict(temperature=3, cloud_cover=20, weather_code=1, precipitation_prob=0), "cold_dry"),
        ("fullsuit", dict(temperature=-3, precipitation_prob=0), "frosty"),
        ("fullsuit", dict(temperature=31, humidity=45, cloud_cover=5, weather_code=0), "heat_danger"),
        ("none", dict(temperature=31, humidity=30, cloud_cover=5, weather_code=0), "hot_sun"),
        ("fullsuit", dict(temperature=23, cloud_cover=10, weather_code=0), "warm_sun"),
        ("fullsuit", dict(temperature=23, cloud_cover=60), "warm"),
        ("none", dict(temperature=26, humidity=35, cloud_cover=60), "warm_fine"),
        ("partial", dict(temperature=24, humidity=85, cloud_cover=80, weather_code=3), "muggy"),
        ("fullsuit", dict(temperature=12, cloud_cover=100, weather_code=51, precipitation=0.1, precipitation_prob=70), "drizzle"),
        ("fullsuit", dict(temperature=14, cloud_cover=100, weather_code=63, precipitation=1.5, precipitation_prob=90), "rain"),
        ("fullsuit", dict(temperature=15, weather_code=80, precipitation=0.5, precipitation_prob=60), "showers"),
        ("fullsuit", dict(precipitation_prob=45, cloud_cover=70), "rain_risk"),
        ("fullsuit", dict(wind_speed=9, wind_gust=17), "windy"),
        ("fullsuit", dict(wind_speed=6.5, wind_gust=12, precipitation_prob=0), "breezy"),
        ("fullsuit", dict(temperature=8, weather_code=45, cloud_cover=100, humidity=100), "fog"),
        ("fullsuit", dict(temperature=-1, weather_code=73, precipitation=0.8, precipitation_prob=80, cloud_cover=100), "snow"),
        ("fullsuit", dict(temperature=26, humidity=70, weather_code=95, precipitation=3, precipitation_prob=60), "thunder"),
        ("fullsuit", dict(wind_speed=12, wind_gust=24), "storm"),
        ("fullsuit", dict(temperature=-1, weather_code=66, precipitation=0.4, precipitation_prob=60), "freezing_rain"),
        ("none", dict(temperature=-12, wind_speed=6, wind_gust=10), "bitter_cold"),
    ],
)
def test_each_situation_is_recognised(suit, weather, expected):
    said = say(at(**weather), suit)
    assert said["situation"] == expected
    assert said["headline"] and said["line"]
    assert said["safety"] is verdict.BY_KEY[expected].safety


def test_a_report_of_light_rain_without_an_amount_reads_as_light():
    """A METAR says "light rain" but not how much: not "steady rain"."""
    metar = at(temperature=6, cloud_cover=75, weather_code=61, precipitation=None, precipitation_prob=None)
    assert say(metar)["situation"] == "drizzle"
    assert say(at(weather_code=63, precipitation=None, precipitation_prob=None))["situation"] == "rain"


def test_an_allergy_that_costs_the_most_is_named_with_its_species():
    said = say(at(), pollen={"species": "birch", "level": "high", "score": 2.0})
    assert said["situation"] == "pollen" and said["cause"] == "pollen"
    assert said["headline"] == "Pollen: birch, high"
    german = say(at(), lang="de", pollen={"species": "birch", "level": "high", "score": 2.0})
    assert german["headline"] == "Pollen: Birke, hoch"


def test_the_cause_is_the_costliest_part_of_the_score():
    said = say(at(wind_speed=6.5, wind_gust=12, precipitation_prob=0))
    assert said["cause"] == "wind"
    assert say(at(precipitation_prob=45, cloud_cover=70))["cause"] == "precipitation"


def test_evening_and_night_have_their_own_words():
    clear = dict(temperature=17, cloud_cover=10, weather_code=0)
    day, evening, night = say(at(14, **clear)), say(at(20, **clear)), say(at(2, **clear))
    assert {day["situation"], evening["situation"], night["situation"]} == {"mild_clear"}
    assert "evening" in evening["headline"].lower()
    assert "night" in (night["headline"] + night["line"]).lower()
    for said in (evening, night):
        assert not re.search(r"\b(sun|sunny|bright)\b", (said["headline"] + " " + said["line"]).lower())


# ------------------------------------------------------- safety comes first


def test_thunder_beats_an_otherwise_lovely_hour():
    said = say(at(temperature=18, cloud_cover=20, weather_code=95, precipitation_prob=20))
    assert said["situation"] == "thunder" and said["safety"] is True


def test_one_thunder_hour_makes_the_whole_day_a_thunder_day():
    hours = [at(h, temperature=18, cloud_cover=10, weather_code=0, precipitation_prob=0) for h in range(7, 23)]
    assert say_hours(hours)["situation"] == "mild_clear"
    hours[9] = at(16, temperature=18, cloud_cover=60, weather_code=95, precipitation_prob=40)
    assert say_hours(hours)["situation"] == "thunder"


def test_dangerous_heat_beats_rain_and_storm_beats_rain():
    hot_and_wet = at(temperature=32, humidity=50, cloud_cover=70, weather_code=80, precipitation=1.0, precipitation_prob=70)
    assert say(hot_and_wet)["situation"] == "heat_danger"
    stormy_and_wet = at(wind_speed=12, wind_gust=25, weather_code=63, precipitation=2.0, precipitation_prob=90)
    assert say(stormy_and_wet)["situation"] == "storm"


def test_the_safety_rows_are_read_before_any_other():
    keys = [s.key for s in verdict.SITUATIONS]
    last_safety = max(i for i, s in enumerate(verdict.SITUATIONS) if s.safety)
    first_other = min(i for i, s in enumerate(verdict.SITUATIONS) if not s.safety)
    assert last_safety < first_other
    assert keys[0] == "thunder"
    assert verdict.SITUATIONS[-1].test(None) is True  # the last row always answers


# ---------------------------------------------------------------- profiles


def test_a_hot_sunny_hour_reads_differently_by_outfit():
    """28 deg C, dry and sunny: hot in a full suit, warm under a partial's head,
    simply pleasant without a suit -- the score says so, and so do the words."""
    hot = at(temperature=28, humidity=40, cloud_cover=5, weather_code=0)
    full, partial, none = (say(hot, suit) for suit in ("fullsuit", "partial", "none"))
    assert (full["situation"], partial["situation"], none["situation"]) == ("hot_sun", "warm_sun", "warm_fine")
    assert full["safety"] and not partial["safety"] and not none["safety"]
    assert re.search(r"suit|headless|handler", (full["headline"] + full["line"]).lower())
    assert "head" in partial["line"].lower()
    assert not re.search(r"suit|headless|handler", (none["headline"] + none["line"]).lower())
    # Past 30 deg C it is hot for anyone, whatever the outfit's score.
    assert say(at(temperature=31, humidity=30, cloud_cover=5, weather_code=0), "none")["situation"] == "hot_sun"


def _times(situation: str):
    """The times of day a situation can happen at."""
    return ("day",) if verdict.BY_KEY[situation].day_only else TIMES


def test_no_suit_is_never_told_to_suit_up():
    """Whatever the weather and the time of day, a reader in no suit gets no
    suit advice (a fursuit parade to watch is fine)."""
    pattern = re.compile(r"\b(suit|suit up|suiting|headless|handlers?|feetpaws)\b", re.I)
    for situation in verdict.PHRASES:
        for when in _times(situation):
            for phrase in verdict.phrases(situation, "none", when):
                for text in phrase.en:
                    assert not pattern.search(text), (situation, when, text)


def test_a_partial_never_reads_about_feetpaws_it_does_not_wear():
    for situation in verdict.PHRASES:
        for when in _times(situation):
            for phrase in verdict.phrases(situation, "partial", when):
                assert "feetpaws" not in " ".join(phrase.en).lower(), situation


def test_profile_groups():
    assert verdict.group_of(profiles.preset("fullsuit")) == "full"
    assert verdict.group_of(profiles.preset("partial")) == "partial"
    assert verdict.group_of(profiles.preset("fullpartial")) == "partial"
    assert verdict.group_of(profiles.preset("none")) == "none"
    assert verdict.group_of(None) == "full"


# ------------------------------------------------------------- determinism


def test_the_same_hour_always_reads_the_same():
    point = at(temperature=17, cloud_cover=10, weather_code=0)
    assert say(point) == say(point) == say(point)


def test_days_of_the_same_weather_do_not_all_read_alike():
    clear = dict(temperature=17, cloud_cover=10, weather_code=0)
    lines = [say(at(14, day, **clear))["headline"] for day in range(1, 7)]
    assert len(set(lines)) >= 3
    assert all(a != b for a, b in zip(lines, lines[1:])), lines


def test_the_pick_does_not_depend_on_pythons_hash_salt():
    code = (
        "from tests.test_verdict import at, say;"
        "print(*(say(at(14, d, temperature=17, cloud_cover=10, weather_code=0))['line'] for d in range(1, 5)))"
    )
    root = Path(__file__).resolve().parent.parent
    outputs = {
        subprocess.run(
            [sys.executable, "-c", code], cwd=root, capture_output=True, text=True, check=True,
            env={**os.environ, "PYTHONHASHSEED": seed},
        ).stdout
        for seed in ("1", "2", "3")
    }
    assert len(outputs) == 1


# ------------------------------------------------------------------- words


def test_english_and_german():
    point = at(temperature=3, cloud_cover=20, weather_code=1, precipitation_prob=0)
    english, german = say(point, lang="en"), say(point, lang="de")
    assert english["situation"] == german["situation"] == "cold_dry"
    assert english["headline"] != german["headline"] and english["line"] != german["line"]
    assert say(point, lang="de-AT") == german
    assert say(point, lang="fr") == english


def _all_phrases():
    for situation, table in verdict.PHRASES.items():
        for key, options in table.items():
            for phrase in options:
                yield situation, key, phrase


def test_every_situation_can_be_said_to_everyone_at_any_time():
    assert set(verdict.PHRASES) == set(verdict.BY_KEY)
    for situation in verdict.BY_KEY:
        for group in GROUPS:
            for when in _times(situation):
                assert verdict.phrases(situation, group, when)
    # A sun situation cannot happen after dark: the sky facts see to it.
    evening = facts_of(at(20, temperature=31, humidity=30, cloud_cover=5, weather_code=0), "none")
    assert evening.clear and not evening.sunny
    assert verdict.classify(evening).key == "hot"


def test_weather_situations_have_several_phrasings():
    """The band rows are a last resort; everything else has more than one way."""
    for situation in verdict.BY_KEY:
        if situation.startswith("band_"):
            continue
        for group in GROUPS:
            for when in _times(situation):
                options = verdict.phrases(situation, group, when)
                assert len(options) >= 1
        assert any(len(verdict.phrases(situation, g, "day")) >= 2 for g in GROUPS), situation


def test_headlines_and_lines_are_short_and_never_shout():
    for situation, key, phrase in _all_phrases():
        for head, line in (phrase.en, phrase.de):
            assert len(head.split()) <= 6, (situation, key, head)
            assert len(line.split()) <= 14, (situation, key, line)
            assert line.endswith("."), (situation, key, line)
            for word in re.findall(r"[A-Za-zÄÖÜäöüß]{2,}", head + " " + line):
                assert not word.isupper(), (situation, key, word)


def test_safety_and_heat_texts_are_plain():
    """No jokes where it matters: no exclamation marks, nothing cute. (Paws
    may be named: in "keep head and paws off" they are suit parts.)"""
    plain = {s.key for s in verdict.SITUATIONS if s.safety} | {"warm", "warm_sun", "muggy"}
    cute = re.compile(r"!|\b(fluff\w*|floof\w*|tail|cosy|lovely|fun|kuschelig|Schwanz)\b", re.I)
    for situation, key, phrase in _all_phrases():
        if situation in plain:
            for text in phrase.en + phrase.de:
                assert not cute.search(text), (situation, key, text)


def test_timeless_texts_name_no_daylight():
    """A list without a time of day is read at night too, so it may not
    mention the sun or the day."""
    english = re.compile(r"\b(sun|sunny|sunshine|bright|today|day|midday)\b", re.I)
    german = re.compile(r"\b(Sonne|sonnig|Sonnenschein|hell|Tag)\b")
    for situation, key, phrase in _all_phrases():
        if key.endswith("@day"):
            continue
        assert not english.search(" ".join(phrase.en)), (situation, key, phrase.en)
        assert not german.search(" ".join(phrase.de)), (situation, key, phrase.de)


def _grid():
    for temperature in (-8, -2, 3, 9, 15, 20, 24, 29, 33):
        for cloud, code in ((5, 0), (55, 2), (95, 3)):
            for rain in ((0.0, 0), (0.0, 35), (0.2, 70), (1.5, 90)):
                for wind in ((2.5, 5.0), (9.0, 17.0)):
                    for hour in (3, 10, 14, 20):
                        yield hour, dict(
                            temperature=temperature, cloud_cover=cloud, weather_code=code if not rain[0] else 61,
                            precipitation=rain[0], precipitation_prob=rain[1], wind_speed=wind[0], wind_gust=wind[1],
                        )


def test_the_words_agree_with_the_numbers():
    """Across a grid of weather: sun words only with little cloud by day,
    hot words only when it is warm, cold words only when it is cold, mild
    words only in between, dry only when no rain is likely."""
    for suit in ("fullsuit", "partial", "none"):
        for hour, weather in _grid():
            point = at(hour, **weather)
            said, facts = say(point, suit), facts_of(point, suit)
            head = said["headline"].lower()
            text = f"{head} {said['line'].lower()}"
            where = (suit, hour, weather, said)
            if said["situation"] == "mild_grey":  # "no strong sun", "the clouds keep the sun off"
                assert facts.cloud >= verdict.GREY_MIN, where
            elif re.search(r"\b(sun|sunny|sunshine|bright|blue sky)\b", text):
                assert facts.cloud <= verdict.CLEAR_MAX and facts.when == "day", where
            if re.search(r"\b(hot|heat)\b", head):
                assert facts.temp_high >= 20, where
            if re.search(r"\bwarm\b", head):
                assert facts.temp_high >= 18, where
            if re.search(r"\b(cold|chilly|crisp|frosty)\b", head):
                assert facts.temp <= 5, where
            if re.search(r"\bmild\b", head):
                assert 12 < facts.temp <= 23, where
            if re.search(r"\bdry\b", head):
                assert facts.dry, where
            if re.search(r"\b(rain|drizzl\w*|showers?)\b", head) and said["situation"] != "freezing_rain":
                assert facts.wet_share > 0 or facts.chance >= 20, where


def test_no_temperature_no_verdict():
    point = at(temperature=None)
    assert say(point) is None
    assert verdict.for_hours([], "en") is None


# ------------------------------------------------------------- day parts


def test_day_parts_are_always_four_in_order():
    hours = [at(h, temperature=10 + h / 2, cloud_cover=10, weather_code=0) for h in range(8, 16)]
    profile = profiles.default()
    series = service.scored_series(hours, "en", profile, TZ)
    parts = verdict.day_parts(series, "en", profile, TZ, SEED)
    assert [p["key"] for p in parts] == ["morning", "afternoon", "evening", "night"]
    assert [(p["from"], p["to"]) for p in parts] == [
        ("06:00", "12:00"), ("12:00", "18:00"), ("18:00", "00:00"), ("00:00", "06:00")
    ]
    morning, afternoon, evening, night = parts
    assert night["hours"] == 0 and night["verdict"] is None
    assert morning["hours"] == 4 and afternoon["hours"] == 4
    assert morning["verdict"]["headline"] and afternoon["score"] is not None
    assert evening == {
        "key": "evening", "from": "18:00", "to": "00:00", "hours": 0, "score": None, "score_min": None,
        "color": None, "temp_max": None, "temp_min": None, "verdict": None, "dark": None,
    }


def test_day_parts_have_the_night_after_from_the_next_dates_small_hours():
    profile = profiles.default()
    day = [at(h, temperature=12, cloud_cover=10, weather_code=0) for h in range(8, 16)]
    # The next calendar day's 00:00 to 06:00, plus an hour outside the night.
    small = [at(h, temperature=4 + h, cloud_cover=90, weather_code=3, day=4) for h in (0, 1, 2, 3, 4, 5, 9)]
    series = service.scored_series(day + small, "en", profile, TZ)
    own = [e for e in series if datetime.fromisoformat(e["time"]).astimezone(TZ).day == day[0].time.astimezone(TZ).day]
    night_in = [e for e in series if e not in own]
    parts = verdict.day_parts(own, "en", profile, TZ, SEED, night_in)
    night = parts[3]
    assert night["key"] == "night" and (night["from"], night["to"]) == ("00:00", "06:00")
    assert night["hours"] == 6  # the 09:00 hour is not part of the night
    assert night["temp_min"] == 4 and night["verdict"]["headline"]


def test_day_parts_say_dark_from_the_sun_at_the_place_not_the_forecast():
    """A December evening far out is dark and a July noon is not, whatever
    the hours' own is_day says (the series here is scored without a place)."""
    profile = profiles.default()
    where = (53.56, 9.98)

    def parts_of(month: int, day: int):
        points = [
            WeatherPoint(time=datetime(2026, month, day, h, tzinfo=TZ).astimezone(timezone.utc),
                         temperature=8.0, humidity=70.0, wind_speed=2.0, wind_gust=4.0, cloud_cover=60.0,
                         precipitation=0.0, precipitation_prob=5.0, weather_code=3)
            for h in range(6, 24)
        ]
        series = service.scored_series(points, "en", profile, TZ)
        for entry in series:
            entry["is_day"] = True  # a source that wrongly says day all night
        return {p["key"]: p for p in verdict.day_parts(series, "en", profile, TZ, SEED, where=where)}

    winter = parts_of(12, 28)
    assert winter["evening"]["dark"] is True
    assert winter["morning"]["dark"] is False or winter["morning"]["dark"] is True  # a bool, not None
    assert winter["afternoon"]["dark"] is False
    assert winter["night"]["dark"] is None  # no hours
    summer = parts_of(7, 15)
    assert summer["afternoon"]["dark"] is False
    assert summer["evening"]["dark"] is False
    assert verdict.day_parts([], "en", profile, TZ, SEED, where=where)[2]["dark"] is None


# ------------------------------------------------------------- in the API


def test_the_event_page_carries_verdicts_beside_the_old_advice(catalogue, forecast):
    start = _today() + timedelta(days=2)
    catalogue(_entry("con", start.isoformat(), (start + timedelta(days=1)).isoformat()))
    body = TestClient(app).get("/api/summary?event=con").json()

    now = body["fsi"]
    assert now["advice"] and now["label"]  # unchanged
    assert set(now["verdict"]) == {"situation", "headline", "line", "safety", "cause"}

    assert all(entry["verdict"]["headline"] for entry in body["fsi_series"])
    for day in body["daily"]:
        assert day["verdict"]["situation"]
        assert [p["key"] for p in day["day_parts"]] == ["morning", "afternoon", "evening", "night"]
    forecast_days = [d for d in body["event"]["days"] if d["source"] == "forecast"]
    assert forecast_days and all(d["summary"]["verdict"]["line"] for d in forecast_days)
    assert all(d["summary"]["advice"] for d in forecast_days)  # unchanged
    assert body["event"]["summary"]["verdict"]["headline"]


def test_the_verdicts_speak_german(catalogue, forecast):
    start = _today() + timedelta(days=2)
    catalogue(_entry("con", start.isoformat(), (start + timedelta(days=1)).isoformat()))
    english = TestClient(app).get("/api/summary?event=con").json()
    german = TestClient(app).get("/api/summary?event=con&lang=de").json()
    assert english["fsi"]["verdict"]["situation"] == german["fsi"]["verdict"]["situation"]
    assert english["fsi"]["verdict"]["line"] != german["fsi"]["verdict"]["line"]


def test_the_front_page_card_has_the_verdict_and_the_suit_comparison_stays_numbers(catalogue, forecast):
    start = _today() + timedelta(days=2)
    catalogue(_entry("con", start.isoformat(), (start + timedelta(days=1)).isoformat(), attendance=900))
    body = TestClient(app).get("/api/featured/con").json()
    now = body["block"]["now"]
    assert now["advice"] and now["verdict"]["headline"]
    assert all("verdict" not in (suit or {}) for suit in body["block"]["by_suit"]["suits"].values())
    assert all(d["summary"]["verdict"] for d in body["event"]["days"] if d["summary"])


def test_the_venue_summary_has_them_too(forecast):
    body = TestClient(app).get("/api/summary?suit=none").json()
    assert body["fsi"]["verdict"]["situation"]
    assert body["daily"][0]["verdict"] and len(body["daily"][0]["day_parts"]) == 4
    # The venue's hours stay lean: only the event page words every hour.
    assert "verdict" not in body["fsi_series"][0]


def test_day_outlook_can_leave_the_words_out(catalogue, forecast):
    start = _today() + timedelta(days=2)
    catalogue(_entry("con", start.isoformat(), (start + timedelta(days=1)).isoformat()))
    event = events.get("con")
    raw = service.place_forecast(event.place())
    series = service.scored_series(raw["points"], "en", profiles.default(), event.tz)
    days, overall = events.day_outlook(event, series, "en", profiles.default(), verdicts=False)
    assert "verdict" not in overall
    assert all("verdict" not in d["summary"] for d in days if d["summary"])


# ------------------------------------------- advice needs its own reason

DRINK = re.compile(r"\b(water|drink|hydrat\w*|shade|cool down|trink\w*|Wasser|Schatten)\b", re.I)
JACKET = re.compile(r"\b(jacket|coat|gloves|wrap up|warm layer\w*|Jacke\w*|Handschuhe|warm an)\b", re.I)
RAIN_GEAR = re.compile(r"\brain|umbrella|\bRegen|Schirm", re.I)


def _wide_grid():
    """Every variable moved on its own and together, wet ground included."""
    for temperature in (-18, -5, 0, 3, 6, 9, 13, 16, 19, 23, 27, 32):
        for humidity in (30, 60, 95):
            for cloud, code in ((5, 0), (95, 3)):
                for rain in ((0.0, 0, None), (0.0, 15, 6.0), (0.0, 45, None), (1.5, 90, 4.0)):
                    for wind in ((0.3, 1.0), (2.5, 5.0), (7.0, 12.0), (9.0, 17.0)):
                        for hour in (3, 14, 20):
                            yield hour, dict(
                                temperature=temperature, humidity=humidity, cloud_cover=cloud,
                                weather_code=61 if rain[0] else code, precipitation=rain[0],
                                precipitation_prob=rain[1], precipitation_24h=rain[2],
                                wind_speed=wind[0], wind_gust=wind[1],
                            )


def test_a_dry_six_degrees_is_never_told_to_drink():
    """The maintainer, 2026-12-27: "stay hydrated" at 6 deg C and dry, because the advice
    hung on the score. Wet ground alone had pulled that hour down to "okay"."""
    weather = dict(temperature=6, humidity=50, precipitation_prob=10, precipitation_24h=4.0)
    assert fsi.compute(at(**weather)).score < 7
    for lang in ("en", "de"):
        said = say(at(**weather), lang=lang)
        assert said["situation"] == "wet_ground"
        assert not DRINK.search(said["line"])


def test_every_piece_of_advice_has_its_reason_in_the_forecast():
    for suit in ("fullsuit", "partial", "none"):
        for hour, weather in _wide_grid():
            point = at(hour, **weather)
            facts = facts_of(point, suit)
            for lang in ("en", "de"):
                for day in ("a", "b", "c", "d"):  # other seeds, other phrasings
                    said = say(point, suit, lang, seed=day)
                    where = (suit, hour, weather, said)
                    if DRINK.search(said["line"]):
                        assert facts.cooling and facts.temp_high >= 15, where
                    if JACKET.search(said["line"]) and not RAIN_GEAR.search(said["line"]):
                        assert facts.temp_low <= verdict.JACKET_MAX, where
                    if RAIN_GEAR.search(said["line"]):
                        assert facts.wet_share > 0 or facts.chance >= 20 or facts.freezing_rain or facts.wet_ground, where


def test_every_list_has_a_way_that_needs_no_reason():
    for situation, table in verdict.PHRASES.items():
        for key, options in table.items():
            assert any(phrase.needs is None for phrase in options), (situation, key)
            for phrase in options:
                assert phrase.needs in (None, "cooling", "jacket"), (situation, key)


def test_the_scale_says_how_good_not_what_to_do_about_the_weather():
    """A band knows only the score, so its sentence may not name the weather."""
    for suit in ("fullsuit", "none"):
        for lang in ("en", "de"):
            for band in fsi.band_scale(lang, profiles.preset(suit)):
                for pattern in (DRINK, JACKET, RAIN_GEAR):
                    assert not pattern.search(band["advice"]), band


def test_the_advice_is_the_verdicts_line_except_where_the_law_forbids_it():
    said = {"line": "Bring an umbrella."}
    assert verdict.advice_of(said, "Okay.", "DE") == "Bring an umbrella."
    assert verdict.advice_of(said, "Okay.", "jp") == "Okay."
    assert verdict.advice_of(None, "Okay.", "DE") == "Okay."
