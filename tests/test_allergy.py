"""The reader's pollen allergy in the score (2026-12-13, app/weather/allergy.py).

Offline: the pollen readings are faked, the forecast comes from the event API
tests' world (two stations, an event in Munich)."""

from __future__ import annotations

from datetime import date, datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.weather import allergy, fsi
from app.dwd import pollen as dwd_pollen
from app.main import app
from app.models import WeatherPoint
from app.providers import cams, openmeteo
from tests.test_event_api import _day, world  # noqa: F401 - the fixture

client = TestClient(app)


def point(hour: int = 3, **kwargs) -> WeatherPoint:
    base = dict(temperature=14.0, humidity=60.0, wind_speed=2.5, wind_gust=4.0,
                precipitation=0.0, precipitation_prob=0.0, cloud_cover=50.0)
    base.update(kwargs)
    return WeatherPoint(time=datetime(2026, 5, 10, hour, tzinfo=timezone.utc), **base)


HIGH_BIRCH = {"species": "birch", "level": "high", "value": 120.0, "score": 2.0}
NONE = {"species": None, "level": "none", "value": 0.0, "score": 10.0}


# ------------------------------------------------------------------ the score


def test_no_allergy_is_the_index_as_it_was():
    plain = fsi.compute(point())
    assert fsi.compute(point(), pollen=None) == plain
    assert "pollen" not in plain.subscores
    assert fsi.compute_series([point()]) == fsi.compute_series([point()], pollen=None)


def test_a_high_pollen_day_caps_the_hour():
    plain = fsi.compute(point())
    allergic = fsi.compute(point(), pollen=HIGH_BIRCH)
    assert plain.score >= 8.5
    assert allergic.score == 2.0
    part = allergic.subscores["pollen"]
    assert part["score"] == 2.0 and part["weight"] == 0.0
    assert part["species"] == "birch" and part["level"] == "high"
    assert part["reason"] == "Pollen: birch high"
    # The other parts are untouched: pollen only holds the hour down.
    for key in ("thermal_humidity", "precipitation", "wind", "stickiness"):
        assert allergic.subscores[key] == plain.subscores[key]


def test_a_cap_never_raises_a_worse_hour():
    wet = point(precipitation=2.0, precipitation_prob=90.0)
    assert fsi.compute(wet, pollen={**HIGH_BIRCH, "level": "low", "score": 8.0}).score == fsi.compute(wet).score


def test_nothing_in_the_air_changes_nothing_but_says_so():
    allergic = fsi.compute(point(), pollen=NONE, lang="de")
    assert allergic.score == fsi.compute(point(), lang="de").score
    assert allergic.subscores["pollen"]["score"] == 10.0
    assert "keine deiner Pollen" in allergic.subscores["pollen"]["reason"]


def test_pollen_takes_the_lost_points_when_it_decides():
    result = fsi.compute(point(), pollen=HIGH_BIRCH)
    cost = fsi.costliest(result.subscores)
    assert cost["key"] == "pollen" and cost["alone"] is True and cost["lost"] == 8.0


def test_the_series_carries_species_and_level():
    entry = fsi.compute_series([point()], pollen=lambda when: HIGH_BIRCH)[0]
    assert entry["score"] == 2.0
    assert entry["subscores"]["pollen"] == {
        "score": 2.0, "reason": "Pollen: birch high", "species": "birch", "level": "high",
    }


def test_the_levels_are_five_round_numbers():
    assert allergy.LEVEL_SCORES == {"none": 10.0, "low": 8.0, "moderate": 5.0, "high": 2.0, "very_high": 1.0}


# -------------------------------------------------------------- the readings


def test_the_allergy_parses_like_a_suit():
    assert allergy.parse("grasses,birch") == ("birch", "grasses")
    assert allergy.parse("Birch grasses birch") == ("birch", "grasses")
    assert allergy.parse("") == () and allergy.parse(None) == () and allergy.parse("none") == ()
    with pytest.raises(ValueError):
        allergy.parse("cats")


