"""The chance of a thunderstorm (2026-12-21): an ensemble's share of members
with a thunderstorm code, carried beside the chance of rain."""

from __future__ import annotations

import pytest

from app.weather import service
from app.providers import catalogue, chain, openmeteo, sources
from tests.test_providers import HOUR, WARSAW, _now, _om_payload, _place, _points


def _members(model_id, count):
    model = catalogue.get(model_id)
    return type(model)(**{**model.__dict__, "members": count})


def test_thunder_is_the_share_of_members_with_a_thunderstorm_code():
    columns = {
        "weather_code": [95.0, 61.0, None],
        "weather_code_member01": [61.0, 3.0, None],
        "weather_code_member02": [96.0, 3.0, None],
        "weather_code_member03": [3.0, 99.0, 95.0],
    }
    thunder = openmeteo.parse_thunder(_om_payload(3, **columns), _members("ecmwf_ens", 4), 48)
    now = _now()
    assert thunder[now] == 50.0
    assert thunder[now + HOUR] == 25.0
    # One member of four is too few to say anything.
    assert now + 2 * HOUR not in thunder


def test_an_answer_without_weather_codes_has_no_thunder():
    payload = _om_payload(2, precipitation=[0.0, 1.0])
    assert openmeteo.parse_thunder(payload, _members("ecmwf_ens", 1), 48) == {}


def test_the_ensemble_request_asks_for_the_weather_codes(monkeypatch):
    seen = {}

    def fake_get(url, params):
        seen.update(params)
        return _om_payload(2, precipitation=[0.0, 1.0], weather_code=[95.0, 3.0])

    monkeypatch.setattr(openmeteo, "_get", fake_get)
    monkeypatch.setattr(openmeteo, "run_info", lambda m: {"init": None, "available": None, "confirmed": False})
    openmeteo.forecast_cache.clear()
    try:
        result = openmeteo.fetch_probability(_members("ecmwf_ens", 1), *WARSAW, 48, 0.1)
    finally:
        openmeteo.forecast_cache.clear()
    assert "weather_code" in seen["hourly"].split(",")
    assert result["thunder"][_now()] == 100.0


@pytest.fixture
def models(monkeypatch):
    answers = {"forecast": {}, "probability": {}, "thunder": {}}

    def fetch(model, lat, lon, hours):
        return {"points": answers["forecast"][model.id], "issued": _now() - 3 * HOUR,
                "run_confirmed": True, "grid": {}}

    def fetch_probability(model, lat, lon, hours, threshold):
        return {"probability": answers["probability"][model.id], "thunder": answers["thunder"].get(model.id),
                "issued": None, "run_confirmed": False, "members": model.members}

    monkeypatch.setattr(openmeteo, "fetch", fetch)
    monkeypatch.setattr(openmeteo, "fetch_probability", fetch_probability)
    return answers


def test_the_chain_takes_thunder_from_the_same_ensemble_as_the_rain(models):
    now = _now()
    models["forecast"]["icon_eu"] = _points("icon_eu", 24)
    models["probability"]["icon_eu_eps"] = {now + HOUR * n: 60.0 for n in range(24)}
    models["thunder"]["icon_eu_eps"] = {now + HOUR * n: 15.0 for n in range(24)}
    chosen = sources.parse({"forecast": ["icon_eu"], "probability": ["icon_eu_eps"]})
    out = chain.forecast(_place(WARSAW, chosen), 12)
    point = next(p for p in out["points"] if p.time == now)
    assert point.precipitation_prob == 60.0
    assert point.thunder_prob == 15.0
    # And the hour on the page carries it.
    assert service._series_detail(point)["thunder_prob"] == 15.0


def test_an_ensemble_answer_cached_without_thunder_leaves_it_unknown(models):
    now = _now()
    models["forecast"]["icon_eu"] = _points("icon_eu", 24)
    models["probability"]["icon_eu_eps"] = {now + HOUR * n: 60.0 for n in range(24)}
    chosen = sources.parse({"forecast": ["icon_eu"], "probability": ["icon_eu_eps"]})
    out = chain.forecast(_place(WARSAW, chosen), 12)
    assert next(p for p in out["points"] if p.time == now).thunder_prob is None
