"""Suit profiles: the index for a full suit, part of one, or none."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.cons import profiles
from app.weather import fsi
from app.main import app
from app.models import WeatherPoint

from tests.test_api import stub_dwd, clear_cache  # noqa: F401 - fixtures

NOON = datetime(2026, 7, 15, 12, tzinfo=timezone.utc)


def _point(**kwargs) -> WeatherPoint:
    base = dict(
        time=NOON,
        temperature=20.0,
        humidity=60.0,
        wind_speed=2.5,
        wind_gust=5.0,
        cloud_cover=50.0,
        precipitation=0.0,
        precipitation_prob=10.0,
        weather_code=2,
    )
    base.update(kwargs)
    return WeatherPoint(**base)


HOURS = {
    "mild": _point(),
    "hot": _point(temperature=29.0, humidity=65.0, cloud_cover=10.0, solar_radiation=700.0),
    "calm_hot": _point(temperature=27.0, humidity=60.0, wind_speed=0.3),
    "showery": _point(precipitation=0.4, precipitation_prob=60.0, weather_code=61),
    "wet_ground": _point(precipitation_24h=6.0),
    "gusty": _point(wind_speed=9.0, wind_gust=16.0),
    "storm": _point(wind_speed=14.0, wind_gust=22.0),
    "thunder": _point(precipitation=2.0, precipitation_prob=80.0, weather_code=95),
    "freezing": _point(temperature=-4.0, humidity=80.0, wind_speed=6.0, cloud_cover=100.0),
}


# ------------------------------------------------------------- parsing


def test_presets_parse_to_their_parts():
    assert profiles.parse("partial").parts == {"head", "handpaws", "tail"}
    assert profiles.parse("fullpartial").parts == {"head", "handpaws", "feetpaws", "tail"}
    assert profiles.parse("none").parts == frozenset()
    assert profiles.parse(None).is_full
    assert profiles.parse("").is_full


def test_parts_parse_in_any_order_and_name_their_preset():
    assert profiles.parse("tail, HEAD,handpaws").key == "partial"
    assert profiles.parse("head,tail").key == "custom"
    assert profiles.parse("head,tail").token() == "head,tail"
    assert profiles.parse("tail,head").token() == "head,tail"


def test_unknown_parts_are_refused():
    with pytest.raises(ValueError):
        profiles.parse("head,wings")


def test_exposure_is_one_in_a_full_suit_and_zero_in_none():
    full, none = profiles.preset("fullsuit"), profiles.preset("none")
    for factor in profiles.FACTORS:
        assert full.exposure(factor) == 1.0
        assert none.exposure(factor) == 0.0


def test_every_factor_column_sums_to_one():
    table = profiles.exposure_table()
    for factor in profiles.FACTORS:
        assert sum(table[part][factor] for part in profiles.PARTS) == pytest.approx(1.0)


# ------------------------------------------------------------- scoring


@pytest.mark.parametrize("name", sorted(HOURS))
def test_a_full_suit_is_the_index_as_it_always_was(name):
    point = HOURS[name]
    plain = fsi.compute(point, "en")
    full = fsi.compute(point, "en", profiles.preset("fullsuit"))
    assert full.score == plain.score
    assert full.subscores == plain.subscores
    assert full.advice == plain.advice


@pytest.mark.parametrize("name", ["hot", "calm_hot", "showery", "wet_ground", "gusty"])
def test_less_suit_never_scores_worse_in_heat_rain_or_wind(name):
    point = HOURS[name]
    scores = [
        fsi.compute(point, "en", profiles.preset(key)).score
        for key in ("fullsuit", "fullpartial", "partial", "none")
    ]
    assert scores == sorted(scores), scores


def test_heat_is_much_kinder_out_of_suit():
    point = HOURS["hot"]
    assert fsi.compute(point, "en", profiles.preset("none")).score >= (
        fsi.compute(point, "en", profiles.preset("fullsuit")).score + 1.5
    )


def test_dead_calm_only_hurts_in_suit():
    point = HOURS["calm_hot"]
    none = fsi.compute(point, "en", profiles.preset("none"))
    assert "no wind" not in none.subscores["thermal_humidity"]["reason"]
    full = fsi.compute(point, "en", profiles.preset("fullsuit"))
    assert "no wind, -2" in full.subscores["thermal_humidity"]["reason"]


def test_wet_ground_is_about_feet_and_tails():
    point = HOURS["wet_ground"]
    head_only = fsi.compute(point, "en", profiles.parse("head"))
    feet = fsi.compute(point, "en", profiles.parse("feetpaws"))
    assert "wet ground" not in head_only.subscores["precipitation"]["reason"]
    assert "wet ground" in feet.subscores["precipitation"]["reason"]


def test_lightning_caps_everyone():
    point = HOURS["thunder"]
    for key in profiles.PRESETS:
        assert fsi.compute(point, "en", profiles.preset(key)).subscores["precipitation"]["score"] <= 2.0


def test_severe_gusts_cap_everyone_strong_gusts_mostly_heads():
    storm = HOURS["storm"]
    for key in profiles.PRESETS:
        assert fsi.compute(storm, "en", profiles.preset(key)).subscores["wind"]["score"] <= 1.0
    gusty = HOURS["gusty"]
    assert fsi.compute(gusty, "en", profiles.preset("fullsuit")).subscores["wind"]["score"] <= 3.0
    assert fsi.compute(gusty, "en", profiles.preset("none")).subscores["wind"]["score"] > 3.0


def test_the_cold_costs_people_out_of_suit_not_in_one():
    point = HOURS["freezing"]
    full = fsi.compute(point, "en", profiles.preset("fullsuit"))
    none = fsi.compute(point, "en", profiles.preset("none"))
    assert full.subscores["thermal_humidity"]["score"] == 10.0
    assert none.subscores["thermal_humidity"]["score"] < 8.0
    assert "wind chill" in none.subscores["thermal_humidity"]["reason"]


def test_advice_out_of_suit_never_mentions_the_suit():
    for score in (9.5, 7.5, 6.0, 4.0, 1.0):
        label, _color, advice = fsi._band(score, "en", profiles.preset("none"))
        assert "suit" not in advice.lower(), (label, advice)


def test_the_scale_carries_the_advice_for_the_profile():
    plain = fsi.band_scale("en", profiles.preset("none"))
    suited = fsi.band_scale("en", profiles.preset("partial"))
    assert [b["color"] for b in plain] == [b["color"] for b in suited]
    assert plain[0]["advice"] != suited[0]["advice"]


# ------------------------------------------------------------- API


def test_summary_is_scored_for_the_profile_asked_for(stub_dwd):  # noqa: F811
    client = TestClient(app)
    body = client.get("/api/summary?suit=none").json()
    assert body["profile"]["key"] == "none"
    assert body["profile"]["suited"] is False
    default = client.get("/api/summary").json()
    assert default["profile"]["key"] == "fullsuit"


def test_a_bad_profile_is_a_422(stub_dwd):  # noqa: F811
    client = TestClient(app)
    assert client.get("/api/summary?suit=wings").status_code == 422
    assert client.get("/api/v1/fsi?suit=wings").status_code == 422


def test_v1_says_which_profile_it_scored(stub_dwd):  # noqa: F811
    client = TestClient(app)
    assert client.get("/api/v1/fsi").json()["meta"]["suit"] == "fullsuit"
    assert client.get("/api/v1/fsi?suit=tail,head").json()["meta"]["suit"] == "head,tail"