def test_the_worst_chosen_species_of_the_day_counts():
    day = date(2026, 5, 10)
    days = {"2026-05-10": {"birch": 60.0, "grasses": 12.0, "hazel": 400.0}}
    # hazel is very high but not chosen; birch (high) beats grasses (moderate)
    load = allergy.day_load(days, "cams", ("birch", "grasses"), day)
    assert load["species"] == "birch" and load["level"] == "high" and load["score"] == 2.0
    # CAMS has no hazel: asking for it alone knows nothing
    assert allergy.day_load(days, "cams", ("hazel",), day) is None
    # a day past the forecast knows nothing either
    assert allergy.day_load(days, "cams", ("birch",), date(2026, 5, 20)) is None
    # next to nothing in the air is "none", which is still an answer
    assert allergy.day_load({"2026-05-10": {"birch": 0.2}}, "cams", ("birch",), day)["level"] == "none"


def test_out_of_season_at_dwd_means_none_in_the_air():
    load = allergy.day_load({}, "dwd", ("birch",), date(2026, 12, 13))
    assert load == {"species": None, "level": "none", "value": 0.0, "score": 10.0}


def test_no_pollen_forecast_outside_europe():
    class Place:
        latitude, longitude, country = 40.44, -79.99, "US"

    assert allergy.source_for(Place()) is None
    assert allergy.species_of(None) == []
    info = allergy.describe(Place(), ("birch",))
    assert info["source"] is None and info["species"] == [] and info["applied"] is False


def test_cams_hours_are_averaged_per_day(monkeypatch):
    times = [f"2026-05-10T{h:02d}:00" for h in range(24)] + [f"2026-05-11T{h:02d}:00" for h in range(24)]
    birch = [100.0] * 12 + [0.0] * 12 + [5.0] * 24

    def fake_get(url, params):
        assert params["forecast_days"] == 4
        hourly = {"time": times, **{v: [0.0] * 48 for v in cams.SPECIES.values()}}
        hourly["birch_pollen"] = birch
        return {"hourly": hourly}

    monkeypatch.setattr(allergy.cache, "get_or_fetch", lambda key, ttl, fetch: fetch())
    monkeypatch.setattr(cams.cache, "get_or_fetch", lambda key, ttl, fetch: fetch())
    monkeypatch.setattr(openmeteo, "_get", fake_get)
    days = allergy._cams_days(48.2, 16.4)
    assert days["2026-05-10"]["birch"] == 50.0
    assert days["2026-05-11"]["birch"] == 5.0


# ------------------------------------------------------------- on the page


def _forecast(body):
    return {entry["time"]: entry["score"] for entry in body["fsi_series"]}


def test_the_event_page_scores_with_the_allergy(world, monkeypatch):  # noqa: F811
    # A high birch day on the event's own day, nothing known about the others.
    # The day is Berlin's, like the event's: UTC is still on the day before at 00:30.
    flying = date.fromisoformat(_day(2))
    monkeypatch.setattr(dwd_pollen, "in_season", lambda key, when=None: True)
    monkeypatch.setattr(allergy, "daily", lambda place, source: {flying.isoformat(): {"birch": 120.0}})

    plain = client.get("/api/summary", params={"event": "munich-meet"}).json()
    allergic = client.get("/api/summary", params={"event": "munich-meet", "allergy": "birch"}).json()

    # The menu's offer comes with every event page; the choice only with one.
    assert plain["allergy"]["chosen"] == [] and plain["allergy"]["source"] == "dwd"
    assert "birch" in plain["allergy"]["species"] and "olive" not in plain["allergy"]["species"]
    assert "pollen" not in plain["subscore_labels"]
    assert allergic["allergy"]["chosen"] == ["birch"] and allergic["allergy"]["applied"] is True
    assert allergic["subscore_labels"]["pollen"] == "Pollen"

    before, after = _forecast(plain), _forecast(allergic)
    assert before.keys() == after.keys()
    for time, score in after.items():
        on_the_day = datetime.fromisoformat(time).astimezone(timezone.utc).date() == flying
        if on_the_day:
            assert score <= 2.0
        else:
            assert score == before[time]  # no reading that day: untouched

    marked = {day["date"]: day.get("pollen") for day in allergic["daily"]}
    assert marked[flying.isoformat()] == {"species": "birch", "level": "high"}
    assert all("pollen" not in day for day in plain["daily"])


def test_an_unknown_allergy_is_refused(world):  # noqa: F811
    response = client.get("/api/summary", params={"event": "munich-meet", "allergy": "cats"})
    assert response.status_code == 422
