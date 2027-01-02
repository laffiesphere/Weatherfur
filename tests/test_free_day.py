"""The free Open-Meteo day: what a place of an outside caller may cost.

Every test fakes ``openmeteo._get`` and ``_meta``: nothing asks the network. The
fake counts the requests, so a test can say "one place, this many requests".
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app import store
from app.cons import placeinfo
from app.dwd import pollen, stations
from app.dwd.client import TTLCache, cache
from app.providers import catalogue, openmeteo
from app.weather import point

HOUR = timedelta(hours=1)
#: The real one, before the fixture puts its fake in place.
REAL_GET = openmeteo._get
#: Mid-Atlantic: no DWD station in reach, so the chain is the world chain
#: (two models and two ensembles) and the place costs a zone and four requests.
AZORES = (0.501, -30.002)


@pytest.fixture(autouse=True)
def fake_openmeteo(monkeypatch):
    requests = []
    base = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0) - 40 * HOUR
    times = [int((base + n * HOUR).timestamp()) for n in range(300)]

    def get(url, params):
        requests.append(dict(params))
        if params.get("timezone") == "auto":
            return {"timezone": "Atlantic/Azores"}
        hourly = {"time": times, "temperature_2m": [14.0] * len(times), "weather_code": [1] * len(times)}
        if "precipitation" in params["hourly"] and "temperature_2m" not in params["hourly"]:
            hourly["precipitation"] = [0.0] * len(times)
            for member in range(1, 61):
                hourly[f"precipitation_member{member:02d}"] = [0.0] * len(times)
        return {"hourly": hourly, "latitude": params["latitude"], "longitude": params["longitude"], "elevation": 0}

    now = datetime.now(timezone.utc)
    meta = {
        "last_run_initialisation_time": int((now - 3 * HOUR).timestamp()),
        "last_run_availability_time": int((now - HOUR).timestamp()),
        "data_end_time": int((now + 200 * HOUR).timestamp()),
    }
    monkeypatch.setattr(openmeteo, "_get", get)
    monkeypatch.setattr(openmeteo, "_meta", lambda model: meta)
    monkeypatch.setattr(
        placeinfo, "timezone_of", lambda lat, lon: get("", {"timezone": "auto", "latitude": lat, "longitude": lon})["timezone"]
    )
    monkeypatch.setattr(pollen, "at_point", lambda *a, **k: [])
    monkeypatch.setattr(stations, "fetch_bytes", lambda *a, **k: stations.BUNDLED.read_bytes())
    for table in (point._point_cache, point._seen_points, openmeteo._calls, openmeteo._last_run, openmeteo._adhoc_last_run):
        table.clear()
    point._new_station_budget.reset()
    openmeteo._day_count = (0.0, None, 0)
    openmeteo.forecast_cache.clear()
    openmeteo.adhoc_cache.clear()
    openmeteo.ahead._used.clear()
    cache.clear()
    return requests


def _use_up(share: float) -> None:
    """Calls already sent today, as the store remembers them."""
    store.add_call("openmeteo", n=int(share * openmeteo.LIMITS["day"]))
    openmeteo._day_count = (0.0, None, 0)


def test_two_points_in_one_cell_cause_the_requests_of_one(fake_openmeteo):
    first = point.forecast(latitude=0.501, longitude=-30.002)
    cost = len(fake_openmeteo)
    assert cost >= 3  # the zone, and the models of the chain
    second = point.forecast(latitude=0.504, longitude=-29.998)
    assert len(fake_openmeteo) == cost
    # The answer keeps the coordinates the caller gave.
    assert first["requested"] == {"latitude": 0.501, "longitude": -30.002}
    assert second["requested"] == {"latitude": 0.504, "longitude": -29.998}


def test_the_forecast_is_asked_at_the_middle_of_the_cell(fake_openmeteo):
    point.forecast(latitude=0.504, longitude=-30.004)
    asked = {(r["latitude"], r["longitude"]) for r in fake_openmeteo}
    assert asked == {(0.5, -30.0)}


def test_the_zone_is_paid_for_before_it_is_asked(fake_openmeteo, monkeypatch):
    monkeypatch.setattr(point._new_station_budget, "limit", 1)
    point.forecast(latitude=10.0, longitude=-40.0)
    asked = len(fake_openmeteo)
    with pytest.raises(point.PointError) as refused:
        point.forecast(latitude=20.0, longitude=-40.0)
    assert refused.value.status == 503
    assert len(fake_openmeteo) == asked


def test_a_new_place_waits_when_sixty_percent_of_the_day_is_used(fake_openmeteo):
    _use_up(0.6)
    with pytest.raises(point.PointError) as refused:
        point.forecast(latitude=10.0, longitude=-40.0)
    assert refused.value.status == 503
    assert "00:00 UTC" in refused.value.detail
    assert fake_openmeteo == []


def test_below_the_share_a_new_place_is_served(fake_openmeteo):
    _use_up(0.59)
    assert point.forecast(latitude=10.0, longitude=-40.0)["status"] == "live"


def test_a_place_that_is_loaded_goes_on_when_the_day_is_used(fake_openmeteo):
    point.forecast(latitude=AZORES[0], longitude=AZORES[1])
    cost = len(fake_openmeteo)
    _use_up(0.9)
    assert point.forecast(latitude=AZORES[0], longitude=AZORES[1])["status"] == "live"
    assert len(fake_openmeteo) == cost


def test_an_event_or_the_venue_is_never_refused(fake_openmeteo, monkeypatch):
    from app.config import settings

    _use_up(0.9)
    spot = (settings.location.latitude, settings.location.longitude)
    assert point._listed_spot(point.cell_of(*spot)) == spot
    # Its square is free: no stop and no charge, whatever the day looks like.
    monkeypatch.setattr(point._new_station_budget, "limit", 1)
    point._budget_point(point.cell_of(*spot), None, None, listed=True)  # a listed place is not even looked at
    # The forecast of an event is not a place of a caller and has no stop.
    assert openmeteo.fetch(catalogue.get("ecmwf_ifs"), 0.5, -30.0, 48)["points"]


def test_an_own_server_or_a_key_has_no_stop(fake_openmeteo, monkeypatch):
    monkeypatch.setattr(openmeteo, "_options", lambda: {"api_key": "x"})
    _use_up(0.99)
    assert openmeteo.new_places_stopped() is False
    assert point.forecast(latitude=10.0, longitude=-40.0)["status"] == "live"


def test_the_count_of_today_survives_a_restart_and_is_read_through_a_cache(monkeypatch):
    store.add_call("openmeteo", n=500)
    openmeteo._calls.clear()  # a restart forgets the memory
    assert openmeteo.calls_sent_today() == 500
    store.add_call("openmeteo", n=100)
    assert openmeteo.calls_sent_today() == 500  # not read again yet
    monkeypatch.setattr(openmeteo, "DAY_COUNT_CACHE_S", 0)
    assert openmeteo.calls_sent_today() == 600


def test_places_of_callers_have_a_cache_of_their_own(fake_openmeteo, monkeypatch):
    held = openmeteo.forecast_cache.get_or_fetch("om:fc:event", 3600, lambda: {"event": True})
    monkeypatch.setattr(openmeteo, "adhoc_cache", TTLCache(max_entries=8))
    for n in range(6):
        point.forecast(latitude=10.0 + n, longitude=-40.0)
    assert openmeteo.forecast_cache.peek("om:fc:event", 3600) == held
    assert not [key for key in openmeteo.forecast_cache._data if key != "om:fc:event"]
    assert 0 < len(openmeteo.adhoc_cache._data) <= 8


def test_the_ensemble_of_a_place_is_kept_apart_too(fake_openmeteo):
    point.forecast(latitude=AZORES[0], longitude=AZORES[1])
    assert [key for key in openmeteo.adhoc_cache._data if key.startswith("om:ens")]
    assert not openmeteo.forecast_cache._data


def test_a_forecast_an_event_holds_is_read_not_asked_again():
    openmeteo.forecast_cache.get_or_fetch("om:fc:x", 3600, lambda: 1)
    with openmeteo.adhoc_places():
        assert openmeteo._space("om:fc:x")[0] is openmeteo.forecast_cache
        assert openmeteo._space("om:fc:y")[0] is openmeteo.adhoc_cache
    assert openmeteo._space("om:fc:y")[0] is openmeteo.forecast_cache


def test_a_place_of_a_caller_is_not_brought_up_to_date_ahead_of_the_hour(fake_openmeteo):
    point.forecast(latitude=AZORES[0], longitude=AZORES[1])
    assert openmeteo.ahead._used == {}
    openmeteo.fetch(catalogue.get("ecmwf_ifs"), 0.5, -30.0, 48)
    assert len(openmeteo.ahead._used) == 1


def test_from_eighty_percent_on_only_events_still_ask(monkeypatch):
    sent = []
    monkeypatch.setattr(openmeteo, "_ask", lambda url, params: sent.append(url) or {})
    _use_up(0.79)
    with openmeteo.adhoc_places():
        REAL_GET("https://weather.test", {})
    _use_up(0.01)
    with openmeteo.adhoc_places(), pytest.raises(openmeteo.Paused):
        REAL_GET("https://weather.test", {})
    REAL_GET("https://weather.test", {})  # an event's
    assert len(sent) == 2
